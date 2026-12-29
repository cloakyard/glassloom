// Browser-routed touch is required for scroll arbitration and implicit
// capture. Never dispatch a synthetic pointercancel to simulate a real pan.
export async function openTouch(page,target) {
  const session = await page.context().newCDPSession(page);
  const monitor = await target?.evaluateHandle(monitorTouch);
  const points = new Map(), used = new Set();
  const send = (type,touchPoints) => session.send("Input.dispatchTouchEvent",{type,touchPoints});
  async function start(x,y,finger=1,element) {
    if (element) await monitor.evaluate((m,[id,target])=>m.expect(id,target),[finger,element]);
    const point = {id:finger,x,y};
    await send("touchStart",[...points.values(),point]);
    points.set(finger,point);
    used.add(finger);
  }
  async function move(x,y,finger=1) {
    const next = {id:finger,x,y};
    await send("touchMove",Array.from(points.values(),p=>p.id===finger ? next : p));
    points.set(finger,next);
  }
  async function lift(finger) {
    // Chromium takes the released contacts on touchEnd. An empty list
    // lifts all contacts. touchCancel only supports the whole sequence.
    await send("touchEnd",finger===undefined ? [] : [points.get(finger)]);
    if (finger===undefined) points.clear();
    else points.delete(finger);
  }
  async function cancel() {
    await send("touchCancel",[]);
    points.clear();
  }
  return {
    start,move,lift,cancel,
    get active() { return [...points.keys()]; },
    used:finger=>used.has(finger),
    read:()=>monitor?.evaluate(m=>m.read()),
    async close() {
      if (points.size) await cancel().catch(()=>{});
      if (monitor) {
        await monitor.evaluate(m=>m.stop()).catch(()=>{});
        await monitor.dispose().catch(()=>{});
      }
      await session.detach().catch(()=>{});
    }
  };
}

export async function withTouch(page,run) {
  const touch = await openTouch(page);
  try { await run(touch); } finally { await touch.close(); }
}

// Pointer IDs are assigned by Chromium and differ from touch identifiers.
// Associate each verified start with its actual pointer. Keep a bounded
// history on the same clock even if the first finger lifts before the rest.
function monitorTouch(target) {
  const controller = new AbortController();
  const options = {capture:true,passive:true,signal:controller.signal};
  const pointers = new Map(), contacts = new Map();
  let pending, start, active = [];
  function expect(finger,element) {
    pending = {finger,element};
  }
  expect(1,target);
  const observe = event=>{
    if (!event.isTrusted) return;
    if (event.type.startsWith("touch")) {
      active = Array.from(event.touches,p=>p.identifier);
      // A single cancellation can list multiple changed touches and
      // appear once on each target. Never overwrite another finger's lift.
      for (const point of event.changedTouches) {
        const state = contacts.get(point.identifier);
        if (state && !state.touchEnd) {
          if (event.type==="touchend" || event.type==="touchcancel") state.touchEnd = event.type;
          state.lastEventMs = Math.round(event.timeStamp-start);
          state.latestTouch = [state.lastEventMs,point.clientX,point.clientY];
        }
      }
      return;
    }
    if (event.pointerType!=="touch") return;
    if (event.type==="pointerdown" && pending) {
      start ??= event.timeStamp;
      const state = {finger:pending.finger,primary:event.isPrimary,
        matched:event.composedPath().includes(pending.element),
        start:[event.clientX,event.clientY],startMs:Math.round(event.timeStamp-start),
        pointerMoves:0,moves:[],pointerEnd:null,pointerEndMs:null,touchEnd:null};
      contacts.set(state.finger,state);
      pointers.set(event.pointerId,state);
      pending = undefined;
    }
    const state = pointers.get(event.pointerId);
    if (!state) return;
    state.lastEventMs = Math.round(event.timeStamp-start);
    if (event.type==="pointermove") {
      state.pointerMoves++;
      if (state.moves.length<60) state.moves.push([state.lastEventMs,event.clientX,event.clientY]);
    } else if (event.type!=="pointerdown") {
      state.pointerEnd = event.type;
      state.pointerEndMs = state.lastEventMs;
    }
  };
  for (const type of ["pointerdown","pointermove","pointerup","pointercancel","touchstart","touchmove","touchend","touchcancel"])
    window.addEventListener(type,observe,options);
  return {
    expect,
    read:()=>({active,contacts:[...contacts.values()],clockStart:start}),
    stop:()=>controller.abort()
  };
}

// Wait for an unchanged observation through several *browser* frames. A
// missing expected state still reaches grading, with its actual values.
export async function quiet(page,read,settled=()=>true) {
  let previous, repeats = 0;
  const end = performance.now()+2200;
  do {
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(()=>resolve())));
    const value = await read();
    const key = JSON.stringify(value);
    repeats = previous===key ? repeats+1 : 0;
    if (repeats>=3 && settled(value)) return value;
    previous = key;
  } while (performance.now()<end);
  return read();
}

// Browser-routed touch is required for scroll arbitration and implicit
// capture. Never dispatch a synthetic pointercancel to simulate a real pan.
export async function openTouch(page,target) {
  const session = await page.context().newCDPSession(page);
  const monitor = await target?.evaluateHandle(monitorTouch);
  let down = false;
  const send = async (type,x,y) => {
    const touchPoints = x === undefined ? [] : [{x,y}];
    await session.send("Input.dispatchTouchEvent",{type,touchPoints});
    down = touchPoints.length>0;
  };
  return {
    start:(x,y)=>send("touchStart",x,y),move:(x,y)=>send("touchMove",x,y),
    lift:()=>send("touchEnd"),cancel:()=>send("touchCancel"),
    read:()=>monitor?.evaluate(m=>m.read()),
    async close() {
      if (down) await send("touchCancel").catch(()=>{});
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

// Observe one browser-routed gesture. Scrolling can end the pointer
// stream early, while the original finger is still touching the screen.
// Keep a fixed-size receipt and avoid affecting scroll arbitration.
function monitorTouch(target) {
  const controller = new AbortController();
  const options = {capture:true,passive:true,signal:controller.signal};
  const state = {matched:false,pointerMoves:0,moves:[],pointerEnd:null,touchEnd:null};
  let pointer, start;
  const observe = event=>{
    if (!event.isTrusted) return;
    if (event.type==="touchend" || event.type==="touchcancel") {
      state.touchEnd = event.type;
    } else {
      if (event.pointerType!=="touch") return;
      if (event.type==="pointerdown") {
        state.matched = event.composedPath().includes(target);
        state.start = [event.clientX,event.clientY];
        pointer = event.pointerId;
        start = event.timeStamp;
      } else if (event.pointerId!==pointer) return;
      else if (event.type==="pointermove") {
        state.pointerMoves++;
        if (state.moves.length<60) state.moves.push([Math.round(event.timeStamp-start),event.clientX,event.clientY]);
      }
      else state.pointerEnd = event.type;
    }
    state.lastEventMs = Math.round(event.timeStamp-start);
  };
  for (const type of ["pointerdown","pointermove","pointerup","pointercancel","touchend","touchcancel"])
    window.addEventListener(type,observe,options);
  return {read:()=>({...state,clockStart:start}),stop:()=>controller.abort()};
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

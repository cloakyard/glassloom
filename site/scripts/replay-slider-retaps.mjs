// Supply the exact event and delivery clocks to a single mounted media
// slider. Keep the idle gaps between groups and the real release gaps
// within a group. Playback time is virtual and independent of headless FPS.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";

export async function loadRetaps(name) {
  const base = new URL("../../evidence/interaction/apple-27/slider-retaps/"+name+"/",import.meta.url);
  const read = async file=>JSON.parse(await readFile(new URL(file,base),"utf8"));
  const {conditions} = await read("index.json"), events = await read("contacts.json");
  const {contacts} = await read("results.json");
  const origin = events[0][0].origin;
  assert.deepEqual(events.map(([p])=>p.tapCount),[1,1,1,2,1,2,3,1,2,1,2,3]);
  let last = -Infinity;
  const taps = events.map(([down,up],i)=>{
    assert.equal(contacts[i].tap,down.tapCount);
    assert.deepEqual([down.phase,up.phase,down.x,down.y],["down","up",up.x,up.y]);
    const dispatch = [down,up].map(p=>{
      const input = (down.origin-origin+p.seconds)*1000, delivered = (down.origin-origin+p.delivered)*1000;
      assert(Number.isFinite(input) && Number.isFinite(delivered) && input<=delivered && last<delivered);
      last = delivered;
      return {phase:p.phase,input,delivered};
    });
    // Classify native re-grips from the first visible rim and rail.
    // The unstamped transition has no known presentation delay.
    const [, , ,blue,width] = contacts[i].press[0];
    const raised = blue>100 && width>45;
    assert.equal(raised,down.tapCount>1);
    return {dispatch,raised};
  });
  return {name,conditions,taps};
}

export async function replayRetaps({taps}) {
  const {mountMediaSlider} = await import("/index.mjs");
  let time = 0, id = 0;
  const pending = new Map(), output = [];
  Object.defineProperty(performance,"now",{value:()=>time});
  window.requestAnimationFrame = callback=>{pending.set(++id,callback); return id};
  window.cancelAnimationFrame = token=>pending.delete(token);
  for (const hz of [60,120]) for (const phase of [0,.25,.5,.75]) {
    document.body.innerHTML = '<div style="width:252px;margin:76px auto"><input type="range" min="0" max="1" step="any" value=".5"></div>';
    const field = document.querySelector("input"), log = [];
    field.oninput = ()=>log.push("input");
    field.onchange = ()=>log.push("change");
    const control = mountMediaSlider(field,{width:37,height:24,
      touch:{thumbOnly:true,dragThreshold:"delivered",momentum:{sampling:"delivered"}},
      onBegin:()=>log.push("begin"),onEnd:()=>log.push("end"),onCancel:()=>log.push("cancel")});
    const thumb = document.querySelector(".gl-media-thumb"), box = field.getBoundingClientRect();
    if (box.width!==252) throw Error("Unexpected rail width");
    const base = time+1000, period = 1000/hz;
    let next = base+phase*period;
    function advance(end) {
      while (next<=end) {
        time = next;
        next += period;
        const callbacks = [...pending.values()];
        pending.clear();
        for (const f of callbacks) f(time);
      }
      time = end;
    }
    let catches = 0, starts = 0;
    const widths = [];
    for (const {raised,dispatch} of taps) {
      log.length = 0;
      for (const p of dispatch) {
        advance(base+p.delivered);
        const down = p.phase==="down";
        if (down) {
          const current = thumb.getBoundingClientRect().width;
          if (raised) {
            if (!thumb.hasAttribute("data-lift") || current<=37) throw Error("Re-grip lost lift before contact");
            widths.push(current);
            catches++;
          } else {
            if (thumb.hasAttribute("data-lift") || Math.abs(current-37)>.01) throw Error("Stale lift at rest");
            starts++;
          }
        }
        const event = new PointerEvent("pointer"+p.phase,{pointerType:"touch",pointerId:1,isPrimary:true,
          bubbles:true,cancelable:true,buttons:down ? 1 : 0,clientX:box.left+126,clientY:box.top+box.height/2});
        Object.defineProperty(event,"timeStamp",{value:base+p.input});
        field.dispatchEvent(event);
        if (field.valueAsNumber!==.5) throw Error("Unexpected slider edit");
        if (raised && down) {
          if (next>base+dispatch[1].delivered) throw Error("No tick before next lift");
          advance(next);
          if (!thumb.hasAttribute("data-lift") || thumb.getBoundingClientRect().width<=37)
            throw Error("Re-grip lost lift at first tick");
        }
      }
      if (log.join()!=="begin,end") throw Error("Unexpected callbacks "+log);
    }
    advance(time+1000);
    if (pending.size || thumb.hasAttribute("data-lift") || Math.abs(thumb.getBoundingClientRect().width-37)>.01)
      throw Error("Final release did not settle");
    control.destroy();
    output.push({hz,phase,catches,starts,min:Math.min(...widths),max:Math.max(...widths)});
  }
  return output;
}

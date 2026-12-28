// Replay the SwiftUI picker contacts against the assembled Web module.
import assert from "node:assert/strict";
import {capture} from "./replay-control-frames.mjs";

async function mount() {
  const {mountPicker}=await import("/index.mjs");
  const group=document.querySelector(".gl-segmented");
  const controls=[...group.children], edits=[];
  const picker=mountPicker(group,i=>{edits.push(i);picker.update(i);},{invalidate:()=>window.surface?.invalidate()});
  picker.update(0);
  window.control={
    layers:picker.layers,target:controls[0],finish:()=>picker.focus(),
    read() {
      const style=getComputedStyle(group,"::after");
      return {
        edits:[...edits],
        selected:controls.findIndex(el=>el.getAttribute("aria-checked")==="true"),
        pressed:controls.findIndex(el=>el.hasAttribute("data-pressed")),
        opacity:controls.map(el=>+getComputedStyle(el).opacity),
        width:parseFloat(style.width)-2*parseFloat(style.borderLeftWidth),
        centerX:34+parseFloat(style.left)+parseFloat(style.width)/2,
        lift:+group.style.getPropertyValue("--gl-lift"),
        ink:group.hasAttribute("data-gl-picker-ink")
      };
    }
  };
}

async function keyboard(page) {
  const group=page.getByRole("radiogroup",{name:"Range"});
  const radios=group.getByRole("radio");
  const read=async ()=>({
    focus:await radios.evaluateAll(items=>items.indexOf(document.activeElement)),
    tree:await group.ariaSnapshot()
  });
  const far=await read();
  await page.keyboard.press("ArrowLeft");
  const preview=await read();
  await page.keyboard.press("Space");
  const commit=await read();

  // Once the raised WebGL ink lands, Escape must give the DOM label
  // and its keyboard ring back even if the finger is still down.
  const point = (phase,i)=>page.evaluate(([phase,i])=>{
    const choices=document.querySelectorAll("[role=radio]");
    const box=choices[i].getBoundingClientRect();
    choices[1].dispatchEvent(new PointerEvent("pointer"+phase,{
      pointerType:"touch",pointerId:9,isPrimary:true,buttons:phase==="up"?0:1,
      clientX:box.left+box.width/2,clientY:box.top+box.height/2,bubbles:true,cancelable:true,
    }));
  },[phase,i]);
  await point("down",1);
  await point("move",0);
  await page.waitForFunction(()=>control.read().ink || matchMedia("(prefers-reduced-motion: reduce)").matches);
  await page.keyboard.press("Escape");
  await page.waitForFunction(()=>!control.read().ink && !control.read().lift);
  const restored=await page.evaluate(()=>{
    const {pressed,opacity,edits}=control.read();
    const ring=getComputedStyle(document.activeElement,"::after");
    return {pressed,opacity,edits,ring:ring.content!=="none" && ring.outlineStyle==="solid"};
  });
  assert.deepEqual(restored,{pressed:-1,opacity:[1,1,1],edits:[2,1],ring:true});
  await point("up",0);
  assert.deepEqual(await read(),commit);
  assert.deepEqual(await page.evaluate(()=>control.read().edits),[2,1]);
  return {far,preview,commit};
}

await capture([{
  archive:"picker-parity",key:"selection",mount,keyboard,
  styles:".gl-segmented {width:252px;top:17px;left:34px}",
  body:`<div class="gl-segmented" role="radiogroup" aria-label="Range">
    <button role="radio">Near</button><button role="radio">Mid</button><button role="radio">Far</button>
  </div>`,
  adjust(markers,device,c) {
    // Under Reduce Motion the nearest movie frame to up - 120 ms is up
    // itself. Use the final recorded frame strictly before release instead.
    if (c.reduceMotion) {
      assert.equal(markers.frames.dragged,markers.up);
      markers.frames.dragged=device==="iPhone"?15.38:14.748333;
    }
  },
  verify(frame,stage,c) {
    const released=stage==="released";
    assert.deepEqual(frame.edits,released?[2]:[]);
    assert.equal(frame.selected,released?2:0);
    if (c.reduceMotion) assert.ok(Math.abs(frame.centerX-(released?244:76))<.1,stage);
  }
}]);

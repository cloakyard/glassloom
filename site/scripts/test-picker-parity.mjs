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

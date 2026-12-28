// Replay the SwiftUI switch and glass button frames from the same fixture.
import assert from "node:assert/strict";
import {capture} from "./replay-control-frames.mjs";

async function mount(key) {
  const {mountGlassButton,mountSwitch}=await import("/index.mjs");
  const button=key==="button";
  const target=document.querySelector(button?"button":"input");
  if (!button) target.checked=key==="switch-off";
  const edits=[];
  target.addEventListener(button?"click":"change",()=>edits.push(button?"action":target.checked));
  const api=(button?mountGlassButton:mountSwitch)(target,{invalidate:()=>window.surface?.invalidate()});
  const face=button?target.firstElementChild:api.thumb;
  window.control={target,layers:button?[api.layer]:api.layers,edits,read() {
    const bounds=face.getBoundingClientRect();
    return {
      edits:[...edits],width:bounds.width,center:bounds.left+bounds.width/2-innerWidth/2,
      pressure:button?+face.style.getPropertyValue("--gl-pressure"):+(face.dataset.lift||0),
      ...!button && {checked:target.checked}
    };
  }};
}

async function keyboard(page,key) {
  const button=key==="button";
  const field=page.getByRole(button?"button":"switch",{name:button?"Soundings":"Depth alerts"});
  const read=async ()=>({
    tree:await field.ariaSnapshot(),
    ...await field.evaluate(el=>({focus:el===document.activeElement,edits:window.control.edits}))
  });
  // A synthetic pointer stream cannot generate the browser's trusted
  // button click. Check native activation separately using real key input.
  await field.focus();
  const start=await read();
  await page.keyboard.press("Space");
  const commit=await read();
  await field.evaluate(el=>{el.disabled=true;});
  await page.keyboard.press("Space");
  const disabled=await read();
  assert.deepEqual(disabled.edits,commit.edits);
  assert.equal(commit.edits.length,start.edits.length+1);
  return {start,commit,disabled};
}

await capture(["button","switch-on","switch-off"].map(key=>({
  key,part:key,archive:"press-parity",mount,keyboard,
  styles:`
    section {display:grid;place-items:center;top:${key==="button"?-80:195}px}
    button.gl-button {position:relative;font:17px system-ui}
    button.gl-button > span {width:122px;height:50px;padding-inline:16px}
  `,
  body:key==="button"?'<button><span>Soundings</span></button>':
    '<span><input type="checkbox" role="switch" aria-label="Depth alerts"></span>'
})));

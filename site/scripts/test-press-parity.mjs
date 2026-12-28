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
  // After the native trace, let the browser resume its own clock. Test
  // that a scaled panel still tracks the finger exactly, can pause at a
  // fractional position and returns without an extra activation.
  const scaled=!button && await field.evaluate(async el=>{
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) return null;
    const host=el.parentElement, rail=el.previousElementSibling;
    host.style.transform="scale(2)";
    const {read}=window.control;
    const box=el.getBoundingClientRect(), origin=read().center;
    const y=box.top+box.height/2;
    const sign=el.checked?-1:1;
    function send(phase,dx) {
      el.dispatchEvent(new PointerEvent("pointer"+phase,{pointerType:"touch",pointerId:19,
        bubbles:true,cancelable:true,isPrimary:true,buttons:phase==="up"?0:1,
        clientX:innerWidth/2+origin+dx*sign,clientY:y}));
    }
    const samples=[];
    async function sample() {
      await new Promise(requestAnimationFrame);
      const {center,pressure,checked,edits}=read();
      samples.push({travel:(center-origin)*sign,pressure,checked,edits,
        on:rail.hasAttribute("data-gl-on"),mixing:rail.hasAttribute("data-gl-mixing")});
    }
    send("down",0);
    send("move",34);
    await sample();
    send("move",16);
    await sample();
    await sample();
    send("up",16);
    await sample();
    host.style.removeProperty("transform");
    return samples;
  });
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
  return {start,commit,disabled,...scaled && {scaled}};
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

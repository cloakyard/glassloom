// Count native decimal probes during a repeat, including a change of direction.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import {checkStepperClock} from "./test-stepper-clock.mjs";

const root=resolve(process.argv[2] ?? fileURLToPath(new URL("../../ports/web/",import.meta.url)));
const previous=process.argv[3] && resolve(process.argv[3]);

async function checkAnyStep() {
  const {mountStepper}=await import("/stepper.mjs");
  const host=document.body.appendChild(document.createElement("div"));
  host.innerHTML='<input type="number" value="1"><div><button type="button">−</button><button type="button">+</button></div>';
  const [field,group]=host.children,[decrement,increment]=group.children;
  const mount=()=>mountStepper(field,{decrement,increment});
  const variants=["any","Any","aNy","anY","ANy","AnY","aNY","ANY"];
  for(const step of variants) {
    field.step=step;
    let rejected=false;
    try { mount().destroy() }
    catch(error) { if(!(error instanceof TypeError)) throw error; rejected=true; }
    if(!rejected || group.classList.contains("gl-stepper")) throw Error("Mounted step="+step);
  }
  field.step=".25";
  const control=mount();
  try {
    for(const step of variants) {
      field.step=step;
      await Promise.resolve(); // Let the attribute observer update both halves.
      for(const button of [decrement,increment]) {
        if(button.getAttribute("aria-disabled")!=="true") throw Error("Enabled step="+step);
        button.click();
        if(field.value!=="1") throw Error("Edited step="+step);
      }
      field.step=".25";
      // A fresh edit can precede delivery of the attribute observer.
      increment.click();
      if(field.value!=="1.25") throw Error("Lost first increment after step="+step);
      decrement.click();
      if(field.value!=="1") throw Error("Lost decrement after step="+step);
    }
  } finally {
    control.destroy();
    host.remove();
  }
}

async function checkLimits(page) {
  const form=await page.evaluateHandle(async()=>{
    const {mountStepper}=await import("/stepper.mjs");
    const form=document.body.appendChild(document.createElement("form"));
    form.innerHTML='<fieldset disabled><input type="number" min="0" max="2" value="1"></fieldset>'+
      '<fieldset><button type="button">−</button><button type="button">+</button></fieldset>';
    const [source,group]=form.children, field=source.firstChild, [decrement,increment]=group.children;
    const control=mountStepper(field,{decrement,increment,touchRepeat:true});
    const edits=[];
    field.oninput=field.onchange=e=>edits.push([e.type,field.value]);
    return {source,group,field,increment,edits,control,destroy(){control.destroy();form.remove()}};
  });
  try {
    for(const region of ["source","group"]) {
      await form.evaluate((f,key)=>{f[key].disabled=false;f.increment.focus()},region);
      await page.keyboard.press("Space");
      assert.deepEqual(await form.evaluate(f=>f.edits.splice(0)),[["input","2"],["change","2"]]);
      await form.evaluate(f=>{f.field.form.reset();f.group.disabled=true});
      assert.deepEqual(await form.evaluate(f=>[...f.group.children].map(b=>b.ariaDisabled)),["true","true"]);
    }
    await form.evaluate(async({group,field,control,edits})=>{
      group.disabled=false;
      await Promise.resolve();
      for(const value of ["02","2.0","2e0","0.0","-0"]) {
        field.value=value;
        control.refresh();
        const button=group.children[+value ? 1 : 0];
        button.click();
        if(button.ariaDisabled!=="true" || field.value!==value || edits.length)
          throw Error("Edited a formatted limit "+value);
      }
    });
  } finally {
    await form.evaluate(f=>f.destroy());
    await form.dispose();
  }
}

async function probe(rtl) {
  const {mountStepper}=await import("/stepper.mjs");
  const host=document.createElement("div");
  host.dir=rtl?"rtl":"ltr";
  host.innerHTML='<input type="number" min="-50" max="50" step=".125" value="0">'+
    '<div><button type="button">−</button><button type="button">+</button></div>';
  document.body.appendChild(host);
  const [field,group]=host.children,[minus,plus]=group.children;
  const base=HTMLInputElement.prototype;
  let probes=0,now=10000,id=0;
  const timers=new Map(), inputs=[],changes=[];
  const saved=[window.setTimeout,window.clearTimeout,base.stepDown,base.stepUp];
  window.setTimeout=(fn,delay)=>{timers.set(++id,{fn,at:now+delay});return id};
  window.clearTimeout=key=>timers.delete(key);
  Object.defineProperty(performance,"now",{configurable:true,value:()=>now});
  for(const method of ["stepDown","stepUp"]) {
    const step=base[method];
    base[method]=function(...args) {probes++;return step.apply(this,args)};
  }
  const control=mountStepper(field,{decrement:minus,increment:plus,touchRepeat:true});
  field.oninput=()=>inputs.push([now,field.value]);
  field.onchange=()=>changes.push([now,field.value]);
  function send(type,button) {
    const rect=button.getBoundingClientRect();
    const e=new PointerEvent("pointer"+type,{isPrimary:true,pointerType:"touch",pointerId:7,
      bubbles:true,cancelable:true,button:0,buttons:type==="up"?0:1,
      clientX:rect.x+rect.width/2,clientY:rect.y+rect.height/2});
    Object.defineProperty(e,"timeStamp",{value:now});
    plus.dispatchEvent(e);
  }
  try {
    const init=probes;
    send("down",plus);
    for(let i=0;i<48;i++) {
      if(i===28) send("move",minus);
      if(timers.size!==1) throw Error("Lost repeat");
      const [[key,{fn,at}]]=timers;
      timers.delete(key);
      now=at;
      fn();
    }
    send("up",minus);
    if(timers.size || group.querySelector("[data-gl-stepping]")) throw Error("Still repeating");
    const repeat=probes-init;
    for(let i=0;i<40;i++) control.refresh();
    const refresh=probes-init-repeat;
    field.oninput=field.onchange=null;
    // Keep the value constant while changing the decimal lattice and
    // the enabled half. The value attribute supplies a missing minimum.
    function check(attrs,value) {
      for(const [name,v] of Object.entries(attrs))
        if(v==null) field.removeAttribute(name); else field.setAttribute(name,v);
      field.value=value;
      control.refresh();
      const disabled=[minus,plus].map(button=>button.getAttribute("aria-disabled"));
      const results=[];
      for(const [i,button] of [minus,plus].entries()) {
        const native=field.cloneNode();
        native.value=value;
        if(!field.readOnly && field.step!=="any") saved[2+i].call(native);
        field.value=value;
        button.click();
        if(field.value!==native.value || disabled[i]!==String(native.value===value))
          throw Error("Step result or availability differs from the native number field");
        results.push(field.value);
      }
      field.value=value;
      control.refresh();
      return [disabled,results];
    }
    const cases=[
      check({max:"1"},"1"),check({max:"2"},"1"),check({step:".25"},"1"),
      check({min:".1"},"1"),check({min:null,value:".15"},"1"),
      check({value:".2"},"1"),check({readonly:""},"1"),
      check({readonly:null},"1"),check({step:"any"},"1"),check({step:".25"},""),
    ];
    return {init,repeat,refresh,inputs,changes,cases};
  } finally {
    control.destroy();
    host.remove();
    [window.setTimeout,window.clearTimeout,base.stepDown,base.stepUp]=saved;
    delete performance.now;
  }
}

for(const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    async function open(dir) {
      const page=await browser.newPage({hasTouch:true,deviceScaleFactor:2,viewport:{width:390,height:844}});
      await page.route("http://localhost/**",async route=>{
        const name=new URL(route.request().url()).pathname.slice(1);
        if(!name) return route.fulfill({contentType:"text/html",body:'<!doctype html><style>'+await readFile(join(dir,"layout.css"),"utf8")+'</style>'});
        return route.fulfill({path:join(dir,name),contentType:"text/javascript"});
      });
      await page.goto("http://localhost/");
      await checkStepperClock(page,"/stepper.mjs");
      return page;
    }
    const page=await open(root), baseline=previous && await open(previous);
    await page.evaluate(checkAnyStep);
    await checkLimits(page);
    for(const rtl of [false,true]) {
      const {init,repeat,refresh,inputs,changes,cases}=await page.evaluate(probe,rtl);
      let before;
      if(baseline) {
        const result=await baseline.evaluate(probe,rtl);
        assert.deepEqual([inputs,changes,cases],[result.inputs,result.changes,result.cases]);
        before={init:result.init,repeat:result.repeat,refresh:result.refresh};
      }
      console.log(JSON.stringify({browser:engine.name(),version:browser.version(),rtl,before,after:{init,repeat,refresh},cases,changes}));
      assert.deepEqual(inputs,changes);
      assert.deepEqual(changes.map(([,v])=>Number(v)),Array.from({length:48},(_,i)=>(i<28?i+1:55-i)/8));
      assert.deepEqual([init,repeat,refresh],[2,96,0]);
    }
    for(const p of [page,baseline].filter(Boolean)) assert.deepEqual(await p.pageErrors(),[]);
  } finally {await browser.close()}
}

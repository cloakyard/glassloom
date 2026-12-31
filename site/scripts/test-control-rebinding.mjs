// Exercise the same controls a host retains while it updates attributes.
// Optional argument: the versioned module folder of an extracted Web package.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,webkit,firefox} from "playwright";
import {withTouch} from "./inspect/contact.mjs";

const baseline=process.argv[3]==="--baseline";
const root=process.argv[2]?resolve(process.argv[2]):fileURLToPath(new URL("../../ports/web/",import.meta.url));
const {outputFiles}=await build({stdin:{resolveDir:root,contents:`
  export {mountMediaSlider} from "./media-slider.mjs";
  export {mountTouchSlider} from "./slider.mjs";
  export {mountSwitch} from "./switch.mjs";
  export {mountStepper} from "./stepper.mjs";
`},bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const css=await readFile(join(root,"layout.css"),"utf8");

// A component's display rule must not keep a hidden control in the
// layout or let it retain focus. Exercise both initial and live hiding.
const sheets=await Promise.all(["editor","presentation","share","commands","documents"]
  .map(name=>readFile(join(root,name+".css"),"utf8")));
async function visibility(page) {
  await page.setContent(`<!doctype html><style>${[css,...sheets].join("\n")}</style>
    <div class="gl-segmented"><button role="radio"></button></div>
    <div class="gl-search-scopes"><label></label></div>
    <div class="gl-swipe"><button></button></div>
    <div class="gl-rail"><button></button></div>
    <div class="gl-sheet"><button data-gl-grip></button></div>
    <div class="gl-table-grid"><button></button></div>
    <div class="gl-calendar-picker"><button class="gl-calendar-day"></button></div>
    <div class="gl-overflow"><button role="menuitem"></button></div>
    <div class="gl-command-popup"><button></button></div>
    <div class="gl-precision"><label></label></div>
    <div class="gl-share-actions"></div><div class="gl-switch"></div>
    <div class="gl-stepper"></div><button class="gl-button gl-help-link"></button>
    <div class="gl-tree"><button class="gl-disclosure"></button></div>
    <div class="gl-confirmation"><footer></footer></div>
    <div class="gl-documents"><div class="gl-launch-actions"></div></div>`);
  return page.evaluate(()=>{
    const leaks=[];
    for(const el of document.querySelectorAll("body > :empty,body > * > :empty")) {
      el.textContent="Test";
      el.tabIndex=0;
      for(const hidden of [true,false,true]) {
        el.hidden=hidden;
        el.focus();
        if (!!el.getClientRects().length===hidden || (document.activeElement===el)===hidden)
          leaks.push([el.parentNode.className,el.className,hidden]);
        el.blur();
      }
    }
    return leaks;
  });
}

async function install(page,dir) {
  await page.setContent(`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
  <style>${css} body{margin:24px;width:320px} #bar{margin:32px 0} :root{color-scheme:light dark}</style>
  <form dir="${dir}">
    <div id="bar"><input aria-label="Playback" type="range" min="0" max="100" step="1" value="50"></div>
    <div><input aria-label="Repeat" type="checkbox"></div>
    <input type="number" aria-label="Copies" value="5" min="0" max="100" step="1">
    <div><button type="button" aria-label="Less">−</button><button type="button" aria-label="More">+</button></div>
  </form>`);
  await page.addScriptTag({content:outputFiles[0].text});
  await page.evaluate(()=>{
    const [field,toggle,number,minus,plus]=document.querySelector("form").elements;
    const edits=[],actions=[];
    const slider=controls.mountMediaSlider(field,{onCancel:()=>edits.push("cancel"),touch:{momentum:false}});
    const step=controls.mountStepper(number,{decrement:minus,increment:plus});
    const repeat=controls.mountSwitch(toggle);
    field.onchange=()=>edits.push(field.valueAsNumber);
    number.onchange=()=>actions.push(number.valueAsNumber);
    const frame=()=>new Promise(requestAnimationFrame);
    function send(el,name,at=.5,pointerType="touch") {
      const b=el.getBoundingClientRect();
      el.dispatchEvent(new PointerEvent("pointer"+name,{pointerId:27,pointerType,isPrimary:true,
        button:0,buttons:name==="up"?0:1,bubbles:true,cancelable:true,clientX:b.left+at*b.width,clientY:b.top+b.height/2}));
    }
    function limits(el,key="max") {
      const original=el.getAttribute(key);
      el.setAttribute(key,{min:"-10",max:"110",step:"2"}[key]);
      el.setAttribute(key,original);
    }
    window.fixture={field,toggle,number,minus,plus,slider,repeat,step,send,edits,actions,limits,frame};
  });
}

async function mutations(page) {
  return page.evaluate(async()=>{
    const {field,toggle,number,plus,slider,repeat,step,send,edits,actions,limits,frame}=window.fixture;
    await frame();await frame();
    const positions=[];
    const defaults=[];
    function position() {
      const {rail,thumb}=slider, a=rail.getBoundingClientRect(), b=thumb.getBoundingClientRect();
      const center=b.left+b.width/2-a.left;
      const f=(field.valueAsNumber-Number(field.min))/(Number(field.max)-Number(field.min));
      const fraction=getComputedStyle(field).direction==="rtl"?1-f:f;
      positions.push(Math.abs(center-(b.width/2+(a.width-b.width)*fraction))<.1);
    }
    for(const [key,value] of [["max","200"],["min","-100"],["value","80"],["step","100"],
      ["min","0"],["step","1"],["max","100"],["value","50"]]) {
      field.setAttribute(key,value);
      await Promise.resolve();
      position();
    }
    for(const on of [true,false,true,false]){
      toggle.toggleAttribute("checked",on);
      await frame();await frame();
      defaults.push(repeat.rail.hasAttribute("data-gl-on")===toggle.checked);
    }
    const initial=edits.splice(0);
    // Hosts that sync a form from an external model can publish only
    // input (checkbox) or only change (range). Check the visible rails.
    for(const on of [true,false]) {
      toggle.checked=on;
      toggle.dispatchEvent(new Event("input",{bubbles:true}));
      field.valueAsNumber=on?100:0;
      field.dispatchEvent(new Event("change",{bubbles:true}));
      await frame();
      defaults.push(repeat.rail.hasAttribute("data-gl-on")===on);
      position();
    }
    if(edits.splice(0).join()!=="100,0") throw Error("Unexpected range commits");
    slider.setValue(50);
    send(field,"down"); send(field,"move",.75);
    const measure=field.getBoundingClientRect.bind(field);
    let reads=0;
    field.getBoundingClientRect=()=>{reads++;return measure()};
    try {
      for(let i=0;i<32;i++) {
        field.setAttribute("max","100");
        await Promise.resolve();
      }
    } finally {delete field.getBoundingClientRect}
    send(field,"up",.75);
    const sustained=edits.splice(0);
    const cancelled=[],taps=[],restored=[];
    for(const asyncDelivery of [false,true]){
      for(const key of ["min","max","step"]) {
        slider.setValue(50);
        send(field,"down");send(field,"move",.75);
        limits(field,key);
        if(asyncDelivery) await Promise.resolve();
        send(field,"up",.8);
        cancelled.push(edits.splice(0));
      }
      for(const mode of ["max","text","step"]){
        const before=number.valueAsNumber;
        send(plus,"down");
        if(mode==="text") plus.textContent="+";
        else number.setAttribute(mode,number.getAttribute(mode));
        if(asyncDelivery) await Promise.resolve();
        send(plus,"up");
        taps.push(number.valueAsNumber===before+1 && actions.length===1);
        actions.length=0;
      }
      send(plus,"down");
      limits(number);
      if(asyncDelivery) await Promise.resolve();
      send(plus,"up");
      restored.push(actions.splice(0));
    }
    await frame();
    // A host render may replay the same checked state on every frame.
    // A different binding, even if restored before lift, owns the edit.
    const switches=[],start=getComputedStyle(toggle).direction==="rtl" ? .75 : .25;
    for(const mode of ["same","revoke","input","change","retry"]) {
      toggle.checked=false;
      repeat.refresh();
      await frame();
      let inputs=0;
      toggle.oninput=()=>inputs++;
      send(toggle,"down",start);
      send(toggle,"move",1-start);
      if(mode==="revoke") {
        toggle.checked=true;
        repeat.refresh();
      }
      if(mode==="change" || mode==="input") toggle.dispatchEvent(new Event(mode));
      toggle.checked=false;
      repeat.refresh();
      send(toggle,"up",1-start);
      switches.push([toggle.checked,inputs]);
    }
    toggle.oninput=null;
    return {positions,defaults,initial,reads,sustained,cancelled,taps,restored,switches};
  });
}
// Browser-routed mouse and keyboard input in all engines, plus touch in Chromium.
// A single dispatch cannot race a mutation callback here. The synthetic cases
// above separately exercise release before mutation delivery.
function mouse(page) {
  return {
    async start(x,y){await page.mouse.move(x,y);await page.mouse.down()},
    move:(x,y)=>page.mouse.move(x,y),lift:()=>page.mouse.up()
  };
}
async function native(page,dir,engine) {
  const step=[];
  for (const mode of ["same","revoke","retry"]) {
    await page.locator('[aria-label="More"]').focus();
    await page.keyboard.down("Space");
    await page.evaluate(mode=>{
      const {number,limits}=window.fixture;
      if(mode==="same") number.setAttribute("min","0");
      if(mode==="revoke") limits(number);
    },mode);
    await page.keyboard.up("Space");
    step.push(await page.evaluate(()=>fixture.actions.splice(0).length));
  }
  const motion={}, layout=[], binding=[];
  for(const kind of engine===chromium?["mouse","touch"]:["mouse"]) {
    const runs=motion[kind]=[];
    for (const revoke of [false,true,false]) {
      const {x,y}=await page.evaluate(async()=>{
        const {field,slider,frame}=fixture;
        slider.setValue(50);
        await frame();
        const b=field.getBoundingClientRect();
        return {x:b.x+b.width/2,y:b.y+b.height/2};
      });
      async function drag({start,move,lift}){
        await start(x,y);
        await move(x+80,y);
        const moved=await page.evaluate(revoke=>{
          const {limits,field}=fixture;
          const changed=field.valueAsNumber!==50;
          if(revoke) limits(field);
          else field.setAttribute("step","1");
          return changed;
        },revoke);
        assert(moved,kind+" preview");
        await lift();
      }
      if(kind==="touch") await withTouch(page,drag);
      else await drag(mouse(page));
      const {actions,value}=await page.evaluate(()=>({actions:fixture.edits.splice(0),value:fixture.field.valueAsNumber}));
      assert.equal(actions.length,1,JSON.stringify({actions,kind,value,revoke}));
      if(actions[0]==="cancel") assert.equal(value,50);
      else {
        assert.equal(actions[0],value);
        assert(dir==="rtl"?value<50:value>50);
      }
      runs.push(actions[0]==="cancel"?"cancel":"commit");
    }
    // An export panel can change scale or direction and return to the
    // original bounds while the user holds still. A repaint keeps the edit.
    for(const control of ["field","toggle"]) for(const mode of ["flip","scale","input","paint"]) {
      if(mode==="input" && control!=="toggle") continue;
      const [x,y,dx]=await page.evaluate(async control=>{
        const {slider,toggle,repeat,frame}=fixture;
        slider.setValue(50);
        toggle.checked=false;
        repeat.refresh();
        await frame();
        const el=fixture[control], b=el.getBoundingClientRect();
        fixture.changes=0;
        el.form.onchange=()=>fixture.changes++;
        const sign=el.form.dir==="rtl"?-1:1;
        return [b.x+b.width/2-(el===toggle?sign*11:0),b.y+b.height/2,sign*(el===toggle?22:80)];
      },control);
      async function drag({start,move,lift}){
        await start(x,y);
        await move(x+dx,y);
        await page.evaluate(async mode=>{
          const {form}=fixture.field, {dir}=form;
          if(mode==="flip") form.dir=dir==="rtl"?"ltr":"rtl";
          if(mode==="scale") form.style.scale=".875";
          if(mode==="input") fixture.toggle.dispatchEvent(new Event("input",{bubbles:true}));
          if(mode==="paint") form.style.color="blue";
          await fixture.frame();
          form.dir=dir;
          form.style.cssText="";
        },mode);
        await lift();
      }
      if(kind==="touch") await withTouch(page,drag);
      else await drag(mouse(page));
      const [changed,count]=await page.evaluate(control=>{
        const {field,toggle,edits}=fixture;
        edits.length=0;
        return [control==="field"?field.valueAsNumber!==50:toggle.checked,fixture.changes];
      },control);
      assert.equal(count,Number(changed),"Unexpected number of changes during "+mode);
      if(mode!=="input") layout.push(changed);
      if(control==="toggle" && (mode==="input" || mode==="paint")) binding.push(changed);
    }
  }
  // The same host confirmation interrupts a held Space key. The next
  // fresh press must toggle once, just like the next drag above.
  for(const confirm of [true,false]) {
    await page.evaluate(()=>{fixture.toggle.checked=false;fixture.repeat.refresh();});
    await page.locator('[aria-label="Repeat"]').focus();
    await page.keyboard.down("Space");
    if(confirm) await page.evaluate(()=>fixture.toggle.dispatchEvent(new Event("input",{bubbles:true})));
    await page.keyboard.up("Space");
    binding.push(await page.evaluate(()=>fixture.toggle.checked));
  }
  return {step,motion,layout,binding};
}

// Escape is captured before the focused field receives keydown. Keep the
// keyboard stop throughout the press, cancellation and delayed release.
async function handoff(page,engine) {
  const rings={};
  await page.evaluate(()=>{
    const form=fixture.field.form;
    form.onchange=()=>fixture.changes++;
    form.onkeydown=e=>{if(e.key==="Escape") fixture.escapes++};
  });
  for(const name of ["field","toggle","plus"]) {
    const row=rings[name]={};
    for(const kind of ["touch","pen","mouse"]) {
      const {x,y,dx}=await page.evaluate(name=>{
        const {toggle,number,slider,repeat,step}=fixture;
        // Begin a new focus visit. Firefox coalesces repeated native
        // changes to 51 if the field stays focused across a script reset.
        fixture.minus.focus();
        slider.setValue(50);
        toggle.checked=false;
        repeat.refresh();
        number.value="5";
        step.refresh();
        const el=fixture[name];
        el.focus();
        const b=el.getBoundingClientRect();
        return {x:b.x+b.width/2,y:b.y+b.height/2,dx:name==="field"?80:name==="toggle"?21:0};
      },name);
      const read=()=>page.evaluate(name=>{
        const {field,toggle,number,plus,repeat,changes,escapes,edits}=fixture;
        const el=fixture[name];
        const face=el===toggle?repeat.rail:el===field?field.parentElement:el;
        const style=getComputedStyle(face);
        if(el!==document.activeElement) throw Error(name+" lost native focus");
        const ring=style.outlineStyle!=="none";
        if(ring && (style.outlineStyle!=="solid" || style.outlineWidth!=="2px")) throw Error(name+" unexpected ring");
        return {ring,
          values:[field.valueAsNumber,toggle.checked,number.valueAsNumber],changes,escapes,edits:edits.slice(),
          stepping:plus.hasAttribute("data-gl-stepping")};
      },name);
      await page.keyboard.press("Escape");
      await page.evaluate(()=>{fixture.changes=fixture.escapes=fixture.edits.length=0});
      assert((await read()).ring,"Missing initial keyboard ring");
      async function hold({start,move,lift}){
        await start(x,y);
        if(dx) await move(x+dx,y);
        if(name==="toggle" && !baseline) await page.evaluate(()=>fixture.repeat.refresh());
        const press=await read();
        if(name==="field") assert.notEqual(press.values[0],50);
        assert.equal(press.stepping,name==="plus");
        await page.keyboard.press("Escape");
        const escape=await read();
        await lift();
        assert.deepEqual(await read(),escape,"A late release changed the cancelled control");
        // Mouse steppers commit on down. Escape stops repeat without undoing that edit.
        const early=Number(name==="plus" && kind==="mouse");
        assert.deepEqual(escape.values,[50,false,5+early]);
        assert.deepEqual(escape.edits,name==="field"?["cancel"]:[]);
        assert.equal(escape.changes,early);
        assert.equal(escape.escapes,0);
        assert(!escape.stepping);
        await page.keyboard.press(name==="field"?"ArrowUp":"Space");
        const next=await read();
        assert.equal(next.changes,early+1,name+" "+kind+" keyboard retry");
        assert.deepEqual(next.values,[name==="field"?51:50,name==="toggle",5+early+Number(name==="plus")]);
        assert(next.ring);
        row[kind]=[press.ring,escape.ring];
        if(!baseline) assert.deepEqual(row[kind],[false,true],name+" "+kind);
      }
      if(kind==="touch" && engine===chromium) await withTouch(page,hold);
      else if(kind==="mouse") await hold(mouse(page));
      else {
        const send=type=>page.evaluate(({name,type,kind,dx})=>{
          const el=fixture[name];
          fixture.send(el,type,.5+(type==="down"?0:dx/el.getBoundingClientRect().width),kind);
        },{name,type,kind,dx});
        await hold({start:()=>send("down"),move:()=>send("move"),lift:()=>send("up")});
      }
    }
  }
  return rings;
}

// Chromium's active tap highlight can expire between Space down and up,
// cancelling the browser's keyboard click. Exercise a genuine hold as well
// as the immediate keyboard retries above. No synthetic clicks or retry.
async function stepperTouch(page) {
  const traces={};
  await page.evaluate(()=>{
    const {plus}=fixture;
    document.body.style.minHeight="200vh";
    plus.addEventListener("touchend",e=>fixture.ends.push(e.defaultPrevented));
    plus.addEventListener("click",e=>fixture.clicks.push([e.isTrusted,e.detail]),true);
    plus.parentElement.addEventListener("pointercancel",()=>fixture.cancelled++);
  });
  for(const mode of ["cancel","tap","disabled","scroll"]) {
    const {x,y}=await page.evaluate(mode=>{
      const {number,plus,step,actions}=fixture;
      number.value="5";
      number.disabled=mode==="disabled";
      step.refresh();
      actions.length=0;
      Object.assign(fixture,{ends:[],clicks:[],cancelled:0});
      plus.focus();
      const b=plus.getBoundingClientRect();
      return {x:b.x+b.width/2,y:b.y+b.height/2};
    },mode);
    const keyboard=mode==="cancel" || mode==="tap";
    await withTouch(page,async({start,move,lift})=>{
      await start(x,y);
      if(mode==="cancel") await page.keyboard.press("Escape");
      if(mode==="scroll") {
        await move(x,y-35);
        await move(x,y-80);
      }
      await lift();
      if(keyboard) await page.keyboard.press("Space",{delay:180});
    });
    if(mode==="scroll") await page.waitForFunction(()=>scrollY>0,null,{timeout:3000});
    const result=traces[mode]=await page.evaluate(()=>{
      const {ends,clicks,cancelled,actions,plus,number}=fixture;
      return {ends,clicks,cancelled,actions,value:number.valueAsNumber,scrollY,
        held:plus.hasAttribute("data-gl-stepping"),focus:plus===document.activeElement};
    });
    const edits=mode==="tap"?[6,7]:keyboard?[6]:[];
    assert.deepEqual(result.actions,edits,mode+" touch and keyboard edits");
    assert.equal(result.value,edits.at(-1)??5);
    assert(!result.held);
    assert.equal(result.cancelled,Number(mode==="scroll"));
    assert.deepEqual(result.ends,[keyboard],"Only committed or cancelled step gestures own touchend");
    if(keyboard) {
      assert(result.focus);
      assert.deepEqual(result.clicks,[[true,0]],"Expected one browser keyboard click");
    }
  }
  return traces;
}

// A plain touch slider reuses the input but has no Glassloom focus
// treatment. A destroyed media slider must not keep marking that field.
async function remount(page) {
  const markers=await page.evaluate(()=>{
    const {field,slider,send}=fixture;
    field.focus();
    send(field,"down");
    const states=[field.dataset.glFocus];
    slider.destroy();
    send(field,"up");
    states.push(field.dataset.glFocus);
    for(const mount of [controls.mountTouchSlider,controls.mountMediaSlider]) {
      const grip=mount(field);
      send(field,"down");
      const escape=new KeyboardEvent("keydown",{key:"Escape",bubbles:true,cancelable:true});
      field.dispatchEvent(escape);
      if(!escape.defaultPrevented) throw Error("Missing grip after remount");
      send(field,"up");
      states.push(field.dataset.glFocus);
      grip.destroy();
    }
    return states;
  });
  assert.deepEqual(markers.slice(0,3),["direct",undefined,undefined]);
  if(!baseline) assert.equal(markers[3],"keyboard");
}

function grade(r,dir) {
  assert(r.positions.every(Boolean),"The visible thumb lost the native value");
  assert(r.defaults.every(Boolean),"The track disagrees with the checkbox");
  assert.deepEqual(r.initial,[]);
  assert.equal(r.reads,0);
  assert.equal(r.sustained.length,1);
  assert(dir==="rtl"?r.sustained[0]<50:r.sustained[0]>50);
  assert.deepEqual(r.cancelled,Array(6).fill(["cancel"]));
  assert.deepEqual(r.taps,Array(6).fill(true));
  assert.deepEqual(r.restored,[[],[]]);
  assert.deepEqual(r.switches,[[true,1],[false,0],[false,1],[false,0],[true,1]],"Switch refresh during a drag");
  assert.deepEqual(r.native.step,[1,0,1]);
  assert.deepEqual(r.native.binding,r.native.binding.map((_,i)=>!!(i%2)),"Checkbox input did not revoke the old press");
  assert.deepEqual(r.native.layout,r.native.layout.map((_,i)=>i%3===2),"Stale drag after layout changes");
  for(const entries of Object.values(r.native.motion))
    assert.deepEqual(entries,["commit","cancel","commit"]);
}
const results={};
for(const engine of [chromium,webkit,firefox]){
  const browser=await engine.launch();
  try{
    const runs=results[engine.name()]={version:browser.version()};
    for(const dir of ["ltr","rtl"]) {
      const page=await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:2,hasTouch:true,
        colorScheme:dir==="ltr"?"light":"dark",reducedMotion:"reduce"});
      await install(page,dir);
      const result=runs[dir]=await mutations(page);
      result.native=await native(page,dir,engine);
      if(!baseline) grade(result,dir);
      result.rings={reduced:await handoff(page,engine)};
      await page.emulateMedia({reducedMotion:"no-preference"});
      result.rings.standard=await handoff(page,engine);
      await remount(page);
      if(engine===chromium && !baseline) result.stepperTouch=await stepperTouch(page);
      result.visibility=await visibility(page);
      if(!baseline) assert.deepEqual(result.visibility,[],"Hidden control layout or focus");
      await page.close();
    }
  } finally {await browser.close()}
}
console.log(JSON.stringify(results,null,2));

// Replay the SwiftUI sheet endpoints, then interrupt a content drag with a modal cover.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";
import {withTouch} from "./inspect/contact.mjs";

const before=process.argv.includes("--before");
const root=process.argv.slice(2).find(v=>!v.startsWith("--"));
const folder=root?resolve(root):fileURLToPath(new URL("../../ports/web/",import.meta.url));
const {outputFiles}=await build({entryPoints:[join(folder,"presentation.mjs")],
  bundle:true,write:false,format:"iife",globalName:"controls"});
const css=await readFile(join(folder,"presentation.css"),"utf8");
const load=async path=>JSON.parse(await readFile(new URL("../../evidence/"+path,import.meta.url),"utf8"));
const {native}=await load("verification/sheet-parity/results.json");
const results=[];

function setup(detents) {
  const $=id=>document.getElementById(id);
  const dialog=$("sheet"),grip=$("grip"),scroller=$("scroll"),text=$("text"),map=$("map");
  const changes=[];
  const sheet=controls.mountPresentation(dialog,{grip,scroller,detents,initial:grip,expandToEdges:true,
    closeButton:$("done"),onChange:v=>changes.push(v)});
  const cover=controls.mountPresentation(map,{initial:$("back"),closeButton:$("back"),dismissOutside:false});
  const finish=()=>{for (const a of dialog.getAnimations()) a.finish()};
  const box=el=>{const {left,top,right,bottom}=el.getBoundingClientRect();return [left,top,right,bottom]};
  const state=()=>[sheet.height,+grip.getAttribute("aria-valuenow"),document.activeElement?.id];
  const key=(el,key)=>!el.dispatchEvent(new KeyboardEvent("keydown",{bubbles:true,cancelable:true,key}));
  const wheel=(el,deltaY,extra={})=>!el.dispatchEvent(new WheelEvent("wheel",{bubbles:true,cancelable:true,deltaY,...extra}));
  const reset=()=>{
    grip.focus();
    key(grip,"Home");
    scroller.scrollTop=0;
    changes.length=0;
    finish();
  };
  function start(target=text) {
    const send=(type,dy=0,dx=0,count=1,cancelable=true)=>{
      const touch={clientX:120+dx,clientY:60+dy,identifier:8};
      const event=new Event("touch"+type,{cancelable,bubbles:true});
      const touches=["end","cancel"].includes(type)?[]:count===2?[touch,{}]:[touch];
      return !target.dispatchEvent(Object.assign(event,{touches,changedTouches:[touch]}));
    };
    send("start");
    return send;
  }
  $("source").onclick=()=>sheet.open($("source"));
  $("open").onclick=()=>cover.open($("open"));
  $("source").focus();
  $("source").click();
  finish();
  window.study={$,dialog,map,grip,scroller,text,sheet,cover,finish,box,state,changes,key,wheel,reset,start};
}

// Scripted touches let all engines receive the same packet order in one task.
function sequences({height}) {
  const {$,dialog,map,grip,scroller,text,sheet,cover,finish,box,state,changes,key,wheel,reset,start}=study;
  const report={};
  const top=()=>box(dialog)[1];
  // Probe the WAAPI effect on each virtual display tick. Seeking a
  // paused effect gives layout positions, not a presentation benchmark.
  function inspectMotion(element,from,to) {
    const [effect]=element.getAnimations();
    if (!effect) return [];
    effect.pause();
    const {duration}=effect.effect.getTiming();
    return [60,120].map(hz=>{
      const top=[];
      for (let tick=0;tick<=duration*hz/1000;tick++) {
        effect.currentTime=tick*1000/hz;
        top.push(box(element)[1]);
      }
      const rounded=value=>Math.round(value*1000)/1000;
      return {hz,samples:top.length,jump:rounded(Math.abs(top[0]-from)),
        overshoot:rounded(Math.max(0,to-Math.min(...top))),landed:rounded(Math.abs(top.at(-1)-to)),
        mid:rounded(top[hz/10])};
    });
  }
  const origin=top();
  grip.setAttribute("aria-disabled","true");
  key(grip,"End");
  report.disabled=sheet.height;
  grip.removeAttribute("aria-disabled");
  reset();
  const pull=start();
  report.pullClaimed=pull("move",42);
  report.displacement=Math.round((top()-origin)*100)/100;
  pull("end",42);
  finish();
  report.small=box(dialog);
  scroller.scrollTop=scroller.scrollHeight;
  const up=start();
  const travel=-.55*height;
  up("move",travel/2);
  report.half=Math.round((origin-top())*100)/100;
  up("move",travel);
  up("end",travel);
  finish();
  report.large=box(dialog);
  report.raised=state();
  report.changes=changes.slice();
  key(grip,"End");
  const expanded=top();
  scroller.scrollTop=0;
  changes.length=0;
  const reverse=start();
  reverse("move",400);
  reverse("move",70);
  report.reversal=Math.round(top()-expanded);
  reverse("cancel");
  report.restored=state();
  const pending=start();
  pending("move",height*.48);
  report.held=state();
  $("open").click();
  pending("end",height*.48);
  const arrival=map.getAnimations()[0];
  if (arrival) {
    report.coverMotion=inspectMotion(map,height,0);
    arrival.currentTime=40;
  }
  report.coverArrival=!!arrival;
  cover.dismiss();
  report.interrupted=[state(),map.open,map.getAnimations().length];
  $("open").click();
  for (const animation of map.getAnimations()) animation.finish();
  report.cover=box(map);
  report.focus=document.activeElement.id;
  report.blockedFocus=($("source").focus(),document.activeElement.id);
  const page=key($("back"),"PageDown");
  const stolen=wheel($("back"),-54);
  report.behind=[page,scroller.scrollTop,stolen,sheet.height,changes.slice()];
  key($("back"),"Escape");
  report.closed=state();
  report.refused=[];
  for (const reason of ["veto","disabled"]) {
    $("open").click();
    const back=$("back");
    if (reason==="veto") map.addEventListener("click",e=>e.preventDefault(),{capture:true,once:true});
    else back.setAttribute("aria-disabled","true");
    back.click();
    report.refused.push(map.open);
    back.removeAttribute("aria-disabled");
    cover.dismiss();
  }

  reset();
  const cases={};
  for (const action of ["middle","horizontal","wrongWay","tap","button","editor","inner","noncancelable",
    "swap","escape","second","resize","hidden","disabledGrip","removed","modal","key","wheel"]) {
    reset();
    if (action==="middle") scroller.scrollTop=26;
    else if (action!=="wrongWay") scroller.scrollTop=scroller.scrollHeight;
    const target=$(action)??text;
    const gesture=start(target);
    const delta=action==="tap"?-3:-height*.48;
    const claimed=gesture("move",delta,action==="horizontal"?height:0,1,action!=="noncancelable");
    const preview=state()[1];
    switch (action) {
      case "escape":key(grip,"Escape");break;
      case "second":gesture("start",0,0,2);break;
      case "swap":gesture("move",0,0,2);break;
      case "resize":dispatchEvent(new Event("resize"));break;
      case "hidden":text.hidden=true;text.hidden=false;break;
      case "disabledGrip":grip.setAttribute("aria-disabled","true");grip.removeAttribute("aria-disabled");break;
      case "removed":scroller.append(text);break;
      case "modal":$("open").click();cover.dismiss();break;
      case "key":key(grip,"End");break;
      case "wheel":wheel(grip,32);break;
    }
    gesture("end",delta);
    cases[action]=[claimed,preview,sheet.height,changes.length];
    if (!dialog.open) {sheet.open($("source"));finish()}
  }
  report.interruptions=cases;
  // Sample quarter-pixel drags on a grip to count redundant accessible writes.
  reset();
  const observer=new MutationObserver(()=>{});
  observer.observe(grip,{attributes:true,attributeFilter:["aria-valuenow","aria-valuetext"]});
  const pointer=(type,dy=0)=>grip.dispatchEvent(new PointerEvent("pointer"+type,{
    bubbles:true,cancelable:true,pointerType:"touch",isPrimary:true,pointerId:7,clientX:100,clientY:150-dy}));
  pointer("down");
  const values=new Set();
  for (let i=0;i<=60;i++) {
    pointer("move",20+i/4);
    values.add(grip.getAttribute("aria-valuenow"));
  }
  report.accessWrites=[values.size,observer.takeRecords().length];
  observer.disconnect();
  pointer("cancel");
  report.wheel=[];
  for (const choice of ["default","inner","editor","horizontal","shift","zoom","disabled","middle","bottom"]) {
    reset();
    scroller.scrollTop=choice==="middle"?12:scroller.scrollHeight;
    if (choice==="default") text.addEventListener("wheel",e=>e.preventDefault(),{once:true});
    if (choice==="disabled") grip.setAttribute("aria-disabled","true");
    wheel($(choice)??text,28,{deltaX:choice==="horizontal"?45:0,shiftKey:choice==="shift",ctrlKey:choice==="zoom"});
    report.wheel.push(sheet.height);
    grip.removeAttribute("aria-disabled");
  }
  reset();
  scroller.scrollTop=scroller.scrollHeight;
  const first=start();
  first("move",-height*.38);
  const released=top();
  first("end",-height*.38);
  const spring=dialog.getAnimations()[0];
  if (spring) {
    report.returnMotion=inspectMotion(dialog,released,expanded);
    spring.currentTime=35;
    const edge=top();
    scroller.scrollTop=0;
    const next=start();
    next("move",12);
    report.catchDelta=Math.round((top()-edge)*100)/100;
    next("cancel");
  }
  report.caught=state();
  report.callbacks=changes.slice();
  reset();
  return report;
}

async function routed(page,spec) {
  const session=await page.context().newCDPSession(page);
  const ax=async()=>{
    const {nodes}=await session.send("Accessibility.getFullAXTree");
    const current=nodes.find(n=>!n.ignored && n.role.value!=="RootWebArea" &&
      n.properties.some(p=>p.name==="focused" && p.value.value));
    return [current?.role.value,current?.name.value,current?.value?.value??null];
  };
  const result={small:await ax()};
  const painted=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))));
  await painted();
  await withTouch(page,async input=>{
    const center=async()=>{
      const {x,y,width,height}=await page.locator("#scroll").boundingBox();
      return [x+width*.68,y+height*.7];
    };
    const [x,y]=await center();
    await input.start(x,y);
    await input.move(x,y-60);
    await input.move(x,y-105);
    // Hold the final point to separate the pan from inertial scrolling.
    await page.waitForFunction(()=>study.scroller.scrollTop>0);
    await page.waitForTimeout(230);
    await input.lift();
    result.nativeScroll=await page.evaluate(()=>study.sheet.height);
    // A new contact at the bottom may now take over the sheet.
    await page.evaluate(()=>{study.scroller.scrollTop=study.scroller.scrollHeight});
    await painted();
    assert(await page.evaluate(()=>study.scroller.scrollTop+study.scroller.clientHeight===study.scroller.scrollHeight));
    await input.start(x,y);
    for (const amount of [.08,.28,.55]) await input.move(x,y-amount*spec.height);
    await input.lift();
    result.expanded=await page.evaluate(()=>{study.finish();return study.state()});
    result.large=await ax();
  });
  await page.getByRole("button",{name:"Show map"}).tap();
  result.cover=await ax();
  await page.getByRole("button",{name:"Close map"}).tap();
  result.back=await ax();
  await session.detach();
  return result;
}

async function modalInput(page) {
  await page.getByRole("button",{name:"Show map"}).click();
  const corners=await page.evaluate(()=>{
    const {map}=study;
    for (const a of map.getAnimations()) a.finish();
    map.addEventListener("wheel",()=>study.seenWheel=true,{once:true});
    return [1,innerWidth-1].flatMap(x=>[1,innerHeight-1].map(y=>map.contains(document.elementFromPoint(x,y))));
  });
  await page.keyboard.press("PageDown");
  await page.mouse.move(120,160);
  await page.mouse.wheel(0,54);
  await page.waitForFunction(()=>study.seenWheel);
  const behind=await page.evaluate(()=>[study.scroller.scrollTop,study.sheet.height,study.changes]);
  await page.getByRole("button",{name:"Close map"}).click();
  const returned=await page.evaluate(()=>document.activeElement.id);
  return {corners,behind,returned};
}

for (const device of ["iPhone","iPad"]) {
  const {modes}=await load("interaction/apple-27/catalog/0.3/sequence/"+device+".json");
  for (const engine of [chromium,firefox,webkit]) {
    const browser=await engine.launch();
    try {
      for (const colorScheme of ["light","dark"]) for (const reducedMotion of ["no-preference","reduce"]) {
        const {tests,conditions}=modes[colorScheme];
        assert.equal(tests.testPanels,"Passed");
        const {width,height,scale}=conditions.testPanels;
        const detents=device==="iPhone"?[302,812]:[280,1128];
        const [small,large]=detents;
        const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:scale,hasTouch:true,colorScheme,reducedMotion});
        page.setDefaultTimeout(4000);
        await page.setContent(`<!doctype html><style>${css}
          :root {color-scheme: light dark}
          button {min-height:44px}
          #scroll {height:calc(100% - 100px);overflow:auto;overscroll-behavior:contain}
          #text {height:2400px}
          #inner {height:48px;overflow:auto}
          </style><button id="source">Show sheet</button>
          <dialog id="sheet" class="gl-sheet gl-translucent" aria-label="Details">
            <div id="grip" aria-label="Sheet height"></div>
            <button id="open">Show map</button><button id="done">Close sheet</button>
            <div id="scroll"><div id="text">Details<button id="button">Action</button>
              <textarea id="editor">Draft</textarea><div id="inner"><div style="height:256px"></div></div></div></div>
            <dialog id="map" class="gl-cover" aria-label="Map"><button id="back">Close map</button></dialog>
          </dialog>`);
        await page.addScriptTag({content:outputFiles[0].text});
        await page.evaluate(setup,detents);
        const run=await page.evaluate(sequences,{height});
        run.modal=await modalInput(page);
        await page.evaluate(()=>study.reset());
        if (engine===chromium && reducedMotion==="no-preference") run.routed=await routed(page,{height});
        await page.keyboard.press("Escape");
        run.dismissed=await page.evaluate(()=>study.state()[2]);
        assert.deepEqual(await page.pageErrors(),[]);
        if (!before) {
          const expected=native[device][colorScheme];
          const animated=reducedMotion==="no-preference";
          const raised=[large,large,"grip"];
          assert.equal(run.disabled,small);
          assert(run.pullClaimed);
          assert(Math.abs(run.displacement-(animated?30.55:0))<.1);
          assert(Math.abs(run.half-height*.275)<.1);
          for (const step of ["small","large"]) {
            const {inset,top,bottom}=expected[step];
            const target=[inset,top,width-inset,bottom];
            assert(run[step].every((v,i)=>Math.abs(v-target[i])<1),JSON.stringify({device,step,run}));
          }
          assert.deepEqual(run.raised,raised);
          assert.deepEqual(run.changes,[large]);
          assert.equal(run.reversal,70);
          assert.deepEqual(run.restored,raised);
          assert(run.held[0]===large && run.held[1]<large && run.held[1]>small && run.held[2]==="grip");
          assert.equal(run.coverArrival,animated);
          assert.deepEqual(run.interrupted,[[large,large,"open"],false,0]);
          assert.deepEqual(run.cover,[0,0,width,height]);
          assert.equal(run.focus,"back");
          assert.equal(run.blockedFocus,"back");
          assert.deepEqual(run.behind,[false,0,false,large,[]]);
          assert.deepEqual(run.closed,[large,large,"open"]);
          assert.deepEqual(run.refused,[true,true]);
          assert.deepEqual(run.modal,{corners:[true,true,true,true],behind:[0,small,[]],returned:"open"});
          for (const [name,[claimed,preview,value,calls]] of Object.entries(run.interruptions)) {
            const leftAlone=["middle","horizontal","wrongWay","tap","button","editor","inner","noncancelable"].includes(name);
            const commit=["key","wheel"].includes(name);
            assert.equal(claimed,!leftAlone,name);
            assert(leftAlone?preview===small:preview>small && preview<large,name);
            assert.deepEqual([value,calls],commit?[large,1]:[small,0],name);
          }
          assert.deepEqual(run.wheel,[...Array(8).fill(small),large]);
          assert(run.accessWrites[0]>=16 && run.accessWrites[1]===2*run.accessWrites[0]);
          assert(animated?Math.abs(run.catchDelta-12)<.2:run.catchDelta===undefined);
          for (const motion of [run.coverMotion,run.returnMotion]) {
            if (!animated) assert.equal(motion,undefined);
            else {
              assert.deepEqual(motion.map(m=>m.samples),[25,49]);
              assert(motion.every(m=>m.jump<.1 && m.landed<.1 && m.overshoot<height*.01));
              assert.equal(motion[0].mid,motion[1].mid);
            }
          }
          assert.deepEqual(run.caught,raised);
          assert.deepEqual(run.callbacks,[large]);
          if (run.routed) assert.deepEqual(run.routed,{
            small:["slider","Sheet height",small],nativeScroll:small,expanded:raised,
            large:["slider","Sheet height",large],cover:["button","Close map",null],back:["button","Show map",null],
          });
          assert.equal(run.dismissed,"source");
        }
        results.push({device,engine:engine.name(),version:browser.version(),colorScheme,reducedMotion,run});
        await page.close();
      }
    } finally {await browser.close()}
  }
}
console.log(results.map(row=>JSON.stringify(row)).join("\n"));

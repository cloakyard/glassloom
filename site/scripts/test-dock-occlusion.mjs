// Pointer capture keeps delivering moves when an unrelated surface covers a
// destination. Only the exposed part of the original button can accept a lift.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const root=process.argv[2] ? resolve(process.argv[2]) : fileURLToPath(new URL("../../ports/web/",import.meta.url));
const baseline=process.argv[3]==="--baseline";
const {outputFiles}=await build({stdin:{resolveDir:root,contents:
  'export {mountPicker} from "./picker.mjs"; export {mountTabDock} from "./navigation.mjs";'},
  bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const style=(await Promise.all(["layout","editor"].map(file=>readFile(join(root,file+".css"),"utf8")))).join("\n");

function install(style) {
  window.mount=({kind,shadow,dir,focused=true,append=false})=>{
    const picker=kind!=="tab";
    const host=document.createElement("div");
    if (append) document.body.append(host);
    else document.body.replaceChildren(host);
    const scope=shadow ? host.attachShadow({mode:"closed"}) : document;
    const item=picker ? 'role="radio"' : 'role="tab"';
    const make=id=>'<button '+item+' id="'+id+'" aria-controls="p'+id+'"><span>'+id+'</span></button>';
    const panels=['a','b','c'].map(id=>'<div role="tabpanel" id="p'+id+'"></div>').join('');
    (shadow ? scope : host).innerHTML='<style>'+style+'</style><nav style="width:320px" dir="'+dir+'">'+
      '<div data-gl-section="tools" role="'+(picker?"radiogroup":"tablist")+'">'+
      ['a','b','c'].map(make).join("")+'</div></nav>'+panels;
    const dock=scope.querySelector("nav"), group=dock.firstElementChild;
    const [a,b,c]=group.children, changes=[];
    if (kind==="segment") group.className="gl-segmented";
    const control=picker ? controls.mountPicker(group,i=>{changes.push(i);control.update(i);},kind==="segment" ? {} : {dock:{}}) :
      controls.mountTabDock(dock,{adaptive:{},onChange:id=>changes.push(id)});
    if (picker) control.update(0);
    if (focused) a.focus();
    const value=()=>group.querySelector(picker?'[aria-checked="true"]':'[aria-selected="true"]').id;
    const box=b.getBoundingClientRect();
    const clean=()=>!dock.matches("[data-gl-tracking],[data-gl-pressed]") && !group.querySelector("[data-gl-highlight],[data-pressed]");
    function cover(mode) {
      const overlay=document.body.appendChild(document.createElement("div"));
      Object.assign(overlay.style,{position:"fixed",zIndex:100,left:box.left+"px",top:box.top+"px",
        width:box.width/2+"px",height:box.height+"px",pointerEvents:mode==="none"?"none":"auto"});
      if (mode==="lift") overlay.remove();
      return overlay;
    }
    return {a,b,c,scope,value,clean,changes,control,cover};
  };
}

function probe() {
  const totals={blocked:0,wrong:0,clear:0,missed:0,dirty:0,retry:0};
  for (const shadow of [false,true]) for (const dir of ["ltr","rtl"]) for (const kind of ["tab","radio","segment"])
    for (const input of ["touch","pen","mouse"]) for (const path of ["tap","slide","reverse"])
      for (const mode of ["solid","none","hole","lift"]) {
    if (input==="mouse" && path==="tap") continue; // A mouse tap uses the native click.
    const {a,b,c,scope,value,clean,changes,control,cover}=window.mount({kind,shadow,dir});
    const send=(type,button,at=button,part=.25)=>{
      const rect=at.getBoundingClientRect();
      button.dispatchEvent(new PointerEvent(type,{bubbles:true,cancelable:true,composed:true,pointerType:input,
        pointerId:32,isPrimary:true,button:0,buttons:type==="pointerup"?0:1,
        clientX:rect.left+part*rect.width,clientY:rect.top+rect.height/2}));
    };
    const start=path==="tap" ? b : a, part=mode==="hole" ? .75 : .25;
    send("pointerdown",start,start,part);
    if (path==="reverse") send("pointermove",start,c,part);
    if (path!=="tap") send("pointermove",start,b,part);
    if (value()!=="a" || changes.length || clean()) throw Error("Expected the initial grip before cover");
    // Unrelated keys during a press must leave the pointer in charge.
    if (mode==="lift") for (const init of [{key:"Shift",shiftKey:true},{key:"x"},
      {key:"ArrowRight",ctrlKey:true},{key:"Enter",isComposing:true}]) {
      scope.activeElement.dispatchEvent(new KeyboardEvent("keydown",{bubbles:true,cancelable:true,...init}));
    }
    const overlay=cover(mode);
    send("pointerup",start,b,part);
    if (!clean()) totals.dirty++;
    if (mode==="solid") {
      totals.blocked++;
      if (value()==="b" && changes.length===1) totals.wrong++;
      else if (value()!=="a" || changes.length || scope.activeElement!==a)
        throw Error("Lost focus or inconsistent selection on covered lift");
      const before=changes.length;
      overlay.remove();
      send("pointerdown",a);
      send("pointermove",a,b);
      send("pointerup",a,b);
      if (value()==="b" && changes.length===before+1 && clean()) totals.retry++;
    } else {
      totals.clear++;
      if (value()!=="b" || changes.length!==1) totals.missed++;
    }
    control.destroy();
  }
  return totals;
}
// Confirm the dispatch matrix with browser-routed mouse drags and
// Chromium touch. Cover a visible slot or reveal a hidden one after
// crossing the first divider. Neither can own the original press.
async function routed(page,input) {
  const session=input==="touch" ? await page.context().newCDPSession(page) : null;
  const result={lifts:0,wrong:0,disabled:0,revived:0};
  try {
    for (const kind of ["tab","radio","segment"]) for (const shadow of [false,true]) for (const reveal of [false,true]) {
      const [start,end]=await page.evaluate(async ({kind,shadow,reveal})=>{
        const test=window.test=window.mount({kind,shadow,dir:"ltr",focused:false});
        if(reveal) test.b.style.visibility="hidden";
        await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
        return [test.a,test.b].map(node=>{
          const r=node.getBoundingClientRect();
          return {x:r.left+r.width/4,y:r.top+r.height/2};
        });
      },{kind,shadow,reveal});
      if (session) {
        await session.send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[start]});
        await session.send("Input.dispatchTouchEvent",{type:"touchMove",touchPoints:[end]});
      } else {
        await page.mouse.move(start.x,start.y);
        await page.mouse.down();
        await page.mouse.move(end.x,end.y,{steps:3});
      }
      const active=await page.evaluate(reveal=>{
        const active=(reveal || !test.clean()) && test.value()==="a" && !test.changes.length;
        if(reveal) test.b.style.visibility="";
        else test.cover("solid");
        return active;
      },reveal);
      assert.ok(active,"Expected a live "+input+" grip on "+kind+" shadow="+shadow);
      if (session) await session.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
      else await page.mouse.up();
      const passed=await page.evaluate(()=>{
        if (!test.clean()) throw Error("Grip survived a routed lift");
        const ok=test.value()==="a" && !test.changes.length;
        if (!ok && (test.value()!=="b" || test.changes.length!==1)) throw Error("Inconsistent routed selection");
        test.control.destroy();
        return ok;
      });
      result.lifts++;
      if (!passed) result.wrong++;
    }
    // A compatibility click can arrive after the app enables a choice
    // that never accepted the original press. A fresh click must work.
    for (const kind of ["tab","radio"]) for (const attr of ["disabled","aria-disabled","section"]) {
      const point=await page.evaluate(({kind,attr})=>{
        const t=window.test=window.mount({kind,shadow:attr==="section",dir:"ltr"});
        const section=attr==="section";
        t.target=section ? t.b.parentElement : t.b;
        t.attr=section ? "aria-disabled" : attr;
        t.target.setAttribute(t.attr,"true");
        const r=t.b.getBoundingClientRect();
        return {x:r.left+r.width/2,y:r.top+r.height/2};
      },{kind,attr});
      if (session) await session.send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});
      else {
        await page.mouse.move(point.x,point.y);
        await page.mouse.down();
      }
      await page.evaluate(()=>test.target.removeAttribute(test.attr));
      if (session) await session.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
      else await page.mouse.up();
      result.disabled++;
      if (!await page.evaluate(()=>test.value()==="a" && !test.changes.length && test.clean())) result.revived++;
      await page.mouse.click(point.x,point.y);
      assert.ok(await page.evaluate(()=>test.value()==="b" && test.changes.length===1 && test.clean()));
      await page.evaluate(()=>test.control.destroy());
    }
    return result;
  } finally { await session?.detach(); }
}

// Chromium can discard the trackpad click if the previous finger or
// pen lifts between the mouse press and release.
async function takeover(page) {
  const client=await page.context().newCDPSession(page);
  const result={lifts:0,wrong:0};
  try {
    for (const width of [390,820]) {
      await page.setViewportSize({width,height:844});
      for (const kind of ["tab","radio"]) for (const shadow of [false,true]) for (const dir of ["ltr","rtl"])
        for (const [source,target] of [["touch","mouse"],["touch","pen"],["pen","mouse"],["other","mouse"]])
        for (const first of [true,false]) {
        const [origin,pointer]=await page.evaluate(({kind,shadow,dir,source})=>{
          const t=window.test=window.mount({kind,shadow,dir});
          window.other=source==="other" && window.mount({kind:kind==="tab"?"radio":"tab",
            shadow:true,dir,focused:false,append:true});
          window.clicks=0;
          t.c.addEventListener("click",()=>window.clicks++);
          return [(other || t).b,t.c].map(node=>{
            const r=node.getBoundingClientRect();
            return {x:r.left+r.width/2,y:r.top+r.height/2};
          });
        },{kind,shadow,dir,source});
        const press=(point,pointerType,down)=>client.send("Input.dispatchMouseEvent",{...point,pointerType,
          type:down?"mousePressed":"mouseReleased",button:"left",buttons:+down,clickCount:1});
        const original=down=>source==="touch" ? client.send("Input.dispatchTouchEvent",
          {type:down?"touchStart":"touchEnd",touchPoints:down?[origin]:[]}) : press(origin,"pen",down);
        await original(true);
        await press(pointer,target,true);
        if (first) await original(false);
        assert.equal(await page.evaluate(()=>test.value()==="a" && !test.changes.length),true);
        await press(pointer,target,false);
        if (!first) await original(false);
        result.lifts++;
        if (!await page.evaluate(()=>{
          const ok=clicks===1 && test.value()==="c" && test.changes.length===1 && test.clean() &&
            test.scope.activeElement===test.c && (!other || (other.clean() && !other.changes.length));
          if (other) other.control.destroy();
          test.control.destroy();
          return ok;
        })) result.wrong++;
      }
    }
    return result;
  } finally { await client.detach(); }
}

// WebKit can blur the focused radio on mousedown before the first
// horizontal move. Verify uninterrupted drags, reversals and ordinary
// clicks while focus already belongs to the picker.
async function focusedDock(page) {
  const result={drags:0,interrupted:0,missed:0,clicks:0,returns:0};
  for (const dir of ["ltr","rtl"]) for (const shadow of [false,true]) {
    const [a,b,c]=await page.evaluate(async ({dir,shadow})=>{
      const test=window.test=window.mount({kind:"radio",shadow,dir});
      await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
      return [test.a,test.b,test.c].map(node=>{
        const r=node.getBoundingClientRect();
        return [r.left+r.width/2,r.top+r.height/2];
      });
    },{dir,shadow});
    await page.mouse.move(...a);
    await page.mouse.down();
    await page.mouse.move(...c,{steps:3});
    await page.mouse.move(...b,{steps:2});
    result.drags++;
    if (await page.evaluate(()=>test.clean() || test.value()!=="a" || test.changes.length)) result.interrupted++;
    await page.mouse.up();
    if (!await page.evaluate(()=>test.clean() && test.value()==="b" && test.changes.join()==="1" &&
        test.scope.activeElement===test.b)) result.missed++;
    // A click uses native activation. Re-establish the same starting
    // focus even if an older implementation cancelled the drag.
    await page.evaluate(()=>test.control.focus());
    await page.mouse.click(...c);
    if (await page.evaluate(()=>test.clean() && test.value()==="c" && test.changes.at(-1)===2 &&
        test.scope.activeElement===test.c)) result.clicks++;
    await page.evaluate(()=>test.control.destroy());
    // Mouse focus can move ahead of selection. Returning to the current
    // tab by keyboard also owns the pending mouse release.
    for (const key of ["Home",dir==="ltr"?"ArrowLeft":"ArrowRight"]) {
      const center=await page.evaluate(({dir,shadow})=>{
        window.test=window.mount({kind:"tab",shadow,dir});
        const box=test.b.getBoundingClientRect();
        return [box.left+box.width/2,box.top+box.height/2];
      },{dir,shadow});
      await page.mouse.move(...center);
      await page.mouse.down();
      await page.keyboard.press(key);
      await page.mouse.up();
      if (await page.evaluate(()=>test.scope.activeElement===test.a && test.value()==="a" &&
          !test.changes.length && test.clean())) result.returns++;
      await page.evaluate(()=>test.control.destroy());
    }
  }
  return result;
}

for (const type of [chromium,firefox,webkit]) {
  const browser=await type.launch();
  try {
    for (const reducedMotion of ["reduce","no-preference"]) {
      const page=await browser.newPage({viewport:{width:390,height:840},reducedMotion,hasTouch:type===chromium});
      const errors=[];
      page.on("pageerror",error=>errors.push(error.message));
      await page.setContent("<!doctype html><body></body>");
      await page.addScriptTag({content:outputFiles[0].text});
      await page.evaluate(install,style);
      const result=await page.evaluate(probe);
      const mouse=await routed(page,"mouse");
      const touch=type===chromium ? await routed(page,"touch") : undefined;
      const focused=await focusedDock(page);
      const mixed=type===chromium ? await takeover(page) : undefined;
      await page.close();
      console.log(type.name(),browser.version(),reducedMotion,JSON.stringify({result,mouse,touch,focused,mixed}));
      assert.deepEqual(errors,[]);
      if (!baseline) {
        assert.deepEqual(result,{blocked:96,wrong:0,clear:288,missed:0,dirty:0,retry:96});
        assert.deepEqual(mouse,{lifts:12,wrong:0,disabled:6,revived:0});
        if (touch) assert.deepEqual(touch,{lifts:12,wrong:0,disabled:6,revived:0});
        if (mixed) assert.deepEqual(mixed,{lifts:128,wrong:0});
        assert.deepEqual(focused,{drags:4,interrupted:0,missed:0,clicks:4,returns:8});
      }
    }
  } finally { await browser.close(); }
}

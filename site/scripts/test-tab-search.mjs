// Exercise only the public Web package. Playwright supplies browser touch
// routing. The reversal probe controls the frame clock separately.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {mkdtemp,readdir,readFile,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const sequence=JSON.parse(await readFile(new URL("../../crates/glassloom/tests/tab-search.json",import.meta.url)));
assert.equal(sequence.length,10);
// Reversal checks run on a clean checkout without archived SwiftUI movies or traces.
const reversalsOnly=process.argv[2]==="--reversals";
const reference=new URL("../../evidence/interaction/convergence/search-apple/",import.meta.url);
const edges=["leadingLeft","leadingRight","searchLeft","searchRight"];
const captures=reversalsOnly ? [] : await Promise.all(["","repeats/1/","repeats/2/"].map(async prefix=>{
  const [header,...rows]=(await readFile(new URL(prefix+"expansion.csv",reference),"utf8")).trim().split(/\r?\n/);
  assert.equal(header,"ms,"+edges.join(","));
  const data=rows.map(row=>row.split(",").map(v=>v===""?null:Number(v))).filter(([ms])=>ms>=0);
  assert.equal(data.length,38);
  assert.equal(data[0][0],0);
  assert(data.every(([ms],i)=>!i || ms>data[i-1][0]));
  return data;
}));
const [native]=captures;
const timestamps=[...new Set(captures.flatMap(data=>data.map(row=>row[0])))].sort((a,b)=>a-b);

function compare(samples,data) {
  assert.equal(samples.length,timestamps.length);
  const round=n=>Number(n.toFixed(4));
  return Object.fromEntries(edges.map((name,index)=>{
    const errors=[];
    for (const [ms,...expected] of data) {
      if (expected[index]===null) continue; // A merged silhouette has no measurable inner edge.
      const delta=samples[timestamps.indexOf(ms)][index]-expected[index];
      assert(Number.isFinite(delta));
      errors.push({ms,delta});
    }
    const worst=errors.reduce((a,b)=>Math.abs(a.delta)>=Math.abs(b.delta)?a:b);
    const mae=errors.reduce((sum,item)=>sum+Math.abs(item.delta),0)/errors.length;
    return [name,{count:errors.length,mae:round(mae),max:round(Math.abs(worst.delta)),
      atMs:worst.ms,signedAtMax:round(worst.delta)}];
  }));
}

// Measure the space between the two inner rims on the same frame.
// This separates spacing from launch time differences across captures.
function compareGap(samples,data) {
  const readings=[];
  for (const [ms,,right,left] of data) {
    if (left===null || right===null) continue;
    const [,rail,field]=samples[timestamps.indexOf(ms)], gap=field-rail;
    assert(gap>=0,"Search rail overlapped the field at "+ms+" ms");
    readings.push(Math.abs(gap-(left-right)));
  }
  return {count:readings.length,mae:+(readings.reduce((a,b)=>a+b,0)/readings.length).toFixed(4),
    max:+Math.max(...readings).toFixed(4)};
}

const html = `<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/layout.css"><link rel="stylesheet" href="/editor.css">
<style>body {margin:0} footer {position:fixed;bottom:12px;left:0;right:0}</style>
<section id="map-pane">Map</section><section id="trips-pane">Trips</section>
<input id="outside" aria-label="Outside search" type="text">
<figure id="art">Coastline</figure>
<footer><fieldset id="host" style="display:contents"><main style="--gl-search-shift:0px!important">
  <div data-gl-tab-rail><nav class="gl-destinations">
    <div data-gl-section="places" role="tablist">
      <button id="map" role="tab" aria-controls="map-pane">Map</button>
      <button id="trips" role="tab" aria-controls="trips-pane">Trips</button>
    </div>
  </nav></div>
  <div data-gl-search-field>
    <button id="find" type="button" aria-label="Search"><span>⌕</span></button>
    <input id="term" type="search" aria-label="Search places" inert>
  </div>
  <button id="back" type="button" data-gl-search-back inert><span>Back</span></button>
  <button id="close" type="button" data-gl-search-close inert><span>×</span></button>
</main></fieldset></footer><input id="after" aria-label="After search">`;

async function mount() {
  const {mountTabDock,mountTabSearch} = await import("/index.mjs");
  const root=document.querySelector("main"), bar=document.querySelector("nav");
  const changes=[], destinations=[];
  // Deliberately use a short host. Search owns its dock layout until
  // detached, independent of the surrounding editor's height.
  const dock=mountTabDock(bar,{selection:"trips",adaptive:{container:root},
    onChange:id=>destinations.push(id)});
  const view=mountTabSearch(root,dock,{onChange:stage=>changes.push(stage)});
  const rect=selector=>{
    const {x,width,height}=document.querySelector(selector).getBoundingClientRect();
    return [x,width,height];
  };
  window.test={root,bar,dock,view,changes,destinations,remount:mountTabSearch};
  window.snapshot=()=>({
    state:view.stage,progress:view.progress,editing:view.editing,active:document.activeElement.id,
    selected:dock.value,changes:[...changes],destinations:[...destinations],
    expanded:document.querySelector("#find").getAttribute("aria-expanded"),
    inert:["nav","#term","#find","#back","#close"].map(s=>document.querySelector(s).inert),
    closeHidden:getComputedStyle(document.querySelector("#close")).visibility==="hidden",
    tabs:rect("nav"),field:rect("[data-gl-search-field]"),open:rect("#find"),
    close:rect("#close"),back:rect("#back"),input:rect("#term"),
  });
}

async function settle(page,state) {
  await page.waitForFunction(state=>{
    const {view}=window.test;
    return view.stage===state && view.progress===+(state!=="tabs") && view.editing===+(state==="editing");
  },state);
  return page.evaluate(()=>window.snapshot());
}

// Check phone bounds and the focused tablet field against the 27.3
// simulator captures in evidence/interaction/convergence/search-apple.
// The tablet reserves the final 49 px slot inside the plate and keeps
// the trailing hit target centered on the native button.
function verify(s,state,width,rtl=false) {
  const tablet=width===820;
  const checks={
    tabs:tablet ? {tabs:[260,300,44],open:[507,49,44]} : {tabs:[21,290,62],open:[319,62,62]},
    selected:tablet ? {tabs:[260,300,44],field:[766,44,44],back:[507,49,44]} : {field:[88,286,48],back:[28,48,48]},
    editing:tablet ? {field:[530,280,44]} : {field:[8,330,48],close:[346,48,48]},
  }[state];
  for (const [name,[x,w,h]] of Object.entries(checks)) {
    const [left,span,height]=s[name];
    assert(Math.abs(left-(rtl ? width-x-w : x))<1 && Math.abs(span-w)<1,
      state+" "+name+" bounds at "+width+"px "+(rtl?"RTL":"LTR")+" "+s[name]);
    assert(Math.abs(height-h)<1,name+" expected "+h+"px high, got "+height);
  }
  assert.equal(s.state,state);
  assert.equal(s.expanded,String(state!=="tabs"));
  const hidden=state==="editing" || (state==="selected" && !tablet);
  assert.deepEqual(s.inert,[hidden,state==="tabs",state!=="tabs",state!=="selected",tablet || state!=="editing"]);
  assert.equal(s.closeHidden,tablet);
  assert.equal(s.selected,"trips");
  assert.deepEqual(s.destinations,[]);
  if (state==="tabs") {
    if (s.changes.length) assert.equal(s.active,"find");
  } else {
    assert.equal(s.active,state==="selected"?"back":"term");
    assert.deepEqual(s.input,s.field,"Input and search capsule must occupy the same box");
  }
}

// Advance a mounted control at the native presentation times or on
// uniform manual clocks for the independent interruption test.
function trace({hz=0,timestamps,interrupt,sequence,measure=false,entry="select",commit}) {
  const {root,view}=window.test;
  const request=window.requestAnimationFrame, cancel=window.cancelAnimationFrame;
  const prior=Object.getOwnPropertyDescriptor(performance,"now");
  const scheduled=new Map(), readings=[];
  // Each trial follows the last on the same monotonic input clock.
  let id=0,time=Math.max(performance.now(),window.test.lastFrame??0);
  // Use a fixed origin when hashing subpixel motion. Floating-point
  // subtraction must not depend on how long the browser took to launch.
  if (measure) time=100000+hz*10000;
  const start=time;
  function bounds() {
    const field=root.querySelector("[data-gl-search-field]");
    const rim=field.getBoundingClientRect();
    const box=innerWidth===820 ? field.querySelector("input").getBoundingClientRect() : rim;
    if (innerWidth===820) {
      // On iPad the glass lifts to 53 pt while the editing line stays
      // at 44. Only the trailing rim travels past the input.
      const rise=36*view.editing*(1-view.editing);
      const rtl=document.dir==="rtl";
      const leading=rtl ? rim.right-box.right : box.left-rim.left;
      const gap=rtl ? box.left : innerWidth-box.right;
      if (box.height!==44 || Math.abs(rim.height-44-rise)>.05 ||
          Math.abs(rim.top+rise/2-box.top)>.05 || Math.abs(leading)>.05 ||
          Math.abs(rim.width-box.width-Math.min(rise,gap-1))>.05)
        throw Error("Tablet Search rim drift "+JSON.stringify({rim,box,rise}));
    }
    return [view.progress,view.editing,box.left,box.right];
  }
  function advance(elapsed) {
    const stamp=start+elapsed;
    time=Math.max(time,stamp);
    for (const key of [...scheduled.keys()]) {
      const paint=scheduled.get(key);
      scheduled.delete(key);
      paint?.(stamp);
    }
  }
  try {
    Object.defineProperty(performance,"now",{configurable:true,value:()=>time});
    window.requestAnimationFrame=fn=>{ scheduled.set(++id,fn); return id; };
    window.cancelAnimationFrame=n=>scheduled.delete(n);
    const priorChanges=window.test.changes.length;
    view[entry]();
    if (commit) {
      const {ms,click,dense}=commit, {dock}=window.test;
      if (dense) advance(ms);
      else time=start+ms;
      const next=dock.value==="trips" ? "map" : "trips";
      const init={bubbles:true,cancelable:true};
      const event=click ? new MouseEvent("click",init) :
        new KeyboardEvent("keydown",{...init,key:next==="map" ? "Home" : "End"});
      Object.defineProperty(event,"timeStamp",{value:time});
      document.getElementById(click ? next : dock.value).dispatchEvent(event);
      if (view.stage!=="tabs" || dock.value!==next) throw Error("Destination commit lost");
      readings.push(view.progress);
      advance(ms+16);
      readings.push(view.progress);
      advance(ms+1500);
    } else if (interrupt) {
      // A skipped display step must not erase either input sample, even
      // when the first close and reopen fall between the same two frames.
      const stage={close:"tabs",select:"selected",focus:"editing"};
      const active={close:"find",select:"back",focus:"term"};
      for (const [i,{ms,action}] of sequence.entries()) {
        let before,velocity;
        if (interrupt==="dense") {
          advance(ms-.01);
          const previous=view.progress;
          advance(ms);
          before=bounds();
          velocity=(view.progress-previous)*100;
        } else time=start+ms;
        view[action]();
        const point=bounds();
        if (view.stage!==stage[action] || document.activeElement.id!==active[action] ||
            window.test.changes.length!==priorChanges+i+2 || window.test.changes.at(-1)!==view.stage)
          throw Error("Focus or change delivery lost at "+ms+" ms on "+action);
        if (interrupt==="instant") {
          if (scheduled.size || view.progress!==+(action!=="close") || view.editing!==+(action==="focus"))
            throw Error("Reduced motion scheduled a transition at "+ms);
          continue;
        }
        if (scheduled.size!==1) throw Error("Expected one pending transition at "+ms);
        if (before) {
          // A same-tick or 1 ms cancellation is already within the rest
          // threshold. Resetting the layout can round each inset once.
          const atRest=point[0]===0 && before[0]<.00001;
          if (before.some((n,j)=>Math.abs(n-point[j])>(atRest && j>=2 ? .034 : .001)))
            throw Error("Jump on "+action+" at "+ms);
          advance(ms+.01);
          if (i===0 && action==="close" &&
              ((ms>0 && !(velocity>0)) || Math.abs((view.progress-point[0])*100-velocity)>.0001))
            throw Error("Early close discarded expansion velocity");
        } else if (i>0) {
          // No callback between the first two inputs. Later callbacks
          // arrive with a display timestamp older than the latest input.
          advance(ms-1);
          if (bounds().some((n,j)=>Math.abs(n-point[j])>.001)) throw Error("Predated frame rewound "+action);
        }
        const [fold,edit,left,right]=point;
        // Gecko can report a mirrored edge at 699.00003 for a 699 px host.
        if (!(fold>=0 && fold<=1.02 && edit>=0 && edit<=Math.min(1,fold) &&
            left>=-.0001 && right<=innerWidth+.0001 && right-left>=43)) throw Error("Invalid field at "+ms+" ms: "+point);
        const logical=document.dir==="rtl" ? [innerWidth-right,innerWidth-left] : [left,right];
        readings.push([fold,edit,...logical]);
      }
      if (interrupt!=="instant") advance(sequence.at(-1).ms+2000);
    }
    if (timestamps) {
      const rail=root.querySelector("[data-gl-tab-rail]"), field=root.querySelector("[data-gl-search-field]");
      for (const ms of timestamps) {
        advance(ms);
        const a=rail.getBoundingClientRect(), b=field.getBoundingClientRect();
        readings.push([a.left,a.right,b.left,b.right]);
      }
      advance(timestamps.at(-1)+1000);
      view.close();
      advance(timestamps.at(-1)+2000);
    }
    for (let step=1;step<=hz*2;step++) {
      advance(step*1000/hz);
      const t=step*60/hz;
      if (Number.isInteger(t)) readings.push(bounds());
      // Turn the search around during expansion, catch the return,
      // then interrupt editing before the keyboard layout has settled.
      if ([1,2,3,7,12,16].includes(t)) {
        const before=bounds();
        if (t===3 && !(before[0]>0 && before[0]<1)) throw Error("Missing expansion");
        if (t===1 || t===3 || t===16) view.close();
        else if (t===2 || t===7) view.select();
        else view.focus();
        if (bounds().some((n,i)=>Math.abs(n-before[i])>.001)) throw Error("Jump on reversal at "+t);
      }
    }
    if (scheduled.size || view.stage!=="tabs" || view.progress || view.editing)
      throw Error("The reversed search kept animating at rest");
    return readings;
  } finally {
    window.test.lastFrame=time;
    if (prior) Object.defineProperty(performance,"now",prior);
    else delete performance.now;
    window.requestAnimationFrame=request;
    window.cancelAnimationFrame=cancel;
  }
}

// Retarget every millisecond of the launch ramp, including a same-tick
// cancellation, then sample again past the ramp at 50 ms. A second turn
// before the next display tick can drive the field into its elastic limit.
async function earlyReversals(page,width) {
  for (const dir of ["rtl","ltr"]) {
    await page.evaluate(dir=>document.documentElement.dir=dir,dir);
    // Match the compact Rust rail, including the interval when its text
    // disappears. Exercise both directions without archived movie frames.
    if (width===402) {
      const frames=await page.evaluate(trace,{timestamps:[25,33,40,45,50,60,75,100]});
      const gaps=frames.map(([l,r,x,y])=>dir==="rtl" ? l-y : x-r);
      assert(Math.abs(gaps[0]-3.05)<.05 && Math.abs(gaps[4]-5.95)<.05 && Math.abs(gaps[7]-10.89)<.05,
        "Shared Rust/Web inner rim gap in "+dir+" "+gaps);
      assert(gaps.every((gap,i)=>!i || gap>=gaps[i-1]),"Search rims closed twice in "+dir);
    }
    // Match Rust when the tab has arrived but its final display callback
    // was skipped. The second tap expands the detached field from rest.
    if (width===820) for (const interrupt of ["dense","sparse"]) {
      for (const [ms,left] of [[50,712.63],[90,650.13],[100,636.19],[200,552.67]]) {
        const sequence=[{ms:1500,action:"focus"},{ms:1500+ms,action:"close"}];
        const [,point]=await page.evaluate(trace,{interrupt,sequence});
        assert(Math.abs(point[2]-left)<.05 && Math.abs(point[3]-810)<.05,
          `Detached tablet field drifted at ${ms} ms in ${dir} ${interrupt}`);
      }
      // A destination takes over a settled lens instantly. Retain genuine
      // in-flight momentum even when no frame preceded the activation.
      for (const click of [true,false]) for (const ms of [35,1500]) {
        const commit={click,ms,dense:interrupt==="dense"};
        const [at,next]=await page.evaluate(trace,{commit});
        assert(ms===35 ? at>0 && next>at && next<1 : at===0 && next===0,
          `Unexpected tab return at ${ms} ms in ${dir} ${interrupt}`);
      }
    }
    for (const entry of ["select","focus"]) {
      for (const ms of [...Array(43).keys(),42.5,43,50]) {
        const sequence=[{ms,action:"close"},{ms:ms+4.125,action:entry},{ms:ms+100,action:"close"}];
        const dense=await page.evaluate(trace,{entry,sequence,interrupt:"dense"});
        const sparse=await page.evaluate(trace,{entry,sequence,interrupt:"sparse"});
        assert(dense.every((row,i)=>row.every((v,j)=>Math.abs(v-sparse[i][j])<.001)),
          `Skipped frames changed ${dir} ${entry} at ${ms} ms in ${width} px`);
        if (width===699 && entry==="focus" && ms===30) {
          const [fold,edit,leading]=dense.at(-1);
          assert(fold===1.02 && edit===1 && Math.abs(leading)<.0001,"Lost the bounded elastic peak in "+dir);
        }
      }
    }
  }
}

async function exercise(page,width) {
  await page.goto("http://localhost/");
  await page.evaluate(mount);
  if (measureOnly) return page.evaluate(trace,{timestamps});
  const tap=id=>page.locator("#"+id).tap();
  const read=()=>page.evaluate(()=>window.snapshot());
  const motion=async reduced=>{
    await page.emulateMedia({reducedMotion:reduced?"reduce":"no-preference"});
    await page.waitForFunction(expected=>matchMedia("(prefers-reduced-motion: reduce)").matches===expected,reduced);
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(done)));
  };
  const resize=async next=>{
    await page.setViewportSize({width:next,height:next===402?874:1180});
    await page.waitForFunction(wide=>window.test.root.hasAttribute("data-gl-search-wide")===wide,next===820);
  };
  const sizes=[width===402?820:402,width];
  const tabs=await settle(page,"tabs");
  assert.equal(await page.locator("nav").getAttribute("data-gl-space"),width===820?"tablet":"phone");
  verify(tabs,"tabs",width);

  // Hold Search with Space, then interrupt a Space press on Back using
  // Escape. Releasing over the newly focused Search must not reactivate it.
  await page.locator("#find").focus();
  await page.keyboard.down("Space");
  await page.waitForFunction(()=>+document.querySelector("#find span").style.getPropertyValue("--gl-pressure")>.95);
  assert.equal((await read()).state,"tabs");
  await page.keyboard.up("Space");
  assert.equal((await read()).active,"back");
  await page.keyboard.down("Space");
  await page.keyboard.press("Escape");
  await page.keyboard.up("Space");
  await page.waitForFunction(()=>!window.test.view.layers.some(layer=>layer.needsFrame?.()) &&
    !document.querySelector(".gl-button span[style*='--gl-pressure']"));
  const cancelled=await read();
  assert.equal(cancelled.active,"find");
  assert.deepEqual(cancelled.changes,["selected","tabs"]);

  await tap("find");
  const selected=await settle(page,"selected");
  verify(selected,"selected",width);
  for (const next of sizes) {
    await resize(next);
    verify(await read(),"selected",next);
  }
  if (width===820) {
    // Split panes change the available width without a window resize.
    for (const span of [402,820]) {
      await page.locator("footer").evaluate((el,w)=>el.style.width=w===820?"":w+"px",span);
      await page.waitForFunction(wide=>window.test.root.hasAttribute("data-gl-search-wide")===wide,span===820);
      verify(await read(),"selected",span);
    }
  }
  // WebKit keeps its tap overlay at the original bounds while the input
  // grows. On iPad that leaves a dark disc over the expanding field.
  const highlight=await page.locator("#term").evaluate(el=>
    getComputedStyle(el).getPropertyValue("-webkit-tap-highlight-color"));
  if (highlight) assert.equal(highlight,"rgba(0, 0, 0, 0)");
  await tap("term");
  const editing=await settle(page,"editing");
  verify(editing,"editing",width);
  console.log(width,JSON.stringify({tabs:tabs.tabs,trigger:tabs.open,selected:selected.field,
    editing:editing.field,close:editing.closeHidden ? null : editing.close}));

  const input=page.locator("#term");
  await input.fill("Harbor");
  await input.evaluate(el=>el.setSelectionRange(1,5,"backward"));
  assert.deepEqual(await input.evaluate(el=>{
    const escape=args=>el.dispatchEvent(new KeyboardEvent("keydown",
      {key:"Escape",bubbles:true,cancelable:true,...args}));
    el.dispatchEvent(new CompositionEvent("compositionstart",{bubbles:true}));
    const result=[escape({})];
    el.dispatchEvent(new CompositionEvent("compositionend",{bubbles:true}));
    result.push(escape({isComposing:true}),escape({shiftKey:true}));
    return result;
  }),[true,true,true]);
  assert.equal((await read()).state,"editing");
  for (const next of sizes) {
    await resize(next);
    verify(await read(),"editing",next);
    assert.deepEqual(await input.evaluate(el=>[el.value,el.selectionStart,el.selectionEnd,el.selectionDirection]),
      ["Harbor",1,5,"backward"]);
  }
  if (width===820) await page.keyboard.press("Escape");
  else await tap("close");
  const closed=await settle(page,"tabs");
  verify(closed,"tabs",width);
  assert.deepEqual(closed.changes,[...cancelled.changes,"selected","editing","tabs"]);
  assert.equal(await input.inputValue(),"Harbor");

  // Reduced motion must settle synchronously, including on mirrored docks.
  await motion(true);
  await page.evaluate(()=>document.documentElement.dir="rtl");
  verify(await read(),"tabs",width,true);
  await tap("find");
  verify(await read(),"selected",width,true);
  await tap("back");
  verify(await read(),"tabs",width,true);
  await tap("find");
  await tap("term");
  verify(await read(),"editing",width,true);
  await page.keyboard.press("Escape");
  const escaped=await read();
  verify(escaped,"tabs",width,true);
  assert.deepEqual(escaped.changes,[...closed.changes,"selected","tabs","selected","editing","tabs"]);
  assert.equal(await input.inputValue(),"Harbor");
  const instant=await page.evaluate(()=>{
    const {view}=window.test;
    view.select();
    const steps=[[view.progress,view.editing]];
    view.focus(); steps.push([view.progress,view.editing]);
    view.close(); steps.push([view.progress,view.editing]);
    return steps;
  });
  assert.deepEqual(instant,[[1,0],[1,1],[0,0]]);

  if (width===820) {
    // Escape must remain available if the layout hides the current
    // keyboard target. Do not redirect a Tab leaving the search region.
    await tap("find");
    if (page.context().browser().browserType().name()==="chromium") {
      await page.emulateMedia({forcedColors:"active",reducedMotion:"reduce"});
      await page.locator("#back").focus();
      assert.deepEqual(await page.evaluate(()=>["#trips","#back > span"].map(selector=>{
        const style=getComputedStyle(document.querySelector(selector));
        // Forced colors can retain a computed width even on outline:none.
        return style.outlineStyle==="none" ? null : [style.outlineStyle,style.outlineWidth];
      })),[null,["solid","2px"]]);
      await page.emulateMedia({forcedColors:"none",reducedMotion:"reduce"});
    }
    await page.locator("#trips").focus();
    await resize(402);
    assert.equal((await read()).active,"back");
    await tap("term");
    await page.locator("#close").focus();
    assert.equal((await read()).active,"close");
    await resize(820);
    assert.equal((await read()).active,"term");
    await page.keyboard.press("Tab");
    const departed=await read();
    assert.equal(departed.active,"after");
    assert.equal(departed.state,"selected");
    assert.equal(departed.inert[0],false);
    assert.equal(await input.inputValue(),"Harbor");
    await page.locator("#back").focus();
    await page.keyboard.press("Escape");
    verify(await read(),"tabs",820,true);

    // A tap elsewhere on the tablet restores the centered row. The next
    // tab tap must change destination once without opening the keyboard.
    await tap("find");
    await tap("term");
    await tap("outside");
    const dismissed=await read();
    assert.equal(dismissed.state,"selected");
    assert.equal(dismissed.active,"outside");
    assert.equal(dismissed.inert[0],false);
    await tap("map");
    const switched=await read();
    assert.equal(switched.state,"tabs");
    assert.equal(switched.selected,"map");
    assert.deepEqual(switched.destinations,["map"]);
    assert.deepEqual(switched.changes.slice(-4),["selected","editing","selected","tabs"]);

    // Observe focus before the browser's default tap action. Relying on
    // that action alone can leave the keyboard open in iPad WebKit.
    await tap("find");
    await tap("term");
    assert.equal((await read()).active,"term");
    await page.locator("#art").evaluate(el=>el.addEventListener("pointerdown",()=>{
      window.test.focusOnArtTap=document.activeElement.id;
    },{once:true}));
    await tap("art");
    const artwork=await read();
    assert.equal(artwork.state,"selected");
    const focusOnArtTap=await page.evaluate(()=>window.test.focusOnArtTap);
    assert.equal(await input.inputValue(),"Harbor");

    // The mirrored tab row handles ArrowLeft as next. Focusing a tab
    // alone should not leave Search until an actual selection.
    await page.locator("#map").focus();
    assert.equal((await read()).state,"selected");
    await page.keyboard.press("ArrowLeft");
    const arrow=await read();
    assert.deepEqual({focusOnArtTap,stillEditing:artwork.active==="term",afterArrow:arrow.state},
      {focusOnArtTap:"",stillEditing:false,afterArrow:"tabs"});
    assert.equal(arrow.selected,"trips");
    assert.equal(arrow.active,"trips");
    assert.deepEqual(arrow.destinations,["map","trips"]);
    assert.deepEqual(arrow.changes.slice(-4),["selected","editing","selected","tabs"]);
  }

  await page.evaluate(trace,{interrupt:"instant",sequence});
  await motion(false);
  const mirrored=await page.evaluate(trace,{interrupt:"sparse",sequence});
  await page.evaluate(()=>document.documentElement.dir="ltr");
  const dense=await page.evaluate(trace,{interrupt:"dense",sequence});
  const sparse=await page.evaluate(trace,{interrupt:"sparse",sequence});
  assert.equal(dense.length,sequence.length);
  for (const [i,row] of dense.entries()) for (const [j,value] of row.entries()) {
    const step=sequence[i], expected=[step.fold,step.editing,...(width===402 ? step.phone : step.pad)];
    assert(Math.abs(expected[j]-value)<(j<2 ? .00001 : .05),"Shared Rust/Web trace diverged at "+step.ms+" ms");
    assert(Math.abs(sparse[i][j]-value)<.001,"A skipped frame changed the interruption at sample "+i);
    assert(Math.abs(mirrored[i][j]-value)<(j<2 ? .001 : .05),"Mirrored interruption diverged at sample "+i);
  }
  assert.equal(await input.inputValue(),"Harbor");
  const expansion=width===402 ? await page.evaluate(trace,{timestamps}) : null;
  const at60=await page.evaluate(trace,{hz:60});
  const at120=await page.evaluate(trace,{hz:120});
  assert(at60.every((row,i)=>row.every((v,col)=>Math.abs(v-at120[i][col])<.001)),
    "Different search motion at common 60 and 120 Hz timestamps");

  await earlyReversals(page,width);
  if (width===402) {
    await resize(699);
    await earlyReversals(page,699);
    await resize(width);
  }

  if (width===820) {
    // The same spring can put the field outside a desktop window
    // because it covers a longer distance than on the tablet.
    await page.setViewportSize({width:2560,height:900});
    for (const dir of ["ltr","rtl"]) {
      await page.evaluate(dir=>document.documentElement.dir=dir,dir);
      const [[,,left,right]]=await page.evaluate(trace,{timestamps:[220]});
      const gap=dir==="rtl" ? left : 2560-right;
      assert(Math.abs(gap-4)<.05,"Toolbar overshoot in "+dir+" leaves "+gap+" px");
    }
    await page.evaluate(()=>document.documentElement.dir="ltr");
    await resize(820);
  }

  // aria-disabled does not suppress native keyboard activation. Also
  // cover inherited fieldset disabling and programmatic entry points.
  const trigger=page.locator("#find");
  await trigger.evaluate(el=>el.setAttribute("aria-disabled","true"));
  await trigger.press("Enter");
  assert.equal((await read()).state,"tabs","Disabled Search accepted Enter");
  await trigger.evaluate(el=>el.removeAttribute("aria-disabled"));
  await page.evaluate(()=>{
    const {view,changes}=window.test;
    for (const [selector,attribute] of [["#host","disabled"],["[data-gl-search-field]","aria-disabled"],
      ["#term","aria-disabled"]]) {
      const target=document.querySelector(selector), count=changes.length;
      target.setAttribute(attribute,"true");
      view.select();
      view.focus();
      if (view.stage!=="tabs" || changes.length!==count) throw Error("Disabled entry via "+selector);
      target.removeAttribute(attribute);
    }
  });

  await motion(true);
  await trigger.press("Enter");
  await page.locator("#back").evaluate(el=>{
    el.setAttribute("aria-disabled","true");
    el.click();
    el.removeAttribute("aria-disabled");
  });
  assert.equal((await read()).state,"selected","Disabled Back activated");
  await input.evaluate(el=>el.setAttribute("aria-disabled","true"));
  await input.focus();
  assert.notEqual((await read()).active,"term");
  assert.equal((await read()).state,"selected");
  await input.evaluate(el=>el.removeAttribute("aria-disabled"));
  await input.focus();
  assert.equal((await read()).state,"editing");
  await input.evaluate(el=>el.parentNode.setAttribute("aria-disabled","true"));
  await page.keyboard.type("X");
  assert.equal(await input.inputValue(),"Harbor","Disabled field accepted typing");
  await input.evaluate(el=>el.parentNode.removeAttribute("aria-disabled"));
  await page.locator("#close").evaluate(el=>{
    el.setAttribute("aria-disabled","true");
    el.click();
    el.removeAttribute("aria-disabled");
  });
  assert.equal((await read()).state,"editing","Disabled Close activated");
  await page.keyboard.press("Escape");
  assert.equal((await read()).state,"tabs");
  await motion(false);

  const restored=await page.evaluate(async()=>{
    const {view,root,dock,changes,remount}=window.test;
    view.focus();
    view.destroy();
    view.destroy();
    if (root.clientWidth===820 && window.test.bar.dataset.glSpace!=="short")
      throw Error("Search retained the dock layout after detaching");
    const before=changes.length;
    root.querySelector("#find").click();
    view.select();
    await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
    const saved=window.snapshot();
    const result={
      inert:saved.inert,expanded:saved.expanded,changes:changes.length-before,
      buttonStyles:root.querySelectorAll(".gl-button, [data-gl-search-covered]").length,
      remaining:root.getAttributeNames().filter(a=>a.startsWith("data-gl-")),
      shift:[root.style.getPropertyValue("--gl-search-shift"),root.style.getPropertyPriority("--gl-search-shift")],
      active:view.layers.filter(layer=>layer.enabled()).length,
    };
    const next=remount(root,dock,{activation:"focus",wideClose:true,spring:{duration:0}});
    root.querySelector("#find").click();
    result.direct=[next.stage,next.progress,next.editing,document.activeElement.id];
    const close=root.querySelector("#close");
    if (close.inert || getComputedStyle(close).visibility==="hidden") throw Error("Missing opt-in Close");
    if (root.hasAttribute("data-gl-search-wide")) {
      // Inspect the hit area halfway through a direct launch. The
      // optional Close must follow the field even before it settles.
      root.style.setProperty("--gl-search-fold",".5");
      root.style.setProperty("--gl-search-edit",".5");
      const bounds=close.getBoundingClientRect();
      const gap=root.querySelector("[data-gl-search-field]").getBoundingClientRect().left
        -(bounds.left+bounds.width/2+close.offsetWidth/2);
      if (Math.abs(gap-8)>.05) throw Error("Opt-in Close gap "+gap);
    }
    close.click();
    if (next.stage!=="tabs") throw Error("Opt-in Close did not restore the tabs");
    next.destroy();
    dock.destroy();
    return result;
  });
  assert.deepEqual(restored,{inert:[false,true,false,true,true],expanded:null,changes:0,buttonStyles:0,
    remaining:[],shift:["0px","important"],active:0,direct:["editing",1,1,"term"]});
  return expansion;
}

// Exercise the distributable example too, including focus moving back
// to Search while the Enter key that submitted the query is still down.
async function coastline(page,dir) {
  await page.addInitScript(disableGlassAPIs);
  await page.emulateMedia({reducedMotion:"reduce"});
  await page.route("http://coast.test/**",route=>{
    const file=new URL(route.request().url()).pathname;
    return route.fulfill({path:join(dir,"..",file)});
  });
  await page.goto("http://coast.test/explore.html");
  const tap=(role,name)=>page.getByRole(role,{name,exact:true}).tap();
  const input=page.locator("#coast-query");
  const returned=async title=>{
    assert.equal(await page.locator(".bar").getAttribute("data-gl-tab-search"),"tabs");
    assert.equal(await page.locator("#route").getAttribute("aria-selected"),"true");
    assert.equal(await page.locator("h1").innerText(),title);
    assert.equal(await page.locator(".results").isVisible(),false);
  };
  await tap("tab","Route");
  await tap("button","Places");
  await tap("menuitem","Sunset Bay");
  await returned("Sunset Bay");
  await tap("button","Search");
  await input.tap();
  await input.fill("77");
  await input.press("Enter");
  assert.equal(await page.locator(".results").innerText(),"No places found");
  await input.fill("lake");
  await tap("button","Lake Cove");
  await returned("Lake Cove");
  await tap("button","Search");
  assert.equal(await input.inputValue(),"lake");
  await input.tap();
  await input.fill("blue");
  await input.press("Enter");
  await returned("Blue Point");
}

// A wide toolbar displays Search in the last slot without changing the
// host's selected tab. Contact must leave that slot, even for a reselect.
async function accessoryGrip(page) {
  await page.emulateMedia({reducedMotion:"no-preference"});
  for (const dir of ["ltr","rtl"]) {
    await page.goto("http://localhost/");
    await page.evaluate(mount);
    await page.evaluate(dir=>{document.documentElement.dir=dir;},dir);
    await page.locator("#find").tap();
    await settle(page,"selected");
    for (const [id,end] of [["trips","pointercancel"],["map","pointercancel"],["trips","pointerup"]]) {
      const result=await page.evaluate(({id,end})=>{
        const {bar,dock,view,root}=window.test;
        const marker=dock.indicator, target=document.getElementById(id);
        const contact=type=>{
          const r=target.getBoundingClientRect();
          target.dispatchEvent(new PointerEvent(type,{pointerType:"touch",pointerId:72,isPrimary:true,
            bubbles:true,cancelable:true,button:0,buttons:+(type==="pointerdown"),
            clientX:r.left+r.width/2,clientY:r.top+r.height/2}));
        };
        const before=document.querySelector("#back").getBoundingClientRect();
        const read=node=>node.getBoundingClientRect().left;
        contact("pointerdown");
        const animation=marker.getAnimations()[0];
        if (!animation) throw Error("No selection glide from Search on "+id+" "+bar.outerHTML.slice(0,370));
        animation.pause();
        animation.currentTime=0;
        const origin=read(marker);
        animation.currentTime=45;
        const middle=read(marker), visible=+getComputedStyle(marker).opacity;
        const left=read(target), during=view.stage;
        contact(end);
        const resumed=marker.getAnimations()[0];
        if (resumed===animation) animation.play();
        return {origin,expected:before.left,middle,left,visible,during,
          detached:view.progress,travel:root.hasAttribute("data-gl-search-travel")};
      },{id,end});
      const {origin,expected,middle,left,visible,during}=result;
      assert(Math.abs(origin-expected)<.15 && visible===1,dir+" hidden or misplaced origin "+JSON.stringify(result));
      assert((middle-origin)*(middle-left)<0,"missing travel "+JSON.stringify(result));
      assert.equal(during,"selected");
      assert.equal(result.detached,end==="pointerup" ? 0 : 1,"Detached Search cap moved after "+end);
      assert.equal(result.travel,end!=="pointerup");
      await page.waitForFunction(()=>!window.test.bar.hasAttribute("data-gl-accessory-grip"));
      const state=await settle(page,end==="pointerup"?"tabs":"selected");
      assert.equal(state.selected,"trips");
      assert.deepEqual(state.destinations,[]);
    }
    await page.locator("#find").tap();
    await settle(page,"selected");
    await page.locator("#map").tap();
    const committed=await settle(page,"tabs");
    assert.equal(committed.selected,"map");
    assert.deepEqual(committed.destinations,["map"]);
  }
}

// A second press can arrive before the first callback. Exercise the
// browser's hit stack and its own trusted dispatch at the same geometry.
async function routeDuringMotion(page,width,dir) {
  await page.goto("http://localhost/");
  await page.evaluate(mount);
  await page.evaluate(dir=>{
    document.documentElement.dir=dir;
    const {view,root}=window.test;
    const scheduled=new Map();
    let id=0,time=performance.now()+10000;
    Object.defineProperty(performance,"now",{configurable:true,value:()=>time});
    window.requestAnimationFrame=callback=>{scheduled.set(++id,callback);return id;};
    window.cancelAnimationFrame=key=>scheduled.delete(key);
    const frame=ms=>{
      time+=ms;
      for (const [key,callback] of [...scheduled]) if (scheduled.delete(key)) callback(time);
    };
    const point=id=>{
      const {x,y,width,height}=document.getElementById(id).getBoundingClientRect();
      return [x+width/2,y+height/2];
    };
    const at=([x,y])=>document.elementFromPoint(x,y)?.closest("input,button")?.id;
    window.probe=(kind,offset)=>{
      view.close();
      frame(1200);
      if (window.test.dock.value!=="trips") window.test.dock.update({selection:"trips"});
      view.select();
      if (kind==="close") {
        frame(1200);
        view.focus();
      }
      if (kind==="restore" || kind==="rail" || kind==="regrip") {
        frame(1200);
        view.focus();
        frame(1200);
        document.getElementById("outside").focus();
        if (view.stage!=="selected") throw Error("Outside focus did not dismiss the tablet editor");
      }
      frame(offset);
      const back=point("back"), field=point("term");
      const target=kind==="rail"?"map":kind==="overlap" || kind==="regrip"?"term":kind==="close"?"close":"back";
      const coords=point(target);
      const visible=+(kind==="rail" ? getComputedStyle(root.querySelector("[data-gl-tab-rail]")).opacity :
        getComputedStyle(document.getElementById(kind==="close"?"close":"back")).opacity);
      const hit=at(coords);
      return {coords,hit,visible,overlaps:Math.abs(field[0]-back[0])<24.5};
    };
  },dir);
  const report={};
  const wide=width===820;
  const checks=wide ? {overlap:[0,8,16,18],rail:[0,8,16,24,32,40],restore:[0,8,16,24,32,40]} :
    {opening:[0,8,16,24,32,40],close:[0]};
  for (const [kind,times] of Object.entries(checks)) {
    const results=report[kind]={};
    for (const ms of times) {
      const {hit,visible,overlaps}=await page.evaluate(([kind,ms])=>window.probe(kind,ms),[kind,ms]);
      if (kind==="overlap") assert(overlaps);
      else assert.equal(visible,0);
      results[ms]=hit??null;
      if (routingOnly) continue;
      // The edge of the retreating tablet editor crosses the original
      // slot around 8 ms. It can still receive this press, never Back.
      if (kind==="restore" && ms===8) assert(hit==null || hit==="term");
      else assert.equal(hit,kind==="overlap" || kind==="close" || kind==="restore" && ms===0 ?
        "term":undefined,kind+" "+dir+" "+ms+" ms");
    }
  }
  // The trailing pull is not drawn while wide, but a split window
  // can expose it again without a new sample from the spring.
  if (!routingOnly && wide) {
    const pull=await page.evaluate(()=>{
      window.probe("opening",80);
      const {root}=window.test;
      const resize=width=>{
        root.style.width=width+"px";
        window.dispatchEvent(new Event("resize"));
        return +root.style.getPropertyValue("--gl-search-pull");
      };
      const values=[402,820,402].map(resize);
      root.style.removeProperty("width");
      window.dispatchEvent(new Event("resize"));
      return values;
    });
    assert(pull[0]>0 && pull[0]===pull[2] && !pull[1],"Search pull did not follow a split resize");
  }
  report.actions={};
  for (const method of ["mouse","touchscreen"]) {
    const actions=report.actions[method]={};
    const cases=wide ?
      [["overlap",16,"editing"],["rail",16,"selected"],["restore",16,"selected"],["regrip",16,"editing"],["restore",40,"selected"],["restore",130,method==="mouse"?"tabs":"selected"],
       ["restore",290,method==="mouse"?"tabs":"selected"],["regrip",290,method==="mouse"?"editing":"selected"],
       ["regrip",355,method==="mouse"?"editing":"selected"],["regrip",600,"editing"],["restore",600,"tabs"]] :
      [["opening",16,"selected"],["opening",120,"tabs"],["close",0,"editing"],["close",120,"tabs"]];
    for (const [kind,ms,expected] of cases) {
      const {coords,visible}=await page.evaluate(([kind,ms])=>window.probe(kind,ms),[kind,ms]);
      if (expected==="tabs") assert(visible>0);
      if (method==="mouse") await page.mouse.click(...coords);
      else await page.touchscreen.tap(...coords);
      const {state,selected}=await page.evaluate(()=>window.snapshot());
      const key=kind+ms;
      actions[key]=[state,selected];
      if (!routingOnly) {
        assert.equal(selected,"trips");
        assert.equal(state,expected,key+" "+dir+" "+method);
      }
    }
  }
  // A plain Escape revokes the original hold and dismisses exactly
  // once. It must not escape into a separate editor outside the dock.
  report.escape={};
  for (const mode of ["mouse","space","outside"]) {
    for (const button of wide || mode==="outside" ? ["back"] : ["back","close"]) {
      const {coords}=await page.evaluate(button=>{
        const trial=window.probe(button==="back"?"opening":"close",900);
        document.getElementById(button).focus();
        window.test.changes.length=0;
        return trial;
      },button);
      if (mode==="space") await page.keyboard.down("Space");
      else {
        await page.mouse.move(...coords);
        await page.mouse.down();
      }
      // WebKit may not focus a mouse-pressed button on macOS.
      await page.evaluate(id=>document.getElementById(id).focus(),mode==="outside"?"outside":button);
      await page.keyboard.press("Escape");
      const before=await page.evaluate(()=>window.snapshot().state);
      if (mode==="space") await page.keyboard.up("Space");
      else await page.mouse.up();
      const {state,active,changes}=await page.evaluate(()=>window.snapshot());
      const result=report.escape[button+"-"+mode]={before,state,active,changes};
      if (!routingOnly) assert.deepEqual(result,mode==="outside" ?
        {before:"selected",state:"selected",active:"outside",changes:[]} :
        {before:"tabs",state:"tabs",active:"find",changes:["tabs"]});
    }
  }
  // Keyboard activation follows logical focus, independently of the
  // opacity gate used for the new pointer press.
  await page.evaluate(()=>window.probe("opening",0));
  await page.keyboard.press("Enter");
  assert.equal((await page.evaluate(()=>window.snapshot())).state,"tabs");
  return report;
}

// Count calls at the CSSOM boundary. Browsers may coalesce unchanged
// assignments. These are not counts of paints, GPU submissions or frames.
async function measureUpdates(page,width) {
  await page.goto("http://localhost/");
  await page.evaluate(mount);
  const result={};
  for (const hz of [60,120]) {
    await page.evaluate(()=>{
      const {root}=window.test;
      const write=CSSStyleDeclaration.prototype.setProperty;
      const toggle=Element.prototype.toggleAttribute;
      const counts={styles:0,sameStyle:0,targets:0,sameTarget:0};
      CSSStyleDeclaration.prototype.setProperty=function(name,value,...rest) {
        if (this===root.style && name.startsWith("--gl-search-")) {
          counts.styles++;
          if (this.getPropertyValue(name)===String(value)) counts.sameStyle++;
        }
        return write.call(this,name,value,...rest);
      };
      Element.prototype.toggleAttribute=function(name,force) {
        if (name==="data-gl-search-travel" || name==="data-gl-search-covered") {
          counts.targets++;
          if (this.hasAttribute(name)===force) counts.sameTarget++;
        }
        return toggle.apply(this,arguments);
      };
      window.finishUpdates=()=>{
        CSSStyleDeclaration.prototype.setProperty=write;
        Element.prototype.toggleAttribute=toggle;
        return counts;
      };
    });
    const samples=await page.evaluate(trace,{hz,measure:true});
    const counts=await page.evaluate(()=>window.finishUpdates());
    assert.equal(samples.length,120);
    if (!updatesOnly) {
      assert.equal(counts.sameStyle,0,width+" px "+hz+" Hz repeated style");
      assert.equal(counts.sameTarget,0,width+" px "+hz+" Hz repeated target");
      assert(counts.targets>0 && counts.styles>0);
    }
    result[hz]={...counts,geometry:createHash("sha256").update(JSON.stringify(samples)).digest("hex")};
  }
  return result;
}

async function run(engine,dir) {
  const browser=await engine.launch();
  const failures=[];
  const report={engine:engine.name(),version:browser.version()};
  try {
    const sizes=[[402,874,3],[820,1180,2]];
    if (reversalsOnly) sizes.push([699,1180,3]);
    for (const [width,height,scale] of sizes) {
      if (measureOnly && width!==402) continue;
      const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:scale,
        hasTouch:true,isMobile:engine!==firefox});
      page.setDefaultTimeout(4500);
      await page.route("http://localhost/**",route=>{
        const file=new URL(route.request().url()).pathname;
        if (file==="/") return route.fulfill({contentType:"text/html",body:html});
        return route.fulfill({path:join(dir,file)});
      });
      try {
        if (reversalsOnly) {
          await page.goto("http://localhost/");
          await page.evaluate(mount);
          await earlyReversals(page,width);
          assert.deepEqual(await page.pageErrors(),[]);
          console.log(engine.name(),browser.version(),width,"early reversals passed");
          continue;
        }
        if (!measureOnly && !routingOnly) {
          report.updates??={};
          report.updates[width]=await measureUpdates(page,width);
          if (updatesOnly) continue;
        }
        if (!measureOnly) {
          const routing=report[width]={};
          for (const dir of ["ltr","rtl"]) routing[dir]=await routeDuringMotion(page,width,dir);
          if (routingOnly) continue;
        }
        const expansion=await exercise(page,width);
        if (expansion) {
          report.gaps=captures.map(data=>compareGap(expansion,data));
          report.edges=compare(expansion,native);
          report.repeats=captures.slice(1).map(data=>compare(expansion,data));
          console.log(engine.name(),JSON.stringify(report.edges));
          if (measureOnly) continue;
          // Each capture includes its own presentation timestamps. Keep
          // separate limits so a slower repeat cannot mask a regression.
          const limits=[
            {max:[1,15,18,8],mae:[.5,2.42,2.5,2]},
            {max:[1,31.9,28,10],mae:[.5,4.48,4.3,2.2]},
            {max:[1,15,18,8],mae:[.5,2.16,2.8,1.6]},
          ];
          for (const [trial,result] of [report.edges,...report.repeats].entries()) {
            const gap=report.gaps[trial];
            assert.equal(gap.count,captures[trial].length);
            assert(gap.max<7 && gap.mae<[1.23,1.50,1.00][trial],
              `Search rim gap drift in take ${trial+1} (max ${gap.max}, mean ${gap.mae})`);
            for (const [i,name] of edges.entries()) {
              const {count,max,mae}=result[name];
              assert.equal(count,captures[trial].length);
              assert(max<limits[trial].max[i] && mae<limits[trial].mae[i],
                `Expansion drift on ${name} in take ${trial+1} (max ${max}, mean ${mae})`);
            }
          }
          // The inward pull and the subsequent leading-edge overshoot.
          for (const ms of [101.7,196.7]) {
            const index=timestamps.indexOf(ms);
            for (const edge of [2,3])
              assert(Math.abs(expansion[index][edge]-native.find(row=>row[0]===ms)[edge+1])<2,"Unexpected field edge at "+ms+"ms");
          }
        }
        if (width===820) await accessoryGrip(page);
        await coastline(page,dir);
        assert.deepEqual(await page.pageErrors(),[]);
        console.log(engine.name(),browser.version(),width,"passed");
      } catch (error) {
        console.error(engine.name(),width,await page.evaluate(()=>window.snapshot?.()));
        failures.push(error);
      } finally { await page.close(); }
    }
    if (failures.length) throw new AggregateError(failures,engine.name());
    return report;
  } finally { await browser.close(); }
}

const [, ,option,output]=process.argv;
const supplied=process.env.GLASSLOOM_WEB_PACKAGE;
const updatesOnly=option==="--measure-updates";
const routingOnly=option==="--measure-routing";
const measureOnly=option==="--measure-opening";
const baseline=measureOnly || routingOnly || updatesOnly;
if (reversalsOnly ? output : option && ((!baseline && option!=="--trajectory") || !output || (baseline && !supplied)))
  throw new Error("Usage: node site/scripts/test-tab-search.mjs [--reversals | --trajectory report.json] or set GLASSLOOM_WEB_PACKAGE and use --measure-opening, --measure-routing or --measure-updates baseline.json");
if (baseline) console.log("Recording a package comparison without enforcing the current limits.");
const scratch=supplied ? null : await mkdtemp(join(tmpdir(),"glassloom-tab-search-"));
try {
  const folder=supplied ? resolve(supplied) : join(scratch,"web");
  if (!supplied) execFileSync(process.execPath,[fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url)),folder]);
  const versions=(await readdir(folder)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
  assert.equal(versions.length,1);
  console.log(versions[0]);
  const runs=await Promise.allSettled([chromium,firefox,webkit].map(engine=>run(engine,join(folder,versions[0]))));
  const failures=runs.filter(result=>result.status==="rejected").map(result=>result.reason);
  if (failures.length) throw new AggregateError(failures,"Tab search checks failed");
  if (output) {
    const timing=routingOnly || updatesOnly ? {} : {samples:captures.map(data=>data.length),fromMs:timestamps[0],toMs:timestamps.at(-1)};
    await writeFile(output,JSON.stringify({package:versions[0],...timing,browsers:runs.map(result=>result.value)},null,2)+"\n");
  }
} finally {
  if (scratch) await rm(scratch,{recursive:true,force:true});
}

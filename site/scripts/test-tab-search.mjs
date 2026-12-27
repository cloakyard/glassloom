// Exercise only the public Web package. Playwright supplies browser touch
// routing. The reversal probe controls the frame clock separately.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readdir,readFile,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const reference=new URL("../../evidence/interaction/convergence/search-apple/expansion.csv",import.meta.url);
const [header,...rows]=(await readFile(reference,"utf8")).trim().split(/\r?\n/);
assert.equal(header,"ms,leadingLeft,leadingRight,searchLeft,searchRight");
const edges=header.split(",").slice(1);
const native=rows.map(row=>row.split(",").map(v=>v===""?null:Number(v))).filter(([ms])=>ms>=0);
const timestamps=native.map(row=>row[0]);
assert.equal(timestamps[0],0);
assert(timestamps.every((ms,i)=>!i || ms>timestamps[i-1]));

function compare(samples) {
  assert.equal(samples.length,native.length);
  const round=n=>Number(n.toFixed(4));
  return Object.fromEntries(edges.map((name,index)=>{
    const errors=[];
    for (const [i,[ms,...expected]] of native.entries()) {
      if (expected[index]===null) continue; // A merged silhouette has no measurable inner edge.
      const delta=samples[i][index]-expected[index];
      assert(Number.isFinite(delta));
      errors.push({ms,delta});
    }
    const worst=errors.reduce((a,b)=>Math.abs(a.delta)>=Math.abs(b.delta)?a:b);
    const mae=errors.reduce((sum,item)=>sum+Math.abs(item.delta),0)/errors.length;
    return [name,{count:errors.length,mae:round(mae),max:round(Math.abs(worst.delta)),
      atMs:worst.ms,signedAtMax:round(worst.delta)}];
  }));
}

const html = `<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/layout.css"><link rel="stylesheet" href="/editor.css">
<style>body {margin:0} footer {position:fixed;bottom:12px;left:0;right:0}</style>
<section id="map-pane">Map</section><section id="trips-pane">Trips</section>
<input id="outside" aria-label="Outside search" type="text">
<figure id="art">Coastline</figure>
<footer><main style="--gl-search-shift:0px!important">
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
</main></footer><input id="after" aria-label="After search">`;

async function mount() {
  const {mountTabDock,mountTabSearch} = await import("/index.mjs");
  const root=document.querySelector("main"), bar=document.querySelector("nav");
  const changes=[], destinations=[];
  // This fixture measures the bar itself. Its short height should not
  // trigger the landscape phone layout at tablet widths.
  const dock=mountTabDock(bar,{selection:"trips",adaptive:{container:root,breakpoints:{shortHeight:1}},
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
function trace({hz=0,timestamps}) {
  const {root,view}=window.test;
  const request=window.requestAnimationFrame, cancel=window.cancelAnimationFrame;
  const prior=Object.getOwnPropertyDescriptor(performance,"now");
  const scheduled=new Map(), readings=[];
  // Each trial follows the last on the same monotonic input clock.
  let id=0,time=Math.max(performance.now(),window.test.lastFrame??0);
  const start=time;
  function bounds() {
    const {left,right}=root.querySelector("[data-gl-search-field]").getBoundingClientRect();
    return [view.progress,view.editing,left,right];
  }
  function advance(elapsed) {
    time=start+elapsed;
    const batch=[...scheduled.values()];
    scheduled.clear();
    for (const paint of batch) paint(time);
  }
  try {
    Object.defineProperty(performance,"now",{configurable:true,value:()=>time});
    window.requestAnimationFrame=fn=>{ scheduled.set(++id,fn); return id; };
    window.cancelAnimationFrame=n=>scheduled.delete(n);
    view.select();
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

async function exercise(page,width) {
  await page.goto("http://localhost/");
  await page.evaluate(mount);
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
  verify(tabs,"tabs",width);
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
  assert.deepEqual(closed.changes,["selected","editing","tabs"]);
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
  assert.deepEqual(escaped.changes,["selected","editing","tabs","selected","tabs","selected","editing","tabs"]);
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

  await motion(false);
  await page.evaluate(()=>document.documentElement.dir="ltr");
  const expansion=width===402 ? await page.evaluate(trace,{timestamps}) : null;
  const at60=await page.evaluate(trace,{hz:60});
  const at120=await page.evaluate(trace,{hz:120});
  assert(at60.every((row,i)=>row.every((v,col)=>Math.abs(v-at120[i][col])<.001)),
    "Different search motion at common 60 and 120 Hz timestamps");

  const restored=await page.evaluate(async()=>{
    const {view,root,dock,changes,remount}=window.test;
    view.focus();
    view.destroy();
    view.destroy();
    const before=changes.length;
    root.querySelector("#find").click();
    view.select();
    await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
    const saved=window.snapshot();
    const result={
      inert:saved.inert,expanded:saved.expanded,changes:changes.length-before,
      buttonStyles:root.querySelectorAll(".gl-button").length,
      remaining:root.getAttributeNames().filter(a=>a.startsWith("data-gl-")),
      shift:[root.style.getPropertyValue("--gl-search-shift"),root.style.getPropertyPriority("--gl-search-shift")],
      active:view.layers.filter(layer=>layer.enabled()).length,
    };
    const next=remount(root,dock,{activation:"focus",wideClose:true,spring:{duration:0}});
    root.querySelector("#find").click();
    result.direct=[next.stage,next.progress,next.editing,document.activeElement.id];
    const close=root.querySelector("#close");
    if (close.inert || getComputedStyle(close).visibility==="hidden") throw Error("Missing opt-in Close");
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

async function run(engine,dir) {
  const browser=await engine.launch();
  const failures=[];
  const report={engine:engine.name(),version:browser.version()};
  try {
    for (const [width,height,scale] of [[402,874,3],[820,1180,2]]) {
      const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:scale,
        hasTouch:true,isMobile:engine!==firefox});
      page.setDefaultTimeout(4500);
      await page.route("http://localhost/**",route=>{
        const file=new URL(route.request().url()).pathname;
        if (file==="/") return route.fulfill({contentType:"text/html",body:html});
        return route.fulfill({path:join(dir,file)});
      });
      try {
        const expansion=await exercise(page,width);
        if (expansion) {
          report.edges=compare(expansion);
          console.log(engine.name(),JSON.stringify(report.edges));
          // Guard the whole sweep against regressions, especially the
          // release of the pressed button before the first overshoot.
          // These margins bound this fixture, not a visual parity claim.
          for (const [i,name] of edges.entries()) {
            const {max,mae}=report.edges[name];
            assert(max<[1,31,23,8][i] && mae<[.5,3.5,3.2,2.25][i],"Expansion drift on "+name);
          }
          // The inward pull and the subsequent leading-edge overshoot.
          for (const ms of [101.7,196.7]) {
            const index=timestamps.indexOf(ms);
            for (const edge of [2,3])
              assert(Math.abs(expansion[index][edge]-native[index][edge+1])<2,"Unexpected field edge at "+ms+"ms");
          }
        }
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
if (option && (option!=="--trajectory" || !output))
  throw new Error("Usage: node site/scripts/test-tab-search.mjs [--trajectory report.json]");
const supplied=process.env.GLASSLOOM_WEB_PACKAGE;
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
  if (output) await writeFile(output,JSON.stringify({package:versions[0],samples:timestamps.length,
    fromMs:timestamps[0],toMs:timestamps.at(-1),browsers:runs.map(result=>result.value)},null,2)+"\n");
} finally {
  if (scratch) await rm(scratch,{recursive:true,force:true});
}

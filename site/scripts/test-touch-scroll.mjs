// Run with node site/scripts/test-touch-scroll.mjs [--origins|--distance] [--load] [unpacked glassloom-web directory].
// Trace the SwiftUI scrolling fixtures in CatalogTests with Chromium's own
// scroll arbitration. Synthetic PointerEvents cannot start a native pan.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readdir,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium} from "playwright";

const root = fileURLToPath(new URL("../../",import.meta.url));
const controls = [
  ["Toggle",.25,.75,[1,1,50]],
  ["Picker",.5,5/6,[0,2,50]],
  ["Slider",.5,.93,[0,1,100]],
];
const original = [0,1,50];
const needsReset = values => values.some((value,i)=>value!==original[i]);
const movesUp = phase => phase==="up" || phase.startsWith("diagonal") || phase==="rail" || phase==="media-rail";

async function fixture({origins,load}) {
  const {mountSwitch,mountPicker,mountMediaSlider,mountTouchSlider} = await import("/index.mjs");
  const host = document.body.appendChild(document.createElement("main"));
  host.style.cssText = "width:390px;height:610px;overflow:auto";
  const content = host.appendChild(document.createElement("section"));
  content.style.cssText = "display:flex;flex-direction:column;gap:40px;width:288px;margin:auto;padding:184px 0 750px";
  content.innerHTML = '<strong>Route controls</strong><span style="align-self:center"><input type="checkbox" role="switch" aria-label="Depth alerts"></span>'+
    '<div class="gl-segmented" role="radiogroup" aria-label="Range">'+
    ["Near","Mid","Far"].map(s=>'<button type="button" role="radio">'+s+'</button>').join("")+
    '</div><div><input type="range" min="0" max="100" value="50" step="25" aria-label="Level"></div>'+
    '<input type="range" min="0" max="100" value="50" step="25" aria-label="Plain level" style="margin:0;height:44px">';
  const [,wrap,group,rail,plain] = content.children;
  const fields = {Toggle:wrap.firstChild,Picker:group,Slider:rail.firstChild};
  const {Toggle,Slider} = fields;
  let selection = 1, trace, start, x, y;
  mountSwitch(Toggle);
  const picker = mountPicker(group,i=>{
    trace.changes.push(["Picker",i]);
    selection = i;
    picker.update(i);
  });
  picker.update(selection);
  const grip = {onBegin:()=>trace.edits.push("begin"),onEnd:()=>trace.edits.push("end")};
  mountMediaSlider(Slider,grip);
  mountTouchSlider(plain,grip);
  const values = ()=>[Number(Toggle.checked),selection,fields.Slider.valueAsNumber];
  Toggle.onchange = ()=>trace.changes.push(["Toggle",Number(Toggle.checked)]);
  for (const field of [Slider,plain]) {
    field.onchange = ()=>trace.changes.push(["Slider",field.valueAsNumber]);
    field.oninput = ()=>trace.inputs.push(field.valueAsNumber);
  }
  // Count clicks visible to the application after compatibility suppression.
  host.addEventListener("click",e=>trace.clicks.push([e.target.tagName,e.detail,e.isTrusted]));
  host.addEventListener("scroll",()=>{ trace.peak = Math.max(trace.peak,host.scrollTop); });
  host.addEventListener("touchmove",e=>{
    trace.prevented ||= e.defaultPrevented;
    trace.multi ||= e.touches.length>1;
  },{passive:true});
  // Observe before the controls' document capture listeners.
  for (const type of ["pointerdown","pointermove","pointercancel","pointerup"]) window.addEventListener(type,e=>{
    if (!e.isPrimary) return;
    trace.trusted &&= e.isTrusted && e.pointerType==="touch";
    if (type==="pointerdown") {
      start = e.timeStamp;
      x = e.clientX;
      y = e.clientY;
      trace.hit = fields[trace.name].contains(e.target);
      trace.action = getComputedStyle(fields[trace.name]).touchAction;
      if (origins) {
        if (trace.name==="Toggle") {
          const thumb = wrap.querySelector(".gl-switch-thumb").getBoundingClientRect();
          trace.hitZone = (Toggle.checked ? "On" : "Off")+(x>=thumb.left && x<=thumb.right ? "Thumb" : "Rail");
        } else trace.hitZone = e.target.textContent;
      }
    } else if (type==="pointermove") {
      // A long task in the capture phase delays the handler past the hold
      // threshold. The finger can still cross 10 px in the short window.
      if (load && trace.moveMs==null) {
        const deadline = performance.now()+load.stallMs;
        while (performance.now()<deadline) {}
      }
      trace.moveMs ??= Math.round(e.timeStamp-start);
      // The first 8 px sample locks an axis. The 10 px pan decision
      // can occur in a later packet, including a coalesced sample.
      if (trace.panMs==null) {
        for (const point of [...e.getCoalescedEvents(),e]) {
          if (Math.max(Math.abs(point.clientX-x),Math.abs(point.clientY-y))<10) continue;
          trace.handledMs = Math.round(performance.now()-start);
          trace.panMs = Math.round(1000*(point.timeStamp-start))/1000;
          break;
        }
      }
    } else {
      trace.ended = type;
      trace.endMs = Math.round(e.timeStamp-start);
    }
  },true);
  // A browser pan cancels the pointer stream before reaching the end.
  // The final touch still gives us the path delivered by Chromium.
  if (origins) host.addEventListener("touchend",e=>{
    const point = e.changedTouches[0];
    trace.dx = point.clientX-x;
    trace.dy = point.clientY-y;
  },{capture:true,passive:true});
  return {
    reset() { host.scrollTop = 0; },
    point(name,fraction,plainRail) {
      fields.Slider = plainRail ? plain : Slider;
      trace = {name,before:values(),changes:[],clicks:[],inputs:[],edits:[],peak:0,trusted:true,prevented:false,multi:false};
      const b = fields[name].getBoundingClientRect();
      return {x:b.left+b.width*fraction,y:b.top+b.height/2,width:b.width};
    },
    read:()=>({...trace,after:values(),scroll:host.scrollTop,scale:visualViewport.scale}),
  };
}

function verifyTracking(row) {
  const {name,phase,holdMs} = row;
  const changed = controls.find(([key])=>key===name)[3];
  const returning = phase==="reset" || phase==="left";
  const forward = phase==="right" || (name==="Toggle" && phase==="up" && holdMs===720);
  verify(row,returning ? changed : original,forward ? changed : original);
}

function verifyOrigin(row) {
  const {zone,phase,holdMs,setup,reset} = row;
  const on = zone.startsWith("On");
  const checked = [1,1,50], before = on ? checked : original;
  const pan = phase==="up" && holdMs===80;
  // A held switch still toggles after crossing its thumb. A picker drag
  // can land on either neighbour even on the steep diagonal from Mid.
  let after = before;
  if (row.name==="Toggle" && !pan) after = on ? original : checked;
  if (row.name==="Picker") {
    if (phase==="tap" || phase==="within") after = [0,zone==="Near" ? 0 : 2,50];
    if (phase==="right" || phase==="diagonalRight") after = [0,2,50];
    if (phase==="left" || phase==="diagonalLeft") after = [0,0,50];
  }
  assert.equal(row.hitZone,zone,"Wrong starting zone");
  assert.equal(!!setup,on,zone+" setup tap");
  if (setup) verify(setup,original,before);
  verify(row,before,after);
  assert.equal(!!reset,needsReset(after),zone+" reset tap");
  if (reset) verify(reset,after,original);
}

function verify(row,before,expected) {
  const {name,phase,holdMs,moveMs,ended,prevented,scroll,peak,scale} = row;
  const index = controls.findIndex(([key])=>key===name);
  const pinch = phase==="pinch", media = phase==="media-rail", rail = media || phase==="rail";
  const pan = holdMs===80 && (rail || (phase==="up" && name!=="Slider"));
  const commit = before[index]!==expected[index];
  const label = [row.zone ?? name,phase,holdMs].join(" ");
  assert(row.trusted && row.hit,label+" missed the intended control");
  assert.deepEqual(row.before,before,label);
  assert.equal(row.earlyActions,0,label+" activated before lift");
  assert.deepEqual(row.after,expected,label);
  assert.deepEqual(row.changes,commit ? [[name,expected[index]]] : [],label);
  assert.deepEqual(row.clicks,commit && name==="Toggle" ? [["INPUT",0,false]] : [],label);
  // The media thumb can lift on contact without publishing a value.
  // The plain rail stays put. The media rail opts into an immediate
  // preview, which must roll back even when the browser never takes over.
  const scrub = name==="Slider" && (phase==="right" || phase==="left");
  assert.deepEqual(row.inputs,scrub ? [75,expected[index]] : media ? [75,50] : [],label);
  if (rail) {
    const preview = media ? 75 : 50;
    // A browser pan cancels before lift. A retained media grip restores
    // the starting value at lift, verified above in the final binding.
    assert.deepEqual(row.levels,{down:preview,held:preview,beforeLift:pan ? 50 : preview},label);
  }
  if (name!=="Slider") assert.deepEqual(row.edits,[],label);
  else if (scrub || row.edits.length) assert.deepEqual(row.edits,["begin","end"],label);
  assert.equal(row.multi,pinch,label);
  if (phase!=="reset" && phase!=="tap") {
    assert(moveMs>=holdMs-2,label+" missing or premature first move");
    if (row.zone) assert(Number.isFinite(row.panMs),label+" missing 10 px crossing");
    if (holdMs===80) {
      assert(row.panMs<150,label+" short move reached 10 px late");
      if (load) assert(row.handledMs>=150,label+" missing handler delay");
    }
  }
  if (pinch) {
    // Chromium's range input can consume the gesture itself even without
    // Glassloom. Report its scale and check that the app left zoom available.
    assert(!prevented && row.action.includes("pinch-zoom"),label);
    assert(ended==="pointercancel" || ended==="pointerup",label);
    if (name!=="Slider") assert(scale>1,label+" did not zoom");
    return;
  }
  assert.equal(ended,pan ? "pointercancel" : "pointerup",label);
  assert.equal(prevented,movesUp(phase) && !pan,label);
  if (pan) assert(scroll>100 && scroll<=148 && peak<=148,label+" did not pan");
  else assert.equal(Math.max(peak,scroll),0,label);
}

async function originTrials(gesture,distance) {
  const samples = [];
  async function trial(zone,from,phase,hold,to,offset) {
    const name = zone.startsWith("On") || zone.startsWith("Off") ? "Toggle" : "Picker";
    // Match the native fixture's setup and restoration taps on the same
    // live controls. Only the scroll offset is reset programmatically.
    const setup = zone.startsWith("On") ? await gesture("Toggle","tap",60,.5) : undefined;
    const row = await gesture(name,phase,hold,from,to,offset);
    const reset = needsReset(row.after) ? await gesture(name,"tap",60,.5) : undefined;
    samples.push({zone,from,setup,...row,reset});
  }
  for (const [zone,from] of [["OffRail",.75],["Near",1/6],["OnRail",.25],["Far",5/6]]) {
    const direction = from<.5 ? 1 : -1, across = direction>0 ? "right" : "left";
    if (distance) {
      await trial(zone,from,across,80,1-from);
      if (zone.endsWith("Rail")) {
        await trial(zone,from,"edge",450,direction>0 ? .95 : .05);
        await trial(zone,from,"beyond",450,from,96*direction);
      } else {
        for (const hold of [80,450]) await trial(zone,from,"within",hold,from,20*direction);
      }
      await trial(zone,from,"tap",0);
    } else {
      for (const hold of [80,720]) await trial(zone,from,"up",hold);
      await trial(zone,from,across,450,1-from);
    }
  }
  if (!distance) {
    await trial("OffThumb",.25,"diagonalRight",450,.25,96);
    await trial("OnThumb",.75,"diagonalLeft",450,.75,-96);
    await trial("Mid",.5,"diagonalLeft",450,.5,-96);
    await trial("Mid",.5,"diagonalRight",450,.5,96);
  }
  return samples;
}

async function run(unpacked,origins) {
  const scratch = await mkdtemp(join(tmpdir(),"glassloom-scroll-"));
  let browser;
  try {
    const web = unpacked ? resolve(unpacked) : join(scratch,"web");
    if (!unpacked) execFileSync(process.execPath,["ports/web/build.mjs",web],{cwd:root});
    const versions = (await readdir(web)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
    assert.equal(versions.length,1,"Expected one versioned module directory");
    const version = versions[0];
    browser = await chromium.launch();
    const viewport = {width:414,height:760};
    const page = await browser.newPage({viewport,hasTouch:true,isMobile:true});
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      if (path==="/") return route.fulfill({contentType:"text/html",body:
        '<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/layout.css"><body></body>'});
      return route.fulfill({path:join(web,version,path)});
    });
    await page.goto("http://localhost/");
    const panel = await page.evaluateHandle(fixture,{origins,load});
    const session = await page.context().newCDPSession(page);
    if (load) await session.send("Emulation.setCPUThrottlingRate",{rate:load.cpuRate});
    const send = (type,...touchPoints)=>session.send("Input.dispatchTouchEvent",{type,touchPoints});
    const samples = [];
    async function gesture(name,phase,holdMs,from,to=from,offset) {
      // Reset only the host offset. Carry the actual bindings, focus and
      // contact history into the next gesture on the same mounted controls.
      await panel.evaluate(p=>p.reset());
      await page.waitForTimeout(100);
      const {x,y,width} = await panel.evaluate((p,args)=>p.point(...args),[name,from,phase==="rail"]);
      const levels = phase==="rail" || phase==="media-rail" ? {} : undefined;
      const dx = offset ?? (to-from)*width;
      const dy = movesUp(phase) ? -148 : 0;
      await send("touchStart",{x,y,id:1});
      if (levels) levels.down = await panel.evaluate(p=>p.read().after[2]);
      await page.waitForTimeout(holdMs);
      if (levels) levels.held = await panel.evaluate(p=>p.read().after[2]);
      if (phase==="pinch") {
        const pair = d=>[{x:x-d,y,id:1},{x:x+55+d,y,id:2}];
        await send("touchStart",...pair(0));
        for (let i=1;i<=7;i++) {
          await page.waitForTimeout(26);
          await send("touchMove",...pair(i*15));
        }
      } else if (phase!=="reset" && phase!=="tap") {
        // Aim for the fixture's 300 pt/s and 550 ms hold at the destination.
        const distance = Math.hypot(dx,dy), steps = Math.ceil(distance/8);
        // Queue on the finger's clock. Waiting for each browser acknowledgement
        // would let a blocked main thread turn a short flick into a hold.
        const begin = performance.now();
        await Promise.all(Array.from({length:steps},async (_,i)=>{
          const wait = begin+i*distance/steps/.3-performance.now();
          if (wait>0) await page.waitForTimeout(wait);
          await send("touchMove",{x:x+dx*(i+1)/steps,y:y+dy*(i+1)/steps,id:1});
        }));
        await page.waitForTimeout(550);
      }
      // Range input previews are allowed. Activation and final change
      // events belong to release, including after a stationary hold.
      const held = await panel.evaluate(p=>p.read());
      if (levels) levels.beforeLift = held.after[2];
      const earlyActions = held.changes.length + held.clicks.length;
      await send("touchEnd");
      await page.waitForTimeout(200);
      // A cancelled gesture must also drop its raised face. Keep the
      // same mounted controls for the following hold and scrub.
      if (load) await page.waitForFunction(()=>!document.querySelector("[data-lift],[data-gl-emphasis]") &&
        document.querySelector(".gl-segmented").style.getPropertyValue("--gl-lift")==="0",null,{timeout:1000});
      const row = {phase,holdMs,earlyActions,levels,...await panel.evaluate(p=>p.read())};
      if (origins) {
        assert(Math.abs(row.dx-dx)<1 && Math.abs(row.dy-dy)<1,name+" "+phase+" missed destination");
      } else samples.push(row);
      if (phase==="pinch") await session.send("Emulation.setPageScaleFactor",{pageScaleFactor:1});
      return row;
    }
    if (origins) samples.push(...await originTrials(gesture,origins==="testScrollDistance"));
    else {
      for (const [name,from,to] of controls) {
        await gesture(name,"up",80,from);
        const held = await gesture(name,"up",720,from);
        if (name==="Toggle" && held.after[0]) await gesture(name,"reset",60,to);
        await gesture(name,"right",450,from,to);
        await gesture(name,"left",450,to,from);
      }
      for (const phase of ["rail","media-rail"])
        for (const hold of [80,720]) await gesture("Slider",phase,hold,.75);
      for (const [name,from] of controls) await gesture(name,"pinch",65,from);
    }
    assert.deepEqual(await page.pageErrors(),[]);
    return {version,chromium:browser.version(),platform:process.platform,
      os:process.platform==="darwin" ? execFileSync("sw_vers",["-productVersion"],{encoding:"utf8"}).trim() : undefined,
      input:"Chromium Input.dispatchTouchEvent",viewport,load,
      scope:origins ? "CatalogTests."+origins+" in CSS pixels. Relative starts use Web hit geometry. Setup and reset taps use CDP. Only scroll offset resets programmatically." :
        "CatalogTests.testScrollTracking paths in CSS pixels. Web grip callbacks can precede a value edit. The range pinch checks permission and reports the observed zoom.",samples};
  } finally {
    await browser?.close();
    await rm(scratch,{recursive:true,force:true});
  }
}

const args = process.argv.slice(2);
const load = args.includes("--load") ? {cpuRate:4,stallMs:100} : null;
if (load) args.splice(args.indexOf("--load"),1);
const origins = args[0]==="--origins" ? "testScrollOrigins" : args[0]==="--distance" ? "testScrollDistance" : null;
if (origins) args.shift();
assert(args.length<=1 && !args[0]?.startsWith("--"),"Expected one study and an optional Web directory");
const report = await run(args[0] ?? process.env.GLASSLOOM_WEB_PACKAGE,origins);
try { report.samples.forEach(origins ? verifyOrigin : verifyTracking); }
catch (error) { console.error(JSON.stringify(report.samples)); throw error; }
console.log(JSON.stringify(report,null,2));

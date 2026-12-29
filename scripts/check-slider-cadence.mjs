// node scripts/check-slider-cadence.mjs <compare-slider-response.py --plan file> [Web package]
// Compare mounted ranges against the Rust tracker at every distinct observation
// time. Each group of four contacts shares a range and its own last landing.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join, resolve} from "node:path";
const {chromium,firefox,webkit} = createRequire(new URL("../site/package.json", import.meta.url))("playwright");
const web = resolve(process.argv[3] ?? "ports/web");
const runs = JSON.parse(await readFile(process.argv[2],"utf8"));
assert.equal(runs.length,16);

async function simulate({strokes,threshold="delivered"}) {
  const {mountTouchSlider} = await import("/slider.mjs");
  const pending = new Map();
  let time = 0, token = 0, offset = 0;
  Object.defineProperty(performance,"now",{value:()=>time,configurable:true});
  window.requestAnimationFrame = f=>{pending.set(++token,f);return token;};
  window.cancelAnimationFrame = id=>pending.delete(id);
  document.body.innerHTML = '<input type="range" min="0" max="1" step="any" value="0.25" style="display:block;width:252px;height:44px;margin:0 auto;padding:0;border:0">';
  const field = document.querySelector("input");
  const box = field.getBoundingClientRect();
  if (box.width!==252) throw Error("Unexpected slider length");
  let commits = 0, cancels = 0;
  field.onchange = ()=>commits++;
  const control = mountTouchSlider(field,{inset:0,gripRadius:10,touchThreshold:threshold,
    touchMomentum:{sampling:"delivered"},onCancel:()=>cancels++});
  function pointer(type,stamp,x) {
    const event = new PointerEvent(type,{pointerType:"touch",pointerId:1,isPrimary:true,
      buttons:type==="pointerup" ? 0 : 1,bubbles:true,cancelable:true,clientX:x,clientY:box.top+22});
    Object.defineProperty(event,"timeStamp",{value:offset+stamp});
    return event;
  }
  const results = [];
  for (const {contacts,coalesced,frames} of strokes) {
    for (const [i,[stamp,arrival,x]] of contacts.entries()) {
      time = offset+arrival;
      const type = i===0 ? "pointerdown" : i===contacts.length-1 ? "pointerup" : "pointermove";
      const event = pointer(type,stamp,x);
      const history = coalesced.filter(([index])=>index===i).map(([,ms,x])=>pointer(type,ms,x));
      if (history.length) Object.defineProperty(event,"getCoalescedEvents",{value:()=>[...history,event]});
      field.dispatchEvent(event);
    }
    const begin = time;
    results.push(frames.map(elapsed=>{
      time = begin+elapsed;
      const callbacks = [...pending.values()];
      pending.clear();
      for (const f of callbacks) f(time);
      return [field.valueAsNumber,pending.size>0];
    }));
    if (commits!==results.length || cancels || pending.size)
      throw Error(JSON.stringify({commits,cancels,pending:pending.size}));
    offset = time+100;
  }
  control.destroy();
  return results;
}

async function replay(page,history) {
  const result = {strokes:0,samples:0,maxErrorPt:0,maxLandingPt:0,editingMismatches:0,failures:[]};
  for (const {trial,family,appearance,width,height,strokes} of runs) {
    assert.equal(strokes.length,4);
    await page.setViewportSize({width,height});
    // Keep expected values in the driver. Only pointer samples and clocks
    // cross into the browser. The grip is never reset between strokes.
    const inputs = strokes.map(({contacts,coalesced,frames})=>({contacts,frames,coalesced:history ? coalesced : []}));
    const results = await page.evaluate(simulate,{strokes:inputs});
    for (const [i,{name,frames,expected}] of strokes.entries()) {
      result.strokes++;
      assert.equal(results[i].length,expected.length);
      assert(frames[0]===0 && frames.at(-1)>=600);
      let failed = false;
      for (const [j,[fraction,active]] of results[i].entries()) {
        const [value,editing] = expected[j];
        const error = Math.abs(fraction-value)*252;
        result.samples++;
        result.maxErrorPt = Math.max(result.maxErrorPt,error);
        if (j===frames.length-1) result.maxLandingPt = Math.max(result.maxLandingPt,error);
        if (editing!==active) result.editingMismatches++;
        if (!failed && (!(error<.001) || active!==editing)) {
          result.failures.push({trial,family,appearance,name,ms:frames[j],errorPt:error,active,editing});
          failed = true;
        }
      }
    }
  }
  return result;
}

async function boundaries(page) {
  await page.setViewportSize({width:768,height:1024});
  const result = {cases:0,failures:[]};
  // 321 is the quarter grip of the centered rail. Include slow deliberate
  // movement of half a point over 250 ms, and a queued move delivered late.
  for (const sign of [-1,1]) for (const [cross,step] of [[12.5,4.5],[10.5,.5]]) {
    for (const gap of [16,25,25.125,33,100,250]) {
      const points = [[1,0],[250,9],[500,cross],[500+gap,cross+step],[1100,cross+step+2],[1200,cross+step+2]];
      const contacts = points.map(([ms,x],i)=>[ms,i===3 ? 800 : ms,321+sign*x]);
      for (const threshold of ["delivered","auto",10]) {
        // Auto keeps the next sample. A fixed numeric threshold never follows it.
        const pickup = threshold===10 ? 10 : threshold==="delivered" && gap>25 ? cross : cross+step;
        const target = 63 + sign*(cross+step+2-pickup);
        const [samples] = await page.evaluate(simulate,{threshold,strokes:[{contacts,coalesced:[],frames:[0,600]}]});
        result.cases++;
        if (!samples.every(([value,active])=>Math.abs(value*252-target)<.001 && !active))
          result.failures.push({sign,cross,gap,threshold,target,actual:samples.at(-1)[0]*252});
      }
    }
  }
  return result;
}

const report = {};
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({hasTouch:true});
    const errors = [];
    page.on("pageerror",error=>errors.push(error.message));
    await page.route("https://cadence.test/**",async route=>{
      const file = new URL(route.request().url()).pathname.slice(1);
      if (!file) return route.fulfill({contentType:"text/html",body:"<!doctype html><body style='margin:0'></body>"});
      if (!/^[a-z-]+\.mjs$/.test(file)) return route.abort();
      return route.fulfill({contentType:"text/javascript",body:await readFile(join(web,file))});
    });
    await page.goto("https://cadence.test/");
    report[engine.name()] = {version:browser.version(),independent:await replay(page,false),
      coalesced:await replay(page,true),boundaries:await boundaries(page)};
    assert.deepEqual(errors,[]);
  } finally { await browser.close(); }
}
console.log(JSON.stringify(report,null,2));
for (const [engine,result] of Object.entries(report))
  for (const mode of ["independent","coalesced","boundaries"])
    assert.deepEqual(result[mode].failures,[],engine+" slider "+mode+" mismatch");

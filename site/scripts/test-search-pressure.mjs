// Check the packaged Coastline dock. Synthetic contact and a controlled clock
// make the first millisecond of the transition directly observable.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readFile,readdir,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

// The native movies start their clock on the last stationary keyboard
// frame. The replay uses pointer release as zero. Keep repeated positions.
const csv=new URL("../../evidence/interaction/convergence/search-apple/close/close.csv",import.meta.url);
const samples=(await readFile(csv,"utf8")).trim().split("\n").slice(1)
  .map(line=>line.split(",").map(Number)).filter(row=>row[2]>=0);
assert.equal(samples.length,34);
const times=[...new Set(samples.map(row=>row[2]))].sort((a,b)=>a-b);

// Back is selected without editing. A long hold merges the two inner
// rims for several frames. Missing edges are unknown, not zero.
const backCSV=new URL("../back/phone/trace.csv",csv);
const backRows=(await readFile(backCSV,"utf8")).trim().split("\n").slice(1)
  .map(line=>line.split(",").map(n=>n==="" ? null : Number(n))).filter(row=>row[2]>=0);
assert.deepEqual([1,2,3].map(t=>backRows.filter(r=>r[0]===t).length),[27,27,29]);
const backTimes=[...new Set(backRows.map(row=>row[2]))].sort((a,b)=>a-b);

// A movie doesn't expose pointer-down. Use the last frame within 0.2 pt
// of the resting radius as the start, retaining the frame at release.
async function contacts(file,column) {
  const rows=(await readFile(file,"utf8")).trim().split("\n").slice(1)
    .map(line=>line.split(",").map(n=>n==="" ? null : Number(n))).filter(r=>r[2]<=0);
  return [...new Set(rows.map(r=>r[0]))].map(take=>{
    const points=rows.filter(r=>r[0]===take);
    const start=points.findLast(r=>r[column]!==null && Math.abs(r[column]-24)<=.2)[2];
    return points.filter(r=>r[2]>=start).map(r=>{
      assert(Number.isFinite(r[column]));
      return [+(r[2]-start).toFixed(1),r[column]];
    });
  });
}
const loads={back:await contacts(backCSV,7),close:await contacts(csv,5)};
assert.deepEqual([...loads.back,...loads.close].map(p=>p.length),[8,8,21,10,11]);

// Repeated Back contacts include the inferred start. For Search retain
// the first rise only. The later dip has no known release timestamp,
// and one recording starts with the button already raised.
async function repeats(file) {
  const data=await readFile(new URL("repeats/"+file,backCSV),"utf8");
  const groups=new Map();
  for (const row of data.trim().split("\n").slice(1)) {
    const values=row.split(",");
    const key=values[0]+"/"+values[1];
    if (!groups.has(key)) groups.set(key,[]);
    groups.get(key).push(values.slice(-2).map(Number));
  }
  assert.equal(groups.size,6);
  return [...groups.values()];
}
loads.repeat=await repeats("trace.csv");
loads.search=[];
for (const points of await repeats("search.csv")) {
  const start=points.findLastIndex(([,r])=>Math.abs(r-31)<=.2);
  if (start<0) continue;
  const peak=Math.max(...points.map(([,r])=>r));
  const end=points.findIndex(([,r])=>r===peak);
  loads.search.push(points.slice(start,end+1).map(([ms,r])=>[+(ms-points[start][0]).toFixed(1),r]));
}
assert.deepEqual(loads.repeat.map(p=>p.length),[8,8,23,8,8,22]);
assert.deepEqual(loads.search.map(p=>p.length),[10,10,9,9,8]);

function trace({rtl,times,backTimes,loads}) {
  document.documentElement.dir=rtl ? "rtl" : "ltr";
  const bar=document.querySelector("[data-gl-tab-search]");
  const field=bar.querySelector("[data-gl-search-field]");
  const button=field.querySelector("button"), face=button.firstElementChild;
  const frames=new Map();
  let now=performance.now(), id=0;
  window.requestAnimationFrame=cb=>{frames.set(++id,cb);return id;};
  window.cancelAnimationFrame=key=>frames.delete(key);
  Object.defineProperty(performance,"now",{configurable:true,value:()=>now});
  function tick(delta) {
    now+=delta;
    const pending=[...frames.keys()];
    for (const key of pending) {
      const cb=frames.get(key);
      frames.delete(key);
      cb?.(now);
    }
  }
  function touch(type,target=button) {
    const box=target.getBoundingClientRect();
    const event=new PointerEvent(type,{pointerId:4,pointerType:"touch",isPrimary:true,
      button:0,buttons:+(type==="pointerdown"),detail:+(type==="click"),bubbles:true,cancelable:true,
      clientX:box.x+box.width/2,clientY:box.y+box.height/2});
    Object.defineProperty(event,"timeStamp",{value:now});
    target.dispatchEvent(event);
  }
  function edges() {
    // The button face is visible until the outer field takes over the ink.
    const owner=bar.hasAttribute("data-gl-search-travel") ? field : face;
    const {left,right,top,bottom}=owner.getBoundingClientRect();
    return rtl ? [innerWidth-right,innerWidth-left,top,bottom] : [left,right,top,bottom];
  }
  function settle() {
    tick(1000);
    tick(16);
    return [bar.dataset.glTabSearch,bar.hasAttribute("data-gl-search-travel"),
      face.style.getPropertyValue("--gl-touch-pressure"),button.inert,...edges()];
  }
  const pressure={search:pressCurve(button,loads.search)};
  touch("pointerdown");
  tick(220);
  touch("pointercancel");
  const cancelled=settle();
  touch("pointerdown");
  tick(220);
  const held=edges();
  touch("pointerup");
  touch("click");
  tick(0);
  const released=edges();
  tick(1);
  const first=edges();
  // The visual lift can extend into the gap. Keep the editor's target
  // at its unraised bounds until the actual field reaches that spot.
  const term=field.querySelector("input");
  const {left,right,top,bottom}=term.getBoundingClientRect();
  const input=rtl ? [innerWidth-right,innerWidth-left,top,bottom] : [left,right,top,bottom];
  const hits=[315,350].map(x=>document.elementFromPoint(rtl ? innerWidth-x : x,822)===term);
  tick(1000/120-1);
  const at120=edges();
  tick(1000/120);
  const at60=edges();
  const selected=settle();
  const rail=bar.querySelector("[data-gl-tab-rail]");
  const back=bar.querySelector("[data-gl-search-back]");
  function dismiss(hold) {
    touch("pointerdown",back);
    tick(hold);
    const radius=back.firstElementChild.getBoundingClientRect().height/2;
    touch("pointerup",back);
    touch("click",back);
    let last=0;
    const path=backTimes.map(ms=>{
      tick(ms-last);
      last=ms;
      const r=rail.getBoundingClientRect(), f=field.getBoundingClientRect();
      const pair=box=>rtl ? [innerWidth-box.right,innerWidth-box.left] : [box.left,box.right];
      return [...pair(r),...pair(f),r.height/2,...pair(button.getBoundingClientRect()),
        bar.hasAttribute("data-gl-search-travel")];
    });
    return {radius,path};
  }
  function pressCurve(control,takes) {
    return takes.map(points=>{
      touch("pointerdown",control);
      let last=0;
      const radii=points.map(([ms])=>{
        tick(ms-last);
        last=ms;
        return control.firstElementChild.getBoundingClientRect().height/2;
      });
      touch("pointercancel",control);
      settle();
      return radii;
    });
  }
  pressure.back=pressCurve(back,loads.back);
  pressure.repeat=pressCurve(back,loads.repeat);
  // Match the Rust navigation controller through the signed rebound.
  // Synthetic pointerup deliberately delivers no activation here.
  const samples=[];
  let elapsed=0;
  function measure(ms) {
    tick(ms-elapsed);
    elapsed=ms;
    const plate=back.firstElementChild;
    samples.push([ms,plate.getBoundingClientRect().height/2,
      Number(plate.style.getPropertyValue("--gl-touch-pressure"))]);
  }
  touch("pointerdown",back);
  for (const ms of [20,40,60,80,83,100,160]) measure(ms);
  touch("pointerup",back);
  for (const ms of [260,337,380]) measure(ms);
  touch("pointerdown",back);
  for (const ms of [414,501]) measure(ms);
  tick(525-elapsed);
  elapsed=525;
  touch("pointercancel",back);
  for (const ms of [643,850]) measure(ms);
  settle();
  const tap=dismiss(100);
  const tapped=settle();
  touch("click");
  settle();
  const press=dismiss(300);
  const returned=settle();

  // Widen during the compact rebound, let a frame pass, then return
  // to the phone width. Read each leading edge before the next paint.
  function outline() {
    const f=field.getBoundingClientRect(), b=button.getBoundingClientRect();
    return {width:f.width,rail:rail.getBoundingClientRect().width,
      inset:rtl ? f.right-b.right : b.left-f.left,
      travel:bar.hasAttribute("data-gl-search-travel")};
  }
  function resize(width) {
    bar.style.width=width;
    window.dispatchEvent(new Event("resize"));
    return outline();
  }
  touch("click");
  settle();
  touch("pointerdown",back);
  tick(100);
  touch("pointerup",back);
  touch("click",back);
  tick(219);
  const wide=resize("820px");
  tick(8);
  const compact=resize("");
  tick(0);
  const painted=outline();
  // A host can veto Search immediately or dismiss it on the next
  // 120 Hz tick. Both rims should land without reopening the field.
  touch("click");
  tick(8);
  const caught=outline();
  const escape=new KeyboardEvent("keydown",{key:"Escape",bubbles:true,cancelable:true});
  Object.defineProperty(escape,"timeStamp",{value:now});
  bar.dispatchEvent(escape);
  const dismissed=outline();
  tick(68);
  const landed=outline();
  const interrupted={wide,compact,painted,caught,dismissed,landed};
  settle();

  // A host may remove an overlay keyboard in a single geometry event.
  // Keep the dock above it, then follow the actual control, in CSS px.
  const keyboard=navigator.virtualKeyboard;
  const close=bar.querySelector("[data-gl-search-close]");
  const tabs=rail.querySelector(".gl-destinations");
  function keys(top) {
    keyboard.boundingRect=new DOMRect(0,top,innerWidth,innerHeight-top);
    keyboard.dispatchEvent(new Event("geometrychange"));
  }
  function read() {
    const mark=close.firstElementChild.getBoundingClientRect();
    const r=rail.getBoundingClientRect(), f=field.getBoundingClientRect();
    const x=mark.x+mark.width/2;
    return {x:rtl ? innerWidth-x : x,y:mark.y+mark.height/2,radius:mark.height/2,
      gap:rtl ? r.left-f.right : f.left-r.right,
      clipped:getComputedStyle(rail).overflowX==="clip",
      visible:Number(getComputedStyle(tabs).opacity)>0,inert:tabs.inert};
  }
  touch("click");
  settle();
  term.focus({preventScroll:true});
  keys(546);
  term.value="77";
  term.dispatchEvent(new Event("input",{bubbles:true}));
  settle();
  pressure.close=pressCurve(close,loads.close);
  touch("pointerdown",close);
  tick(220);
  const raised=read();
  touch("pointerup",close);
  touch("click",close);
  keys(innerHeight);
  let last=0;
  const path=times.map(ms=>{
    tick(ms-last);
    last=ms;
    return read();
  });
  const end=settle(), idle=frames.size;
  // Reopen before the overlay keyboard has come back. The field changes
  // direction horizontally, but its center must continue down the same path.
  const center=()=>{
    const box=field.getBoundingClientRect();
    return +(box.y+box.height/2).toFixed(3);
  };
  function activate(target) {
    touch("pointerdown",target);
    touch("pointerup",target);
    touch("click",target);
  }
  function dismissEditor() {
    activate(close);
    keys(innerHeight);
  }
  function startReturn() {
    activate(button);
    settle();
    term.focus({preventScroll:true});
    keys(546);
    settle();
    dismissEditor();
  }
  const interruptions=[16,48,93,127,185];
  const control=new Map();
  startReturn();
  last=0;
  for (const ms of interruptions.flatMap(t=>[t,t+16])) {
    tick(ms-last);
    control.set(ms,center());
    last=ms;
  }
  settle();
  const reopen=[];
  for (const ms of interruptions) {
    startReturn();
    tick(ms);
    const before=center();
    activate(button);
    term.focus({preventScroll:true});
    const after=center();
    const editing=document.activeElement===term && bar.dataset.glTabSearch==="editing" && term.value==="77";
    tick(16);
    const next=center();
    keys(616);
    const docked=center();
    settle();
    dismissEditor();
    settle();
    reopen.push({ms,before,after,next,expected:[control.get(ms),control.get(ms+16)],docked,editing,rest:center()});
  }
  // A hardware keyboard may never send geometry. Repeatedly change
  // direction before the next sample, then drop every intermediate frame.
  startReturn();
  tick(93);
  for (let pass=0;pass<2;pass++) {
    if (pass) dismissEditor();
    activate(button);
    term.focus({preventScroll:true});
  }
  tick(16);
  const repeated=center();
  settle();
  const settled=[center(),frames.size,bar.dataset.glTabSearch,term.value];
  const repeat={repeated,expected:control.get(109),settled};
  // A fixed host can place the dock flush against the bottom. The
  // extra 1 px of input clearance does not mean the keyboard is back.
  dismissEditor();
  settle();
  bar.style.bottom="0";
  bar.style.translate="0 var(--gl-search-shift,0px)";
  startReturn();
  tick(93);
  const flush=[center()];
  activate(button);
  term.focus({preventScroll:true});
  flush.push(center());
  settle();
  flush.push(center(),frames.size);
  return {cancelled,held,released,first,input,hits,at120,at60,selected,tap,tapped,press,returned,raised,path,end,idle,pressure,regrip:samples,reopen,repeat,flush,interrupted};
}

function pressureError(pressure) {
  return Object.fromEntries(Object.entries(loads).map(([control,takes])=>[control,
    takes.map((points,i)=>{
      const deltas=points.map(([,radius],j)=>Math.abs(pressure[control][i][j]-radius));
      const mean=deltas.reduce((a,b)=>a+b,0)/deltas.length;
      return {ms:points.at(-1)[0],count:points.length,mean:+mean.toFixed(3),max:+Math.max(...deltas).toFixed(3)};
    })
  ]));
}

function compare(path) {
  const result={};
  for (const [key,index] of [["x",3],["y",4],["radius",5]]) {
    const deltas=samples.map(row=>Math.abs(path[times.indexOf(row[2])][key]-row[index]));
    const mean=deltas.reduce((a,b)=>a+b,0)/deltas.length;
    result[key]={mean:+mean.toFixed(2),max:+Math.max(...deltas).toFixed(2)};
  }
  return result;
}

function backError({path},held) {
  const result={};
  const rows=backRows.filter(row=>(row[0]===3)===held);
  for (const [i,key] of ["leadingLeft","leadingRight","searchLeft","searchRight","upperExtent"].entries()) {
    const delta=rows.filter(row=>row[i+3]!==null)
      .map(row=>Math.abs(path[backTimes.indexOf(row[2])][i]-row[i+3]));
    const mean=delta.reduce((a,b)=>a+b,0)/delta.length;
    result[key]={count:delta.length,mean:+mean.toFixed(2),max:+Math.max(...delta).toFixed(2)};
  }
  return result;
}

// Check the analytic spring independently of the browser layout. A
// skipped callback must not change where the next contact takes over.
async function checkReversals(dir,module) {
  const {searchTransition}=await import(pathToFileURL(join(dir,module,"tab-search.mjs")));
  // The launch clock must hand off both edges without a step in
  // acceleration, including when a developer changes the duration.
  for (const duration of [250,400,800]) {
    const fold=searchTransition({duration}), h=.0001;
    fold.to(1,0);
    for (let n=1;n<=100;n++) {
      const t=n*duration/800;
      const a=fold.sample(t-h), b=fold.sample(t), c=fold.sample(t+h);
      for (const key of ["velocity","rate"]) {
        const delta=(c[key]-b[key])-(b[key]-a[key]);
        assert(Math.abs(delta)*1000/h<1,"Launch acceleration jump in "+key+" at "+t+" ms");
      }
    }
  }
  function returning(back,spring) {
    const fold=searchTransition(spring);
    fold.to(1,0,true);
    fold.to(0,0,false,back);
    return fold;
  }
  const at60=returning(true), at120=returning(true);
  for (let n=1;n<=60;n++) {
    at120.sample((2*n-1)*1000/120);
    assert.deepEqual(at120.sample(n*1000/60),at60.sample(n*1000/60));
  }
  const dense=returning(true);
  let interrupted=0;
  for (let ms=1;ms<375;ms++) {
    const sparse=returning(true);
    const before=dense.sample(ms);
    assert.deepEqual(sparse.sample(ms),before);
    assert.deepEqual(sparse.to(1,ms),before,"Back reversal at "+ms+" ms");
    assert.equal(sparse.sample(ms+1000).value,1);
    if (!before.recoil) continue;
    for (let delay=0;delay<=10;delay++) {
      const fold=returning(true);
      fold.to(1,ms);
      const at=ms+delay, caught=fold.sample(at);
      if (!caught.recoil) break;
      interrupted++;
      assert.deepEqual(fold.to(0,at),caught,"lost compression at "+ms+" + "+delay);
      // Sample across the next arc, including the case where Escape
      // arrives before any opening frame reached the display.
      for (let t=1;t<=500;t++) {
        const frame=fold.sample(at+t);
        assert(frame.value<=0,"Search reopened at "+ms+" + "+delay+" + "+t);
        if (!frame.moving) break;
      }
      assert(!fold.sample(at+500).moving);
    }
  }
  assert(interrupted>0);
  assert.equal(dense.sample(375).moving,false);
  assert.equal(returning(true).sample(236,true).value,0);
  assert.equal(returning(true,{duration:0}).sample(0).moving,false);
  const spring={duration:330,bounce:.21};
  for (const ms of [0,63,125,210,380,1000]) {
    assert.deepEqual(returning(true,spring).sample(ms),returning(false,spring).sample(ms));
  }
  console.log("Compact Back passed 374 reversals,",interrupted,"interruptions, paired clocks and custom timing");
}

async function test(engine,folder,baseline=false) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({viewport:{width:402,height:874},hasTouch:true});
    page.setDefaultTimeout(5000);
    await page.addInitScript(disableGlassAPIs);
    await page.addInitScript(()=>Object.defineProperty(navigator,"virtualKeyboard",{
      configurable:true,value:new EventTarget()
    }));
    const report={engine:engine.name(),version:browser.version()};
    await page.route("http://localhost/**",route=>route.fulfill({
      path:join(folder,new URL(route.request().url()).pathname)}));
    const load=async()=>{
      await page.goto("http://localhost/explore.html");
      await page.waitForSelector("[data-gl-tab-search]");
    };
    for (const rtl of [false,true]) {
      await load();
      const {cancelled,held,released,first,input,hits,at120,at60,selected,tap,tapped,press,returned,raised,path,end,idle,pressure,regrip,reopen,repeat,flush,interrupted}=await page.evaluate(trace,{rtl,times,backTimes,loads});
      const name=engine.name()+(rtl ? " RTL" : " LTR");
      const error=compare(path);
      const overlapping=samples.filter(row=>{
        const p=path[times.indexOf(row[2])];
        return p.visible && (!p.clipped || p.gap<7.9);
      }).length;
      const back={tap:backError(tap,false),press:backError(press,true)};
      const loading=pressureError(pressure);
      report[rtl?"rtl":"ltr"]={error,releaseY:+path[0].y.toFixed(2),overlapping,back,loading,reopen,repeat,flush,interrupted};
      if (baseline) continue;
      const {wide,compact,painted,caught,dismissed,landed}=interrupted;
      assert.deepEqual(wide,{width:49,rail:300,inset:0,travel:false},name+" wide Search");
      assert.deepEqual(compact,painted,name+" split resize changed the next frame");
      assert(compact.inset<-3.8 && caught.inset<-1,name+" lost compression");
      assert.deepEqual(caught,dismissed,name+" Escape displaced a rim");
      assert.deepEqual(landed,{width:62,rail:290,inset:0,travel:false},name+" reopened on Escape");
      for (const r of reopen) {
        const context=name+" refocus at "+r.ms+" ms "+JSON.stringify(r);
        assert(r.before>514 && r.before<800 && r.editing && r.rest===822,context);
        assert(Math.abs(r.before-r.expected[0])<.05 && Math.abs(r.after-r.before)<.05,context);
        assert(Math.abs(r.next-r.expected[1])<.05 && Math.abs(r.docked-584)<.05,context);
      }
      assert(flush[0]>600 && flush[0]<750 && Math.abs(flush[0]-flush[1])<.05 &&
        Math.abs(flush[2]-842)<.05 && !flush[3],name+" flush dock "+JSON.stringify(flush));
      assert(Math.abs(repeat.repeated-repeat.expected)<.05,name+" repeated "+JSON.stringify(repeat));
      assert.deepEqual(repeat.settled,[822,0,"editing","77"],name+" return without software keyboard");
      const expected=[[20,24.969289,.033683],[40,26.797872,.116162],[60,28.509117,.225026],
        [80,29.966052,.344119],[83,30.183963],[100,31.232559],[160,32.661582],[260,26.853697,.356375],
        [337,23.196712,0],[380,22.722588,0],[414,25.289344,0],[501,32.097498,.513542],
        [643,25.923747,.24685],[850,24,0]];
      for (const [i,[ms,radius,tint]] of expected.entries()) {
        const [at,r,t]=regrip[i];
        assert(at===ms && Math.abs(r-radius)<.02 && (tint===undefined || Math.abs(tint-t)<.00001),
          name+" regrip "+JSON.stringify(regrip[i]));
      }
      for (const contact of [...loading.back,...loading.close,...loading.repeat]) {
        assert(contact.mean<.8 && contact.max<2.7,name+" pressure "+JSON.stringify(contact));
      }
      for (const contact of loading.search) {
        assert(contact.mean<.5 && contact.max<.8,name+" Search rise "+JSON.stringify(contact));
      }
      const rest=["tabs",false,"",false,319,381,791,853];
      assert.deepEqual(tapped,rest,name+" back tap");
      for (const [input,stats] of [[tap,back.tap],[press,back.press]]) {
        assert(Math.abs(input.path[0][4]-input.radius)<.1,name+" lost Back lift");
        for (const [i,ms] of backTimes.entries()) {
          const [,,left,,,hitStart,hitEnd,travel]=input.path[i];
          if (ms>=187) {
            assert(Math.abs(hitStart-319)<.1 && Math.abs(hitEnd-381)<.1,name+" Back moved the target "+ms);
            assert(left>=318.95 && left<=323.05,name+" excessive recoil "+left);
          }
          if (ms>=230 && ms<=240) assert(left>322.6 && travel,name+" missing Back rebound "+left);
          if (ms>=375) assert(!travel && Math.abs(left-319)<.1,name+" second swing "+ms);
        }
        assert(stats.searchLeft.mean<2 && stats.searchLeft.max<12,name+" Search return "+JSON.stringify(stats));
        assert(stats.leadingRight.mean<4 && stats.searchRight.max<1,name+" Back rail "+JSON.stringify(stats));
      }
      assert(Math.abs(press.radius-32)<1,name+" held Back radius");
      assert.deepEqual(end,rest,name+" close");
      assert.equal(idle,0,name+" pending frames");
      assert(Math.abs(raised.radius-32)<1 && Math.abs(raised.y-514)<.1,name+" pickup "+JSON.stringify(raised));
      assert(Math.abs(path[0].y-raised.y)<.1,name+" release jump");
      for (const p of path) {
        assert.equal(p.inert,!p.visible,name+" hidden tab activation");
        assert(p.clipped && (!p.visible || p.gap>=7.9),name+" tab overlap "+JSON.stringify(p));
      }
      assert(error.x.mean<1.5 && error.y.mean<12 && error.radius.mean<3 &&
        error.x.max<2 && error.y.max<31 && error.radius.max<3,name+" "+JSON.stringify(error));
      assert.deepEqual(cancelled,rest,name+" cancellation");
      assert.deepEqual(returned,rest,name+" return");
      assert.deepEqual(selected,["selected",true,"",true,88,374,798,846],name+" selection");
      assert(Math.abs(held[3]-held[2]-78)<1,name+" missing touch lift");
      for (const sample of [released,first])
        assert(sample.every((edge,i)=>Math.abs(edge-held[i])<1),
          name+" pressure discontinuity "+held+" -> "+sample);
      assert(input.every((edge,i)=>Math.abs(edge-rest[i+4])<.1),name+" editor hit bounds "+input);
      assert.deepEqual(hits,[false,true],name+" editor activation");
      // Keep at least half the 16 px lift through the first 60 Hz interval
      // while the field starts moving toward the tabs.
      for (const sample of [at120,at60])
        assert(sample[3]-sample[2]>70,name+" lost lift before 16.7 ms");
      assert(at60[0]<held[0],name+" field stalled after release");
    }
    // A navigation discards the controlled clock. Use browser keyboard activation.
    await page.emulateMedia({reducedMotion:"reduce"});
    await load();
    const bar=page.locator("[data-gl-tab-search]");
    await page.getByRole("button",{name:"Search",exact:true}).press("Enter");
    assert.equal(await bar.getAttribute("data-gl-tab-search"),"selected");
    assert.equal((await bar.locator("[data-gl-search-field]").boundingBox()).height,48);
    const input=bar.locator("input");
    await input.fill("77");
    await page.evaluate(()=>{
      const k=navigator.virtualKeyboard;
      k.boundingRect=new DOMRect(0,546,402,328);
      k.dispatchEvent(new Event("geometrychange"));
    });
    assert.equal((await input.boundingBox()).y,490);
    await page.keyboard.press("Escape");
    assert.equal(await bar.getAttribute("data-gl-tab-search"),"tabs");
    assert.equal((await bar.locator("[data-gl-search-field]").boundingBox()).y,791);
    assert.equal(await input.inputValue(),"77");
    assert.deepEqual(await page.pageErrors(),[]);
    console.log(engine.name(),browser.version(),baseline ? "baseline" : "touch handoff, Back, Close, RTL and reduced motion passed",report.ltr.error);
    return report;
  } finally { await browser.close(); }
}

const supplied=process.env.GLASSLOOM_WEB_PACKAGE;
const scratch=supplied ? null : await mkdtemp(join(tmpdir(),"glassloom-pressure-"));
try {
  const folder=supplied ? resolve(supplied) : join(scratch,"web");
  if (!supplied) execFileSync(process.execPath,[fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url)),folder]);
  async function run(dir,baseline=false) {
    const [module]=(await readdir(dir)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
    assert(module);
    if (!baseline) await checkReversals(dir,module);
    const runs=await Promise.allSettled([chromium,firefox,webkit].map(engine=>test(engine,dir,baseline)));
    const failures=runs.filter(r=>r.status==="rejected").map(r=>r.reason);
    if (failures.length) throw new AggregateError(failures,"Search pressure checks failed");
    return {module,results:runs.map(r=>r.value)};
  }
  const after=await run(folder);
  if (process.argv[2]==="--compare") {
    const before=await run(resolve(process.argv[3]),true);
    await writeFile(process.argv[4],JSON.stringify({samples:samples.length,backSamples:backRows.length,before,after},null,2)+"\n");
  }
} finally {
  if (scratch) await rm(scratch,{recursive:true,force:true});
}

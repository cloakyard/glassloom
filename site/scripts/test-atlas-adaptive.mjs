// Exercise public controls from the unpacked distribution at the actual
// SwiftUI proposals. Native frames anchor the states, not a pixel score.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile, readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium, firefox, webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
const modules = (await readdir(folder)).filter(n => /^glassloom-[a-f0-9]{16}$/.test(n));
assert.equal(modules.length, 1);
const [version] = modules;
const evidence = file => readFile(new URL("../../evidence/" + file, import.meta.url));
const sequence = async name => JSON.parse(await evidence("interaction/apple-27/catalog/0.3/sequence/"+name+".json"));
const profiles = [];
for (const device of ["iPhone","iPad"]) {
  const run = await sequence(device), frames = await sequence(device+"-states");
  for (const colorScheme of ["light","dark"]) {
    const {conditions,tests} = run.modes[colorScheme];
    const {width,height,scale} = conditions.testArrangement;
    for (const [test,roles,states] of [
      ["testArrangement",["ArrangementView"],{compact:"Compact proposal",regular:"Regular proposal"}],
      ["testTabActions",["TabSection","tabViewBottomAccessory"],{tabs:"Selected library tab"}],
      ["testTableSelection",["DisclosureTableRow"],{table:"Expanded table"}]
    ]) {
      assert.equal(tests[test],"Passed");
      for (const role of roles) assert(run.plan[test].targets[role]);
      const c = conditions[test];
      assert.deepEqual([c.width,c.height,c.scale,c.os,c.appearance,c.reduceMotion,c.reduceTransparency,c.increaseContrast],
        [width,height,scale,frames.os,colorScheme,false,false,false]);
      for (const [key,label] of Object.entries(states)) {
        const ref = frames.attempts[0].compared.find(r=>r.state===test+" "+label+".png" && r.appearance===colorScheme);
        const png = await evidence("verification/atlas-adaptive/native/"+[device,colorScheme,key].join("-")+".png");
        assert.equal(createHash("sha256").update(png).digest("hex"),ref.pngSHA256[0]);
      }
    }
    profiles.push({device,colorScheme,viewport:{width,height},deviceScaleFactor:scale,hasTouch:true});
  }
}
for (const colorScheme of ["light","dark"]) profiles.push({device:"desktop",colorScheme,
  viewport:{width:1200,height:960},deviceScaleFactor:1,hasTouch:false});

const fixture = `<!doctype html>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/layout.css"><link rel="stylesheet" href="/editor.css">
<style>
  :root { color-scheme: light dark; --gl-editor-dock-width: 384px; }
  body { font: 1rem system-ui; }
  main { max-width: 620px; margin: auto; }
  #pair { width:310px; height:240px; }
  #pair > * { display:grid; place-items:center; }
  #pair button, #edit { min-height:44px; min-width:44px; }
  #routes { height:218px; }
  #dock { margin:12px auto; }
  [data-gl-accessory] { display:flex; justify-content:center; }
  #dock [data-gl-section=library] { flex:2; }
</style>
<main>
  <div id="pair"><section><button id="primary">Primary</button></section>
  <aside><button id="companion">Companion</button></aside></div>
  <div id="routes"></div>
  <div id="map-panel" role="tabpanel" aria-labelledby="map">Map panel</div>
  <div id="saved-panel" role="tabpanel" aria-labelledby="saved"><button id="edit">Saved panel</button></div>
  <div id="recent-panel" role="tabpanel" aria-labelledby="recent">Recent panel</div>
  <div id="dock">
    <div data-gl-accessory><button disabled hidden>Unavailable</button><button id="mark">Mark destination</button></div>
    <div role="tablist" aria-label="Explore" data-gl-section="explore">
      <button role="tab" id="map" aria-selected="true" aria-controls="map-panel">Map</button>
    </div>
    <div role="tablist" aria-label="Library" data-gl-section="library">
      <button role="tab" id="saved" aria-controls="saved-panel">Saved</button>
      <button role="tab" id="recent" aria-controls="recent-panel">Recent</button>
    </div>
  </div>
</main>`;

async function setup(page) {
  page.setDefaultTimeout(7000);
  await page.route("http://localhost/**", route=>{
    const path = new URL(route.request().url()).pathname;
    return route.fulfill(path==="/" ? {contentType:"text/html",body:fixture} : {path:join(folder,version,path)});
  });
  await page.goto("http://localhost/");
  await page.evaluate(async ()=>{
    const lib = await import("/index.mjs");
    const half = {width:120,height:80};
    window.calls = 0;
    window.layout = lib.mountArrangement(pair,{primary:half,secondary:half,fraction:.5,axis:"horizontal",
      compact:true,onChange() { calls++; }});
    window.frames = lib.arrangementFrames;
    window.table = lib.mountTable(routes,{label:"Places",columns:[{id:"label",label:"Place"}],
      items:[{id:"route",label:"Route",children:[{id:"shore",label:"Shore"}]},{id:"pine",label:"Pine"}],
      expanded:["route"]});
    window.changes = [];
    window.marks = [];
    window.tabs = lib.mountTabDock(dock,{adaptive:{container:document.documentElement},
      onChange:id=>changes.push(id)});
    mark.onclick = ()=>marks.push(tabs.value);
  });
}

async function panes(page) {
  const result = await page.evaluate(()=>{
    const center = el=>{
      const bounds = el.parentElement.getBoundingClientRect();
      return [bounds.x+bounds.width/2-pair.getBoundingClientRect().x,bounds.y+bounds.height/2-pair.getBoundingClientRect().y];
    };
    const compact = ()=>[layout.frames.placement,center(primary),!!companion.getClientRects().length];
    const first = compact();
    layout.update({compact:false});
    const regular = [layout.frames.placement,center(primary),center(companion)];
    const seen = new MutationObserver(()=>{}), prior = calls;
    seen.observe(pair,{attributes:true});
    for (let i=0;i<200;i++) layout.update({compact:false});
    const idle = [calls-prior,seen.takeRecords().length];
    seen.disconnect();
    companion.focus();
    layout.update({compact:true});
    const restored = compact(), focus = document.activeElement.id;
    pair.dir = "rtl";
    layout.update({compact:false});
    const reversed = [center(primary),center(companion)];
    const pinned = ["horizontal","vertical"].map(axis=>{
      const small = {width:200,height:160};
      const options = {primary:{width:140,height:90},secondary:{width:130,height:80},axis};
      return frames(small,options).placement;
    });
    let rejected = false;
    try { layout.update({axis:"diagonal"}); } catch(e) { rejected = e instanceof RangeError; }
    return {first,regular,idle,restored,focus,reversed,pinned,rejected};
  });
  assert.deepEqual(result.regular,["beside",[77.5,120],[232.5,120]]);
  assert.deepEqual(result.reversed,[[232.5,120],[77.5,120]]);
  assert.deepEqual(result.restored,result.first);
  if (!baseline) {
    assert.deepEqual(result.first,["primary",[155,120],false]);
    assert.deepEqual(result.idle,[0,0]);
    assert.equal(result.focus,"primary");
    assert.deepEqual(result.pinned,["trailing overlay","bottom overlay"]);
    assert(result.rejected);
  }
  return result;
}

async function disclosure(page,activate) {
  const branch = ".gl-table-disclosure";
  const row = id=>'.gl-table-row[data-key="'+id+'"]';
  const active = ()=>page.evaluate(()=>{
    const grid = routes.querySelector("[role=treegrid]");
    return document.getElementById(grid.getAttribute("aria-activedescendant"))?.dataset.key ?? null;
  });
  const expanded = async value=>{
    assert.equal(await page.locator(branch).getAttribute("aria-expanded"),String(value));
    assert.equal(await page.locator(row("shore")).isVisible(),value);
  };
  await expanded(true);
  for (const id of ["shore","pine"]) {
    await activate(row(id));
    assert.equal(await active(),id);
    assert.equal(await page.locator(row(id)).getAttribute("aria-selected"),"true");
  }
  await activate(branch);
  await expanded(false);
  await activate(branch);
  await expanded(true);
  assert.equal(await active(),"pine");
  await activate(row("shore"));
  await activate(branch);
  const ancestor = await active();
  assert.deepEqual(await page.evaluate(()=>table.value.selection),["shore"]);
  if (!baseline) assert.equal(ancestor,"route");
  await activate(branch);
  assert.equal(await active(),"shore");
  await page.keyboard.press("ArrowLeft");
  assert.equal(await active(),"route");
  await page.keyboard.press("ArrowLeft");
  await expanded(false);
  await page.keyboard.press("ArrowRight");
  await expanded(true);
  return {selection:["shore","pine"],ancestor};
}

async function sections(page,activate,capture) {
  const selected = async id=>{
    assert.equal(await page.getByRole("tab",{selected:true}).getAttribute("id"),id);
    assert.equal(await page.getByRole("tabpanel").getAttribute("id"),id+"-panel");
  };
  for (const id of ["saved","map"]) {
    await activate("#"+id);
    await selected(id);
    await activate("#mark");
    if (id==="saved" && capture) {
      await page.waitForFunction(()=>{
        const a = saved.getBoundingClientRect(), b = tabs.indicator.getBoundingClientRect();
        return Math.abs(a.x-b.x)<.25 && Math.abs(a.width-b.width)<.25 && Math.abs(tabs.lift)<.01;
      });
      await page.locator("#dock").screenshot({path:capture,scale:"css"});
    }
  }
  const marks = await page.evaluate(()=>marks);
  assert.deepEqual(marks,["saved","map"]);
  await page.locator("#map").focus();
  await page.keyboard.press("ArrowRight");
  await selected("saved");
  await page.evaluate(()=>tabs.update({hiddenSections:["library"]}));
  await selected("map");
  assert.equal(await page.evaluate(()=>tabs.selection),"saved");
  await page.evaluate(()=>tabs.update({hiddenSections:[],order:["recent"]}));
  await selected("saved");
  const fallback = await page.evaluate(()=>{
    edit.focus();
    tabs.update({hiddenSections:["library","explore"]});
    return [document.activeElement.id,tabs.selection,tabs.placement];
  });
  if (!baseline) assert.deepEqual(fallback,["mark","saved","expanded"]);
  await page.evaluate(()=>{
    tabs.update({hiddenSections:[],minimized:true});
    dock.dir="rtl";
  });
  assert.equal(await page.evaluate(()=>tabs.placement),"inline");
  await selected("saved");
  await page.locator("#map").focus();
  await page.keyboard.press("ArrowLeft");
  await selected("recent");
  await page.keyboard.press("End");
  await selected("saved");
  await page.keyboard.press("Home");
  await selected("map");
  await page.evaluate(()=>{
    dock.dir="ltr";
    tabs.update({order:[],minimized:false});
  });
  return {marks,fallback};
}

async function motion(page,touch) {
  const settle = id=>page.waitForFunction(id=>{
    const a = document.getElementById(id).getBoundingClientRect(), b = tabs.indicator.getBoundingClientRect();
    return tabs.value===id && Math.abs(a.x-b.x)<.25 && Math.abs(a.width-b.width)<.25 &&
      Math.abs(tabs.lift)<.01 && !dock.hasAttribute("data-gl-pressed");
  },id);
  await settle("map");
  const point = async id=>{
    const {x,y,width,height} = await page.locator("#"+id).boundingBox();
    assert(width>=44 && height>=44);
    return {x:x+width/2,y:y+height/2,id:1};
  };
  const map = await point("map"), saved = await point("saved"), recent = await point("recent");
  const session = touch && await page.context().newCDPSession(page);
  async function send(type,point) {
    if (session) return session.send("Input.dispatchTouchEvent",
      {type:"touch"+type,touchPoints:point?[point]:[]});
    if (point) await page.mouse.move(point.x,point.y);
    if (type==="Start") await page.mouse.down();
    if (type==="End") await page.mouse.up();
  }
  await page.evaluate(()=>{changes.length=0;});
  await send("Start",map);
  await page.waitForFunction(()=>tabs.lift>0 && dock.hasAttribute("data-gl-pressed"));
  // A finger pushed past the first destination meets a yielding rim.
  // The lens must never follow the full overtravel.
  const dx = Math.min(48,map.x-2);
  await send("Move",{...map,x:map.x-dx});
  await page.waitForFunction(()=>dock.hasAttribute("data-gl-tracking"));
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  const shift = await page.evaluate(()=>{
    const a = map.getBoundingClientRect(), b = tabs.indicator.getBoundingClientRect();
    return Math.abs(a.x+a.width/2-b.x-b.width/2);
  });
  assert(shift<dx,"Unbounded edge travel");
  await send("Move",recent);
  await page.waitForFunction(()=>recent.hasAttribute("data-gl-highlight"));
  await send("Move",saved);
  await page.waitForFunction(()=>saved.hasAttribute("data-gl-highlight"));
  assert.deepEqual(await page.evaluate(()=>[tabs.value,changes.length]),["map",0]);
  if (session) await send("Cancel");
  else {
    await page.evaluate(()=>tabs.update({hiddenSections:["library"]}));
    await send("End");
    await page.evaluate(()=>tabs.update({hiddenSections:[]}));
  }
  await settle("map");
  assert.deepEqual(await page.evaluate(()=>changes),[]);
  await send("Start",map);
  await send("Move",saved);
  await send("End");
  await settle("saved");
  assert.deepEqual(await page.evaluate(()=>changes),["saved"]);
  await page.emulateMedia({reducedMotion:"reduce"});
  await page.waitForFunction(()=>matchMedia("(prefers-reduced-motion: reduce)").matches);
  // Allow the media query change event to cancel the previous gesture
  // before beginning the reduced-motion pass.
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  // The new panel can move the dock. Hit the current tab rectangles.
  await send("Start",await point("saved"));
  assert.equal(await page.evaluate(()=>tabs.lift),0);
  await send("Move",await point("recent"));
  await send("End");
  await settle("recent");
  assert.deepEqual(await page.evaluate(()=>changes),["saved","recent"]);
  return {drag:session?"touch":"mouse",cancel:session?"touchCancel":"hide",reduced:true};
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    for (const {device,...profile} of profiles) {
      const page = await browser.newPage(profile);
      const errors = [];
      page.on("pageerror",error=>errors.push(error.message));
      try {
        await setup(page);
        const activate = selector=>page.locator(selector)[profile.hasTouch?"tap":"click"]();
        const controls = ["#mark",".gl-table-disclosure"];
        if (profile.hasTouch) for (const selector of controls) {
          const {width,height} = await page.locator(selector).boundingBox();
          assert(width>=44 && height>=44,selector+" "+width+"x"+height);
        }
        const arrangement = await panes(page);
        const table = await disclosure(page,activate);
        const capture = process.env.GLASSLOOM_ATLAS_CAPTURES;
        const image = capture && engine===chromium && profile.hasTouch && !baseline &&
          join(capture,device+"-"+profile.colorScheme+".png");
        const tabs = await sections(page,activate,image);
        const drag = !baseline && await motion(page,engine===chromium && profile.hasTouch);
        await page.evaluate(()=>{layout.destroy(); table.destroy(); tabs.destroy();});
        assert.deepEqual(errors,[]);
        console.log(JSON.stringify({version,browser:engine.name(),build:browser.version(),device,
          appearance:profile.colorScheme,viewport:profile.viewport,scale:profile.deviceScaleFactor,arrangement,table,tabs,drag}));
      } catch(error) {
        console.error(engine.name(),device,profile.colorScheme,errors);
        throw error;
      } finally { await page.close(); }
    }
  } finally { await browser.close(); }
}

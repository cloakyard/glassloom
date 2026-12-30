import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const matched=process.argv[3]==="--matched";
const local=process.argv[3]==="--previews" ? "immediate/previews" :
  ["--dock-repeat","--immediate-repeat"].includes(process.argv[3]) ? process.argv[3].slice(2).replace("-repeat","/repeat") :
  ["--launch","--ready","--snapshots","--dock","--immediate"].includes(process.argv[3]) ? process.argv[3].slice(2) : null;
assert.equal(process.argv.length,matched || local ? 4 : 3,
  "Usage: node site/scripts/test-webkit-startup.mjs VIEWER.html [--matched|--launch|--ready|--snapshots|--dock|--dock-repeat|--immediate|--immediate-repeat|--previews]");
const file=pathToFileURL(process.argv[2]).href;
const evidence=new URL("../../evidence/interaction/convergence/search-mobile/compact/delivery/",import.meta.url);
const comparison=local ? JSON.parse(await readFile(new URL("../"+local+"/comparison.json",evidence),"utf8")).devices : null;
const devices={phone:[1206,1440],pad:[1640,1152]};
const typedDifference={phone:"6 × 63 px difference at (198, 123)",pad:"4 × 42 px difference at (1176, 42)"};
const launches=["expansion","submission"];
const states=["start","selected","editing","typed"];
const reports={before:{},after:{}};
for (const side of Object.keys(reports)) for (const device of Object.keys(devices)) {
  const model=device==="phone" ? "iPhone-17" : "iPad-A16";
  const pair=local==="immediate/previews" ? (side==="before"?"immediate/before":local) :
    (local || "parallel")+"/"+side;
  const path=local || matched ? "../"+pair+"/"+model+"/startup.json" : side+"/"+device+".json";
  reports[side][device]=JSON.parse(await readFile(new URL(path,evidence),"utf8"));
}

function expectedRows({trace,intervals:t},observed) {
  const elapsed=([start,end])=>end-start+" ms";
  const rows=Object.entries({
    "Renderer module":elapsed(trace.module),
    "Generated GLSL":elapsed(trace.glsl),
    "Shader source":elapsed(trace.shader),
    "Renderer and WGSL overlap":t.sourceOverlap+" ms",
    "All three overlap":Math.max(0,Math.min(trace.module[1],trace.shader[1],trace.glsl[1])-
      Math.max(trace.module[0],trace.shader[0],trace.glsl[0]))+" ms",
    "Context to compile":t.contextToCompile+" ms",
    "Link to status":t.lastLinkToFirstStatus+" ms",
    "Frame validation":t.frameCheck+" ms",
    "Interactive to live":t.interactiveToLive+" ms",
  });
  // Preserve duplicate row labels. A late artwork poll must never mask
  // the glass program's longer wait or replace its measurements.
  if (observed) {
    const gap=observed.maxCallbackGap;
    rows.push(["Interactive to artwork context",observed.interactiveToArtContext+" ms"],
      ["Longest callback gap ("+gap.start+"–"+gap.end+" ms)",gap.duration+" ms"]);
    for (const p of observed.programs) {
      rows.push(["Link to first poll",p.linkToFirstPoll+" ms"],
        ["First poll to observed ready",p.firstPollToReady+" ms"],
        ["Time inside "+p.polls+(p.polls===1?" poll":" polls"),p.pollBusy+" ms"],
        ["Observed ready to status check",p.readyToStatus+" ms"]);
      if ("flushBusy" in p) rows.push(["Time inside flush",p.flushBusy+" ms"],
        ["Flush to next poll",p.flushToSecondPoll+" ms"]);
      rows.push(["Time inside status check",p.statusBusy+" ms"]);
    }
  }
  rows.push([t.downMinusLive<0 ? "Press before live" : "Press after live",Math.abs(t.downMinusLive)+" ms"],
    ["Lift to selected",t.upToSelected+" ms"]);
  return rows;
}

async function inspect(page) {
  return page.evaluate(async ()=>{
    const root=document.documentElement;
    const controls={};
    for (const id of ["device","launch","state"]) {
      const field=document.querySelector("select#"+id);
      controls[id]={value:field.value,options:Array.from(field.options,o=>o.value)};
    }
    const panels={};
    for (const id of ["before","after"]) {
      const panel=document.getElementById(id);
      const [img,extra]=panel.querySelectorAll("img");
      if (!img || extra) throw Error("Expected one sheet in #"+id);
      await img.decode();
      if (getComputedStyle(img).visibility!=="visible" || getComputedStyle(img).opacity==="0")
        throw Error("Hidden sheet in #"+id);
      const box=img.getBoundingClientRect(), crop=img.parentElement.getBoundingClientRect();
      const rows=Array.from(panel.querySelectorAll(".row"),row=>
        [row.querySelector("span").innerText,row.querySelector("strong").innerText]);
      panels[id]={rows,snapshot:panel.querySelector(".snapshot")?.textContent,links:Array.from(panel.querySelectorAll("h3"),h=>h.innerText).filter(s=>s.endsWith(" link")),
        samples:Array.from(panel.querySelectorAll(".sample"),sample=>[sample.dataset.fallback,
          getComputedStyle(sample.querySelector("span")).backgroundColor,sample.textContent]),
        build:panel.querySelector("code").innerText,dimensions:[img.naturalWidth,img.naturalHeight],
        width:box.width,height:box.height,cropHeight:crop.height,offset:crop.top-box.top};
    }
    return {controls,panels,width:innerWidth,overflow:root.scrollWidth-root.clientWidth,
      difference:document.querySelector("#difference")?.innerText};
  });
}

async function exercise(page,engine,width) {
  await page.setViewportSize({width,height:840});
  await page.waitForFunction(w=>innerWidth===w,width);
  for (const [device,dimensions] of Object.entries(devices)) {
    const choices=device==="pad" ? [...states,"outside","returned"] : [...states,"returned"];
    await page.selectOption("#device",device);
    for (const launch of launches) {
      await page.selectOption("#launch",launch);
      for (const [index,state] of choices.entries()) {
        await page.selectOption("#state",state);
        const key=[engine,width,device,launch,state].join(" ");
        const result=await inspect(page);
        assert.equal(result.width,width,key);
        assert.ok(result.overflow<=0,key+" overflows by "+result.overflow+"px");
        const box=comparison?.[device].pixelBounds[state];
        const expected=local ? (box ? (box[2]-box[0])+" × "+(box[3]-box[1])+" px difference at ("+box[0]+", "+box[1]+")" :
          "Identical pixels") : state==="typed" ? typedDifference[device] :
          matched && device==="phone" && state==="editing" ? "6 × 63 px difference at (144, 123)" : "Identical pixels";
        assert.equal(result.difference,expected,key);
        assert.deepEqual(result.controls,{
          device:{value:device,options:Object.keys(devices)},
          launch:{value:launch,options:launches},
          state:{value:state,options:choices},
        },key);
        for (const [side,sheet] of Object.entries(result.panels)) {
          const label=key+" "+side;
          assert.deepEqual(sheet.dimensions,dimensions,label);
          // The full sheet stays decoded. Each selection must expose
          // exactly its own row at both the narrow and wide scale.
          const row=sheet.height/choices.length;
          assert.ok(sheet.width>0 && row>0 && Math.abs(sheet.cropHeight-row)<=1,label+" wrong crop");
          assert.ok(Math.abs(sheet.offset-index*row)<=1,label+" wrong row");
          const report=reports[side][device];
          const endpoints=comparison?.[device].restSamples[side];
          const samples=endpoints && launch==="expansion" ? ["start","returned"].map(id=>{
            const {fallbackColor,medianRGB}=endpoints[id];
            const label=id==="start"?"Opening":"Return";
            const rgb=medianRGB.join(", ");
            return [String(fallbackColor),"rgb("+rgb+")",label+" · "+
              (fallbackColor?"Solid fallback":"Outside fallback range")+" · RGB "+rgb];
          }) : [];
          assert.deepEqual(sheet.samples,samples,label+" Search pixels");
          if(report.snapshots && launch==="expansion"){
            const [a,b]=report.snapshots[state].relativeToLiveMs;
            const text=b<0 ? (-b)+" to "+(-a)+" ms before" : a>0 ? a+" to "+b+" ms after" : "across";
            assert.ok(sheet.snapshot?.includes(text+" the page’s live mark"),label+" wrong screenshot interval");
          }else assert.equal(sheet.snapshot,undefined,label+" unexpected screenshot interval");
          assert.equal(sheet.build,report.package+" · "+report.runtime,label);
          assert.deepEqual(sheet.links,local ? ["Glass link","Artwork link"] : [],label);
          assert.deepEqual(sheet.rows,expectedRows(report[launch],comparison?.[device][launch].observed[side]),label);
        }
      }
    }
  }
  // A tablet-only selection cannot survive the switch back to iPhone.
  await page.selectOption("#state","outside");
  await page.selectOption("#device","phone");
  assert.equal(await page.inputValue("#state"),"start");
}

for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({offline:true,viewport:{width:320,height:840}});
    const errors=[],requests=[];
    page.on("pageerror",error=>errors.push(error.message));
    page.on("console",message=>{if (message.type()==="error") errors.push(message.text().slice(0,300));});
    // Firefox may omit the request for the local document itself.
    page.on("request",request=>{if (request.url()!==file) requests.push(request.url().slice(0,160));});
    await page.goto(file);
    page.setDefaultTimeout(6000);
    const {controls}=await inspect(page);
    assert.deepEqual([controls.device.value,controls.launch.value,controls.state.value],
      ["phone","expansion","start"],engine.name()+" defaults");
    for (const width of [320,1100]) await exercise(page,engine.name(),width);
    assert.equal(page.url(),file);
    assert.deepEqual(requests,[],engine.name()+" requested external assets");
    assert.deepEqual(errors,[],engine.name()+" browser errors");
    console.log(engine.name(),browser.version(),"verified both offline launch reports and all sheet crops at 320 and 1100 px");
  } finally { await browser.close(); }
}

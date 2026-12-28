// node site/scripts/view-motion.mjs target/inspect/matrix.json target/inspect/motion.html
import {createHash} from "node:crypto";
import {readFile,realpath,stat,writeFile} from "node:fs/promises";
import {dirname,extname,isAbsolute,join,relative,resolve,sep} from "node:path";
import {fileURLToPath} from "node:url";
import {playerScenes} from "./inspect/player-scene.mjs";

const root = fileURLToPath(new URL("../../",import.meta.url));
const base = resolve(root,"target/inspect");
const names = ["light","dark","detail"];
const columns = ["ms","center","centerY","width","height","lift","lensX","lensY","lensWidth","lensHeight",
  "lensLift","centerSpeed","widthSpeed","value","pending"];
const metrics = ["stretchPx","overshootPx","compressionPx","overtravelPx","settleMs","maxLensErrorPx"];
const finite = n=>Number.isFinite(n) && Math.abs(n)<1e7;
function check(ok) {
  if (!ok) throw new Error("Invalid motion matrix, frame or path");
}

async function local(name,extension,write=false) {
  check(typeof name==="string" && extname(name)===extension && !name.split(sep).includes(".."));
  const path = resolve(root,name), rel = relative(base,path);
  check(rel && !isAbsolute(rel) && rel!==".." && !rel.startsWith(".."+sep));
  const source = write ? dirname(path) : path;
  check(await realpath(source)===source);
  if (!write) {
    const file = await stat(path);
    check(file.isFile() && file.size<=64*1024*1024);
  }
  return path;
}

function review(report) {
  const {schema,phase,scene,scenario,settings,status,failures,observations:o,backend,session,generation} = report;
  check(schema===1 && phase==="matrix" && settings?.matrix===true && typeof scene==="string" && settings.scene===scene &&
    settings.scenario===scenario && Object.hasOwn(playerScenes,scene) && playerScenes[scene].scenarios.includes(scenario));
  check(typeof session==="string" && /^session-[\w-]+$/.test(session) && Number.isSafeInteger(generation) && generation>0);
  check(Array.isArray(failures) && failures.length<=512 && status===(failures.length ? "failed" : "passed"));
  check(["WebGPU","WebGL 2","Solid"].includes(backend) && ["hardware","software"].includes(settings.adapter));
  check(["frames","always","failure"].includes(settings.capture) && o?.clock==="virtual" &&
    [60,120].includes(o.hz) && o.hz===settings.hz && JSON.stringify(o.columns)===JSON.stringify(columns));
  const {width,height} = settings.viewport;
  check([width,height].every(n=>Number.isInteger(n) && n>0 && n<=2560) &&
    [1,2,3].includes(settings.scale) && width*height*settings.scale**2<=10000000);
  const {trajectory,backgrounds} = o;
  check(Array.isArray(trajectory) && trajectory.length>0 && trajectory.length<=360);
  for (const [index,row] of trajectory.entries()) {
    check(Array.isArray(row) && row.length===columns.length && Math.abs(row[0]-(index+1)*1000/o.hz)<.001);
    check(row.every((n,i)=>finite(n) || (i>=6 && i<=10 && n===null) ||
      (i===13 && (n===null || typeof n==="boolean"))));
  }
  check(Array.isArray(backgrounds) && backgrounds.length===3);
  let points;
  const profiles = backgrounds.map((profile,i)=>{
    const {background,checkpoints,measuredCadence} = profile;
    check(background===names[i] && Array.isArray(checkpoints) && checkpoints.length>=2 && checkpoints.length<=12);
    const timeline = checkpoints.map(({phase,ms},i)=>{
      check(typeof phase==="string" && /^[a-z-]{1,24}$/.test(phase) && finite(ms) && (!i || ms>checkpoints[i-1].ms));
      return {phase,ms};
    });
    check(timeline[0].ms===0 && timeline[0].phase==="initial" && timeline.at(-1).phase==="final" &&
      new Set(timeline.map(c=>c.phase)).size===timeline.length && timeline.at(-1).ms===trajectory.at(-1)[0]);
    points ??= timeline;
    check(JSON.stringify(points)===JSON.stringify(timeline));
    const values = [...metrics.map(k=>profile[k]),measuredCadence?.p50Ms ?? null,measuredCadence?.p95Ms ?? null];
    check(values.every((n,j)=>(finite(n) && n>=0) ||
      (status==="failed" && n===null && (j===4 || j>=6))));
    return values;
  });
  const first = backgrounds[0].checkpoints[0];
  const start = [0,first.center,first.centerY,first.width,first.height,first.lift];
  check(start.every(finite));
  for (const key of ["center","centerY","width","height","lift"]) {
    const value = first.material?.[key] ?? null;
    check(value===null || finite(value));
    start.push(value);
  }
  const issues = failures.map(({name,actual})=>{
    check(typeof name==="string" && /^(light|dark|detail)\.[\w.-]{1,96}$/.test(name));
    const tick = actual?.first?.ms ?? actual?.firstMs ?? null;
    check(tick===null || finite(tick) && tick>=0 && tick<=trajectory.at(-1)[0]);
    const fields = actual?.first?.fields ?? [];
    check(Array.isArray(fields) && fields.length<=columns.length && fields.every(k=>columns.includes(k) || k==="missing"));
    const field = columns.indexOf(fields[0]);
    const a = actual?.first?.reference?.[field], b = actual?.first?.observed?.[field];
    const delta = finite(a) && finite(b) ? [a,b] : null;
    return {name,tick,fields,delta};
  });
  const phases = settings.capture==="frames" ? points : points.slice(-1);
  return {control:playerScenes[scene].name,scenario,backend,adapter:settings.adapter,hz:o.hz,
    width,height,phases,profiles,issues,rows:[start,...trajectory]};
}

async function images(report,{phases,width,height}) {
  const {artifacts,session,generation,settings:{scale}} = report;
  check(Array.isArray(artifacts) && artifacts.length===phases.length*3);
  const stages = new Map(artifacts.map(frame=>[frame.stage,frame]));
  const output = [];
  let total = 0;
  for (const point of phases) {
    const pictures = [];
    for (const name of names) {
      const stage = name+"-"+point.phase, frame = stages.get(stage);
      check(frame?.path===join("target","inspect",session,String(generation),"matrix",stage+".png") &&
        frame.width===width*scale && frame.height===height*scale);
      const bytes = await readFile(await local(frame.path,".png"));
      total += bytes.length;
      check(total<=128*1024*1024 && bytes.length>=45 && bytes.subarray(0,8).toString("hex")==="89504e470d0a1a0a" &&
        bytes.toString("ascii",12,16)==="IHDR" && bytes.readUInt32BE(16)===frame.width && bytes.readUInt32BE(20)===frame.height &&
        bytes.subarray(-12).toString("hex")==="0000000049454e44ae426082" &&
        createHash("sha256").update(bytes).digest("hex")===frame.sha256);
      pictures.push(bytes.toString("base64"));
    }
    output.push(pictures);
  }
  return output;
}

function viewer() {
  const byId = id=>document.getElementById(id);
  const set = (id,text)=>{ byId(id).textContent=text; };
  const item = (parent,tag,text)=>{
    const el=document.createElement(tag);
    el.textContent=text;
    parent.append(el);
    return el;
  };
  const {control,scenario,hz,backend,adapter,width,height,profiles,phases,rows,pictures,issues} =
    JSON.parse(byId("report").textContent);
  const title = text=>text[0].toUpperCase()+text.slice(1).replaceAll("-"," ");
  const fmt = n=>String(Math.round(n*1000)/1000);
  const names = ["Light","Dark","Detail"];
  const tick=byId("tick"), stage=byId("stage"), metric=byId("metric");
  const screens = Array.from(document.images);
  const end = rows.length-1;
  const find = ms=>Math.round(ms*hz/1000);
  const device = backend==="Solid" ? backend : backend+" · "+(adapter==="hardware" ? "Hardware" : "SwiftShader");
  const action = {"stretch-return":"Stretch and return",regrip:"Release and regrip","drag-on":"Drag to turn on",
    "drag-cancel":"Drag and cancel","press-exit":"Press, exit and return","triple-tap":"Three rapid taps"};
  set("heading",control+" · "+action[scenario]);
  set("context",device+" · Synthetic touch · "+hz+" Hz simulation");
  set("status",issues.length ? issues.length+" failed check"+(issues.length===1 ? "" : "s") : "Checks passed");
  byId("status").classList.toggle("warning",!!issues.length);
  for (const issue of issues) {
    const {name,tick:ms,fields,delta}=issue;
    const caption = name+(fields.length ? " · "+fields.join(", ") : "")+
      (delta ? " · Light "+fmt(delta[0])+" → "+title(name.split(".")[0])+" "+fmt(delta[1]) : "");
    if (ms==null) item(byId("issues"),"span",caption);
    else item(byId("issues"),"button",caption+" at "+fmt(ms)+" ms").onclick=()=>{
      const code = new Map([["center",1],["lensX",1],["width",3],["lensWidth",3],
        ["height",4],["lensHeight",4],["lift",5],["lensLift",5]]).get(fields[0]);
      if (code) metric.value=code;
      tick.value=find(ms);
      plot();
    };
  }
  const labels = scenario==="triple-tap" ? {pickup:"First tap",second:"Second tap",held:"Third tap"} : {};
  for (const [i,{phase,ms}] of phases.entries())
    item(stage,"option",(Object.hasOwn(labels,phase) ? labels[phase] : title(phase))+" · "+fmt(ms)+" ms").value=i;
  for (const [i,values] of profiles.entries()) {
    const tr = item(byId("metrics"),"tr","");
    item(tr,"th",names[i]).scope="row";
    for (const [j,value] of values.entries()) {
      const text=value===null ? (j===4 ? "Unsettled" : "Unavailable") : fmt(value)+(j===4 || j>=6 ? " ms" : " px");
      const cell=item(tr,"td",text);
      cell.dataset.label=byId("labels").children[j+1].textContent;
    }
  }
  function frameSize() {
    const full=byId("full").checked;
    const w=full ? width : Math.min(width,364), h=full ? height : Math.min(height,246);
    for (const img of screens) {
      img.parentElement.style.aspectRatio=w+"/"+h;
      img.style.width=width/w*100+"%";
    }
  }
  let showing;
  function show(index) {
    tick.value=index;
    const row=rows[index], ms=row[0], k=Number(metric.value);
    const unit=k===5 ? "" : " px";
    const closest=phases.reduce((best,p,i)=>Math.abs(p.ms-ms)<Math.abs(phases[best].ms-ms) ? i : best,0);
    if (closest!==showing) {
      showing=closest;
      stage.value=closest;
      for (const [i,image] of screens.entries()) {
        image.alt=names[i]+" background at "+fmt(phases[closest].ms)+" ms";
        image.src="data:image/png;base64,"+pictures[closest][i];
      }
    }
    // Matrix rows round to a microsecond. Checkpoints retain their exact
    // virtual timestamp, including repeating fractions at 60 and 120 Hz.
    set("capture",fmt(phases[closest].ms)===fmt(ms) ? "Capture" : phases.length===1 ? "Final capture" : "Nearest capture");
    set("time",fmt(ms)+" ms");
    tick.setAttribute("aria-valuetext",fmt(ms)+" milliseconds");
    set("face",fmt(row[k])+unit);
    set("lens",row[k+5]==null ? "—" : fmt(row[k+5])+unit);
    byId("cursor").style.left=index/end*100+"%";
  }
  function plot() {
    const k=Number(metric.value);
    const values=rows.flatMap(row=>[row[k],row[k+5]]).filter(Number.isFinite);
    const min=Math.min(...values), max=Math.max(...values);
    for (const [id,key] of [["shape",k],["optic",k+5]]) {
      let path="", pen="M";
      for (const [i,row] of rows.entries()) {
        const n=row[key];
        if (n==null) { pen="M"; continue; }
        const y=max===min ? 50 : 92-(n-min)/(max-min)*84;
        path+=pen+fmt(i/end*1000)+" "+fmt(y);
        pen="L";
      }
      byId(id).setAttribute("d",path);
    }
    show(Number(tick.value));
  }
  tick.max=end;
  tick.value=find(issues.find(i=>i.tick!=null)?.tick ?? phases.find(p=>p.phase==="held")?.ms ?? phases[0].ms);
  tick.oninput=()=>show(Number(tick.value));
  stage.onchange=()=>show(find(phases[Number(stage.value)].ms));
  metric.onchange=plot;
  byId("full").onchange=frameSize;
  byId("chart").onclick=event=>{
    const box=byId("chart").getBoundingClientRect();
    show(Math.round(Math.max(0,Math.min(1,(event.clientX-box.x)/box.width))*end));
  };
  set("end",fmt(rows.at(-1)[0])+" ms");
  frameSize();
  plot();
}

const css = `
:root{color-scheme:light dark;--wash:light-dark(#f2f5fa,#11151c);--paper:light-dark(#fff,#20252e);
 --ink:light-dark(#141c2a,#f6f8ff);--quiet:light-dark(#526078,#bfcbdf);--line:light-dark(#dae2ee,#3b4451);
 --blue:light-dark(#005bc7,#83c3ff);--orange:light-dark(#ae4609,#ffae62);
 font:15px/1.42 system-ui,sans-serif;font-variant-numeric:tabular-nums;background:var(--wash);color:var(--ink)}
*{box-sizing:border-box}body,figure,h1,h2,p{margin:0}main,.bar{width:min(1140px,94%);margin:auto}
.bar,.row,.key,figcaption,label{display:flex;align-items:center;flex-wrap:wrap;gap:8px 16px}
.bar,.row{justify-content:space-between}
header{background:color-mix(in srgb,var(--paper) 86%,transparent);backdrop-filter:blur(20px);border-bottom:1px solid var(--line)}
.bar{padding:12px 0;font-size:17px;letter-spacing:-.035em}
#status{border-radius:20px;padding:6px 13px;font-size:13px;font-weight:600;letter-spacing:0;
 color:light-dark(#075c44,#97f6d8);background:light-dark(#d6f5e7,#104c3a)}
#status.warning,#issues>*{color:var(--orange);background:light-dark(#fff0df,#442d18)}
#issues{display:flex;flex-wrap:wrap;gap:8px}#issues>*{margin-bottom:14px;overflow-wrap:anywhere;padding:10px 14px;border-radius:14px}
h1{font-size:clamp(21px,2.4vw,30px);letter-spacing:-.04em}h2{font-size:17px;letter-spacing:-.025em}
.intro{margin:20px 0 14px}p,label,small{font-size:13px;color:var(--quiet)}label{min-height:44px;gap:7px;font-weight:500}
select,input,button{font:inherit;color:var(--ink);accent-color:var(--blue);cursor:pointer;margin:0;min-width:0}
select,button{font-size:14px;font-weight:550;padding:8px 13px;border:1px solid var(--line);border-radius:22px;background:var(--paper);min-height:44px}
input[type=checkbox]{width:18px;height:18px}
:focus-visible{outline:3px solid var(--blue);outline-offset:2px}
#frames{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
figure>div{overflow:hidden;position:relative;border-radius:20px;box-shadow:0 3px 14px #10203c12,inset 0 0 0 1px var(--line)}
img{display:block;position:absolute;left:50%;top:50%;transform:translate(-50%,-50%)}
figcaption{justify-content:center;font-weight:600;font-size:14px;margin-top:7px}
section{margin:16px 0;background:var(--paper);border:1px solid var(--line);border-radius:22px;padding:16px 22px}
.key{gap:10px 20px;font-size:14px}.face{color:var(--blue)}.lens{color:var(--orange)}
.key span::before{content:"";display:inline-block;width:18px;border-top:3px solid;vertical-align:middle;margin-right:6px}
.key .lens::before{border-top-style:dashed}#time{font-size:18px;letter-spacing:-.03em;font-weight:650}
#chart{height:94px;margin:10px 8px 0;position:relative;cursor:crosshair;
 background:linear-gradient(90deg,var(--line) 1px,transparent 1px) 0 0/10% 100%,linear-gradient(var(--line) 1px,transparent 1px) 0 0/100% 50%;
 box-shadow:inset -1px -1px var(--line)}
svg{width:100%;height:100%}path{fill:none;vector-effect:non-scaling-stroke;stroke:currentColor;stroke-width:4;stroke-linejoin:round}
#optic{stroke-width:2;stroke-dasharray:6 5}
#cursor{position:absolute;inset:0 auto 0 0;border-left:2px solid var(--ink);pointer-events:none;transform:translateX(-1px)}
#tick{display:block;width:100%;height:44px}.axis{font-size:13px;color:var(--quiet);margin-top:-4px}
table{width:100%;border-collapse:collapse;margin:10px 0;font-size:14px}td,th{text-align:right;padding:8px 2px;border-bottom:1px solid var(--line)}
tr:last-child td,tr:last-child th[scope=row]{border-bottom:none}th:first-child{text-align:left}thead th{font-weight:500;color:var(--quiet);font-size:13px}
@media(max-width:900px){section{padding:14px}#frames{gap:9px}table{display:block}thead{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
 tbody{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}tr{display:grid}td,th{font-size:13px}
 td{display:flex;flex-wrap:wrap;justify-content:space-between;gap:5px}td::before{content:attr(data-label);color:var(--quiet)}}
@media(max-width:630px){.intro{margin-top:12px}.bar{font-size:15px}#frames{grid-template-columns:1fr}
 figure>div{border-radius:16px}figcaption{margin:4px 0}figure{position:relative}section{border-radius:16px}label{font-size:12px}
 .key{gap:9px 13px;font-size:13px}.axis{font-size:11px}.axis span{max-width:52%;text-align:center}
 tbody{grid-template-columns:1fr}tr:last-child td{border-bottom:1px solid var(--line)}td,th{padding:5px 2px}}
`;

function html(data) {
  // Only the fixed application script is executable. Render the projected
  // report through text nodes and verified PNG data URLs.
  const json=JSON.stringify(data).replace(/[<>&\u2028\u2029]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
  const script="("+viewer.toString()+")()";
  const hash=createHash("sha256").update(script).digest("base64");
  return `<!doctype html><html lang="en"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'sha256-${hash}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Glassloom · Motion inspector</title><style>${css}</style>
<header><div class="bar"><strong>Glassloom · Motion inspector</strong><span id="status"></span></div></header>
<main>
<div class="row intro"><div><h1 id="heading"></h1><p id="context"></p></div>
<div class="row"><label><input id="full" type="checkbox">Full frame</label>
<label><span id="capture"></span><select id="stage"></select></label></div></div>
<div id="issues"></div>
<div id="frames">
<figure><div><img alt="Light"></div><figcaption>Light</figcaption></figure>
<figure><div><img alt="Dark"></div><figcaption>Dark</figcaption></figure>
<figure><div><img alt="Detail"></div><figcaption>Detail</figcaption></figure>
</div>
<section>
<div class="row"><div class="row"><h2>Motion</h2><select id="metric" aria-label="Measurement">
<option value="3">Width</option><option value="1">Horizontal center</option><option value="4">Height</option><option value="5">Lift</option>
</select></div><div class="key"><span class="face">Control <b id="face"></b></span><span class="lens">Lens <b id="lens"></b></span></div>
<output for="tick" id="time"></output></div>
<div id="chart"><svg viewBox="0 0 1000 100" preserveAspectRatio="none" aria-hidden="true"><path class="face" id="shape"/><path class="lens" id="optic"/></svg><div id="cursor"></div></div>
<input id="tick" type="range" min="0" step="1" aria-label="Simulation time">
<div class="row axis"><small>0 ms</small><span>Light reference · Simulated time</span><small id="end"></small></div>
</section>
<section><h2>Background comparison</h2>
<table><thead><tr id="labels"><th>Backdrop</th><th>Stretch</th><th>Overshoot</th><th>Compression</th><th>Overtravel</th><th>Settle</th><th>Lens error</th><th>Median</th><th>95th percentile</th></tr></thead><tbody id="metrics"></tbody></table>
<p>Distances use CSS pixels. Settle time starts at release. Median and 95th percentile measure browser callback intervals within each segment. Display presentation timing is unverified.</p>
</section></main>
<script type="application/json" id="report">${json}</script><script>${script}</script></html>`;
}

export async function renderMotion(input,output) {
  const report=JSON.parse(await readFile(await local(input,".json"),"utf8"));
  const data=review(report);
  const path=await local(output,".html",true);
  data.pictures=await images(report,data);
  await writeFile(path,html(data),{flag:"wx",mode:0o600});
}

if (import.meta.main) {
  if (process.argv.length!==4) {
    console.error("Usage: node site/scripts/view-motion.mjs REPORT.json OUTPUT.html");
    process.exitCode=2;
  } else {
    try { await renderMotion(process.argv[2],process.argv[3]); }
    catch {
      console.error("Use a local motion matrix with PNG captures and a new output path inside target/inspect.");
      process.exitCode=1;
    }
  }
}

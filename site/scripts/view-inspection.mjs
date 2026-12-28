// node site/scripts/view-inspection.mjs target/inspect/report.json target/inspect/view.html
import {createHash} from "node:crypto";
import {readFile,realpath,stat,writeFile} from "node:fs/promises";
import {dirname,extname,isAbsolute,join,relative,resolve,sep} from "node:path";
import {fileURLToPath} from "node:url";

const root = fileURLToPath(new URL("../../",import.meta.url));
const base = resolve(root,"target/inspect");
const digest = data=>createHash("sha256").update(data).digest("hex");
function check(ok) {
  if (!ok) throw new Error("Invalid inspection report, frame or path");
}

async function local(name,extension,write=false) {
  check(typeof name==="string" && name && extname(name)===extension);
  const path = resolve(root,name), rel = relative(base,path);
  check(rel && !isAbsolute(rel) && rel!==".." && !rel.startsWith(".."+sep));
  // Reject symlinks anywhere below the repository, including target itself.
  const source = write ? dirname(path) : path;
  check(await realpath(source)===source);
  if (!write) {
    const file = await stat(path);
    check(file.isFile() && file.size<=64*1024*1024);
  }
  return path;
}

function viewer() {
  const get = id=>document.getElementById(id);
  const {status,scene,tree,hits} = JSON.parse(get("report").textContent);
  const {nodes,viewport:{width,height}} = tree;
  const byId = new Map(nodes.map(n=>[n.id,n]));
  const rows = new Map(), depth = new Map();
  const set = (id,text)=>{ get(id).textContent = text; };
  const item = (parent,tag,text)=>{
    const el = document.createElement(tag);
    el.textContent = text;
    parent.append(el);
    return el;
  };
  const round = n=>Math.round(n*10)/10;
  const label = n=>/^n\d+$/.test(n.id) ? n.tag+" · "+n.id : n.id;
  let current, active;
  set("scene",scene);
  set("size",width+" × "+height+" CSS px");
  set("status",status==="passed" ? "Passed" : "Failed");
  get("status").classList.toggle("warning",status==="failed");
  get("frame").style.setProperty("--ratio",width/height);
  get("bounds").addEventListener("change",()=>get("frame").classList.toggle("plain",!get("bounds").checked));
  set("count",nodes.length);
  for (const n of nodes) {
    const level = n.parent ? depth.get(n.parent)+1 : 0;
    depth.set(n.id,level);
    const row = item(get("tree"),"button","");
    row.style.paddingLeft = 10+Math.min(7,level)*11+"px";
    item(row,"span",label(n));
    item(row,"small",n.hidden ? "hidden" : n.role==="generic" ? "" : n.role);
    row.classList.toggle("muted",n.hidden);
    row.addEventListener("click",()=>select(n));
    rows.set(n.id,row);
  }
  get("filter").addEventListener("input",()=>{
    const query = get("filter").value.trim().toLowerCase();
    for (const n of nodes) rows.get(n.id).hidden = ![n.id,n.role,n.tag].join(" ").toLowerCase().includes(query);
  });

  function box(el,rect) {
    el.hidden = !rect;
    if (!rect) return;
    el.style.left = rect.x/width*100+"%";
    el.style.top = rect.y/height*100+"%";
    el.style.width = rect.width/width*100+"%";
    el.style.height = rect.height/height*100+"%";
  }
  function select(node,follow=true) {
    if (current) rows.get(current.id).removeAttribute("aria-current");
    current = node;
    if (!node) {
      box(get("outline"),null);
      set("selected","Target unavailable");
      get("properties").replaceChildren();
      return;
    }
    const row = rows.get(node.id);
    row.setAttribute("aria-current","true");
    if (row.hidden) {
      get("filter").value = "";
      get("filter").dispatchEvent(new Event("input"));
    }
    const tree = get("tree");
    if (row.offsetTop<tree.scrollTop || row.offsetTop+row.offsetHeight>tree.scrollTop+tree.clientHeight)
      tree.scrollTop = row.offsetTop-tree.clientHeight/2;
    box(get("outline"),node.hidden ? null : node.rect);
    set("selected",node.id);
    const {x,y,width:w,height:h} = node.rect;
    const flags = ["hidden","clipped","focused","disabled","inert","checked","selected","expanded","pressed"].filter(k=>node[k]);
    if (node.readOnly) flags.push("read only");
    if (node.ariaHidden) flags.push("ARIA hidden");
    get("properties").replaceChildren();
    for (const [key,value] of [
      ["Element",node.tag===node.role ? node.tag : node.tag+" · "+node.role],
      ["Origin",round(x)+", "+round(y)],["Size",round(w)+" × "+round(h)],
      ["Pointer events",node.pointerEvents],["Opacity",round(node.opacity*100)+"%"],["Z index",node.zIndex ?? "auto"],
      ["Background",node.transparentBackground ? "transparent" : "painted"],
      ["State",flags.join(", ") || (node.visible ? "visible" : "not visible")],["Actions",node.actions.join(", ") || "—"]
    ]) {
      item(get("properties"),"dt",key);
      item(get("properties"),"dd",value);
    }
    if (follow) {
      const hit = hits.find(h=>h.target===node.id && !h.reachable) ?? hits.find(h=>h.target===node.id);
      if (hit && hit!==active) showHit(hit);
    }
  }

  function showHit(hit) {
    active = hit;
    get("checks").value = String(hits.indexOf(hit));
    const blocker = byId.get(hit.interceptedBy);
    box(get("blocker"),blocker?.rect);
    const point = hit.point;
    const marker = get("marker");
    marker.hidden = !point;
    if (point) {
      marker.style.left = point.x/width*100+"%";
      marker.style.top = point.y/height*100+"%";
    }
    set("result",blocker ? "Blocked by "+blocker.id : hit.reachable ? "Reachable" : hit.reason.replaceAll("-"," "));
    get("result").classList.toggle("warning",!hit.reachable);
    set("point",point ? "At "+round(point.x)+", "+round(point.y) : "");
    const stack = get("stack");
    stack.replaceChildren();
    for (const id of hit.stack) {
      const n = byId.get(id);
      const button = item(stack,"button","");
      item(button,"span",label(n));
      const blocked = id===hit.interceptedBy;
      const obstruction = n.zIndex==null ? "blocker" : "blocker · z "+n.zIndex;
      item(button,"small",blocked ? obstruction : id===hit.target ? "target" : id===hit.actual ? "front" : n.tag);
      button.classList.toggle("warning",blocked);
      button.classList.toggle("target",id===hit.target);
      button.addEventListener("click",()=>select(n,false));
    }
  }
  for (const [index,hit] of hits.entries())
    item(get("checks"),"option",hit.sample ? hit.target+" · "+hit.sample+(hit.reachable ? "" : " · failed")
      : hit.target ?? "Missing target").value = String(index);
  get("checks").addEventListener("change",()=>{
    const hit = hits[Number(get("checks").value)];
    showHit(hit);
    select(byId.get(hit.target),false);
  });
  get("diagnosis").hidden = !hits.length;
  const initial = hits.find(h=>!h.reachable) ?? hits[0];
  if (initial) showHit(initial);
  select(initial ? byId.get(initial.target) : nodes.find(n=>n.visible && n.actions.length) ?? nodes[0],false);
}

const css = `
:root{color-scheme:light dark;--paper:light-dark(#fff,#202329);--ink:light-dark(#181d27,#fafbff);--quiet:light-dark(#566274,#b6becb);
 --line:light-dark(#d8e0e8,#3e444f);--accent:light-dark(#005fc7,#81c1ff);--water:light-dark(#e3f0ff,#173858);
 --amber:light-dark(#8a3600,#ffb974);--peach:light-dark(#ffecd9,#512e14);--wash:light-dark(#f1f5fa,#12151c);
 font:15px/1.4 system-ui,sans-serif;color:var(--ink);background:var(--wash)}
*{box-sizing:border-box}body,h1,h2,h3,dl,dd{margin:0}button,input,select{font:inherit;color:inherit}
[hidden]{display:none!important}
header{display:flex;align-items:center;gap:16px;padding:12px 22px;min-height:68px;border-bottom:1px solid var(--line);
 background:color-mix(in srgb,var(--paper) 86%,transparent);backdrop-filter:blur(20px)}
h1{font-size:18px;letter-spacing:-.04em;white-space:nowrap}
#scene{color:var(--quiet);border-left:1px solid var(--line);padding-left:16px;overflow-wrap:anywhere}
#status,#result{font-size:13px;font-weight:650;color:light-dark(#00634c,#8ef6cd);background:light-dark(#ddf6ea,#13483a);
 border-radius:22px;padding:6px 12px;overflow-wrap:anywhere;display:inline-block}
#status{margin-left:auto} main{display:grid;grid-template-columns:minmax(238px,22%) 1fr minmax(266px,23%);height:calc(100dvh - 68px)}
aside,section{background:var(--paper);padding:18px;min-width:0}
aside{display:flex;flex-direction:column;border-right:1px solid var(--line);min-height:0}
section{border-left:1px solid var(--line);overflow:auto}
h2{font-size:17px;letter-spacing:-.035em;display:flex;justify-content:space-between;align-items:center;gap:8px;overflow-wrap:anywhere}
h3{font-size:13px;color:var(--quiet);font-weight:550;margin:16px 0 6px}
small,#count,#point,dt,figcaption{font-size:13px;font-weight:450;color:var(--quiet)}
input[type=search],select{width:100%;border:1px solid var(--line);border-radius:24px;background:var(--wash);padding:9px 13px;min-height:44px;margin:14px 0}
button{display:flex;align-items:center;width:100%;min-height:44px;gap:5px;justify-content:space-between;
 padding:6px 10px;background:none;border:0;border-radius:13px;cursor:pointer;text-align:left}
button span{overflow-wrap:anywhere}button:hover{background:var(--wash)}
button[aria-current],.target{background:var(--water);color:var(--accent);font-weight:650}
button[aria-current] small,.target small,.warning small{color:inherit}
:focus-visible{outline:3px solid var(--accent);outline-offset:-3px}
#tree{overflow:auto;position:relative;flex:1}
.muted{color:var(--quiet)}
figure{margin:0;padding:28px;display:grid;grid-template-rows:1fr auto;gap:18px;place-items:center;min-width:0;
 background:radial-gradient(var(--line) .9px,transparent 1px) 0 0/16px 16px}
#frame{position:relative;width:min(100%,calc((100dvh - 186px)*var(--ratio)));aspect-ratio:var(--ratio);overflow:hidden;
 box-shadow:0 12px 42px #18295220,0 0 0 1px var(--line);background:var(--paper)}
img{display:block;width:100%;height:100%}#outline,#blocker,#marker{position:absolute;pointer-events:none}
#outline{box-shadow:inset 0 0 0 2px #007aff;outline:1px solid #fff9;background:#007aff18}
#blocker{border:2px dashed #fa7500;background:#ff99001f}
#marker{width:12px;height:12px;border:2px solid #075fda;border-radius:50%;transform:translate(-50%,-50%);box-shadow:0 0 0 1px white}
#frame.plain div{display:none}
figcaption{display:flex;align-items:center;gap:16px;padding:0 16px;border-radius:24px;background:var(--paper)}
figcaption label{display:flex;align-items:center;gap:6px;min-height:44px;cursor:pointer}
#bounds{width:17px;height:17px;accent-color:var(--accent)}
.warning{color:var(--amber)!important;background:var(--peach)!important}
#diagnosis{border-bottom:1px solid var(--line);padding-bottom:18px;margin-bottom:18px}
#point{white-space:nowrap}dl{display:grid;grid-template-columns:auto 1fr;gap:9px 10px;align-items:baseline;padding-top:12px}
dd{text-align:right;overflow-wrap:anywhere;font-size:14px;font-variant-numeric:tabular-nums}
@media(max-width:860px){main{height:auto;grid-template-columns:1fr 1fr}figure{grid-area:1/1/2/3;padding:18px}
 #frame{width:min(100%,calc(54dvh*var(--ratio)))}aside,section{max-height:72dvh;border-top:1px solid var(--line)}}
@media(max-width:560px){main{display:flex;flex-direction:column}aside{order:3;height:54dvh}section{order:2;max-height:none}
 header{padding:10px 14px;gap:9px;flex-wrap:wrap}#scene{font-size:14px}h1{font-size:16px}}
@media(prefers-contrast:more){:root{--quiet:var(--ink);--line:var(--ink)}}
`;

function html(data,png) {
  const json = JSON.stringify(data).replace(/[<>&\u2028\u2029]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
  const script = "("+viewer.toString()+")()";
  const hash = createHash("sha256").update(script).digest("base64");
  return `<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'sha256-${hash}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Glassloom · Interaction inspector</title><style>${css}</style>
<header><h1>Glassloom Inspector</h1><span id="scene"></span><span id="status"></span></header>
<main>
<aside><h2>Hierarchy <span id="count"></span></h2><input id="filter" type="search" placeholder="Filter components" aria-label="Filter components"><div id="tree"></div></aside>
<figure><div id="frame"><img alt="Captured fixture" src="data:image/png;base64,${png.toString("base64")}"><div id="outline"></div><div id="blocker" hidden></div><div id="marker" hidden></div></div>
<figcaption><span id="size"></span><label><input type="checkbox" id="bounds" checked>Bounds</label></figcaption></figure>
<section>
<div id="diagnosis"><h2>Hit test <span id="point"></span></h2><select id="checks" aria-label="Recorded target"></select>
<div id="result"></div><h3>Hit stack · Front to back</h3><div id="stack"></div></div>
<h2 id="selected"></h2><dl id="properties"></dl></section>
</main>
<script id="report" type="application/json">${json}</script><script>${script}</script></html>`;
}

export async function renderInspection(input,output) {
  const report = JSON.parse(await readFile(await local(input,".json"),"utf8"));
  const {schema,status,scene,session,tree,hits=[],artifacts} = report;
  check(schema===1 && ["passed","failed"].includes(status) && typeof scene==="string" &&
    typeof session==="string" && /^session-[\w-]+$/.test(session) && Array.isArray(hits) &&
    Array.isArray(artifacts) && artifacts.length===1 && Array.isArray(tree?.nodes) && tree.nodes.length>0);
  const {width,height} = tree.viewport;
  check([width,height].every(n=>Number.isInteger(n) && n>0 && n<=2560));
  const parents = new Map();
  for (const n of tree.nodes) {
    check(typeof n.id==="string" && n.id && !parents.has(n.id) && (n.parent===null || parents.has(n.parent)) &&
      typeof n.tag==="string" && typeof n.role==="string" && Array.isArray(n.actions) &&
      [n.rect.x,n.rect.y,n.rect.width,n.rect.height,n.opacity].every(Number.isFinite));
    parents.set(n.id,n.parent);
  }
  for (const hit of hits) {
    const missing = hit.reason==="unknown-target";
    check((hit.sample===undefined || ["center","top","right","bottom","left"].includes(hit.sample)) &&
      typeof hit.reason==="string" && hit.reachable===(hit.reason==="hit") &&
      Array.isArray(hit.stack) && hit.stack.every(id=>parents.has(id)) &&
      hit.actual===(hit.stack[0] ?? null) && hit.interceptedBy===(hit.reason==="intercepted" ? hit.actual : null) &&
      (missing ? !parents.has(hit.target) && !hit.point && !hit.actual :
        parents.has(hit.target) && [hit.point?.x,hit.point?.y].every(Number.isFinite)));
    // A child may own a real click on a button. A sibling may not.
    let owner = hit.actual;
    while (owner && owner!==hit.target) owner = parents.get(owner);
    if (hit.reachable) check(owner===hit.target);
    if (hit.reason==="intercepted") check(!owner && hit.stack.includes(hit.target));
  }
  const passed = hits.every(hit=>hit.reachable);
  check((status==="passed")===passed && (report.passed===undefined || report.passed===passed));

  // Capture numbers advance independently of reset/reload generations.
  // A frame from a different session can have a valid digest of its own.
  const [frame] = artifacts;
  const number = frame.path.split(sep).at(-2);
  check(frame.stage==="frame" && /^[1-9]\d*$/.test(number) &&
    frame.path===join("target","inspect",session,number,"frame.png") &&
    [1,2,3].some(scale=>frame.width===width*scale && frame.height===height*scale) &&
    frame.width*frame.height<=10000000);
  const png = await readFile(await local(frame.path,".png"));
  check(png.length>=45 && png.subarray(0,8).toString("hex")==="89504e470d0a1a0a" &&
    png.toString("ascii",12,16)==="IHDR" && png.subarray(-12).toString("hex")==="0000000049454e44ae426082" &&
    digest(png)===frame.sha256 &&
    png.readUInt32BE(16)===frame.width && png.readUInt32BE(20)===frame.height);
  await writeFile(await local(output,".html",true),html({scene,status,tree,hits},png),{flag:"wx",mode:0o600});
}

if (import.meta.main) {
  if (process.argv.length!==4) {
    console.error("Usage: node site/scripts/view-inspection.mjs REPORT.json OUTPUT.html");
    process.exitCode = 2;
  } else {
    try { await renderInspection(process.argv[2],process.argv[3]); }
    catch {
      console.error("Unable to create the local inspection view. Check the report, PNG, and new output path inside target/inspect.");
      process.exitCode = 1;
    }
  }
}

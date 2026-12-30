import {isDeepStrictEqual} from "node:util";
import {openScene,inspectScene,InspectionError} from "./browser.mjs";
import {playerScenes,thumbOptics} from "./player-scene.mjs";

const backgrounds = ["light","dark","detail"];
const dimensions = ["center","centerY","width","height"];
const columns = ["ms",...dimensions,"lift","lensX","lensY","lensWidth","lensHeight","lensLift",
  "centerSpeed","widthSpeed","value","pending"];
const round = value => Math.round(value*1000)/1000;
const row = f => [round(f.ms),...dimensions.map(k=>f[k]),f.lift,
  ...dimensions.map(k=>f.material ? round(f.material[k]) : null),
  f.material?.lift==null ? null : round(f.material.lift),f.centerSpeed,f.widthSpeed,f.value,f.pending];

function cadence(frames) {
  const gaps = frames.map(f=>f.interval).filter(n=>n!=null).sort((a,b)=>a-b);
  const percentile = p => gaps.length ? round(gaps[Math.ceil(gaps.length*p)-1]) : null;
  const p50Ms = percentile(.5);
  return {intervals:gaps.length,p50Ms,p95Ms:percentile(.95),maxMs:percentile(1),
    slowestAtTickMs:gaps.length ? round(frames.find(f=>f.interval===gaps.at(-1)).ms) : null,
    overTwiceMedian:gaps.filter(gap=>gap>2*p50Ms).length};
}

// Compare what the control displayed against the optical layer actually
// requested by the surface. Inactive caps can continue recoiling in CSS.
function profile({frames=[],checkpoints,input=[],hz},options,check) {
  const initial = checkpoints[0], held = checkpoints.find(p=>p.phase==="held"), final = checkpoints.at(-1);
  const release = input.at(-1);
  if (!frames.length || !held || final?.phase!=="final" || !release) {
    check("complete",false,true);
    return {frames:frames.length};
  }
  const expected = Math.round(final.ms*hz/1000);
  check("ticks",frames.length,expected);
  const button = options.scene==="player/play", slider = options.scene==="player/position";
  const role = button ? "button" : slider ? "slider" : "switch";
  const travel = button ? 0 : slider ? (initial.bounds[2]-initial.width)/2 : 22;
  let lensFrames=0, drift=0;
  const issues = new Map();
  const flag = (name,f,detail) => {
    if (!issues.has(name)) issues.set(name,{firstMs:round(f.ms),count:0,...detail});
    issues.get(name).count++;
  };
  for (const [i,f] of frames.entries()) {
    if (f.ms!==(i+1)*1000/hz) flag("clock",f);
    if (!f.hit || !f.readout || !isDeepStrictEqual(f.bounds,initial.bounds)) flag("target",f);
    if (f.visible!==(options.renderer!=="opaque")) flag("canvas",f);
    const m = f.material;
    const live = options.renderer!=="opaque" && (button || f.lift>0);
    if ((live && m?.role!==role) || (!live && m && !(m.lift>0 && m.lift<.0005))) flag("layer",f);
    if (!m) continue;
    lensFrames++;
    const distance = Math.max(...dimensions.map(k=>Math.abs(m[k]-f[k])));
    if (!(distance<=.05)) flag("lensGeometry",f);
    drift = Math.max(drift,distance);
    if (button) continue;
    if (!Number.isFinite(m.lift) || !(Math.abs(m.lift-f.lift)<=.001)) {
      flag("lensLift",f);
      continue;
    }
    // Geometry can match while a single frame goes clear or jumps in
    // zoom. Capture the first bad request even between named checkpoints.
    const expected = thumbOptics(m.lift,slider);
    for (const key of ["opacity","magnification"]) {
      if (!Number.isFinite(m[key]) || Math.abs(m[key]-expected[key])>.001)
        flag(key,f,{expected:round(expected[key]),observed:Number.isFinite(m[key]) ? round(m[key]) : null});
    }
  }
  for (const name of ["clock","target","canvas","layer","lensGeometry","lensLift"])
    check(name,issues.get(name) ?? 0,0);
  if (!button && lensFrames) for (const name of ["opacity","magnification"])
    check(name,issues.get(name) ?? 0,0);
  const released = frames.filter(f=>f.ms>release.ms);
  const moving = f=>f.pending || f.lift || dimensions.some(k=>Math.abs(f[k]-final[k])>.05);
  const settled = released[released.findLastIndex(moving)+1];
  check("settled",!!settled,true);
  const peak = fn=>round(Math.max(0,...frames.map(fn)));
  const pickup = frames.find(f=>f.lift>0 || Math.abs(f.width-initial.width)>.05);
  return {frames:frames.length,lensFrames,target:initial.bounds,maxLensErrorPx:round(drift),
    pickupMs:pickup ? round(pickup.ms) : null,
    stretchPx:peak(f=>f.width-initial.width),overshootPx:peak(f=>f.width-held.width),
    overtravelPx:peak(f=>f.center-initial.center-travel),
    compressionPx:round(Math.max(0,...released.map(f=>final.width-f.width))),
    peakCenterSpeed:peak(f=>Math.abs(f.centerSpeed)),peakWidthSpeed:peak(f=>Math.abs(f.widthSpeed)),
    release:release.type,settleMs:settled ? round(settled.ms-release.ms) : null,
    events:final.events,measuredCadence:cadence(frames)};
}

// Exclude wall time from deterministic comparisons. Report the first
// divergent tick even if every named checkpoint later agrees.
function divergence(reference,frames) {
  let first, count=0;
  for (let i=0;i<Math.max(reference.length,frames.length);i++) {
    const a = reference[i], b = frames[i];
    const fields = !a || !b ? ["missing"] : columns.filter((_,j)=>a[j]!==b[j]);
    if (!fields.length) continue;
    count++;
    first ??= {ms:(a||b)[0],fields,reference:a ?? null,observed:b ?? null};
  }
  return count ? {count,first} : 0;
}

// Fresh isolated consumers share only the immutable bundle. Route and
// receipt checks, protected-content refusal and screenshots all use the
// normal inspector. No caller-supplied code, file paths or URLs enter a page.
export async function runMotionMatrix(browser,options,bundle,current=async()=>{},signal) {
  const {scene,scenario,hz=60,capture} = options;
  if (!Object.hasOwn(playerScenes,scene) || !playerScenes[scene].scenarios.includes(scenario) || ![60,120].includes(hz))
    throw new InspectionError("unsupported","matrix-scenario");
  const images = new Map(), failures = [];
  const observations = {clock:"virtual",hz,
    inputType:"synthetic touch",units:"CSS px, px/s and simulated ms",
    timing:"Measured browser callback intervals within replay segments, excluding screenshots. Not display or GPU presentation times.",
    reference:"light",columns,backgrounds:[]};
  let backend, adapter, checked=0;
  for (const background of backgrounds) {
    signal?.throwIfAborted();
    await current();
    const settings = {...options,hz,matrixBackground:background,capture:capture==="failure" ? "always" : capture};
    const host = await openScene(browser,settings,bundle,bundle.id+"-"+background);
    // Playwright can return immediately from a second close while the
    // cancellation is still running. Join the first close in all cases.
    let closing;
    const close = ()=>closing ??= host.context.close();
    const cancel = ()=>void close().catch(()=>{});
    signal?.addEventListener("abort",cancel,{once:true});
    let result;
    try {
      signal?.throwIfAborted();
      result = await inspectScene(host,settings,current);
    } finally {
      signal?.removeEventListener("abort",cancel);
      await close();
    }
    const check = (name,actual,expected) => {
      checked++;
      if (!isDeepStrictEqual(actual,expected)) failures.push({name:background+"."+name,actual,expected,pass:false});
    };
    checked += result.checked;
    for (const failure of result.failures) failures.push({...failure,name:background+"."+failure.name});
    for (const [name,bytes] of result.images) images.set(background+"-"+name,bytes);
    const {frames=[],input=[],checkpoints} = result.observations;
    const trajectory = frames.map(row);
    const metrics = profile(result.observations,options,check);
    if (background==="light") {
      backend = result.backend;
      adapter = result.adapter;
      Object.assign(observations,{input,trajectory});
    } else {
      check("backend",result.backend,backend);
      check("adapter",result.adapter,adapter);
      check("input",input,observations.input);
      check("targetBounds",metrics.target,observations.backgrounds[0].target);
      check("events",metrics.events,observations.backgrounds[0].events);
      check("trajectory",divergence(observations.trajectory,trajectory),0);
    }
    observations.backgrounds.push({background,...metrics,checkpoints});
  }
  signal?.throwIfAborted();
  await current();
  if (capture==="failure" && !failures.length) images.clear();
  return {backend,adapter,checked,failures,observations,images};
}

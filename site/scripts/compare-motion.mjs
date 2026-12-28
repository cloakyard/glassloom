// node site/scripts/compare-motion.mjs MATRIX-60.json MATRIX-120.json
import {readFile,stat} from "node:fs/promises";
import {isDeepStrictEqual as same} from "node:util";
import {playerScenes} from "./inspect/player-scene.mjs";

const columns=["ms","center","centerY","width","height","lift","lensX","lensY","lensWidth",
  "lensHeight","lensLift","centerSpeed","widthSpeed","value","pending"];
const renderers={webgpu:"WebGPU",webgl:"WebGL 2",opaque:"Solid"};
const validHash=n=>typeof n==="string" && /^[a-f0-9]{64}$/.test(n);
const finite=n=>Number.isFinite(n) && Math.abs(n)<1e7;
function check(ok,reason) {
  if (!ok) throw new Error(reason);
}

function validate(report,hz) {
  const {scene,scenario,settings:s,observations:o,adapter}=report;
  check(report.schema===1 && report.phase==="matrix" && report.status==="passed" &&
    Number.isInteger(report.checked) && report.checked>0 && same(report.failures,[]) &&
    s?.matrix===true && s.backend==="web" && ["never","always","frames","failure"].includes(s.capture),"matrix");
  check(typeof scene==="string" && Object.hasOwn(playerScenes,scene) && playerScenes[scene].scenarios.includes(scenario) &&
    s.scene===scene && s.scenario===scenario && playerScenes[scene].source===report.source &&
    playerScenes[scene].implementation===report.implementation,"scene");
  check(validHash(report.input) && validHash(report.build) && /^glassloom-[a-f0-9]{16}$/.test(report.module),"build");
  check(Object.hasOwn(renderers,s.renderer) && renderers[s.renderer]===report.backend &&
    (s.adapter==="software" ? adapter===undefined : s.adapter==="hardware" &&
      s.renderer==="webgpu" && adapter?.vendor && adapter.architecture && adapter.isFallbackAdapter===false),"adapter");
  check([s.viewport?.width,s.viewport?.height].every(n=>Number.isInteger(n) && n>=240 && n<=2560) &&
    [1,2,3].includes(s.scale) && ["light","dark"].includes(s.appearance) && typeof s.reducedMotion==="boolean" &&
    typeof s.browser==="string" && typeof s.os==="string","settings");
  check(s.hz===hz && o?.hz===hz && o.clock==="virtual" && o.inputType==="synthetic touch" &&
    o.reference==="light" && same(o.columns,columns),"clock");
  check(Array.isArray(o.input) && o.input.length>=2 && o.input[0].type==="down" && o.input[0].ms===0 &&
    o.input.every(p=>["down","move","up","cancel"].includes(p.type) && finite(p.ms) &&
      (p.dx===undefined || finite(p.dx))) && ["up","cancel"].includes(o.input.at(-1).type),"input");
  const rows=o.trajectory;
  check(Array.isArray(rows) && rows.length>0 && rows.length<=360,"empty-or-oversized");
  for (const [i,r] of rows.entries()) {
    check(Array.isArray(r) && r.length===columns.length && r[0]===Math.round((i+1)*1e6/hz)/1000,"grid");
    const lens=r.slice(6,10);
    check(r.slice(1,6).every(finite) && (lens.every(n=>n===null) ? r[10]===null :
      lens.every(finite) && (finite(r[10]) || scene==="player/play" && r[10]===null)) &&
      (scene==="player/play" ? r[13]===null : scene==="player/repeat" ? typeof r[13]==="boolean" : finite(r[13])) &&
      finite(r[11]) && finite(r[12]) && Number.isInteger(r[14]) && r[14]>=0,"sample");
  }
  check(Array.isArray(o.backgrounds) && same(o.backgrounds.map(b=>b.background),["light","dark","detail"]),"backgrounds");
  for (const {frames,checkpoints,target} of o.backgrounds) {
    check(frames===rows.length && Array.isArray(target) && target.length===4 && target.every(finite) &&
      Array.isArray(checkpoints) && checkpoints.length>=2 &&
      checkpoints[0].phase==="initial" && checkpoints[0].ms===0 && checkpoints.at(-1).phase==="final" &&
      checkpoints.at(-1).ms===rows.at(-1)[0] && o.input.at(-1).ms<rows.at(-1)[0],"coverage");
  }
  const {hz:rate,...settings}=s;
  return {settings,rows,backgrounds:o.backgrounds.map(b=>({target:b.target,events:b.events,initial:b.checkpoints[0]}))};
}

export function compareMotion(slow,fast) {
  const a=validate(slow,60), b=validate(fast,120);
  for (const key of ["scene","scenario","input","build","module","backend","adapter"])
    check(same(slow[key],fast[key]),key);
  check(same(a.settings,b.settings),"settings");
  check(same(slow.observations.input,fast.observations.input),"gesture");
  check(same(a.backgrounds,b.backgrounds),"initial-target-or-events");
  check(a.rows.length*2===b.rows.length,"duration");
  const maxDelta=Object.fromEntries(columns.slice(1,11).map(key=>[key,0]));
  let firstFailure=null, mismatchedTicks=0, lensTicks=0;
  // Common timestamps are the even 120 Hz ticks, starting at tick two.
  // Compare the exact recorded precision. Finite-difference speeds span
  // different intervals, and callback timings belong to separate runs.
  for (const [index,left] of a.rows.entries()) {
    const right=b.rows[index*2+1];
    check(left[0]===right[0],"timestamp");
    if (left[6]!==null && right[6]!==null) lensTicks++;
    let mismatch=false;
    for (const i of [1,2,3,4,5,6,7,8,9,10,13]) {
      if (left[i]===right[i]) continue;
      const field=columns[i];
      if (i!==13 && left[i]!==null && right[i]!==null)
        maxDelta[field]=Math.max(maxDelta[field],Math.round(Math.abs(left[i]-right[i])*1000)/1000);
      firstFailure ??= {ms:left[0],field,at60:left[i],at120:right[i]};
      mismatch=true;
    }
    if (mismatch) mismatchedTicks++;
  }
  return {schema:1,status:firstFailure ? "failed" : "passed",scene:slow.scene,scenario:slow.scenario,
    backend:slow.backend,commonTicks:a.rows.length,lensTicks,mismatchedTicks,maxDelta,firstFailure};
}

async function read(name) {
  const file=await stat(name);
  check(file.isFile() && file.size<=4*1024*1024,"input-file");
  return JSON.parse(await readFile(name,"utf8"));
}

if (import.meta.main) {
  let result;
  try {
    check(process.argv.length===4,"expected-two-matrices");
    result=compareMotion(await read(process.argv[2]),await read(process.argv[3]));
  } catch (error) {
    const reason=/^[a-z-]+$/.test(error.message) ? error.message : "invalid-report";
    result={schema:1,status:"failed",firstFailure:{reason}};
  }
  console.log(JSON.stringify(result));
  if (result.status==="failed") process.exitCode=process.argv.length===4 ? 1 : 2;
}

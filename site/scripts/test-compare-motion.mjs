import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {mkdtemp,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {test} from "node:test";
import {fileURLToPath} from "node:url";
import {compareMotion} from "./compare-motion.mjs";
import {playerScenes} from "./inspect/player-scene.mjs";

function matrix(hz) {
  const scene="player/repeat", scenario="drag-on", {source,implementation}=playerScenes[scene];
  const trajectory=Array.from({length:hz*2.15},(_,i)=>{
    const ms=Math.round((i+1)*1e6/hz)/1000;
    const lens=ms<1400 ? [100,80,58,38,1] : [null,null,null,null,null];
    return [ms,100,80,58,38,1,...lens,hz,0,ms>1150,0];
  });
  const backgrounds=["light","dark","detail"].map(background=>({background,frames:trajectory.length,
    target:[80,58,63,44],events:{change:1},measuredCadence:{p95Ms:hz},
    checkpoints:[{phase:"initial",ms:0},{phase:"final",ms:2150}]}));
  return {schema:1,status:"passed",phase:"matrix",checked:5,failures:[],scene,scenario,source,implementation,
    input:"a".repeat(64),build:"b".repeat(64),module:"glassloom-1234567890abcdef",backend:"WebGPU",
    adapter:{vendor:"test",architecture:"hardware",isFallbackAdapter:false},
    settings:{hz,scene,scenario,matrix:true,backend:"web",renderer:"webgpu",adapter:"hardware",capture:"never",
      appearance:"light",viewport:{width:390,height:520},scale:2,reducedMotion:false,browser:"Chromium",os:"test"},
    observations:{clock:"virtual",hz,inputType:"synthetic touch",reference:"light",backgrounds,trajectory,
      columns:["ms","center","centerY","width","height","lift","lensX","lensY","lensWidth","lensHeight",
        "lensLift","centerSpeed","widthSpeed","value","pending"],
      input:[{type:"down",ms:0},{type:"move",ms:650,dx:42},{type:"up",ms:1150,dx:42}]}};
}

test("compare common ticks, excluding intermediate peaks, speeds and real clock intervals",()=>{
  const slow=matrix(60), fast=matrix(120);
  fast.observations.trajectory[0][3]+=2;
  const result=compareMotion(slow,fast);
  assert.equal(result.status,"passed");
  assert.equal(result.commonTicks,129);
  assert.equal(result.lensTicks,83);
  assert.equal(result.firstFailure,null);
  assert(Object.values(result.maxDelta).every(delta=>delta===0));
  for (const i of [1,2,3,4,5,6,7,8,9,10,13]) {
    const changed=structuredClone(fast);
    const row=changed.observations.trajectory[1];
    row[i]=i===13 ? true : row[i]-.001;
    const bad=compareMotion(slow,changed);
    assert.equal(bad.status,"failed");
    assert.equal(bad.firstFailure.field,fast.observations.columns[i]);
    assert.equal(bad.firstFailure.ms,16.667);
  }
});

test("reject missing ticks, invalid clocks, mixed builds, adapters, gestures and settings",()=>{
  const slow=matrix(60);
  for (const edit of [
    m=>{m.status="failed";},m=>{m.input="b".repeat(64);},m=>{m.build="a".repeat(64);},
    m=>{m.backend="Solid";},m=>{m.adapter.vendor="other";},m=>{m.settings.appearance="dark";},
    m=>{m.settings.scale=1;},m=>{m.settings.viewport.height++;},m=>{m.observations.input[1].dx++;},
    m=>{m.scenario="drag-cancel";},m=>{m.observations.trajectory=[];},m=>{m.observations.trajectory.splice(2,1);},
    m=>{m.observations.trajectory[4][0]++;},m=>{m.observations.backgrounds.pop();},m=>{m.settings.hz=60;}
  ]) {
    const fast=matrix(120);
    edit(fast);
    assert.throws(()=>compareMotion(slow,fast));
  }
});

test("CLI exits nonzero on a mismatch and preserves the earliest failure and largest delta",async t=>{
  const dir=await mkdtemp(join(tmpdir(),"matrix-compare-"));
  t.after(()=>rm(dir,{recursive:true,force:true}));
  const a=join(dir,"60.json"),b=join(dir,"120.json");
  const script=fileURLToPath(new URL("./compare-motion.mjs",import.meta.url));
  const cli=(...args)=>spawnSync(process.execPath,[script,...args],{encoding:"utf8"});
  const fast=matrix(120);
  await writeFile(a,JSON.stringify(matrix(60)));
  await writeFile(b,JSON.stringify(fast));
  assert.equal(cli(a,b).status,0);
  assert.equal(cli(b,a).status,1);
  assert.equal(cli(a,b,a).status,2);
  fast.observations.trajectory[1].fill(null,6,11);
  fast.observations.trajectory[3][3]+=4;
  fast.observations.trajectory[5][3]-=8;
  await writeFile(b,JSON.stringify(fast));
  const run=cli(a,b);
  assert.equal(run.status,1);
  const result=JSON.parse(run.stdout);
  assert.equal(result.mismatchedTicks,3);
  assert.equal(result.maxDelta.width,8);
  assert.deepEqual(result.firstFailure,{ms:16.667,field:"lensX",at60:100,at120:null});
});

// Measure angular aliasing and the change in error between frames.
// Native parity is graded separately in test-gradient-parity.mjs.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const hashes={};
async function drawing(dir,globalName) {
  const file=join(dir,"drawing.mjs");
  hashes[globalName]=createHash("sha256").update(await readFile(file)).digest("hex");
  const {outputFiles}=await build({entryPoints:[file],write:false,bundle:true,format:"iife",globalName});
  return outputFiles[0].text;
}
const current=await drawing(process.argv[2] ?? "ports/web","trial");
const previous=process.argv[3] && await drawing(process.argv[3],"baseline");

function motion(compare) {
  const opaque=[[0,0x2454ed],[.36,0x17beb7],[1,0xff6040]];
  const faded=[[0,0x2454ed,.2],[.36,0x17beb7,.85],[1,0xff6040,.45]];
  const sources=compare ? [baseline,trial] : [trial];
  const same=(a,b)=>a.length===b.length && a.every((v,i)=>v===b[i]);
  // Use the same sRGB arithmetic as the board. On a translucent fill,
  // averaging unassociated colors would let a transparent endpoint bleed.
  const over=(img,i,c)=>238+(img[i+c]-238)*img[i+3]/255;
  const metrics=[];
  let fullDensityPixels=0;
  for (const sweep of [240,360]) for (const stops of [opaque,faded]) {
    const [w,h]=sweep===360 ? [67,43] : [80,52];
    const paint=sources.map(s=>s.createGradient(stops));
    const totals=paint.map(()=>({sum:0,change:0,worst:0,prior:new Float64Array(w*h*3)}));
    for (let frame=0;frame<=48;frame++) {
      const t=frame/48;
      const g={type:"angular",center:[.25+.5*t,.75-.5*t],start:-90+180*t,sweep};
      const high=paint[0](w,h,2,g).data;
      if (compare && !same(high,paint[1](w,h,2,g).data)) throw new Error("2x pixels changed");
      fullDensityPixels+=high.length/4;
      for (const [j,render] of paint.entries()) {
        const low=render(w,h,1,g).data;
        const score=totals[j];
        for (let y=0,k=0;y<h;y++) for (let x=0;x<w;x++) for (let c=0;c<3;c++,k++) {
          const i=(y*w+x)*4, a=(y*2*w+x)*8, b=a+8*w;
          const target=(over(high,a,c)+over(high,a+4,c)+over(high,b,c)+over(high,b+4,c))/4;
          const error=over(low,i,c)-target;
          score.sum+=error*error;
          if (frame) score.change+=(error-score.prior[k])**2;
          score.prior[k]=error;
          score.worst=Math.max(score.worst,Math.abs(error));
        }
      }
    }
    const samples=w*h*3;
    metrics.push({sweep,translucent:stops===faded,frames:49,results:totals.map(t=>({
      rms:Math.sqrt(t.sum/(49*samples)),changeRms:Math.sqrt(t.change/(48*samples)),worst:t.worst,
    }))});
  }

  // Reuse a ramp with transparent endpoints. A reused scratch pixel from a
  // previous opaque sample must never be observable at the seam.
  const clear=trial.createGradient([[0,0xffffff,0],[.5,0x123456],[1,0xffffff,0]]);
  const seam=clear(31,101,1,{type:"angular",start:0,sweep:360});
  if (seam.data.slice((50*31+26)*4,51*31*4).some(Boolean)) throw new Error("Stale transparent seam");
  const solid=trial.createGradient([[0,0x123456]]);
  const empty=trial.createGradient([]);
  for (const scale of [1,1.25,1.5,1.75,2,3]) {
    for (const sweep of [0,.25,180,360]) {
      const g={type:"angular",start:725,sweep,center:[.25,.8]};
      if (empty(31,9,scale,g).data.some(Boolean)) throw new Error("Empty ramp changed");
      const rgba=[18,52,86,255];
      if (!solid(31,9,scale,g).data.every((v,i)=>v===rgba[i%4])) throw new Error("Solid ramp changed");
      if (compare && scale>=2) {
        const a=baseline.createGradient(faded)(31,9,scale,g).data;
        const b=trial.createGradient(faded)(31,9,scale,g).data;
        if (!same(a,b)) throw new Error("Full density wrap changed");
        fullDensityPixels+=a.length/4;
      }
    }
  }
  return {metrics,fullDensityPixels};
}

function timings() {
  const stops=[[0,0x2454ed],[.36,0x17beb7],[1,0xff6040]];
  const geometry={type:"angular",center:[.25,.75],start:45,sweep:240};
  const painters=[baseline.createGradient(stops),trial.createGradient(stops)];
  return [[160,112,1,32],[160,112,2,8],[1280,720,1,1]].map(([w,h,scale,count])=>{
    const ms=[[],[]];
    for (let round=0;round<16;round++) for (const i of [round%2,1-round%2]) {
      const render=painters[i], start=performance.now();
      let checksum=0;
      for (let j=0;j<count;j++) checksum+=render(w,h,scale,geometry).data[4*j];
      const elapsed=performance.now()-start;
      if (!checksum) throw new Error("Blank frame");
      if (round>=5) ms[i].push(elapsed/count);
    }
    return {w,h,scale,count,ms,medianMs:ms.map(a=>[...a].sort((x,y)=>x-y)[5])};
  });
}

for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage();
    await page.addScriptTag({content:current});
    if (previous) await page.addScriptTag({content:previous});
    const result=await page.evaluate(motion,!!previous);
    for (const {results} of result.metrics) {
      // Keep both area coverage and its frame-to-frame change within one
      // channel level across the entire sequence, even without a baseline.
      assert(results.at(-1).rms<1 && results.at(-1).changeRms<1);
      if (previous) {
        assert(results[1].rms<results[0].rms);
        assert(results[1].changeRms<results[0].changeRms);
      }
    }
    if (previous) result.batches=await page.evaluate(timings);
    console.log(JSON.stringify({browser:engine.name(),version:browser.version(),hashes,...result}));
  } finally {await browser.close()}
}

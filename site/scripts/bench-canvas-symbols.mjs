// Repeated 48 × 48 waveform thumbnails. Keep the draw count, physical
// dimensions and readback work identical for the direct and cached cases.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const root=process.argv[2]?resolve(process.argv[2]):fileURLToPath(new URL("../../ports/web",import.meta.url));
const src="data:text/javascript;base64,"+(await readFile(join(root,"canvas.mjs"))).toString("base64");

async function compare(src) {
  const {mountCanvas}=await import(src);
  const art=document.body.appendChild(document.createElement("canvas"));
  art.style.cssText="display:block;width:480px;height:240px";
  const ctx=art.getContext("2d",{willReadFrequently:true});
  const symbol={width:48,height:48,paint:wave};
  const bars=Array.from({length:22},(_,i)=>4+Math.round(Math.abs(Math.sin(i*.45))*16));
  let calls=0, cached=false, frame=0;
  function wave(ctx) {
    calls++;
    ctx.fillStyle="#12344d";
    ctx.fillRect(0,0,48,48);
    ctx.fillStyle="#64b8ff";
    for (let i=0;i<bars.length;i++) ctx.fillRect(i*2+2,24-bars[i],1,bars[i]*2);
  }
  const scene=mountCanvas(art,{width:480,height:240,draw(d) {
    for (let i=0;i<50;i++) {
      const x=i%10*48,y=Math.floor(i/10)*48-(frame+i)%3;
      if (cached) d.symbol(symbol,x,y);
      else d.translated(x,y,p=>wave(p.context));
    }
  }});
  const warmup=10, count=20, repetitions=9;
  function batch(reuse,n) {
    cached=reuse;
    calls=0;
    const start=performance.now();
    for (frame=0;frame<n;frame++) {
      scene.redraw();
      ctx.getImageData(0,0,1,1);
    }
    return {elapsed:performance.now()-start,calls};
  }
  const direct=batch(false,warmup);
  const expected=art.toDataURL();
  const first=batch(true,warmup);
  if (art.toDataURL()!==expected || first.calls!==1 || direct.calls!==warmup*50) throw Error("Warmup mismatch");
  const draws=[],reuse=[];
  for (let i=0;i<repetitions;i++) {
    for (const key of [i%2===0,i%2!==0]) {
      const {elapsed,calls}=batch(key,count);
      if (calls!==(key?0:count*50)) throw Error("Unexpected paint count "+calls);
      (key?reuse:draws).push(+elapsed.toFixed(3));
    }
  }
  const median=series=>[...series].sort((a,b)=>a-b)[Math.floor(series.length/2)];
  const restored=art.toDataURL();
  batch(false,count);
  const exact=restored===art.toDataURL();
  scene.destroy();
  return {readback:"1x1 per frame",scale:devicePixelRatio,exact,warmup,count,repetitions,
    directMs:draws,cachedMs:reuse,medianDirect:median(draws),medianCached:median(reuse)};
}
const results=[];
for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    for (const scale of [1,2]) {
      const page=await browser.newPage({deviceScaleFactor:scale,viewport:{width:600,height:400}});
      const row=await page.evaluate(compare,src);
      assert(row.exact);
      results.push({engine:engine.name(),version:browser.version(),...row});
      await page.close();
    }
  } finally {await browser.close();}
}
console.log(JSON.stringify(results,null,2));

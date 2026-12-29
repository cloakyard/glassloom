// Compare the CPU rasterizer in two Web packages. Each only needs drawing.mjs.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const [before,after="ports/web"]=process.argv.slice(2);
assert(before,"Pass a baseline Web module directory, then the candidate directory");
const modules=await Promise.all([before,after].map(dir=>readFile(join(dir,"drawing.mjs"))));
const hashes=modules.map(file=>createHash("sha256").update(file).digest("hex"));
const urls=modules.map(file=>"data:text/javascript;base64,"+file.toString("base64"));

async function compare(urls) {
  const sources=await Promise.all(urls.map(url=>import(url)));
  const palettes=[
    [[0,0x2454ed],[.36,0x17beb7],[1,0xff6040]],
    [[0,0xffffff,0],[.5,0xff0000],[.5,0x0000ff,.45],[1,0,0]],
    // Every off-by-one choice on the ramp is visible.
    Array.from({length:2049},(_,i)=>[i/2048,i%2 ? 0xffffff : 0]),
  ];
  const pairs=palettes.map(stops=>sources.map(mod=>mod.createGradient(stops)));
  const counts={linear:{frames:0,pixels:0},radial:{frames:0,pixels:0}};
  function check(pair,w,h,scale,g) {
    const [a,b]=pair.map(render=>render(w,h,scale,g).data);
    if (a.length!==b.length) throw new Error("Raster size changed");
    for (let i=0;i<a.length;i++) if (a[i]!==b[i]) {
      throw new Error(JSON.stringify({w,h,scale,g,i,previous:a[i],candidate:b[i]}));
    }
    counts[g.type].frames++;
    counts[g.type].pixels+=a.length/4;
  }
  const linear=(from,to)=>({type:"linear",from,to});
  const radial=(center,inner,outer)=>({type:"radial",center,inner,outer});
  // Time ordinary geometry before forcing extreme inputs through the JIT.
  const costs=[];
  for (const [w,h,scale] of [[160,112,2],[1280,720,1]]) {
    const ratio=w/160;
    const shapes=[
      ["horizontal",linear()],["vertical",linear([.5,0],[.5,1])],
      ["diagonal",linear([.15,.75],[.85,.25])],
      ["disk",radial([.5,.5],0,76*ratio)],["ring",radial([.5,.5],20*ratio,54*ratio)],
    ];
    // Warm every geometry before the first measurement. A monomorphic
    // run can charge the next geometry for recompiling the shared painter.
    for (let j=0;j<32;j++) for (const [,g] of shapes) {
      for (const render of pairs[0]) render(160,112,2,g);
    }
    for (const [name,g] of shapes) {
      check(pairs[0],w,h,scale,g);
      const batch=w===160 ? 24 : name==="horizontal" || name==="vertical" ? 4 : 1;
      const ms=[[],[]];
      for (let round=0;round<16;round++) for (const i of [round%2,1-round%2]) {
        const render=pairs[0][i];
        let checksum=0;
        const start=performance.now();
        for (let j=0;j<batch;j++) checksum+=render(w,h,scale,g).data[4*j];
        const elapsed=performance.now()-start;
        if (!checksum) throw new Error("Blank frame");
        if (round>=5) ms[i].push(elapsed/batch);
      }
      costs.push({name,w,h,scale,batch,ms,medianMs:ms.map(a=>[...a].sort((x,y)=>x-y)[5])});
    }
  }
  for (const pair of pairs) for (const scale of [1,1.25,1.5,1.75,2,3]) {
    for (const [w,h] of [[1,31],[37,1],[31,31],[44,25],[43.25,67.75]]) {
      for (const g of [
        linear(),linear([1,.5],[0,.5]),linear([0,0],[0,1]),linear([.5,1],[.5,0]),
        linear([.15,.75],[.85,.25]),linear([0,0],[0,0]),linear([.5,.5],[.5+1e-12,.5]),
        linear([1e308,0],[1e308,1]),linear([0,1e308],[1,1e308]),
        radial([0,0],0,0),radial([.5,.5],0,10),radial([.5,.5],10,0),radial([.5,.5],1,1),
        radial([.5,.5],0,1e-20),radial([.5,.5],8,8.000000001),radial([-1,1.5],10,2),
      ]) check(pair,w,h,scale,g);
    }
    for (let i=0;i<=36;i++) {
      const t=i/36;
      check(pair,75,41,scale,linear([.125-t/3,.625],[.5+t,.625-t/2]));
      check(pair,75,41,scale,radial([t,1-t],32*t,32*(1-t)));
    }
  }
  return {counts,costs};
}

for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage();
    const result=await page.evaluate(compare,urls);
    console.log(JSON.stringify({engine:engine.name(),version:browser.version(),hashes,...result}));
  } finally {await browser.close()}
}

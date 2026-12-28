// Compare angular rasterization in two drawing modules, including every
// output byte. The two package directories may contain just drawing.mjs.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const full=process.argv.includes("--full");
const [before,after="ports/web"]=process.argv.slice(2).filter(x=>x!=="--full");
assert(before,"Pass the previous Web module directory, then the candidate directory");
const hashes={};
async function load(dir,globalName) {
  const file=join(dir,"drawing.mjs");
  hashes[globalName]=createHash("sha256").update(await readFile(file)).digest("hex");
  const {outputFiles}=await build({entryPoints:[file],write:false,bundle:true,format:"iife",globalName});
  return outputFiles[0].text;
}
const scripts=await Promise.all([load(before,"original"),load(after,"revised")]);

function compare(full) {
  const palettes=[
    [[0,0x2454ed],[.36,0x17beb7],[1,0xff6040]],
    [[0,0x2454ed,.2],[.68,0x35d699,.85],[1,0xff6040,.45]],
    [[0,0xffffff,0],[.5,0xff0000],[.5,0x0000ff],[1,0,0]],
  ];
  const pairs=palettes.map(stops=>[original.createGradient(stops),revised.createGradient(stops)]);
  let pixels=0,frames=0;
  function check([a,b],w,h,scale,center,start,sweep) {
    const g={type:"angular",center,start,sweep};
    const x=a(w,h,scale,g).data,y=b(w,h,scale,g).data;
    if (x.length!==y.length) throw new Error("Raster size changed");
    for (let i=0;i<x.length;i++) if (x[i]!==y[i]) {
      throw new Error(JSON.stringify({w,h,scale,g,i,previous:x[i],candidate:y[i]}));
    }
    frames++;
    pixels+=x.length/4;
  }
  for (const pair of pairs) {
    for (const scale of [1,1.25,1.5,1.75,2,3]) {
      for (const [w,h] of [[1,31],[37,1],[31,31],[44,25]]) {
        for (const [i,sweep] of [0,.001,30,90,179.99,180,180.01,240,320,358.6,359.99,360].entries()) {
          const start=[-725,-360,-90,-45,0,90,359.99,360,725][i%9];
          const center=[[.5,.5],[.25,.75],[0,1],[-1,.8]][i%4];
          check(pair,w,h,scale,center,start,sweep);
        }
      }
    }
    for (let i=0;i<180;i++) {
      const t=i/179;
      check(pair,67,43,1,[.25+t/2,.75-t/2],t*720-360,t*360);
    }
  }
  if (full) for (const pair of pairs) for (let i=0;i<400;i++) {
    const scale=[1,1.25,1.5,1.75,2,3][i%6];
    const center=[[.5,.5],[0,1],[.25,.75],[.72,.06],[-1,.6],[i/400,1-i/400],[0,0],[1,1],[1.5,-.2]][i%9];
    const start=[-725,-360,-45,0,45,360,720,-.087890625,179.912109375,181.25,i*1.8-360][i%11];
    check(pair,15+(i*91)%65,7+(i*13)%61,scale,center,start,360);
  }
  const costs=[];
  const angle=full ? 360 : 240;
  for (const [w,h,scale,sweep,count] of [[160,112,1,angle,32],[1280,720,1,240,1],[1280,720,1,360,1],[640,360,2,angle,1]]) {
    const g={type:"angular",center:[.25,.75],start:45,sweep};
    check(pairs[0],w,h,scale,g.center,g.start,sweep);
    const ms=[[],[]];
    for (let round=0;round<16;round++) for (const i of [round%2,1-round%2]) {
      const render=pairs[0][i];
      let checksum=0;
      const start=performance.now();
      for (let j=0;j<count;j++) checksum+=render(w,h,scale,g).data[4*j];
      const elapsed=performance.now()-start;
      if (!checksum) throw new Error("Blank frame");
      if (round>=5) ms[i].push(elapsed/count);
    }
    costs.push({w,h,scale,sweep,count,ms,medianMs:ms.map(a=>[...a].sort((x,y)=>x-y)[5])});
  }
  return {frames,pixels,costs};
}

for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage();
    for (const content of scripts) await page.addScriptTag({content});
    const result=await page.evaluate(compare,full);
    console.log(JSON.stringify({engine:engine.name(),version:browser.version(),hashes,...result}));
  } finally {await browser.close()}
}

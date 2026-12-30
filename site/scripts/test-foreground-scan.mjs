// Replay completed WebGL and WebGPU label transfers without driver or display timing.
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {chromium,firefox,webkit} from "playwright";

const baseline = "5b7701d72f8bb375e359d93f82d2b8bfdaa9a180";
const timed = process.argv.includes("--time");
const photos = ["camera","chelsea","coffee","rocket"];
const files = new Map();
const path = "ports/web/foreground.mjs";
files.set("/before.mjs",execFileSync("git",["show",baseline+":"+path]));
files.set("/after.mjs",readFileSync(path));
for (const name of ["glass","profiles","parameters","material","luminance"])
  files.set("/"+name+".mjs",readFileSync("ports/web/"+name+".mjs"));
for (const name of photos) files.set("/"+name+".png",readFileSync("reference/groups/"+name+".png"));

async function study({photos,timed}) {
  const modules = await Promise.all([import("/before.mjs"),import("/after.mjs")]);
  const width = 151, height = 30;
  const frame = {left:0,top:0,width,height};
  const batches = [{layers:[{rect:{x:0,y:0,width,height}}]}];
  const crops = [];
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d",{willReadFrequently:true});
  for (const name of photos) {
    const image = new Image();
    image.src = "/"+name+".png";
    await image.decode();
    for (let i=0;i<6;i++) {
      ctx.drawImage(image,Math.floor((image.width-width)*i/5),Math.floor((image.height-height)/2),
        width,height,0,0,width,height);
      crops.push(ctx.getImageData(0,0,width,height).data);
    }
  }
  const rows = [];
  for (const format of ["packed-rgba","aligned-bgra","aligned-rgba","five-points"]) {
    const packed = format==="packed-rgba", bgra = format==="aligned-bgra";
    const controls = modules.map(({trackForeground})=>{
      const el = document.body.appendChild(document.createElement("span"));
      if (format!=="five-points") el.className="gl-legible";
      el.style.color = "teal";
      const tracker = trackForeground(()=>{throw Error("Unexpected redraw");});
      const inspect = tracker.inspect([el],frame,undefined,new Map([[el,frame]]));
      return {el,read:()=>inspect(batches,width,height),clear:tracker.clear};
    });
    const requests = controls.map(c=>c.read());
    const {copies,size} = requests[0];
    if (JSON.stringify(copies)!==JSON.stringify(requests[1].copies) || size!==requests[1].size)
      throw Error("Different sample plans");
    for (const request of requests) request.finish();
    function staged(rgba) {
      const data = new Uint8Array(size).fill(255);
      for (const copy of copies) {
        for (let y=0;y<copy.height;y++) for (let x=0;x<copy.width;x++) {
          const row = packed ? copy.height-y-1 : y;
          const out = copy.offset+row*(packed ? copy.width*4 : (copy.stride??4))+4*x;
          const src = ((copy.y+y)*width+copy.x+x)*4;
          data[out] = rgba[src+(bgra?2:0)];
          data[out+1] = rgba[src+1];
          data[out+2] = rgba[src+(bgra?0:2)];
          data[out+3] = rgba[src+3];
        }
      }
      return data;
    }
    const frames = crops.map(staged);
    function run({read,el},bytes) {
      read().finish(bytes,bgra,packed);
      const face = el.getAttribute("data-gl-contrast-backing");
      return el.style.color+"/"+face;
    }
    let compared = 0;
    function compare(bytes) {
      if (run(controls[0],bytes)!==run(controls[1],bytes)) throw Error(format+" mismatch at "+compared);
      compared++;
    }
    frames.forEach(compare);
    // Include the 4.5:1 overlap, saturated channels, invisible fields and
    // pure black/white ties whose result depends on the count and sum.
    const pixels = new Uint8Array(width*height*4);
    for (let level=0;level<256;level++) {
      pixels.fill(level);
      for (let i=3;i<pixels.length;i+=4) pixels[i]=255;
      compare(staged(pixels));
    }
    for (const color of [[255,0,0,255],[0,0,255,255],[255,255,255,254],[0,0,0,0]]) {
      for (let i=0;i<pixels.length;i+=4) pixels.set(color,i);
      compare(staged(pixels));
    }
    for (let k=1;k<=32;k++) {
      for (let i=0;i<pixels.length;i+=4) {
        const v = i/4%33<k ? 255 : 0;
        pixels[i]=pixels[i+1]=pixels[i+2]=v;
        pixels[i+3]=(i/4+k)%19===0 ? 128 : 255;
      }
      compare(staged(pixels));
    }
    const pairs = [], loops = format==="five-points"?300:80;
    if (timed) {
      const time = ({read,el})=>{
        let checksum = 0;
        const start = performance.now();
        for (let j=0;j<loops;j++) for (const data of frames) {
          read().finish(data,bgra,packed);
          checksum += el.style.color==="black" ? 1 : 2;
        }
        return [performance.now()-start,checksum];
      };
      for (let n=0;n<12;n++) {
        const order = n%2 ? [1,0] : [0,1], pair = [];
        for (const side of order) pair[side]=time(controls[side]);
        if (pair[0][1]!==pair[1][1]) throw Error("Checksum differs");
        if (n>=4) pairs.push(pair.map(([elapsed])=>Math.round(elapsed*100)/100));
      }
    }
    for (const {el,clear} of controls) {
      clear();
      if (el.style.color!=="teal" || el.hasAttribute("data-gl-contrast-backing"))
        throw Error("Lost host style");
      el.remove();
    }
    rows.push({format,compared,transfers:timed ? loops*frames.length : 0,pairs});
  }
  return rows;
}

const report = {baseline,platform:process.platform,node:process.version,
  hashes:Object.fromEntries([...files].slice(0,2).map(([key,source])=>
    [key,createHash("sha256").update(source).digest("hex")])),engines:{}};
for (const type of [chromium,firefox,webkit]) {
  const browser = await type.launch();
  try {
    const page = await browser.newPage();
    await page.route("https://glass.test/**",route=>{
      const path = new URL(route.request().url()).pathname;
      if (path==="/") return route.fulfill({contentType:"text/html",body:"<!doctype html><body></body>"});
      if (!files.has(path)) return route.abort();
      return route.fulfill({contentType:path.endsWith(".png")?"image/png":"text/javascript",body:files.get(path)});
    });
    await page.goto("https://glass.test/");
    report.engines[type.name()] = {version:browser.version(),rows:await page.evaluate(study,{photos,timed})};
  } finally { await browser.close(); }
}
console.log(JSON.stringify(report,null,2));

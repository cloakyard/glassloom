// Time the actual glass render pass. Reuse the uploaded, already filtered
// background so that one draw is exactly one render pass per frame.
import assert from "node:assert/strict";
import {readFile, readdir} from "node:fs/promises";
import {join} from "node:path";
import {createHash} from "node:crypto";
import {launch, installAdapterProbe, verifyAdapter} from "../../../site/scripts/inspect/adapter.mjs";
const deep = process.argv.includes("--deep");
const {filter, finish, planner} = await import(deep ? "../material-deep/filter.mjs" : "./filter.mjs");

const candidate = deep ? "deep" : process.argv.includes("--eight") ? "eight"
  : process.argv.includes("--twelve") ? "twelve" : "prefiltered";

const [root] = process.argv.slice(2);
const folders = (await readdir(root)).filter(f => /^glassloom-[0-9a-f]{16}$/.test(f));
assert.equal(folders.length, 1);
const [version] = folders;
const dir = join(root, version);
const wgsl = await readFile(join(dir, (await readdir(dir)).find(f => f.endsWith(".wgsl"))), "utf8");
const original = deep && await readFile(join(dir, "glass.mjs"), "utf8");
const material = await readFile(join(dir, "material.mjs"), "utf8");
const hash = text => createHash("sha256").update(text).digest("hex");
const browser = await launch("hardware");
try {
  const report = {version, browser:browser.version(), runs:[]};
  for (const scale of [1, 2]) {
    const pages = {};
    for (const name of ["base", candidate]) {
      const glass = name === "deep" ? planner(original) : original;
      const shader = name === "base" ? wgsl : filter(wgsl, name);
      const paint = name === "base" ? material : finish(material, name);
      const page = await browser.newPage({deviceScaleFactor:scale});
      await installAdapterProbe(page, "hardware");
      await page.route("**/*", route => {
        const path = new URL(route.request().url()).pathname;
        if (path === "/") return route.fulfill({body:'<canvas id="glass"></canvas>',contentType:"text/html"});
        if (glass && path === "/glass.mjs") return route.fulfill({body:glass,contentType:"text/javascript"});
        if (path === "/material.mjs") return route.fulfill({body:paint,contentType:"text/javascript"});
        if (!/^\/[\w.-]+\.mjs$/.test(path)) return route.abort();
        return route.fulfill({path:join(dir,path)});
      });
      await page.goto("http://127.0.0.1/");
      await page.evaluate(async ({shader,scale}) => {
        const {openGlassRenderer} = await import("/glass.mjs");
        const {thicknesses} = await import("/material.mjs");
        const request = GPUAdapter.prototype.requestDevice;
        GPUAdapter.prototype.requestDevice = function() {
          return request.call(this, {requiredFeatures:["timestamp-query"]});
        };
        const canvas = document.querySelector("canvas");
        const source = document.createElement("canvas");
        canvas.width = source.width = 960*scale;
        canvas.height = source.height = 540*scale;
        const ctx = source.getContext("2d");
        for (let i=0; i<960; i+=8) {
          ctx.fillStyle = i%16 ? "#e85142" : "#038566";
          ctx.fillRect(i*scale,0,8*scale,source.height);
        }
        const failed = [];
        const {renderer,reason,error} = await openGlassRenderer(canvas,shader,e=>failed.push(String(e)));
        if (!renderer) throw error || Error(reason);
        const device = canvas.getContext("webgpu").getConfiguration().device;
        device.addEventListener("uncapturederror", e=>failed.push(e.error.message));
        const layers = thicknesses.map((thickness,i)=>({
          x:32,y:18+104*i,width:896,height:88,radius:16,scale,standard:{thickness}
        }));
        const painting = {};
        const draw = () => renderer.draw(source,layers,painting);
        for(let i=0; i<24; i++) {
          draw();
          await device.queue.onSubmittedWorkDone();
        }
        await device.queue.onSubmittedWorkDone();
        const count = 48, size = count*16;
        const querySet = device.createQuerySet({type:"timestamp",count:2*count});
        const data = device.createBuffer({size,usage:GPUBufferUsage.QUERY_RESOLVE|GPUBufferUsage.COPY_SRC});
        const out = device.createBuffer({size,usage:GPUBufferUsage.MAP_READ|GPUBufferUsage.COPY_DST});
        const original = GPUCommandEncoder.prototype.beginRenderPass;
        window.measure = async () => {
          let offset = 0;
          GPUCommandEncoder.prototype.beginRenderPass = function(desc) {
            return original.call(this,{...desc,timestampWrites:{querySet,
              beginningOfPassWriteIndex:offset++,endOfPassWriteIndex:offset++}});
          };
          try {
            for(let i=0; i<count; i++) {
            draw();
            await device.queue.onSubmittedWorkDone();
          }
          } finally {
            GPUCommandEncoder.prototype.beginRenderPass = original;
          }
          if(offset !== count*2) throw Error("unexpected number of passes: "+offset);
          const command = device.createCommandEncoder();
          command.resolveQuerySet(querySet,0,2*count,data,0);
          command.copyBufferToBuffer(data,0,out,0,size);
          device.queue.submit([command.finish()]);
          await out.mapAsync(GPUMapMode.READ);
          const stamp = new BigUint64Array(out.getMappedRange());
          const ns = Array.from({length:count},(_,i)=>Number(stamp[2*i+1]-stamp[2*i]));
          out.unmap();
          if(failed.length) throw Error(failed.join(", "));
          return ns;
        };
      },{shader,scale});
      const device = await verifyAdapter(page,"hardware");
      pages[name] = {page,device,shader:hash(shader),finish:hash(paint),...(glass ? {planner:hash(glass)} : {})};
    }
    for(let pair=0; pair<8; pair++) {
      const order = Object.keys(pages);
      if(pair%2) order.reverse();
      for(const name of order) {
        const {page,...info} = pages[name];
        const ns = await page.evaluate(()=>window.measure());
        assert.deepEqual(await page.pageErrors(),[]);
        report.runs.push({name,scale,pair,...info,ns});
      }
    }
    for(const {page} of Object.values(pages)) await page.close();
  }
  console.log(JSON.stringify(report,null,2));
} finally {
  await browser.close();
}

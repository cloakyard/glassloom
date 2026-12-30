// Run this experiment against a built materials page and an extracted Web ZIP.
// Intercept the experimental page and modules in the browser. Only --deep changes the mip planner.
import assert from "node:assert/strict";
import {readFile,readdir,mkdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {stripTypeScriptTypes} from "node:module";
import {launch,installAdapterProbe,verifyAdapter} from "../../../site/scripts/inspect/adapter.mjs";

const [folder,dest] = process.argv.slice(2);
const mode = ["deep", "eight", "twelve", "stratified"].find(key => process.argv.includes("--" + key));
const referencePhases = process.argv.includes("--reference-phases");
const capped = ["cap", "center"].find(name => process.argv.includes("--" + name));
if (capped) assert(mode === "deep" && !referencePhases);
const factorial = process.argv.includes("--factorial");
if (referencePhases || factorial) assert.equal(mode, "deep");
assert(!(referencePhases && factorial) && !(capped && factorial));
if (factorial) await mkdir(dest);
const study = capped ? await import("../material-cap/filter.mjs") : mode === "deep" ? await import("../material-deep/filter.mjs")
  : mode ? await import("../material-stratified/filter.mjs") : null;
const sweeps = [8,4,5,7,11,13,17,6,9,15];
const [names, widths] = {
  deep: [["base","deep"], [...sweeps,3,10,12,19,14,18,16,20,21,23,22,24,25,26]],
  eight: [["base","eight"], [...sweeps,3,10,12,19,14,18]],
  twelve: [["base","twelve"], sweeps],
  stratified: [["base","stratified","prefiltered"], [8,4,5,11,13,7,17]],
  bounded: [["base","compact","balanced","windowed"], [8,4,5,11,13]],
}[mode ?? "bounded"];
const modules = (await readdir(folder)).filter(s=>/^glassloom-[0-9a-f]{16}$/.test(s));
assert.equal(modules.length,1);
const [version] = modules;
const files = await readdir(join(folder,version));
const wgsl = await readFile(join(folder,version,files.find(f=>f.endsWith(".wgsl"))),"utf8");
const component = await readFile("site/src/pages/showcase/materials.astro","utf8");
// Leave chart geometry and labels in place. Retain the unshifted bars for the
// SwiftUI chart. For phase checks, wrap the same bars at the right edge.
const code = component.split("<script>")[1].split("</script>")[0]
  .replace(/import .*?;\s*/g,"")
  .replace("backdropKey: () => swap.checked","backdropKey: () => (phase + 64 * stripeWidth) * 2 + Number(swap.checked)")
  .replace("...Array(16).fill(8)", "...Array(Math.ceil(128/stripeWidth)+2).fill(stripeWidth)")
  .replace("const x = Math.round(edge * el.width / 640);", `
    if (i===4) edge -= phase;
    const x = Math.round((i<4 ? edge : Math.max(edge,512)) * el.width / 640);`)
  .replace("ctx.fillRect(x, 0, Math.round(edge * el.width / 640) - x", "ctx.fillRect(x, 0, Math.max(0, Math.round(edge * el.width / 640) - x)");

// The shipped 4x4 kernel is separable. Keep the farthest taps at ±0.75
// radius. Each group covers all four sign combinations at one radius pair.
function variant(name) {
  if (name==="base") return wgsl;
  const group = (x,y,mip,weight) => {
    const taps = [];
    for (const i of ["-", "+"]) for (const j of ["-", "+"]) {
      taps.push(`textureSampleLevel(backdrop, filtering, uv ${i} ${x}*dx ${j} ${y}*dy, ${mip}).rgb`);
    }
    return `(${taps.join(" + ")}) * (0.25 * ${weight})`;
  };
  const blend = name==="windowed"
    ? "1.0 - smoothstep(7.0, 8.0, u)*(1.0 - smoothstep(8.0, 13.0, u))"
    : "smoothstep(8.0, 12.0, u)";
  const balance = name==="balanced" ? "0.5 * f * (1.0-f) * (1.0-t)" : "0.0";
  const shader = wgsl.replace(/let outer = material_row[\s\S]+?let blurred = \(outer \+ 3.0 \* inner\) \* 0.125;/,`
      let u = material.frost / material.scale;
      let t = ${blend};
      let a = mix(0.2, 1.0, t);
      let w = mix(${name==="windowed" ? "0.57" : "0.6"}, 0.75, t);
      let v = 1.0-w;
      let f = fract(level);
      let d = ${balance};
      let inner_lod = min(ceil(level), level + d*v/w);
      let outer_lod = max(floor(level), level - d*w/v);
      let blurred = ${group("a","a","inner_lod","w*w")}
                  + ${group("a","3.0","level","w*v")}
                  + ${group("3.0","a","level","w*v")}
                  + ${group("3.0","3.0","outer_lod","v*v")};`);
  assert.notEqual(shader,wgsl);
  return shader;
}
const hash = text=>createHash("sha256").update(text).digest("hex");
const report = {
  version,
  os: execFileSync("sw_vers",["-productVersion"],{encoding:"utf8"}).trim(),
  build: execFileSync("sw_vers",["-buildVersion"],{encoding:"utf8"}).trim(),
  observations:[]
};
for (const adapter of ["hardware"]) {
  const browser = await launch(adapter);
  try {
    const session = await browser.newBrowserCDPSession();
    const {gpu} = await session.send("SystemInfo.getInfo");
    async function capture(name) {
      const original = mode === "deep" && await readFile(join(folder, version, "glass.mjs"), "utf8");
      // In the factorial run only the browser receives the crossed combinations.
      // The mip planner must always travel with its matching sampling shader.
      const filter = factorial ? (name === "sampling" || name === "deep" ? "deep" : "base") : name;
      const palette = capped ? "base" : factorial ? (name === "finish" || name === "deep" ? "deep" : "base") : name;
      const planner = capped || filter === "deep" ? study.planner(original) : original;
      const shader = study && filter !== "base" ? study.filter(wgsl, filter) : variant(filter);
      const paint = study && await readFile(join(folder, version, "material.mjs"), "utf8");
      const finish = study && palette !== "base" ? study.finish(paint, palette) : paint;
      assert.equal(shader===wgsl,filter==="base");
      if (factorial) assert.equal(finish===paint,palette==="base");
      const module=stripTypeScriptTypes(`
        import {mountTouchSlider, materialLayer, mountSurface, thicknesses} from "/${version}/index.mjs";
        import {prepareLayers} from "/${version}/glass.mjs";
        const shader=${JSON.stringify(shader)};
        let phase=0, stripeWidth=8;
        ${code}
        canvas.id="glass";
        window.change=([width,frame])=>{ stripeWidth=width; phase=frame; surface.invalidate(); };
        window.readBounds=(thickness="regular")=>prepareLayers({x: 432,y: 260,width: 160,height: 80,radius: 16,scale:devicePixelRatio,
          standard:{thickness}},1024*devicePixelRatio,600*devicePixelRatio).batches[0].layers[0].read;
      `);
      const dir=join(dest,adapter,name);
      await mkdir(dir,{recursive:true});
      for(const scale of [2,1]) {
        const page=await browser.newPage({viewport:{width:1230,height:970},deviceScaleFactor:scale,colorScheme:"light"});
        await installAdapterProbe(page,adapter);
        page.on("pageerror",e=>console.log("ERROR",e.message));
        page.setDefaultTimeout(30000);
        await page.route("**/*",async route=>{
          const path=new URL(route.request().url()).pathname;
          if(path.startsWith("/_astro/materials.")) return route.fulfill({body:module,contentType:"text/javascript"});
          if (study && path === "/"+version+"/material.mjs") {
            return route.fulfill({body:finish, contentType:"text/javascript"});
          }
          if (planner && path === "/"+version+"/glass.mjs") {
            return route.fulfill({body:planner, contentType:"text/javascript"});
          }
          if(path.startsWith("/"+version+"/")) return route.fulfill({path:join(folder,path)});
          return route.fulfill({path:join("site/dist",path.endsWith("/")?path+"index.html":path)});
        });
        await page.goto("http://127.0.0.1/showcase/materials/");
        await page.waitForFunction(()=>/^(WebGPU|WebGL 2|Opaque)/.test(document.querySelector("#mode").textContent));
        assert((await page.locator("#mode").textContent()).startsWith("WebGPU"));
        const device=await verifyAdapter(page,adapter);
        const bounds=await page.evaluate(()=>window.readBounds());
        await page.addStyleTag({content:".chart{position:fixed!important;left:0;top:0;width:640px;z-index:1;border-radius:0!important}"});
        const chart=page.locator(".chart");
        const settle=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
        for(const theme of ["light","dark"]){
          await page.emulateMedia({colorScheme:theme});
          for(const state of ["normal","shift"]){
            await page.locator("#swap").setChecked(state==="shift");
            await settle();
            const file=theme+"-"+state+"-"+scale+".png";
            await chart.screenshot({path:join(dir,file)});
            await page.locator("#protect").check();
            await settle();
            await chart.screenshot({path:join(dir,"protected-"+file)});
            await page.locator("#protect").uncheck();
          }
        }
        await page.locator("#swap").uncheck();
        // Repeat the standard sweep in both appearances for the moving SwiftUI chart.
        for (const theme of referencePhases || factorial || capped ? ["light","dark"] : ["dark"]) {
          await page.emulateMedia({colorScheme:theme});
          for (const width of referencePhases || theme === "light" ? [8] : widths) for (let i=0;i<=2*width;i++) {
            await page.evaluate(args=>window.change(args),[width,i%(2*width)]);
            await settle();
            const prefix = theme === "light" ? "light-phase" : width === 8 ? "phase" : "phase"+width;
            await page.screenshot({clip:{x:512,y:0,width:128,height:480},path:join(dir,prefix+"-"+scale+"-"+i+".png")});
          }
        }
        assert.deepEqual(await page.pageErrors(),[]);
        const reads = planner ? {
          planner: hash(planner),
          footprints: await page.evaluate(()=>["ultraThin","thin","regular","thick","ultraThick"].map(window.readBounds))
        } : {};
        report.observations.push({name,adapter,scale,bounds,...reads,shader:hash(shader),...(study ? {finish:hash(finish)} : {}),device,gpu:gpu.devices[0].deviceString,browser:browser.version()});
        console.log(adapter,name,scale,bounds);
        await page.close();
      }
    }
    if (capped) await capture(capped);
    else if (factorial) await Promise.all(["base", "sampling", "finish", "deep"].map(capture));
    else if (mode === "deep") await Promise.all(names.map(capture));
    else for (const name of names) await capture(name);
  } finally {await browser.close()}
}
await writeFile(join(dest,"capture.json"),JSON.stringify(report,null,2)+"\n");

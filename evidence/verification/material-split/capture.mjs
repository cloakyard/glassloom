// Run this experiment against a built materials page and an extracted Web ZIP.
// Only intercepted modules change. Vivid also turns up the saturation control.
import assert from "node:assert/strict";
import {readFile,readdir,mkdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {stripTypeScriptTypes} from "node:module";
import {launch,installAdapterProbe,verifyAdapter} from "../../../site/scripts/inspect/adapter.mjs";

const [folder,dest] = process.argv.slice(2);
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
  .replace("backdropKey: () => swap.checked","backdropKey: () => phase * 2 + Number(swap.checked)")
  .replace("...Array(16).fill(8)", "...Array(18).fill(8)")
  .replace("const x = Math.round(edge * el.width / 640);", `
    if (i===4) edge -= phase;
    const x = Math.round((i<4 ? edge : Math.max(edge,512)) * el.width / 640);`)
  .replace("ctx.fillRect(x, 0, Math.round(edge * el.width / 640) - x", "ctx.fillRect(x, 0, Math.max(0, Math.round(edge * el.width / 640) - x)");
function variant(name) {
  if (name==="base") return wgsl;
  // Four close taps and three rotated quartets. Both axes project to
  // ±0.5, ±1.5, …, ±5.5 pitches, with no repeated outer coordinates.
  const tap = (step,x,y) =>
    `textureSampleLevel(backdrop, filtering, uv + ${step} * vec2f(${x}, ${y}), level).rgb`;
  const close = [], far = [];
  for (const x of [-1,1]) for (const y of [-1,1]) close.push(tap("step_uv",x,y));
  for (let [x,y] of [[.5,3.5],[1.5,-4.5],[2.5,5.5]]) {
    for (let i=0;i<4;i++) {
      far.push(tap("tail",x,y));
      [x,y] = [-y,x];
    }
  }
  const narrow = name === "split";
  const pitch = narrow ? "min(u, 4.0 + 0.4*u)" : "min(1.2*u, 5.0 + 0.5*u)";
  const weight = narrow ? "clamp(0.5 - (u - 6.5) * 0.025, 0.3, 0.5)"
    : "clamp(0.45 - (u - 6.) * 0.025, 0.2, 0.45)";
  const shader = wgsl.replace(/let outer = material_row[\s\S]+?let blurred = \(outer \+ 3.0 \* inner\) \* 0.125;/,`
      let u = material.frost / material.scale;
      let tail = ${pitch} * material.scale / uv_scale;
      let close = (${close.join(" + ")}) * 0.25;
      let far = (${far.join(" + ")}) * (1./12.);
      let blurred = mix(far, close, ${weight});`);
  assert.notEqual(shader,wgsl);
  return shader;
}
const report = {version, observations:[]};
for (const adapter of ["hardware"]) {
  const browser = await launch(adapter);
  try {
    const session = await browser.newBrowserCDPSession();
    const {gpu} = await session.send("SystemInfo.getInfo");
    for (const name of ["base","split","extended","vivid"]) {
      const shader = variant(name);
      assert.equal(shader===wgsl,name==="base");
      const module=stripTypeScriptTypes(`
        import {mountTouchSlider, materialLayer, mountSurface, thicknesses} from "/${version}/index.mjs";
        import {prepareLayers} from "/${version}/glass.mjs";
        const shader=${JSON.stringify(shader)};
        let phase=0;
        ${code}
        canvas.id="glass";
        window.change=value=>{ phase=value; surface.invalidate(); };
        window.readBounds=()=>prepareLayers({x: 432,y: 260,width: 160,height: 80,radius: 16,scale:devicePixelRatio,
          standard:{thickness:"regular"}},1024*devicePixelRatio,600*devicePixelRatio).batches[0].layers[0].read;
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
          if(path.endsWith("/glass.mjs") && name!=="base") {
            const pitch = name==="split" ? "Math.min(frost, 4*scale + .4*frost)"
              : "Math.min(1.2*frost, 5*scale + .5*frost)";
            const original=await readFile(join(folder,path),"utf8");
            const body=original.replace("1 + .75 * frost", "1 + 5.5 * "+pitch);
            assert.notEqual(original,body);
            return route.fulfill({body,contentType:"text/javascript"});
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
          if (name==="vivid") {
            await page.locator("#saturation").evaluate(field=>{
              field.value="200";
              field.dispatchEvent(new Event("input",{bubbles:true}));
            });
          }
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
        for (let i=0;i<=16;i++) {
          await page.evaluate(frame=>window.change(frame),i%16);
          await settle();
          await page.screenshot({clip:{x:512,y:0,width:128,height:480},path:join(dir,"phase-"+scale+"-"+i+".png")});
        }
        assert.deepEqual(await page.pageErrors(),[]);
        report.observations.push({name,adapter,scale,bounds,device,gpu:gpu.devices[0].deviceString,browser:browser.version()});
        console.log(adapter,name,scale,bounds);
        await page.close();
      }
    }
  } finally {await browser.close()}
}
await writeFile(join(dest,"capture.json"),JSON.stringify(report,null,2)+"\n");

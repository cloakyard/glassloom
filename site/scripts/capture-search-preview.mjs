// Capture the packaged controls during real input. Use a new folder for each build.
import assert from "node:assert/strict";
import {mkdir,readdir,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {launch,installAdapterProbe,verifyAdapter} from "./inspect/adapter.mjs";
import {withTouch} from "./inspect/contact.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const [input,destination,flag,...rest]=process.argv.slice(2);
if (!destination || (flag && flag!=="--baseline") || rest.length)
  throw Error("Use capture-search-preview.mjs WEB_PACKAGE NEW_FOLDER [--baseline]");
const folder=resolve(input);
const modules=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(modules.length,1);
await mkdir(destination);
const browser=await launch("hardware");
const report={version:modules[0],browser:browser.version(),runs:[]};
try {
  for (const backend of ["solid","WebGL 2","WebGPU"]) for (const colorScheme of ["light","dark"]) {
    const page=await browser.newPage({viewport:{width:820,height:1180},deviceScaleFactor:2,
      isMobile:true,hasTouch:true,reducedMotion:"reduce",colorScheme});
    try {
      page.setDefaultTimeout(15000);
      if (backend==="solid") await page.addInitScript(disableGlassAPIs);
      else if (backend==="WebGL 2") await page.addInitScript(()=>Object.defineProperty(navigator,"gpu",{value:undefined}));
      else await installAdapterProbe(page,"hardware");
      await page.route("http://localhost/**",route=>route.fulfill({path:join(folder,new URL(route.request().url()).pathname)}));
      await page.goto("http://localhost/explore.html");
      if (backend!=="solid") await page.waitForSelector('#coast[data-renderer="'+backend+'"] [data-gl-tab-ink]');
      await page.getByRole("button",{name:"Search",exact:true}).tap();
      await page.waitForFunction(()=>document.querySelector(".bar").style.getPropertyValue("--gl-search-fold")==="1");
      const points=await page.evaluate(()=>Object.fromEntries([...document.querySelectorAll("[role=tab]")].map(tab=>{
        const r=tab.getBoundingClientRect();
        return [tab.id,[r.x+r.width/2,r.y+r.height/2]];
      })));
      const run={backend,colorScheme,points,states:{}};
      if (backend==="WebGPU") run.driver=await verifyAdapter(page,"hardware");
      if (backend==="WebGL 2") {
        run.driver=await page.evaluate(()=>{
          const gl=document.querySelector("#coast canvas+canvas").getContext("webgl2");
          const info=gl.getExtension("WEBGL_debug_renderer_info");
          return info && gl.getParameter(info.UNMASKED_RENDERER_WEBGL);
        });
        assert(run.driver && !/swiftshader|llvmpipe/i.test(run.driver));
      }
      const snap=async (stage,target)=>{
        const state=await page.evaluate(async()=>{
          await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve())));
          const dock=document.querySelector(".gl-destinations");
          const marker=dock.querySelector(".gl-selection");
          const rect=marker.getBoundingClientRect();
          return {renderer:document.querySelector("#coast").dataset.renderer,
            search:document.querySelector(".bar").dataset.glTabSearch,
            tab:dock.querySelector("[aria-selected=true]").id,
            preview:dock.querySelector("[data-gl-highlight]")?.id,
            center:rect.x+rect.width/2,opacity:+getComputedStyle(marker).opacity,
            motion:marker.getAnimations().length};
        });
        assert.equal(state.search,"selected");
        assert.equal(state.tab,"guide");
        assert.equal(state.preview,target);
        assert.equal(state.motion,0);
        if (!flag) assert.equal(state.opacity,Number(!!target));
        if (target) assert(Math.abs(state.center-points[target][0])<.15);
        if (backend!=="solid") assert.equal(state.renderer,backend);
        const file=[backend.replace(" ",""),colorScheme,stage].join("-")+".png";
        await page.screenshot({clip:{x:198,y:0,width:425,height:105},path:join(destination,file)});
        run.states[stage]={file,...state};
      };
      await snap("selected");
      await withTouch(page,async touch=>{
        await touch.start(...points.guide);
        await snap("press","guide");
        await touch.move(...points.saved);
        await snap("drag","saved");
        await touch.cancel();
        await snap("cancel");
      });
      await page.mouse.move(...points.guide);
      await page.mouse.down();
      await page.mouse.move(...points.route);
      await snap("mouse","route");
      await page.mouse.move(points.route[0],points.route[1]+110);
      await page.mouse.up();
      await snap("outside");
      assert.deepEqual(await page.pageErrors(),[]);
      report.runs.push(run);
      console.log(backend,colorScheme,"captured",Object.keys(run.states).length);
    } finally {await page.close();}
  }
  await writeFile(join(destination,"report.json"),JSON.stringify(report,null,2)+"\n");
} finally {await browser.close();}

// Capture the actual opaque and WebGL states. Gate only the shader response
// so the first state lasts long enough for a screenshot on a warm browser.
import assert from "node:assert/strict";
import {mkdir,readdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import {launch} from "./inspect/adapter.mjs";

const [input,destination,...rest]=process.argv.slice(2);
if (!destination || rest.length) throw Error("Use measure-dock-startup.mjs WEB_PACKAGE NEW_FOLDER");
const folder=resolve(input);
const modules=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(modules.length,1);
await mkdir(destination);
const browser=await launch("hardware");
try {
  console.log(browser.version(),modules[0]);
  for (const width of [402,820]) for (const colorScheme of ["light","dark"]) {
    const page=await browser.newPage({viewport:{width,height:width===402?874:1180},
      deviceScaleFactor:2,hasTouch:true,isMobile:true,colorScheme});
    let resume;
    const gate=new Promise(resolve=>{resume=resolve;});
    try {
      await page.addInitScript(()=>Object.defineProperty(navigator,"gpu",{value:undefined}));
      await page.route("http://localhost/**",async route=>{
        const path=new URL(route.request().url()).pathname;
        if (path.endsWith(".wgsl")) await gate;
        await route.fulfill({path:join(folder,path)});
      });
      const clip=width===402 ? {x:0,y:762,width,height:112} : {x:198,y:0,width:425,height:105};
      const snap=step=>page.screenshot({clip,path:join(destination,width+"-"+colorScheme+"-"+step+".png")});
      await page.goto("http://localhost/explore.html",{waitUntil:"domcontentloaded"});
      await page.waitForSelector('#coast[data-renderer^="Checking"]');
      await snap("before");
      resume();
      await page.waitForSelector('#coast[data-renderer="WebGL 2"] [data-gl-tab-ink]');
      await snap("after");
      const driver=await page.evaluate(()=>{
        const gl=document.querySelector("#coast canvas+canvas").getContext("webgl2");
        const info=gl.getExtension("WEBGL_debug_renderer_info");
        return info && gl.getParameter(info.UNMASKED_RENDERER_WEBGL);
      });
      console.log(width,colorScheme,driver ?? "unreported renderer");
    } finally {
      resume();
      await page.close();
    }
  }
} finally { await browser.close(); }

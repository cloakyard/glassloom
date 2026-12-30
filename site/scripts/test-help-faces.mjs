// Rest, hold and release the actual GPU control, retaining a 70 × 72 CSS pixel crop.
import assert from "node:assert/strict";
import {mkdir,readdir,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {launch} from "./inspect/adapter.mjs";

const [root,out]=process.argv.slice(2).map(x=>resolve(x));
const modules=(await readdir(root)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(modules.length,1);
const dir=join(root,modules[0]),files=new Set(await readdir(dir));
const browser=await launch("hardware");
const report={module:modules[0],chromium:browser.version(),runs:[]};
try {
  await mkdir(out);
  for (const api of ["webgpu","webgl"]) {
    const page=await browser.newPage({viewport:{width:390,height:340},deviceScaleFactor:2,
      colorScheme:"light",reducedMotion:"no-preference"});
    page.setDefaultTimeout(6000);
    try {
      await page.route("**/*",route=>{
        const url=new URL(route.request().url()),file=url.pathname.slice(1);
        if (url.origin!=="http://127.0.0.1") return route.abort();
        if (!file) return route.fulfill({contentType:"text/html",body:`<!doctype html>
          <link rel=stylesheet href="/layout.css"><style>
          body{font:14px system-ui;text-align:center;margin:24px auto}
          canvas{position:fixed;inset:0;width:100%;height:100%;z-index:-1}
          dialog{width:306px;height:222px}</style>
          <canvas></canvas><canvas hidden></canvas><button id="help">Help</button>
          <dialog><p>Plan your visit</p><button>Done</button></dialog>`});
        if (!files.has(file)) return route.abort();
        return route.fulfill({path:join(dir,file),contentType:file.endsWith(".css")?"text/css":"text/javascript"});
      });
      await page.goto("http://127.0.0.1/");
      await page.evaluate(async api=>{
        const {mountHelpLink,mountSurface,loadShader}=await import("/index.mjs");
        const [art,canvas]=document.querySelectorAll("canvas");
        const opener=document.querySelector("#help"),dialog=document.querySelector("dialog");
        const done=dialog.querySelector("button");
        let surface;
        const panel=mountHelpLink({opener,dialog,done,label:"Calendar help",invalidate:()=>surface?.invalidate()});
        surface=mountSurface({art,canvas,shader:loadShader,layers:[panel.layer],
          webgpu:api==="webgpu",webgl:api==="webgl",paintBackdrop(el){
            const ctx=el.getContext("2d");
            ctx.fillStyle="#fff";
            ctx.fillRect(0,0,el.width,el.height);
          },onState:s=>window.backend=s.backend});
        window.probe=()=>{
          const face=opener.firstElementChild;
          const {width,height}=face.getBoundingClientRect();
          const {radius,pressed}=panel.layer.material({width,height},2,false);
          return {open:dialog.open,live:face.hasAttribute("data-gl-live"),width,height,radius,pressed};
        };
        window.motion=()=>({opacity:Number(getComputedStyle(dialog).opacity),open:dialog.open,
          focus:document.activeElement.id||document.activeElement.textContent,
          inert:dialog.inert,animations:dialog.getAnimations().map(a=>a.effect.getTiming().duration)});
        window.unmount=()=>{surface.destroy();panel.destroy()};
      },api);
      await page.waitForFunction(()=>window.probe().live);
      const backend=await page.evaluate(()=>window.backend);
      assert.equal(backend,api==="webgpu"?"WebGPU":"WebGL 2");
      const driver=await page.evaluate(()=>{
        const canvas=document.querySelector("canvas + canvas");
        if (window.backend==="WebGPU") {
          const {vendor,architecture,isFallbackAdapter}=canvas.getContext("webgpu").getConfiguration().device.adapterInfo;
          return {vendor,architecture,isFallbackAdapter};
        }
        const gl=canvas.getContext("webgl2");
        return gl.getParameter(gl.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL);
      });
      if (api==="webgpu") assert.equal(driver.isFallbackAdapter,false);
      else assert.doesNotMatch(driver,/swiftshader|llvmpipe|software/i);
      const control=page.getByRole("button",{name:"Calendar help"});
      const {x,y,width,height}=await control.boundingBox();
      const cx=x+width/2,cy=y+height/2;
      const clip={x:cx-35,y:cy-36,width:70,height:72};
      const states={};
      async function record(name) {
        const state=await page.evaluate(()=>probe());
        assert.deepEqual(state,{live:true,width:24,height:24,radius:12,open:name==="open",pressed:name==="held"});
        const file=api+"-"+name+".png";
        await page.screenshot({path:join(out,file),clip,scale:"css"});
        states[name]={...state,file};
      }
      await page.mouse.move(cx,cy);
      await record("rest");
      await page.mouse.down();
      await page.evaluate(()=>new Promise(resolve=>setTimeout(resolve,230)));
      await record("held");
      await page.mouse.up();
      const opening=await page.evaluate(()=>new Promise(resolve=>setTimeout(()=>resolve(motion()),90)));
      assert(opening.open && opening.focus==="Done" && opening.opacity>0 && opening.opacity<1);
      await page.evaluate(()=>new Promise(resolve=>setTimeout(resolve,430)));
      await record("open");
      await page.keyboard.press("Escape");
      const closing=await page.evaluate(()=>motion());
      assert(!closing.open && closing.focus==="help" && closing.inert);
      await page.evaluate(()=>unmount());
      assert.deepEqual(await page.pageErrors(),[]);
      report.runs.push({backend,driver,states,opening,closing});
    } finally {await page.close()}
  }
  await writeFile(join(out,"faces.json"),JSON.stringify(report,null,2)+"\n");
} finally {await browser.close()}

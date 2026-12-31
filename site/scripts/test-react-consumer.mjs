// Exercise an extracted ZIP, or install GLASSLOOM_NPM_TARBALL in an isolated app.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp, readFile, readdir, rm, writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import {catalogs,checkDraftReturn} from "./test-editor-consumer.mjs";

const site = fileURLToPath(new URL("../",import.meta.url));
const tarball = process.env.GLASSLOOM_NPM_TARBALL;
const scratch = await mkdtemp(join(tarball ? tmpdir() : site,".react-consumer-"));
const root = join(scratch,"editor");
const app = join(root,"src");
const base = "/editor/";
const options = {root,base,configFile:false,publicDir:false,logLevel:"error"};
const flags = ["--enable-unsafe-webgpu","--use-angle=swiftshader","--enable-features=Vulkan","--use-vulkan=swiftshader"];

// Change the deadline without remounting, then revoke during a retry.
// A stale button must never be able to reauthorize artwork.
async function verifyRetry(page,url) {
  await page.clock.install();
  await page.addInitScript(() => {
    Object.defineProperty(navigator,"gpu",{value:undefined});
    const download = window.fetch;
    window.shaders = [];
    window.fetch = (url,options) => {
      if (String(url).endsWith(".wgsl") && window.shaders.push(options.signal) <= 2) {
        return new Promise((_, reject) => options.signal.addEventListener("abort",
          () => reject(options.signal.reason),{once:true}));
      }
      return download(url,options);
    };
  });
  await page.goto(url);
  const press = name => page.getByRole("button",{name,exact:true}).click();
  const retry = async accepted => {
    await press("Retry");
    assert.equal(await page.locator("body").getAttribute("data-accepted"),String(accepted));
  };
  await press("Deadline");
  await press("Enable");
  await page.waitForFunction(() => window.shaders.length === 1);
  await press("Deadline"); // Disable only for the next attempt.
  await page.clock.fastForward(5000);
  await page.waitForSelector("body[data-can-retry=true]");
  assert(await page.evaluate(() => window.shaders[0].aborted));
  await press("Pause");
  await retry(false);
  await press("Pause");
  await retry(true);
  await page.waitForFunction(() => window.shaders.length === 2);
  await page.clock.fastForward(32000);
  await retry(false);
  assert(!await page.evaluate(() => window.shaders[1].aborted));
  await press("Revoke");
  await retry(false);
  assert(await page.evaluate(() => window.shaders[1].aborted));
  assert(await page.evaluate(() => [...document.querySelectorAll("canvas")].every(el => el.width === 1)));
  await press("Replace");
  await page.waitForSelector("[data-gl-live]");
  assert.equal(await page.evaluate(() => window.shaders.length),3);
}

async function verifyReconfiguration(page,url,backend) {
  await page.addInitScript(backend => {
    const observe = (proto,key) => {
      const original = proto[key];
      proto[key] = function(...args) {
        document.body.dataset.setups = String(Number(document.body.dataset.setups ?? 0)+1);
        return original.apply(this,args);
      };
    };
    if (backend === "WebGPU") observe(GPUAdapter.prototype,"requestDevice");
    else {
      Object.defineProperty(navigator,"gpu",{value:undefined});
      observe(WebGL2RenderingContext.prototype,"createProgram");
    }
  },backend);
  await page.goto(url);
  const press = name => page.getByRole("button",{name,exact:true}).click();
  const state = () => page.evaluate(() => ({
    paints:Number(document.body.dataset.paints), setups:Number(document.body.dataset.setups),
  }));
  await press("Enable");
  await page.waitForSelector("[data-panel='0'][data-gl-live]");
  const before = await state();
  assert(before.setups > 0);
  const label = color => page.waitForFunction(color =>
    document.querySelector("[data-panel] span").style.color === color, color);
  await label("wheat");
  await press("Contrast");
  await label("white");
  // A CSS translation changes the optical plate without resizing it.
  const frames = await page.evaluate(() => {
    document.querySelector("[data-panel]").style.transform = "translateX(16px)";
    return document.body.dataset.frames;
  });
  await press("Layout");
  await page.waitForFunction(before => document.body.dataset.frames !== before,frames);
  for (let i = 1; i <= 4; i++) {
    const old = await page.locator("[data-panel]").elementHandle();
    await press("Swap");
    await page.waitForSelector("[data-panel='"+i+"'][data-gl-live]");
    await label("white");
    assert.equal(await old.evaluate(el => el.firstElementChild.style.color),"wheat");
    assert.equal(await old.getAttribute("data-gl-live"),null);
    if (i === 4) {
      await page.evaluate(async old => {
        const settle = () => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
        await settle();
        const frames = document.body.dataset.frames;
        old.dispatchEvent(new Event("scroll"));
        await settle();
        assertFrame(false);
        document.querySelector("[data-panel]").dispatchEvent(new Event("scroll"));
        await settle();
        assertFrame(true);
        function assertFrame(changed) {
          if ((document.body.dataset.frames !== frames) !== changed) throw Error("Wrong scroll source");
        }
      },old);
    }
    await old.dispose();
  }
  const swapped = await state();
  await press("Budget");
  await page.waitForFunction(() => document.querySelector("canvas").width === 64 &&
    document.querySelector("[data-panel]").hasAttribute("data-gl-live"));
  const resized = await state();
  await label("white");
  await press("Pause");
  await label("wheat");
  assert(await page.evaluate(() => [...document.querySelectorAll("canvas")].every(el => el.width === 1)));
  await press("Swap");
  await press("Revoke");
  await press("Pause");
  assert.deepEqual(await state(),resized);
  await press("Replace");
  await page.waitForSelector("[data-panel='5'][data-gl-live]");
  await label("white");
  await press("Contrast");
  await label("wheat");
  const restored = await state();
  assert.deepEqual(swapped,before,"changing panels rebuilt the renderer or repainted keyed artwork");
  assert.deepEqual(resized,{...before,paints:before.paints+1});
  assert.deepEqual(restored,{...before,paints:before.paints+2});
  // A host can update the same span while adaptive text owns the ink.
  // Forced colors and opt-out should both return the newest React style.
  await press("Contrast");
  await label("white");
  await press("Recolor");
  await press("Layout");
  await label("white");
  await page.emulateMedia({forcedColors:"active"});
  await label("navy");
  await page.waitForSelector("[data-panel='5']:not([data-gl-live])");
  await page.emulateMedia({forcedColors:"none",contrast:"more"});
  await page.waitForSelector("[data-panel='5'][data-gl-live]");
  await label("white");
  await press("Contrast");
  await label("navy");
  const initial = await state();
  const move = top => page.locator("canvas,[data-panel]").evaluateAll((nodes,top) => {
    for (const el of nodes) el.style.transform = "translateY("+top+"px)";
  },top);
  await move(900);
  await press("Viewport");
  await page.waitForFunction(() => [...document.querySelectorAll("canvas")].every(el => el.width === 1));
  await press("Pause");
  await move(0);
  await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
  assert.deepEqual(await state(),initial);
  await press("Pause");
  await page.waitForSelector("[data-panel='5'][data-gl-live]");
  assert.deepEqual(await state(),{...initial,paints:initial.paints+1});
  console.log(backend,"four panel swaps, budget change, protected and viewport resume",restored);
}

async function verifyPrivacy(page,url) {
  await page.goto(url);
  const button = name => page.getByRole("button",{name});
  const settle = () => page.evaluate(() => new Promise(done =>
    requestAnimationFrame(() => requestAnimationFrame(done))));
  const snapshot = () => page.evaluate(() => [
    Number(document.body.dataset.paints), ...Array.from(document.querySelectorAll("canvas"),el => el.width*el.height),
  ]);
  await button("Refresh 0").waitFor();
  await settle();
  // StrictMode can replay mount effects across an animation frame.
  // Measure only the commits following that initial setup.
  const [initial,...pixels] = await snapshot();
  assert(initial === 1 || initial === 2);
  assert.deepEqual(pixels,[16384,1]);
  const frames = () => page.locator("body").getAttribute("data-frames");
  const before = await frames();
  assert(Number(before) > 0);
  for (let n = 0; n < 20; n++) await button("Refresh "+n).evaluate(el => el.click());
  await button("Refresh 20").waitFor();
  await settle();
  assert.equal(await frames(),before,"unrelated React commits scheduled frames");
  assert.deepEqual(await snapshot(),[initial,16384,1],"unrelated React commits repainted the artwork");
  await button("Revoke").click();
  await settle();
  assert.deepEqual(await snapshot(),[initial,1,1]);
  await button("Replace").click();
  await settle();
  assert.deepEqual(await snapshot(),[initial+1,16384,1]);
  await button("Toggle").click();
  assert.deepEqual(await snapshot(),[initial+1]);
  await button("Revoke").click();
  await button("Toggle").click();
  await settle();
  assert.deepEqual(await snapshot(),[initial+1,1,1],"remounting canvases reauthorized a revoked source");
}

async function verifyHost(page,url,total,development) {
  const catalog = catalogs.find(items => items.split("|").length === total);
  assert(catalog);
  await page.goto(url+"?"+encodeURIComponent(catalog));
  const rail = page.locator(".gl-rail"), field = page.getByRole("spinbutton");
  const status = page.locator("output");
  await field.waitFor();
  assert.equal(await page.locator("body").getAttribute("data-mounts"),development ? "2" : "1");
  assert.equal(await rail.count(),1);
  assert.equal(await rail.locator("svg").count(),total+1);
  assert.equal(await page.locator(".gl-index svg,.gl-result").count(),0);
  const send = name => page.evaluate(name => window.dispatchEvent(new Event(name)),name);
  await field.fill("1.");
  await field.evaluate(el => el.setSelectionRange(0,2,"backward"));
  await send("catalog");
  await page.waitForSelector(".gl-glyph[aria-disabled=true]");
  await field.press("Control+k");
  const search = page.getByRole("searchbox");
  await search.fill("last");
  const result = page.getByRole("dialog").getByRole("button",{name:catalog.split("|").at(-1),exact:true});
  await page.locator(".gl-result svg").first().waitFor({state:"attached"});
  assert.equal(await page.locator(".gl-index svg").count(),total+1);
  const firstRow = await page.locator(".gl-result").first().elementHandle();
  await page.waitForSelector(".gl-result:not([hidden])[aria-disabled=true]");
  await search.press("Enter");
  assert.equal(await search.inputValue(),"last");
  assert.equal(await status.textContent(),"");
  // Reorder the retained result, change another icon and remove two tools
  // while the user's search and the draft behind the modal are both live.
  await search.evaluate(el => el.setSelectionRange(1,3,"backward"));
  const query = await search.elementHandle(), retained = await result.elementHandle();
  for (const alternate of [true,false]) {
    await send("replaceTools");
    await page.waitForFunction(n => document.querySelectorAll(".gl-result").length === n,alternate ? total-2 : total);
    const keys = alternate ? total-2 : total;
    assert.equal(await page.locator(".gl-rail-icon svg").count(),2*(keys+1));
    assert.equal(await page.locator('[data-symbol="revised"]').count(),alternate ? 2 : 0);
    assert.deepEqual(await query.evaluate(el => [document.activeElement === el,el.value,
      el.selectionStart,el.selectionEnd,el.selectionDirection]),[true,"last",1,3,"backward"]);
    assert(await retained.evaluate(el => el === document.querySelector(".gl-result:not([hidden])")));
  }
  await query.dispose();
  await retained.dispose();
  await send("catalog");
  await page.waitForSelector(".gl-result:not([hidden]):not([aria-disabled])");
  await search.press("Escape");
  assert.deepEqual(await field.evaluate(el => [document.activeElement === el,el.value,
    el.selectionStart,el.selectionEnd,el.selectionDirection]),[true,"1.",0,2,"backward"]);
  await field.press("Enter");
  await field.press("Control+k");
  await search.fill("last");
  assert(await firstRow.evaluate(row => row === document.querySelector(".gl-result")));
  await firstRow.dispose();
  await result.click();
  await page.waitForFunction(() => document.querySelector("output").textContent.includes("tool"));
  assert.equal(await status.textContent(),"commit 1, tool "+total+" at 2");
  assert.equal(await rail.locator("[data-key='"+total+"']").getAttribute(
    total === 13 ? "aria-current" : "aria-pressed"),total === 13 ? "page" : "true");
  for (let i=0;i<3;i++) {
    await rail.locator(".gl-find").click();
    await search.waitFor();
    await send("detach");
    await rail.waitFor({state:"detached"});
    assert.equal(await page.locator(".gl-name,.gl-index,.gl-rail-icon").count(),0);
    await send("attach");
    await rail.waitFor();
  }
  await rail.locator(".gl-find").click();
  await search.fill("last");
  await search.press("Enter");
  await page.waitForFunction(() => document.querySelector("output").textContent.includes("tool"));
  assert.equal(await status.textContent(),"tool "+total+" at 0");
}

async function verifyGlass(page,url,backend) {
  await page.addInitScript(backend => {
    if (backend !== "WebGPU") Object.defineProperty(navigator,"gpu",{value:undefined});
    else {
      const request = GPUAdapter.prototype.requestDevice;
      GPUAdapter.prototype.requestDevice = async function(...args) {
        return window.editorDevice = await request.apply(this,args);
      };
    }
    const get = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function(type,...args) {
      if (backend === "solid" && type === "webgl2") return null;
      const ctx = get.call(this,type,...args);
      if (ctx && (type === "webgpu" || type === "webgl2")) this.dataset.api = type;
      return ctx;
    };
  },backend);
  let shaders = 0;
  page.on("request",req => { if (new URL(req.url()).pathname.endsWith(".wgsl")) shaders++; });
  await page.goto(url);
  const field = page.getByRole("spinbutton");
  await field.waitFor();
  const live = page.locator(".gl-rail[data-gl-live]");
  if (backend !== "solid") await live.waitFor();
  assert.equal(await page.locator("canvas").nth(1).getAttribute("data-api"),
    backend === "solid" ? null : backend === "WebGPU" ? "webgpu" : "webgl2");
  const sample = () => page.evaluate(() => document.querySelector("canvas").getContext("2d").getImageData(5,5,1,1).data[0]);
  await page.waitForFunction(() => document.querySelector("canvas").getContext("2d").getImageData(5,5,1,1).data[3] === 255);
  const before = await sample();
  const undo = page.getByRole("button",{name:"Undo"});
  await checkDraftReturn(page,"1.","0",undo);
  await field.fill("1.");
  await page.waitForFunction(n => document.querySelector("canvas").getContext("2d").getImageData(5,5,1,1).data[0] > n,before);
  // The renderer may restart while the search field and the editor
  // behind it both own nonempty selections. Keep the same input nodes.
  const selection = el => [document.activeElement===el,el.value,el.selectionStart,el.selectionEnd,el.selectionDirection];
  const draft = await field.elementHandle();
  await draft.evaluate(el=>el.setSelectionRange(0,2,"backward"));
  await field.press("Control+k");
  const search = page.getByRole("searchbox");
  await search.fill("color");
  const query = await search.elementHandle();
  await query.evaluate(el=>el.setSelectionRange(1,4,"backward"));
  if (backend==="WebGPU") {
    await page.evaluate(()=>{
      const device = window.editorDevice;
      window.editorDevice = undefined;
      device.destroy();
    });
    await page.waitForFunction(()=>!!window.editorDevice);
  } else if (backend==="WebGL 2") {
    await page.evaluate(()=>{
      const canvas = document.querySelector('canvas[data-api="webgl2"]');
      window.loss = canvas.getContext("webgl2").getExtension("WEBGL_lose_context");
      window.loss.loseContext();
    });
    await live.waitFor({state:"detached"});
    await page.evaluate(()=>window.loss.restoreContext());
  }
  await page.setViewportSize({width:390,height:844});
  await page.waitForSelector('[data-gl-editor="phone"]');
  if (backend!=="solid") await live.waitFor();
  assert.deepEqual(await query.evaluate(selection),[true,"color",1,4,"backward"]);
  await search.press("Escape");
  assert.deepEqual(await draft.evaluate(selection),[true,"1.",0,2,"backward"]);
  assert(await undo.isDisabled());
  await query.dispose();
  await draft.dispose();
  await field.press("Enter");
  await undo.click();
  assert.equal(await field.inputValue(),"0");
  assert(await undo.isDisabled());
  await page.locator(".gl-find").tap();
  await page.getByRole("searchbox").fill("color");
  await page.getByRole("dialog").getByRole("button",{name:"Saturation"}).tap();
  await page.getByRole("spinbutton",{name:/Saturation/}).waitFor();
  await field.fill("-50");
  await field.press("Enter");
  await undo.tap();
  assert.equal(await field.inputValue(),"0");
  assert(await undo.isDisabled());
  await page.getByRole("button",{name:"Hide artwork"}).click();
  await page.waitForFunction(() => [...document.querySelectorAll("canvas")].every(el => el.width === 1 && el.height === 1));
  assert.equal(await live.count(),0);
  await page.getByRole("button",{name:"Show artwork"}).click();
  if (backend !== "solid") await live.waitFor();
  else assert.equal(await live.count(),0);
  assert.equal(shaders,backend === "solid" ? 0 : 1);
}

async function test(variant,main,development) {
  await writeFile(join(app,"main.tsx"),main);
  // Vite sets NODE_ENV on first use. Keep the dev server and production builds independent.
  process.env.NODE_ENV = development ? "development" : "production";
  const fromApp = createRequire(join(root,"package.json"));
  execFileSync(process.execPath,[join(tarball ? root : site,"node_modules/typescript/bin/tsc"),"-p",root],{stdio:"inherit"});
  const vite = await import(pathToFileURL(fromApp.resolve("vite")));
  const glass = variant === "glass" || variant === "glass dev", privacy = variant === "privacy";
  const local = {host:"127.0.0.1",port:0};
  let server;
  if (variant === "glass dev") {
    // Test Vite's dependency optimizer and the shader URL under a subpath.
    server = await vite.createServer({...options,server:local});
    await server.listen();
  } else {
    await vite.build(options);
    const assets = await readdir(join(root,"dist/assets"));
    assert.equal(assets.filter(name => name.endsWith(".wgsl")).length,glass || privacy ? 1 : 0);
    server = await vite.preview({...options,preview:local});
  }
  const url = "http://127.0.0.1:"+server.httpServer.address().port+base;
  try {
    for (const engine of development ? [chromium] : [chromium,firefox,webkit]) {
      const browser = await engine.launch(engine === chromium ? {args:flags} : {});
      try {
        const cases = privacy ? ["revoke","retry","WebGPU","WebGL 2"] : glass ? (engine === chromium ? ["WebGPU","WebGL 2","solid"] : ["solid"]) : [26,22,13];
        for (const item of cases) {
          const page = await browser.newPage({viewport:{width:1080,height:720},hasTouch:true});
          const errors = [];
          page.on("pageerror",e => errors.push(e.message));
          try {
            if (privacy && item === "revoke") await verifyPrivacy(page,url);
            else if (privacy && item === "retry") await verifyRetry(page,url);
            else if (privacy) await verifyReconfiguration(page,url,item);
            else if (glass) await verifyGlass(page,url,item);
            else await verifyHost(page,url,item,development);
            assert.deepEqual(errors,[]);
          } catch (error) {
            console.error(engine.name(),variant,item,errors);
            throw error;
          } finally { await page.close(); }
        }
        console.log(engine.name(),browser.version(),variant,cases.join(", "),"passed");
      } finally { await browser.close(); }
    }
  } finally { await server.close(); }
}

try {
  const packaged = process.env.GLASSLOOM_WEB_PACKAGE;
  const web = packaged ? resolve(packaged) : join(scratch,"web");
  if (!packaged) execFileSync(process.execPath,[join(site,"../ports/web/build.mjs"),web]);
  execFileSync(process.execPath,[join(web,"create-react.mjs"),root,...(tarball ? [] : ["--standalone"])]);
  const modules = (await readdir(app)).filter(name => /^glassloom-[a-f0-9]{16}$/.test(name));
  assert.equal(modules.length,tarball ? 0 : 1);
  if (tarball) {
    const name = "@cloakyard/glassloom";
    execFileSync("npm",["install","--no-save","--ignore-scripts","--no-fund","--no-audit",resolve(tarball)],
      {cwd:root,stdio:"inherit"});
    const manifest = async dir => JSON.parse(await readFile(join(dir,"package.json"),"utf8"));
    const installed = await manifest(join(root,"node_modules",name));
    assert.equal(installed.name,name);
    assert.equal(installed.version,(await manifest(root)).dependencies[name]);
  }
  const entry = await readFile(join(app,"main.tsx"),"utf8");
  const fixture = async file => {
    const text = await readFile(new URL(file,import.meta.url),"utf8");
    return tarball ? text.replaceAll(/\.\/glassloom\/(react(?:-glass)?|editor\.css)(?:\.mjs)?"/g,'@cloakyard/glassloom/$1"')
      : text.replaceAll("./glassloom/","./"+modules[0]+"/");
  };
  const host = await fixture("react-consumer.tsx");
  if (tarball) await test("glass dev",entry,true);
  await test("strict development",host,true);
  await test("privacy",await fixture("react-privacy.tsx"),true);
  await test("solid production",host,false);
  await test("glass",entry,false);
} finally {
  await rm(scratch,{recursive:true,force:true});
}

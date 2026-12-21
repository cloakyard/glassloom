// Compile only the distributed files. An extracted ZIP is mandatory in CI.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp, readFile, readdir, rm, writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build,preview} from "vite";
import {chromium,firefox,webkit} from "playwright";
import {catalogs} from "./test-editor-consumer.mjs";

const site = fileURLToPath(new URL("../",import.meta.url));
const scratch = await mkdtemp(join(site,".react-consumer-"));
const root = join(scratch,"editor");
const app = join(root,"src");
const base = "/editor/";
const options = {root,base,configFile:false,publicDir:false,logLevel:"error"};
const flags = ["--enable-unsafe-webgpu","--use-angle=swiftshader","--enable-features=Vulkan","--use-vulkan=swiftshader"];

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
  await field.fill("1.");
  await field.evaluate(el => el.setSelectionRange(0,2,"backward"));
  await field.press("Control+k");
  const search = page.getByRole("searchbox");
  await search.fill("last");
  const result = page.getByRole("dialog").getByRole("button",{name:catalog.split("|").at(-1),exact:true});
  const send = name => page.evaluate(name => window.dispatchEvent(new Event(name)),name);
  await send("catalog");
  await page.waitForSelector(".gl-result:not([hidden])[aria-disabled=true]");
  await search.press("Enter");
  assert.equal(await search.inputValue(),"last");
  assert.equal(await status.textContent(),"");
  await send("catalog");
  await page.waitForSelector(".gl-result:not([hidden]):not([aria-disabled])");
  await search.press("Escape");
  assert.deepEqual(await field.evaluate(el => [document.activeElement === el,el.value,
    el.selectionStart,el.selectionEnd,el.selectionDirection]),[true,"1.",0,2,"backward"]);
  await field.press("Enter");
  await field.press("Control+k");
  await search.fill("last");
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
  await field.fill("1.");
  await page.waitForFunction(n => document.querySelector("canvas").getContext("2d").getImageData(5,5,1,1).data[0] > n,before);
  await page.setViewportSize({width:390,height:844});
  await page.waitForSelector('[data-gl-editor="phone"]');
  assert.equal(await field.inputValue(),"1.");
  await field.press("Enter");
  const undo = page.getByRole("button",{name:"Undo"});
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
  execFileSync(join(site,"node_modules/.bin/tsc"),["-p",root],{stdio:"inherit"});
  await build({...options,...(development ? {define:{"process.env.NODE_ENV":'"development"'}} : {})});
  const assets = await readdir(join(root,"dist/assets"));
  const glass = variant === "glass", privacy = variant === "privacy";
  assert.equal(assets.filter(name => name.endsWith(".wgsl")).length,glass || privacy ? 1 : 0);
  const server = await preview({...options,preview:{host:"127.0.0.1",port:0}});
  const url = "http://127.0.0.1:"+server.httpServer.address().port+base;
  try {
    for (const engine of development ? [chromium] : [chromium,firefox,webkit]) {
      const browser = await engine.launch(engine === chromium ? {args:flags} : {});
      try {
        const cases = privacy ? ["revoke"] : glass ? (engine === chromium ? ["WebGPU","WebGL 2","solid"] : ["solid"]) : [26,22,13];
        for (const item of cases) {
          const page = await browser.newPage({viewport:{width:1080,height:720},hasTouch:true});
          const errors = [];
          page.on("pageerror",e => errors.push(e.message));
          try {
            if (privacy) await verifyPrivacy(page,url);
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
  execFileSync(process.execPath,[join(web,"create-react.mjs"),root]);
  const modules = (await readdir(app)).filter(name => /^glassloom-[a-f0-9]{16}$/.test(name));
  assert.equal(modules.length,1);
  const entry = await readFile(join(app,"main.tsx"),"utf8");
  const fixture = async file => (await readFile(new URL(file,import.meta.url),"utf8"))
    .replaceAll("./glassloom/","./"+modules[0]+"/");
  const host = await fixture("react-consumer.tsx");
  await test("strict development",host,true);
  await test("privacy",await fixture("react-privacy.tsx"),true);
  await test("solid production",host,false);
  await test("glass",entry,false);
} finally {
  await rm(scratch,{recursive:true,force:true});
}

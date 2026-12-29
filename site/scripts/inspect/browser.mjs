import {createHash} from "node:crypto";
import {searchScenes,replaySearch} from "./search-scene.mjs";
import {isDeepStrictEqual} from "node:util";
import {installAdapterProbe,verifyAdapter} from "./adapter.mjs";
import {disableGlassAPIs} from "../opaque-rendering.mjs";
import {editorScenes, readyEditor, replayEditor} from "./editor-scene.mjs";
import {views,replayViews} from "./views-scene.mjs";
import {scrollScenes,replayScroll} from "./scroll-scene.mjs";
import {playerScenes,replayPlayer} from "./player-scene.mjs";
import {scenes, replay} from "./scenes.mjs";

// Bind each route to one registered replay and its own host script. Keep
// executable functions separate from the JSON catalog returned by the CLI.
const drivers = new Map();
for (const [collection,play,script,touch] of [
  [scenes,replay,"app.mjs",false],
  [editorScenes,replayEditor,"editor.mjs",false],
  [{"editor/views":views},replayViews,"editor.mjs",true],
  [searchScenes,replaySearch,"explore.mjs",true],
  [playerScenes,replayPlayer,"player.mjs",true],
  [scrollScenes,replayScroll,"scroll.mjs",true],
]) {
  for (const [name,definition] of Object.entries(collection)) {
    if (drivers.has(name)) throw new Error("Duplicate inspection scene");
    drivers.set(name,{definition,play,script,touch});
  }
}
export const catalog = Object.fromEntries([...drivers].map(([name,{definition}])=>[name,definition]));
export {launch} from "./adapter.mjs";
const mime = {html:"text/html",css:"text/css",mjs:"text/javascript",wgsl:"text/plain",wasm:"application/wasm"};
const origin = "http://127.0.0.1";
export const settle = page => page.evaluate(async () => {
  await document.fonts.ready;
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
});

const lensSelector = path => path==="/explore.html" ? "#coast > canvas + canvas" :
  path==="/editor.html" ? "#glass" : "#lens";

// A ready label and two animation frames can both precede the first
// completed glass draw. Wait once per interactive document, never between
// contact samples. The session deadline also covers a stalled GPU queue.
export async function initialDraw(page,path,renderer) {
  if (renderer==="opaque") return {method:"none",waitMs:0};
  const result = await page.evaluate(async ({selector,renderer})=>{
    const canvas = document.querySelector(selector);
    const start = performance.now();
    if (renderer==="webgpu") {
      const device = canvas?.getContext("webgpu")?.getConfiguration()?.device;
      if (!device) return null;
      await device.queue.onSubmittedWorkDone();
    } else {
      const gl = canvas?.getContext("webgl2");
      const fence = gl?.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE,0);
      if (!fence) return null;
      try {
        gl.flush();
        for (;;) {
          // Yield to a browser task before polling a WebGL sync object.
          await new Promise(requestAnimationFrame);
          const state = gl.clientWaitSync(fence,0,0);
          if (state===gl.CONDITION_SATISFIED || state===gl.ALREADY_SIGNALED) break;
          if (state!==gl.TIMEOUT_EXPIRED || gl.isContextLost()) return null;
        }
      } finally { gl.deleteSync(fence); }
    }
    return Math.round((performance.now()-start)*10)/10;
  },{selector:lensSelector(path),renderer});
  if (result===null) throw new InspectionError("failed","initial-draw-unavailable");
  return {method:renderer==="webgpu" ? "queue" : "fence",waitMs:result};
}

export class InspectionError extends Error {
  constructor(status, reason) {
    super(reason);
    this.status = status;
  }
}

// No server, real profile or arbitrary destination. The route table closes
// over an immutable build. Identify the response inside the loaded document.
export async function openScene(browser, options, pendingBundle, token) {
  const {scene,scenario,renderer,viewport,scale,appearance,reducedMotion} = options;
  const registered = scene.startsWith("app/");
  const {definition:{path},script,touch} = registered
    ? {definition:{path:"/inspect.html"},script:"inspect.mjs",touch:true} : drivers.get(scene);
  const context = await browser.newContext({viewport,deviceScaleFactor:scale,colorScheme:appearance,
    hasTouch:options.interactive || scenario === "touch-cancel" || touch,
    reducedMotion:reducedMotion ? "reduce" : "no-preference",
    serviceWorkers:"block",acceptDownloads:false,locale:"en-US",timezoneId:"UTC"});
  try {
    context.setDefaultTimeout(8000);
    const documentURL = origin + path;
    const page = await context.newPage();
    // Creating a fresh browsing context can overlap packaging. Navigation
    // must wait until the immutable files for this generation are ready.
    const bundle = await pendingBundle;
    const host = {context,page,token,bundle,documentURL,errors:0,blocked:0};
    page.on("pageerror",() => host.errors++);
    context.on("page",popup => { host.blocked++; void popup.close().catch(() => {}); });
    await context.routeWebSocket("**/*",socket => { host.blocked++; return socket.close(); });
    await context.route("**/*",route => {
      const url = new URL(route.request().url());
      const name = url.pathname.slice(1);
      const type = mime[name.split(".").pop()];
      const allowed = url.href === documentURL || name === script || name.startsWith(bundle.version+"/");
      const bytes = bundle.files.get(name);
      if (url.origin !== origin || !allowed || !bytes || !type || route.request().method() !== "GET") {
        host.blocked++;
        return route.abort();
      }
      if (url.href !== documentURL) return route.fulfill({body:bytes,contentType:type});
      // A response-specific marker is never written to the distributed app.
      const body = bytes.toString().replace(/<meta charset="utf-8">/i,
        match => match + '<meta name="inspection-build" content="' + token + '">');
      // Coastline has a single inline module bootstrap. Allow only those
      // exact bytes in the immutable host, with no general inline scripts.
      const bootstrap = script==="explore.mjs" && body.match(/<script type="module">([\s\S]*?)<\/script>/)?.[1];
      const inline = bootstrap ? " 'sha256-"+createHash("sha256").update(bootstrap.replaceAll("\r\n","\n")).digest("base64")+"'" : "";
      // Registered apps can opt into the bundled Rust grid. Permit Wasm
      // compilation only there, keeping dynamic JavaScript disabled.
      const wasm = registered ? " 'wasm-unsafe-eval'" : "";
      return route.fulfill({body,contentType:type,headers:{
        "Content-Security-Policy":"default-src 'none'; script-src 'self'" + inline + wasm + "; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'"
      }});
    });
    if (renderer === "opaque") await page.addInitScript(disableGlassAPIs);
    if (renderer === "webgl") await page.addInitScript(() => Object.defineProperty(navigator,"gpu",{value:undefined}));
    await installAdapterProbe(page,options.adapter);
    await page.goto(documentURL);
    return host;
  } catch (error) {
    await context.close();
    throw error;
  }
}

// Only used on the synthetic range after a checked step. Always follow
// this provisional replay with an independent, clean context.
export async function previewStyle(host, patch, token) {
  const {page} = host;
  const updated = await page.evaluate(({patch,previous,token}) => {
    const marker = document.querySelector('meta[name="inspection-build"]');
    const styles = document.querySelectorAll("style");
    if (marker?.content !== previous || styles.length !== 1 || styles[0].textContent !== patch.previous) return false;
    styles[0].textContent = patch.css;
    if (styles[0].textContent !== patch.css) return false;
    // Moving a lens need not change its size or trigger ResizeObserver.
    window.dispatchEvent(new Event("resize"));
    marker.content = token;
    return true;
  }, {patch,previous:host.token,token});
  if (!updated) throw new InspectionError("stale","style-identity");
  host.token = token;
  await page.locator("#volume").press("ArrowLeft");
}

export async function ready(page, path) {
  if (path==="/inspect.html") {
    const value = await page.waitForFunction(() => {
      const backend = document.body?.dataset.glInspectReady;
      return ["WebGPU","WebGL 2","Solid"].includes(backend) && backend;
    });
    try { return await value.jsonValue(); } finally { await value.dispose(); }
  }
  if (path==="/explore.html") {
    const result = await page.waitForFunction(() => {
      const backend = document.querySelector("#coast")?.dataset.renderer;
      if (backend==="WebGPU" || backend==="WebGL 2") return backend;
      if (backend?.startsWith("Opaque")) return "Solid";
    });
    try { return await result.jsonValue(); } finally { await result.dispose(); }
  }
  if (path==="/editor.html") return readyEditor(page);
  const result = await page.waitForFunction(() => {
    const status = document.querySelector("p[role=status]:not(#diagnostic)")?.textContent;
    const lens = document.querySelector("#lens");
    if (!lens) return false;
    if (!lens.hidden && status === "WebGPU · Shared glass shader") return "WebGPU";
    if (!lens.hidden && status === "WebGL 2 · Shared glass shader") return "WebGL 2";
    if (lens.hidden && status?.startsWith("Opaque · ")) return "Solid";
  });
  try { return await result.jsonValue(); } finally { await result.dispose(); }
}

// Never publish a screenshot from the wrong document, an unapproved
// surface or a page with a protected field. No editor text leaves the page.
export async function receipt(host, path) {
  const {page,token,documentURL} = host;
  if (page.url() !== documentURL) throw new InspectionError("stale","navigation");
  const state = await page.evaluate(({token,selector}) => {
    const markers = document.querySelectorAll('meta[name="inspection-build"]');
    if (markers.length !== 1 || markers[0].content !== token) return "stale";
    if (document.querySelector('input[type=password], [data-gl-private], iframe, #remove:not([hidden])') ||
        [...document.querySelectorAll("*")].some(el => el.shadowRoot) ||
        [...document.querySelectorAll('input[type=file]')].some(el => el.files.length)) return "protected";
    const canvas = document.querySelector(selector);
    return {lens:!!canvas?.checkVisibility({opacityProperty:true,visibilityProperty:true})};
  },{token,selector:lensSelector(path)});
  if (state === "stale") throw new InspectionError("stale","document-identity");
  if (state === "protected") throw new InspectionError("blocked","protected-content");
  if (host.blocked) throw new InspectionError("blocked","unexpected-request");
  if (host.errors) throw new InspectionError("failed","page-error");
  return state;
}

export async function inspectScene(host, options, current, {preview = false} = {}) {
  const {page} = host;
  const {scene,scenario,capture,renderer} = options;
  const {path} = catalog[scene];
  const images = new Map();
  let stable = async () => {};
  const photograph = async name => {
    const before = await receipt(host,path);
    await stable();
    const bytes = await page.screenshot({type:"png"});
    await stable();
    const after = await receipt(host,path);
    if (!isDeepStrictEqual(before,after)) throw new InspectionError("stale","changed-during-capture");
    images.set(name,bytes);
    return bytes;
  };
  const checkpoint = async (name,expected,read) => {
    stable = async () => {
      if (!isDeepStrictEqual(expected,await read())) throw new InspectionError("stale","observation-changed");
    };
    if (capture === "frames") return photograph(name);
  };
  // Check before renderer readiness too. Protected content can itself
  // obscure the canvas and stop the application from finishing startup.
  await receipt(host,path);
  const backend = await ready(page,path);
  if (!preview) await settle(page);
  const requested = {webgpu:"WebGPU",webgl:"WebGL 2",opaque:"Solid"}[renderer];
  const initial = await receipt(host,path);
  if (backend !== requested || initial.lens !== (requested !== "Solid"))
    throw new InspectionError("unsupported","renderer-mismatch");
  const verify = async () => {
    try { return await verifyAdapter(page,options.adapter); }
    catch { throw new InspectionError("unsupported","hardware-adapter-unconfirmed"); }
  };
  const adapter = await verify();
  await current();
  const {play} = drivers.get(scene);
  const {checks,observations} = await play(page,catalog[scene],scenario,checkpoint,options);
  // A preview only runs the range adapter, which already waits two
  // animation frames for the new geometry. Recheck after settling on replay.
  if (!preview) await settle(page);
  const final = await receipt(host,path);
  if (final.lens !== initial.lens || await ready(page,path) !== backend)
    throw new InspectionError("failed","renderer-changed");
  const failures = checks.filter(c => !c.pass);
  if (capture === "always" || (capture === "failure" && failures.length) ||
      (capture === "frames" && !images.has("final"))) await photograph("final");
  await receipt(host,path);
  await stable();
  if (adapter && !isDeepStrictEqual(adapter,await verify()))
    throw new InspectionError("stale","adapter-changed");
  return {backend,adapter,observations,failures,checked:checks.length,images};
}

import {isDeepStrictEqual} from "node:util";
import {installAdapterProbe,verifyAdapter} from "./adapter.mjs";
import {disableGlassAPIs} from "../opaque-rendering.mjs";
import {editorScenes, readyEditor, replayEditor} from "./editor-scene.mjs";
import {playerScenes,replayPlayer} from "./player-scene.mjs";
import {scenes, replay} from "./scenes.mjs";

export const catalog = {...scenes,...editorScenes,...playerScenes};
export {launch} from "./adapter.mjs";
const mime = {html:"text/html",css:"text/css",mjs:"text/javascript",wgsl:"text/plain"};
const origin = "http://127.0.0.1";
const settle = page => page.evaluate(async () => {
  await document.fonts.ready;
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
});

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
  const {path} = catalog[scene];
  const context = await browser.newContext({viewport,deviceScaleFactor:scale,colorScheme:appearance,
    hasTouch:scenario === "touch-cancel" || Object.hasOwn(playerScenes,scene),reducedMotion:reducedMotion ? "reduce" : "no-preference",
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
      const allowed = url.href === documentURL || name === "app.mjs" || name === "editor.mjs" ||
        (Object.hasOwn(playerScenes,scene) && name === "player.mjs") ||
        name.startsWith(bundle.version+"/");
      const bytes = bundle.files.get(name);
      if (url.origin !== origin || !allowed || !bytes || !type || route.request().method() !== "GET") {
        host.blocked++;
        return route.abort();
      }
      if (url.href !== documentURL) return route.fulfill({body:bytes,contentType:type});
      // A response-specific marker is never written to the distributed app.
      const body = bytes.toString().replace(/<meta charset="utf-8">/i,
        match => match + '<meta name="inspection-build" content="' + token + '">');
      return route.fulfill({body,contentType:type,headers:{
        "Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'"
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

async function ready(page, editor) {
  if (editor) return readyEditor(page);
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
async function receipt(host, editor) {
  const {page,token,documentURL} = host;
  if (page.url() !== documentURL) throw new InspectionError("stale","navigation");
  const state = await page.evaluate(({token,editor}) => {
    const markers = document.querySelectorAll('meta[name="inspection-build"]');
    if (markers.length !== 1 || markers[0].content !== token) return "stale";
    if (document.querySelector('input[type=password], [data-gl-private], iframe, #remove:not([hidden])') ||
        [...document.querySelectorAll("*")].some(el => el.shadowRoot) ||
        [...document.querySelectorAll('input[type=file]')].some(el => el.files.length)) return "protected";
    const canvas = document.querySelector(editor ? "#glass" : "#lens");
    return {lens:!!canvas?.checkVisibility({opacityProperty:true,visibilityProperty:true})};
  },{token,editor});
  if (state === "stale") throw new InspectionError("stale","document-identity");
  if (state === "protected") throw new InspectionError("blocked","protected-content");
  if (host.blocked) throw new InspectionError("blocked","unexpected-request");
  if (host.errors) throw new InspectionError("failed","page-error");
  return state;
}

export async function inspectScene(host, options, current, {preview = false} = {}) {
  const {page} = host;
  const {scene,scenario,capture,renderer} = options;
  const editor = Object.hasOwn(editorScenes,scene);
  const images = new Map();
  let stable = async () => {};
  const photograph = async name => {
    const before = await receipt(host,editor);
    await stable();
    const bytes = await page.screenshot({type:"png"});
    await stable();
    const after = await receipt(host,editor);
    if (!isDeepStrictEqual(before,after)) throw new InspectionError("stale","changed-during-capture");
    images.set(name,bytes);
  };
  const checkpoint = async (name,expected,read) => {
    stable = async () => {
      if (!isDeepStrictEqual(expected,await read())) throw new InspectionError("stale","observation-changed");
    };
    if (capture === "frames") await photograph(name);
  };
  // Check before renderer readiness too. Protected content can itself
  // obscure the canvas and stop the application from finishing startup.
  await receipt(host,editor);
  const backend = await ready(page,editor);
  if (!preview) await settle(page);
  const requested = {webgpu:"WebGPU",webgl:"WebGL 2",opaque:"Solid"}[renderer];
  const initial = await receipt(host,editor);
  if (backend !== requested || initial.lens !== (requested !== "Solid"))
    throw new InspectionError("unsupported","renderer-mismatch");
  const verify = async () => {
    try { return await verifyAdapter(page,options.adapter); }
    catch { throw new InspectionError("unsupported","hardware-adapter-unconfirmed"); }
  };
  const adapter = await verify();
  await current();
  const play = editor ? replayEditor : Object.hasOwn(playerScenes,scene) ? replayPlayer : replay;
  const {checks,observations} = await play(page,catalog[scene],scenario,checkpoint,options);
  // A preview only runs the range adapter, which already waits two
  // animation frames for the new geometry. Recheck after settling on replay.
  if (!preview) await settle(page);
  const final = await receipt(host,editor);
  if (final.lens !== initial.lens || await ready(page,editor) !== backend)
    throw new InspectionError("failed","renderer-changed");
  const failures = checks.filter(c => !c.pass);
  if (capture === "always" || (capture === "failure" && failures.length) ||
      (capture === "frames" && !images.has("final"))) await photograph("final");
  await receipt(host,editor);
  await stable();
  if (adapter && !isDeepStrictEqual(adapter,await verify()))
    throw new InspectionError("stale","adapter-changed");
  return {backend,adapter,observations,failures,checked:checks.length,images};
}

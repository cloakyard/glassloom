// JSON lines over standard I/O. A request can operate only on a registered
// synthetic page, and never supplies a script, URL, selector or output path.
import {createInterface} from "node:readline";
import {mkdir,mkdtemp,rm} from "node:fs/promises";
import {basename,join} from "node:path";
import {isDeepStrictEqual} from "node:util";
import {setTimeout as delay} from "node:timers/promises";
import {catalog,launch,openScene,receipt,ready,settle,InspectionError} from "./browser.mjs";
import {verifyAdapter} from "./adapter.mjs";
import {openTouch} from "./contact.mjs";
import {sources,build} from "./package.mjs";
import {failure,saveImages} from "./session.mjs";
import {diagnoseHit,inspectTree,targetHandle,traceBounds,verifyTargets} from "./tree.mjs";

const token = value => typeof value==="string" && /^[A-Za-z][\w.-]{0,63}$/.test(value);
const keys = new Set(["Tab","Shift+Tab","Enter","Escape","Space","Backspace","Delete",
  "ArrowLeft","ArrowRight","ArrowUp","ArrowDown","Home","End","PageUp","PageDown"]);
const touchOps = ["touchStart","touchMove","touchEnd","touchCancel","touchStroke"];
const ops = ["tree","probe","verify","snapshot","click","tap","focus","fill","key","down","move","up",...touchOps,
  "wait","background","reset","reload","quit"];
const reject = reason => { throw new InspectionError("invalid",reason); };

export async function drive(root,command,options,emit,signal) {
  const {scene,renderer,adapter,viewport} = options;
  const app = scene.startsWith("app/") ? scene.slice(4) : null;
  const path = app ? "/inspect.html" : catalog[scene].path;
  const base = join(root,"target","inspect");
  await mkdir(base,{recursive:true});
  const directory = await mkdtemp(join(base,"session-"));
  const session = basename(directory);
  const browser = await launch(adapter);
  const backend = {webgpu:"WebGPU",webgl:"WebGL 2",opaque:"Solid"}[renderer];
  const source = app==="aperture" ? "site/src/aperture" : app ? "examples/inspect/"+app : catalog[scene].source;
  let host, bundle, input, generation=0, capture=0, held=false, touch, gpu;
  const close = async () => {
    const old = host;
    host = undefined;
    held = false;
    // Closing the context also releases any unfinished contact and its
    // CDP session, even when a previous command hit the deadline.
    touch = undefined;
    await old?.context.close().catch(()=>{});
  };
  const interrupt = () => { void close(); };
  signal.addEventListener("abort",interrupt);
  async function guard() {
    if (!host || (await sources(root,app)).id!==input) throw new InspectionError("stale","reload-required");
    const state = await receipt(host,path);
    if (state.lens!==(backend!=="Solid")) throw new InspectionError("unsupported","renderer-mismatch");
    if (!isDeepStrictEqual(gpu,await verifyAdapter(host.page,adapter)))
      throw new InspectionError("stale","adapter-changed");
  }
  async function load(rebuild,deadline) {
    await close();
    generation++;
    if (rebuild) {
      const src = await sources(root,app);
      bundle = await build(src,deadline);
      input = src.id;
    }
    host = await openScene(browser,{...options,interactive:true},bundle,session+"-"+generation+"-"+input);
    await receipt(host,path);
    const active = await ready(host.page,path);
    if (active!==backend) throw new InspectionError("unsupported","renderer-mismatch");
    if (scene.startsWith("player/")) await host.page.evaluate(()=>window.player.interactive());
    await settle(host.page);
    gpu = await verifyAdapter(host.page,adapter);
    await guard();
    return {ops,backend,adapter:gpu,viewport,scale:options.scale,source,browser:browser.version()};
  }
  function point(req) {
    if (req.x===undefined && req.y===undefined) return;
    if (!(Number.isFinite(req.x) && Number.isFinite(req.y) && req.x>=0 && req.x<viewport.width &&
          req.y>=0 && req.y<viewport.height)) reject("bad-point");
    return {x:req.x,y:req.y};
  }
  async function action(req) {
    await guard();
    if (req.trace===undefined) return dispatch(req);
    const {targets,ms} = req.trace ?? {};
    if (!["tap","click","down","move","up",...touchOps,
          "focus","key","fill","background","wait"].includes(req.op) ||
        !Array.isArray(targets) || !targets.every(token)) reject("bad-trace");
    try {
      const {result,trace,clockStart} = await traceBounds(host.page,targets,()=>dispatch(req),ms);
      if (result.touch) {
        // Browser pointer timestamps and frame samples share a time origin.
        // A trace started during a hold has a negative contact offset.
        trace.touchStartMs = Math.round(result.touch.clockStart-clockStart);
        delete result.touch.clockStart;
      }
      // A transition can continue after dispatch. Publish the settled
      // hierarchy while preserving the exact point of a rejected hit.
      if (result.passed!==false) result.tree = await inspectTree(host.page);
      return {...result,trace};
    } catch (error) {
      if (error instanceof RangeError) reject("unknown-trace-target");
      if (error instanceof TypeError) reject("bad-trace");
      throw error;
    }
  }
  function validateStroke({path,endMs}) {
    if (!Array.isArray(path) || !path.length || path.length>60) reject("bad-path");
    let last = 0;
    for (const p of path) {
      if (!Number.isInteger(p?.ms) || p.ms<=last || p.ms>5000 || !point(p)) reject("bad-path");
      last = p.ms;
    }
    if (endMs!==undefined && (!Number.isInteger(endMs) || endMs<last || endMs>5000)) reject("bad-duration");
  }
  async function dispatch(req) {
    const {op,target} = req;
    const {page} = host;
    if (touchOps.includes(op)) {
      if (req.targets!==undefined) reject("bad-target");
      if (op==="touchStroke") validateStroke(req);
      else if (req.path!==undefined || req.endMs!==undefined) reject("bad-path");
    }
    if (op==="verify") {
      if (target!==undefined && req.targets!==undefined) reject("bad-target");
      const ids = req.targets===undefined ? [target] : req.targets;
      if (!Array.isArray(ids) || !ids.length || !ids.every(token)) reject("bad-target");
      const p = point(req);
      if (p && (ids.length!==1 || req.edges)) reject("bad-point");
      return verifyTargets(page,ids,p,{edges:req.edges});
    }
    if (op==="tree" || op==="snapshot") return {tree:await inspectTree(page)};
    if (op==="wait") {
      if (!Number.isInteger(req.ms) || req.ms<0 || req.ms>5000) reject("bad-duration");
      await page.waitForTimeout(req.ms);
    } else if (op==="background") {
      if (!scene.startsWith("player/") || !["light","dark","detail"].includes(req.name)) reject("bad-background");
      if (!await page.evaluate(name=>window.player.background(name),req.name))
        throw new InspectionError("failed","background-unconfirmed");
    } else if (op==="key") {
      if (!keys.has(req.key)) reject("bad-key");
      await page.keyboard.press(req.key);
    } else if (op==="move" || op==="up") {
      if (!held) reject("no-press");
      const p = point(req);
      if (p) await page.mouse.move(p.x,p.y);
      else if (op==="move") reject("bad-point");
      if (op==="up") { await page.mouse.up(); held = false; }
    } else if (op==="touchMove" || op==="touchEnd" || op==="touchCancel") {
      if (!touch) reject("no-touch");
      if (target!==undefined) reject("bad-target");
      const p = point(req);
      if (op==="touchMove") {
        if (!p) reject("bad-point");
        await touch.move(p.x,p.y);
      } else {
        if (p) reject("bad-point");
        if (op==="touchEnd") await touch.lift();
        else await touch.cancel();
      }
    } else {
      if (!token(target)) reject("bad-target");
      if (op==="focus" || op==="fill") {
        const handle = await targetHandle(page,target);
        if (!handle) reject("unknown-target");
        try {
          if (op==="fill") {
            if (typeof req.text!=="string" || req.text.length>256 ||
                !await handle.evaluate(el=>el.matches('textarea,input:is([type=text],[type=search],:not([type]))') &&
                  !el.matches(':disabled,[readonly]') && !el.closest('[inert],[aria-disabled="true" i]')))
              reject("bad-fill");
            await handle.fill(req.text);
          } else await handle.focus();
          if (!await handle.evaluate(el=>document.activeElement===el))
            throw new InspectionError("failed","focus-refused");
        } finally { await handle.dispose(); }
      } else {
        const p = point(req);
        if (op==="probe") return {hit:{...await diagnoseHit(page,target,p),target}};
        if (held || touch) reject("already-pressed");
        const check = await verifyTargets(page,[target],p);
        if (!check.passed) return check;
        const [hit] = check.hits;
        const {x,y} = hit.point;
        if (op==="touchStart" || op==="touchStroke") {
          const handle = await targetHandle(page,target);
          if (!handle) throw new InspectionError("stale","target-changed");
          try { touch = await openTouch(page,handle); } finally { await handle.dispose(); }
          const start = performance.now();
          await touch.start(x,y);
          if (op==="touchStroke") {
            if (!(await touch.read()).matched) throw new InspectionError("stale","touch-target-changed");
            // Avoid a tree walk and two paint waits between motion samples.
            // Deadlines are relative to dispatch. Never forge input timestamps.
            const until = async ms=>{
              const remaining = start+ms-performance.now();
              if (remaining>0) await delay(remaining,undefined,{signal});
            };
            for (const p of req.path) {
              await until(p.ms);
              await touch.move(p.x,p.y);
            }
            if (req.endMs!==undefined) await until(req.endMs);
            await touch.lift();
          }
        } else if (op==="tap") await page.touchscreen.tap(x,y);
        else if (op==="click" || op==="down") {
          // Hover itself can reveal a blocker or move the intended target.
          await page.mouse.move(x,y);
          const hovered = await verifyTargets(page,[target],{x,y});
          if (!hovered.passed) return hovered;
          await page.mouse.down();
          if (op==="click") await page.mouse.up();
          else held = true;
        } else reject("unknown-operation");
      }
    }
    await settle(page);
    if (touch) {
      const observed = await touch.read();
      if (!req.trace) delete observed.clockStart;
      if (!observed.matched) throw new InspectionError("stale","touch-target-changed");
      if (op==="touchEnd" || op==="touchCancel" || op==="touchStroke") {
        await touch.close();
        touch = undefined;
        if (!observed.pointerEnd || observed.touchEnd!==(op==="touchCancel" ? "touchcancel" : "touchend"))
          throw new InspectionError("failed","touch-incomplete");
      }
      return {tree:await inspectTree(page),touch:observed};
    }
    return {tree:await inspectTree(page)};
  }
  async function run(req,initial=false) {
    const start = performance.now();
    const deadline = AbortSignal.timeout(20000);
    const stop = AbortSignal.any([signal,deadline]);
    stop.addEventListener("abort",interrupt);
    let result, status="passed", saved;
    const id = Number.isSafeInteger(req?.id) && req.id>=0 ? req.id : null;
    const op = initial ? "ready" : ops.includes(req?.op) ? req.op : null;
    try {
      if (id===null || !op) reject("invalid-command");
      if (req.generation!==undefined && req.generation!==generation) reject("wrong-generation");
      if (req.edges!==undefined && (op!=="verify" || typeof req.edges!=="boolean")) reject("bad-edges");
      if (req.trace!==undefined && ["reload","reset","quit"].includes(op)) reject("bad-trace");
      if (initial || op==="reload" || op==="reset") result = await load(op!=="reset",stop);
      else if (op==="quit") result = {};
      else {
        result = await action(req);
        if (result.passed===false) status="failed";
        await guard();
        if (op==="snapshot" || ((op==="verify" || command!=="drive") && (["always","frames"].includes(options.capture) ||
            (status==="failed" && options.capture==="failure")))) {
          const png = await host.page.screenshot({type:"png"});
          await guard();
          if (!isDeepStrictEqual(result.tree,await inspectTree(host.page)))
            throw new InspectionError("stale","layout-changed");
          const n = ++capture;
          saved = join(directory,String(n));
          if (n>8) await rm(join(directory,String(n-8)),{recursive:true,force:true});
          result.artifacts = await saveImages(root,saved,new Map([["frame",png]]));
          await guard();
        }
      }
      stop.throwIfAborted();
    } catch (error) {
      if (saved) await rm(saved,{recursive:true,force:true});
      result = deadline.aborted ? {status:"timeout",reason:"deadline"} : failure(error,initial?"open-scene":"command");
      status = result.status;
      if (status!=="invalid") await close();
    } finally { stop.removeEventListener("abort",interrupt); }
    if (!signal.aborted && (!initial || command==="drive" || status!=="passed"))
      emit({schema:1,id,op,status,scene,session,generation,input,build:bundle?.id,module:bundle?.version,
        elapsedMs:Math.round(performance.now()-start),...result});
    return status==="passed";
  }
  try {
    if (!await run({id:0},true)) return 1;
    if (command!=="drive") {
      return await run({id:1,op:command,targets:options.targets,edges:options.edges,x:options.at?.[0],y:options.at?.[1]}) ? 0 : 1;
    }
    const reader = createInterface({input:process.stdin,crlfDelay:Infinity,signal});
    let failed=false;
    try {
      for await (const line of reader) {
        let req;
        if (line.length<=4096) try { req = JSON.parse(line); } catch { /* Emit one sanitized error. */ }
        if (!await run(req)) failed=true;
        else if (req.op==="quit") break;
        if (signal.aborted) break;
      }
    } finally { reader.close(); }
    return failed ? 1 : 0;
  } finally {
    signal.removeEventListener("abort",interrupt);
    await close();
    await browser.close();
  }
}

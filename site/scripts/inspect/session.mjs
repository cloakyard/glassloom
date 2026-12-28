import {mkdir, mkdtemp, rm, writeFile} from "node:fs/promises";
import {basename, join, relative} from "node:path";
import {platform, release} from "node:os";
import {setTimeout as delay} from "node:timers/promises";
import {build, sources, sha256, stylePatch, watchSources} from "./package.mjs";
import {catalog, launch, openScene, previewStyle, inspectScene, InspectionError} from "./browser.mjs";

// Keep the session local. An exited CLI leaves the latest artifacts available
// for review, but a long-lived watcher cannot accumulate unbounded frames.
export async function saveImages(root, directory, images) {
  const artifacts = [];
  if (images.size) await mkdir(directory,{recursive:true});
  for (const [stage,bytes] of images) {
    const file = join(directory,stage+".png");
    await writeFile(file,bytes,{flag:"wx",mode:0o600});
    artifacts.push({stage,path:relative(root,file),sha256:sha256(bytes),
      width:bytes.readUInt32BE(16),height:bytes.readUInt32BE(20)});
  }
  return artifacts;
}

export function failure(error, stage) {
  if (error instanceof InspectionError) return {status:error.status,reason:error.message};
  if (error.name === "TimeoutError" || error.killed) return {status:"timeout",reason:stage};
  // Never pass page text, compiler output or a browser exception to a client.
  return {status:"failed",reason:stage};
}

export async function runSession(root, options, emit, signal) {
  const {scene,scenario,watch,capture} = options;
  const {source,implementation} = catalog[scene];
  const base = join(root,"target","inspect");
  await mkdir(base,{recursive:true});
  const directory = await mkdtemp(join(base,"session-"));
  const session = basename(directory);
  const adapter = options.adapter ?? "software";
  const browser = await launch(adapter);
  const settings = {...options,adapter,browser:"Chromium "+browser.version(),os:platform()+" "+release(),
    adapterRequest:options.renderer === "opaque" ? null : adapter === "hardware" ? "hardware" : "SwiftShader"};
  let host, stop, watchError, generation = 0, revision = 0;
  let wake = Promise.withResolvers();
  let active;
  const changed = () => {
    revision++;
    active?.abort();
    wake.resolve();
  };
  const close = async () => {
    await host?.context.close();
    host = undefined;
  };
  const canPreview = watch && scene === "audio/volume" && scenario === "step-right" && capture === "always";

  async function cycle() {
    const start = performance.now();
    const elapsed = () => Math.round(performance.now()-start);
    const atStart = revision;
    // Playwright's default timeout does not bound page.evaluate or a
    // stalled animation frame. Reclaim the context even in that case.
    active = new AbortController();
    const deadline = AbortSignal.timeout(options.matrix ? 180000 : 15000);
    const interrupted = AbortSignal.any([active.signal,signal,deadline]);
    const cancel = () => { void host?.context.close().catch(() => {}); };
    interrupted.addEventListener("abort",cancel);
    const checkGeneration = () => {
      if (deadline.aborted) throw new InspectionError("timeout","deadline");
      if (interrupted.aborted) throw new InspectionError("stale","sources-changed");
    };
    const descriptor = {schema:1,session,generation:++generation,scene,scenario,source,implementation,settings};
    const path = join(directory,String(generation));
    let stage = "source-read", lastPreview;
    const current = async () => {
      checkGeneration();
      const input = await sources(root);
      checkGeneration();
      if (input.id !== descriptor.input) {
        if (watch && atStart === revision) changed();
        throw new InspectionError("stale","sources-changed");
      }
    };
    const publish = async (result, phase) => {
      const {images,...details} = result;
      const output = join(path,phase);
      const artifacts = await saveImages(root,output,images);
      try {
        await current();
      } catch (error) {
        await rm(output,{recursive:true,force:true});
        throw error;
      }
      const final = artifacts.find(a => a.stage === "final");
      const report = {...descriptor,phase,...details,artifacts,elapsedMs:elapsed()};
      if (phase === "preview") {
        lastPreview = final?.sha256;
        report.status = "preview";
      } else {
        if (lastPreview) report.matchesPreview = lastPreview === final?.sha256;
        report.status = result.failures.length ? "failed" : "passed";
      }
      emit(report);
      return report.status;
    };

    try {
      if (generation > 8) await rm(join(directory,String(generation-8)),{recursive:true,force:true});
      const snapshot = await sources(root);
      descriptor.input = snapshot.id;
      stage = "package-build";
      const token = session + "-" + generation + "-" + snapshot.id;
      const packed = build(snapshot,interrupted).then(bundle => {
        descriptor.build = bundle.id;
        descriptor.module = bundle.version;
        descriptor.buildMs = elapsed();
        checkGeneration();
        return bundle;
      });
      if (options.matrix) {
        const bundle = await packed;
        await current();
        stage = "motion-matrix";
        const {runMotionMatrix} = await import("./matrix.mjs");
        const result = await runMotionMatrix(browser,options,bundle,current,interrupted);
        return await publish(result,"matrix");
      }
      // Draw the exact source edit while the packager works. Only publish it
      // if the built bytes differ by that same CSS alone. Always run the
      // authoritative replay with fresh state and a new document.
      const preview = async () => {
        if (!host) return;
        const patch = stylePatch(host.snapshot,snapshot,"ports/web/example/index.html");
        if (!patch) return;
        try {
          await previewStyle(host,patch,token);
          const result = await inspectScene(host,options,current,{preview:true});
          const actual = stylePatch(host.bundle,await packed);
          if (actual?.previous === patch.previous && actual.css === patch.css) await publish(result,"preview");
        } catch (error) {
          descriptor.previewSkipped = failure(error,"preview").reason;
        }
      };
      const [packaged,fresh] = await Promise.allSettled([packed,openScene(browser,options,packed,token),preview()]);
      await close();
      if (packaged.status === "rejected") throw packaged.reason;
      stage = "load-scene";
      if (fresh.status === "rejected") throw fresh.reason;
      host = fresh.value;
      if (canPreview) host.snapshot = snapshot;
      checkGeneration();
      stage = "replay";
      const result = await inspectScene(host,options,current);
      stage = "write-artifacts";
      if (!canPreview || result.failures.length) await close();
      return await publish(result,"replay");
    } catch (error) {
      await close();
      const reason = deadline.aborted ? {status:"timeout",reason:"deadline"}
        : atStart !== revision ? {status:"stale",reason:"sources-changed"} : failure(error,stage);
      if (!signal.aborted) emit({...descriptor,phase:"replay",...reason,elapsedMs:elapsed()});
      return reason.status;
    } finally {
      interrupted.removeEventListener("abort",cancel);
      active = undefined;
    }
  }

  signal.addEventListener("abort",changed);
  try {
    if (watch) stop = watchSources(root,changed,error => { watchError = error; changed(); });
    while (!signal.aborted) {
      if (watchError) throw watchError;
      const status = await cycle();
      if (!watch) return status === "passed" ? 0 : 1;
      await wake.promise;
      if (signal.aborted) break;
      // Collapse a burst of saves into the newest complete generation.
      await delay(12);
      wake = Promise.withResolvers();
    }
    return 0;
  } finally {
    stop?.();
    signal.removeEventListener("abort",changed);
    await browser.close();
  }
}

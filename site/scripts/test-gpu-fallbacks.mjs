import assert from "node:assert/strict";

// Run the standalone app on a phone-sized viewport. Keep a real device and
// shader for the compatibility path, suppressing only the first adapter.
export async function checkGPUFallbacks(browser, url, assets) {
  const report = {};
  const headings = {
    insecure: "Page needs HTTPS", rejected: "Adapter request failed", unsupported: "No adapter offered",
    noAdapter: "WebGL 2 fallback ready", noAPI: "WebGL 2 fallback ready",
    compatibility: "Graphics ready", canvas: "WebGL 2 fallback ready", device: "WebGL 2 fallback ready",
    pipeline: "Glass shader failed", draw: "Canvas check failed",
  };
  for (const [scenario, message, requests] of [
    ["insecure", /secure context.*HTTPS/, []],
    ["rejected", /rejected.*adapter/, ["core"]],
    ["noAdapter", /Using WebGL 2 because WebGPU offered no adapter/, ["core", "compatibility"]],
    ["noAPI", /Using WebGL 2 because WebGPU is unavailable/, []],
    ["unsupported", /WebGL 2 is also unavailable/, ["core", "compatibility"]],
    ["compatibility", /compatibility adapter/, ["core", "compatibility"]],
    ["canvas", /Using WebGL 2.*WebGPU canvas/, ["core"]],
    ["device", /Using WebGL 2.*start a WebGPU device/, ["core"]],
    ["pipeline", /rendering pipeline/, ["core"]],
    ["draw", /drawing the glass/, ["core"]],
  ]) {
    const page = await browser.newPage({viewport: {width: 393, height: 852}, deviceScaleFactor: 2, isMobile: true});
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    page.setDefaultTimeout(12000);
    try {
      await page.addInitScript(scenario => {
        window.attempts = [];
        if (scenario === "noAPI") Object.defineProperty(navigator, "gpu", {value: undefined});
        if (!navigator.gpu) return;
        const request = navigator.gpu.requestAdapter.bind(navigator.gpu);
        navigator.gpu.requestAdapter = async options => {
          window.attempts.push(options?.featureLevel ?? "core");
          if (scenario === "rejected") throw new Error("private adapter details");
          if (scenario === "unsupported" || scenario === "noAdapter" || (scenario === "compatibility" && !options)) return null;
          return request(options);
        };
        if (scenario === "canvas" || scenario === "unsupported") {
          const get = HTMLCanvasElement.prototype.getContext;
          HTMLCanvasElement.prototype.getContext = function(kind, ...args) {
            return kind === (scenario === "canvas" ? "webgpu" : "webgl2") ? null : get.call(this, kind, ...args);
          };
        }
        const fail = () => { throw new Error("private driver details"); };
        if (scenario === "device") GPUAdapter.prototype.requestDevice = fail;
        if (scenario === "pipeline") GPUDevice.prototype.createRenderPipelineAsync = fail;
        if (scenario === "draw") GPUQueue.prototype.submit = fail;
      }, scenario);
      if (scenario === "insecure") {
        // Let Chromium decide isSecureContext for a non-loopback HTTP origin.
        await page.route("http://glassloom.test/**", route => {
          const path = new URL(route.request().url()).pathname;
          const body = assets.get(path);
          const contentType = path.endsWith(".mjs") ? "text/javascript" : path.endsWith(".css") ? "text/css" : "text/html";
          return body ? route.fulfill({body, contentType}) : route.abort();
        });
        await page.goto("http://glassloom.test/demo/index.html");
      } else await page.goto(url);
      const diagnostic = page.locator("#diagnostic");
      await diagnostic.waitFor();
      assert.match(await diagnostic.innerText(), message);
      assert.doesNotMatch(await diagnostic.innerText(), /private/);
      assert.equal(await page.evaluate(() => isSecureContext), scenario !== "insecure");
      const webgl = ["noAdapter", "noAPI", "canvas", "device"].includes(scenario);
      const live = webgl || scenario === "compatibility";
      assert.equal(await page.locator("#lens").isVisible(), live);
      if (webgl) await page.getByText("WebGL 2 · Shared glass shader", {exact: true}).waitFor();
      await page.locator("#volume").press("ArrowRight");
      assert.equal(await page.locator("output").innerText(), "51%");
      await page.setViewportSize({width: 360, height: 780});
      await page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
      assert.deepEqual(await page.evaluate(() => window.attempts), requests);
      assert.equal(await page.locator("#lens").isVisible(), live);
      report[scenario] = {adapterRequests: requests, rendered: live, detail: await diagnostic.innerText()};
      if (scenario === "noAdapter") {
        // Lose and restore the actual context. The form must remain editable
        // while opaque and the restored canvas must keep the same context type.
        await page.context().setOffline(true);
        await page.evaluate(() => {
          const gl = document.querySelector("#lens").getContext("webgl2");
          window.loss = gl.getExtension("WEBGL_lose_context");
          window.loss.loseContext();
        });
        await page.getByText(/WebGL 2 context was lost/).waitFor();
        assert(await page.locator("#lens").isHidden());
        await page.locator("#volume").press("ArrowRight");
        await page.evaluate(() => window.loss.restoreContext());
        await page.locator("#lens").waitFor();
        await page.context().setOffline(false);
        assert.equal(await page.locator("output").innerText(), "52%");
        assert.deepEqual(await page.evaluate(() => window.attempts), requests);
        await page.emulateMedia({forcedColors: "active"});
        await page.locator("#lens").waitFor({state: "hidden"});
        assert(await diagnostic.isHidden());
        await page.emulateMedia({forcedColors: "none"});
        await page.locator("#lens").waitFor();
        report[scenario].restoredVolume = "52%";
      }
      // The independent check must distinguish a failed canvas readback
      // from a working device that rejects Glassloom's shader.
      await page.goto(new URL("check-gpu.html", page.url()).href);
      // The device probe has a 15 s deadline of its own. Its WebGL
      // fallback also links a shader and reads back two frames.
      await page.getByRole("heading", {name: headings[scenario], exact: true}).waitFor({timeout:30000});
      assert.deepEqual(await page.evaluate(() => window.attempts), requests);
      if (scenario === "pipeline" || scenario === "compatibility") assert.equal(await page.locator("#pixel").innerText(), "Passed");
      if (scenario === "compatibility") {
        assert.equal(await page.locator("#shader").innerText(), "Compiled");
        assert.equal(await page.locator("#gpuGlass").innerText(), "Passed");
      } else assert.equal(await page.locator("#gpuGlass").innerText(), "—");
      if (scenario === "compatibility" || scenario === "noAdapter") {
        // Android file viewers can deny clipboard access. The manual path
        // must preserve both adapter results without exposing the URL.
        await page.evaluate(allow => {
          Object.defineProperty(navigator, "clipboard", {value:{async writeText(text) {
            if (!allow) throw new Error("denied");
            window.copied = text;
          }}});
        }, scenario === "compatibility");
        await page.getByRole("button", {name:"Copy results"}).click();
        const copied = scenario === "compatibility";
        await page.getByText(copied ? "Copied" : "Copy the selected text.", {exact:true}).waitFor();
        const summary = copied ? await page.evaluate(() => window.copied)
          : await page.locator("#report").evaluate(el => el.value.slice(el.selectionStart, el.selectionEnd));
        assert(summary.includes(headings[scenario]));
        assert(summary.includes("Default adapter · None"));
        assert(summary.includes("Compatibility adapter · " + (copied ? "Found" : "None")));
        assert(summary.includes((copied ? "WebGPU" : "WebGL 2") + " glass pixels · Passed"));
        assert.doesNotMatch(summary, /\/\/|check-gpu\.html|private|—/);
      }
      const fallback = await page.locator("#gl, #link, #glass").allTextContents();
      assert.deepEqual(fallback, webgl ? ["Ready", "Linked", "Passed"]
        : scenario === "unsupported" ? ["Failed", "—", "—"] : ["—", "—", "—"]);
      if (webgl || scenario === "unsupported") report[scenario].fallback = fallback;
      assert.deepEqual(errors, []);
      report[scenario].check = await page.locator("h1").innerText();
    } finally {
      await page.close();
    }
  }
  // Return a valid Regular lens twice. The canvas check, shader compilation
  // and either frame in isolation would miss a frozen material update.
  const stale = await browser.newPage();
  try {
    await stale.addInitScript(() => {
      const get = GPUBuffer.prototype.getMappedRange;
      GPUBuffer.prototype.getMappedRange = function(...args) {
        const result = get.apply(this, args);
        if (result.byteLength === 512) new Uint8Array(result).copyWithin(0, 256);
        return result;
      };
    });
    await stale.goto(new URL("check-gpu.html", url).href);
    await stale.getByRole("heading", {name:"Glass pixels failed"}).waitFor();
    assert.deepEqual(await stale.locator("#pixel, #shader, #gpuGlass, #gl").allTextContents(),
      ["Passed", "Compiled", "Failed", "—"]);
  } finally {
    await stale.close();
  }
  // Reject broken fallback implementations even if a context is present.
  // Simulate a failed link and a driver returning an empty readback.
  for (const stage of ["link", "glass"]) {
    const page = await browser.newPage();
    try {
      await page.addInitScript(stage => {
        navigator.gpu.requestAdapter = async () => null;
        const gl = WebGL2RenderingContext.prototype;
        if (stage === "link") gl.getProgramParameter = () => false;
        else gl.readPixels = () => {};
      }, stage);
      await page.goto(new URL("check-gpu.html", url).href);
      await page.getByRole("heading", {name:"No adapter offered"}).waitFor();
      assert.equal(await page.locator("#" + stage).innerText(), "Failed");
      assert.equal(await page.locator("#link").innerText(), stage === "link" ? "Failed" : "Linked");
      assert.equal(await page.locator("#glass").innerText(), stage === "link" ? "—" : "Failed");
    } finally {
      await page.close();
    }
  }
  // Freeze and navigate away during separate shader fetches, then
  // suspend during device setup. A late response must never take over.
  const page = await browser.newPage();
  try {
    await page.addInitScript(() => {
      const request = GPUAdapter.prototype.requestDevice;
      window.requests = 0;
      GPUAdapter.prototype.requestDevice = async function(...args) {
        const first = ++window.requests === 1;
        const device = await request.apply(this, args);
        if (first) {
          // Destroying a device synchronously unmaps its buffers. Probe the
          // stale device directly, even if Chromium defers its lost event.
          const probe = device.createBuffer({size:4, usage:GPUBufferUsage.COPY_SRC, mappedAtCreation:true});
          const range = probe.getMappedRange();
          const destroy = device.destroy.bind(device);
          device.destroy = () => {
            const before = range.byteLength;
            destroy();
            window.release = {before, after:range.byteLength, state:probe.mapState};
          };
          await new Promise(resolve => window.resumeRequest = resolve);
        }
        return device;
      };
    });
    let hold;
    const intercepted = () => new Promise(resolve => { hold = resolve; });
    await page.route("**/*.wgsl", route => hold(route), {times:2});
    const resume = () => page.evaluate(() => {
      window.dispatchEvent(new PageTransitionEvent("pagehide", {persisted:true}));
      window.dispatchEvent(new PageTransitionEvent("pageshow", {persisted:true}));
    });
    const [initial] = await Promise.all([intercepted(),page.goto(url)]);
    const [replacement] = await Promise.all([intercepted(),page.waitForRequest("**/*.wgsl"),page.evaluate(() => {
      document.dispatchEvent(new Event("freeze"));
      document.dispatchEvent(new Event("resume"));
    })]);
    await resume();
    await page.waitForFunction(() => window.resumeRequest !== undefined);
    await Promise.all([initial.abort(),replacement.abort()]);
    await page.context().setOffline(true);
    await resume();
    await page.getByText("WebGPU · Shared glass shader", {exact: true}).waitFor();
    await page.evaluate(() => window.resumeRequest());
    await page.waitForFunction(() => window.release);
    assert.deepEqual(await page.evaluate(() => window.release), {before:4, after:0, state:"unmapped"});
    await page.locator("#volume").press("ArrowRight");
    await page.setViewportSize({width: 387, height: 764});
    await page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
    assert.equal(await page.evaluate(() => window.requests), 2);
    assert(await page.locator("#lens").isVisible());
    assert.equal(await page.locator("output").innerText(), "51%");
    report.resume = {devices: 2, staleDeviceReleased: true, offline: true, volume: "51%"};
  } finally {
    await page.close();
  }
  // Collapse a panel while the pipeline is pending. The device should be
  // released before compilation completes, even if it never completes.
  const hidden = await browser.newPage();
  try {
    await hidden.addInitScript(holdFirstPipeline);
    await hidden.goto(url);
    await hidden.waitForFunction(() => window.finishOld !== undefined);
    const section = hidden.locator("section");
    await section.evaluate(el => el.style.display = "none");
    await hidden.waitForFunction(() => window.released, null, {timeout:5000});
    await hidden.emulateMedia({forcedColors:"active"});
    await section.evaluate(el => el.style.display = "");
    await hidden.getByText("Opaque", {exact:true}).waitFor();
    await hidden.locator("#volume").press("ArrowRight");
    assert.equal(await hidden.evaluate(() => window.devices.length), 1);
    await hidden.emulateMedia({forcedColors:"none"});
    await hidden.locator("#lens").waitFor();
    await hidden.evaluate(() => window.finishOld());
    await hidden.setViewportSize({width:360, height:760});
    await hidden.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
    // A contracting panel can cross zero backing pixels without ever
    // reaching zero CSS width. Keep its live device for the next resize.
    const art = hidden.locator("#art");
    await art.evaluate(el => el.style.width = "0.25px");
    await hidden.locator("#lens").waitFor({state:"hidden"});
    await art.evaluate(el => el.style.width = "");
    await hidden.locator("#lens").waitFor();
    assert.equal(await hidden.evaluate(() => window.devices.length), 2);
    assert(await hidden.locator("#lens").isVisible());
    assert.equal(await hidden.locator("output").innerText(), "51%");
    report.collapsed = {devices:2, releasedBeforePipeline:true, volume:"51%"};
  } finally {
    await hidden.close();
  }
  report.startupLoss = await checkStartupLoss(browser, url);
  report.webglLoss = await checkWebGLLoss(browser, url);
  report.startupDeadline = await checkStartupDeadline(browser, url);
  await checkProbeDeadline(browser, url);
  return report;
}

// Only a timeout before the canvas is bound can try WebGL. Finish each
// stalled request after a successful rerun and check the shareable report.
export async function checkProbeDeadline(browser, url) {
  for (const stage of ["device","gpuGlass"]) {
    const page = await browser.newPage({viewport:{width:360,height:740}});
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    try {
      await page.clock.install();
      await page.addInitScript(stage => {
        const open = GPUAdapter.prototype.requestDevice;
        const map = GPUBuffer.prototype.mapAsync;
        const hold = () => new Promise(resolve => window.finishOld = resolve);
        GPUAdapter.prototype.requestDevice = async function(...args) {
          const device = await open.apply(this,args);
          if (!window.finishOld) {
            device.lost.then(() => window.released = true);
            if (stage === "device") await hold();
          }
          return device;
        };
        GPUBuffer.prototype.mapAsync = async function(...args) {
          await map.apply(this,args);
          if (stage === "gpuGlass" && this.size === 512 && !window.finishOld) await hold();
        };
        Object.defineProperty(navigator,"clipboard",{value:{writeText:() =>
          new Promise((_,reject) => window.denyCopy = reject)}});
      },stage);
      await page.goto(new URL("check-gpu.html?private-file", url).href);
      await page.waitForFunction(() => !!window.finishOld);
      await page.clock.fastForward(16000);
      const copy = page.getByRole("button",{name:"Copy results"});
      await copy.waitFor();
      assert.equal(await page.locator("#"+stage).innerText(),"Timed out");
      assert.equal(await page.locator("#glass").innerText(),stage === "device" ? "Passed" : "—");
      if (stage === "gpuGlass") await page.waitForFunction(() => window.released);
      const report = page.locator("#report");
      assert.match(await report.inputValue(),/Timed out/);
      assert.doesNotMatch(await report.inputValue(),/private-file|\/\//);
      await copy.click();
      await page.getByRole("button",{name:"Run again"}).press("Enter");
      await page.getByRole("heading",{name:"Graphics ready"}).waitFor();
      const fresh = await report.inputValue();
      await page.evaluate(() => { window.finishOld(); window.denyCopy(); });
      await page.waitForFunction(() => window.released);
      assert.equal(await report.inputValue(),fresh);
      assert.match(fresh,/WebGPU glass pixels · Passed/);
      assert.doesNotMatch(fresh,/Timed out|WebGL 2/);
      assert(await report.isHidden());
      assert.deepEqual(errors,[]);
    } finally { await page.close(); }
  }
}

// Link real programs. Hold only the driver completion signal and make
// synchronous status checks fail while the editor must stay interactive.
function holdWebGLLink(mode) {
  Object.defineProperty(navigator,"gpu",{value:undefined});
  const proto = WebGL2RenderingContext.prototype;
  const {getExtension, getProgramParameter, clientWaitSync, deleteSync, linkProgram, deleteProgram} = proto;
  const completion = 0x91b1;
  // The opaque volume surface links the glass and the backdrop together.
  // Count renderer starts separately from the two program lifetimes.
  const track = window.link = {attempts:0, linked:0, programs:0, fences:0, polls:0};
  const material = new WeakSet(), released = new WeakSet();
  const source = proto.shaderSource, attach = proto.attachShader;
  proto.shaderSource = function(shader,code) {
    if (code.includes("GlassParameters")) material.add(shader);
    return source.call(this,shader,code);
  };
  proto.attachShader = function(program,shader) {
    if (material.has(shader)) material.add(program);
    return attach.call(this,program,shader);
  };
  let blocked = true;
  function pending() {
    track.polls++;
    window.finishOld = () => { blocked = false; };
  }
  proto.linkProgram = function(program) {
    track.linked++;
    if (material.has(program)) track.attempts++;
    return linkProgram.call(this,program);
  };
  proto.getExtension = function(name) {
    if (name !== "KHR_parallel_shader_compile") return getExtension.call(this,name);
    return mode === "parallel" ? {COMPLETION_STATUS_KHR:completion} : null;
  };
  proto.getShaderParameter = () => { throw Error("Blocking shader query"); };
  proto.getProgramParameter = function(program,key) {
    if (key === completion) { pending(); return !blocked; }
    if (blocked && key === this.LINK_STATUS) throw Error("Premature link status query");
    return getProgramParameter.call(this,program,key);
  };
  proto.clientWaitSync = function(...args) {
    if (!blocked) return clientWaitSync.apply(this,args);
    pending();
    return this.TIMEOUT_EXPIRED;
  };
  proto.deleteSync = function(fence) {
    if (fence) track.fences++;
    return deleteSync.call(this,fence);
  };
  proto.deleteProgram = function(program) {
    if (program) {
      if (released.has(program)) throw Error("Released WebGL program twice");
      released.add(program);
      track.programs++;
    }
    return deleteProgram.call(this,program);
  };
}

// Lose the real context while linking, then lose it again after a paint.
// Only an explicit retry may start another program after the second loss.
export async function checkWebGLLoss(browser, url) {
  const page = await browser.newPage({viewport:{width:390,height:740}});
  page.setDefaultTimeout(12000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  const lens = page.locator("#lens"), volume = page.locator("#volume");
  const retry = page.getByRole("button", {name:"Retry glass"});
  const attempts = () => page.evaluate(() => window.link.attempts);
  async function lose() {
    await page.evaluate(() => {
      const gl = document.querySelector("#lens").getContext("webgl2");
      window.loss = gl.getExtension("WEBGL_lose_context");
      window.loss.loseContext();
    });
    await page.getByText(/WebGL 2 context was lost/).waitFor();
    assert(await lens.isHidden());
    assert(await retry.isHidden());
    await volume.press("ArrowRight");
  }
  async function restore() {
    await page.evaluate(() => new Promise(resolve => {
      document.querySelector("#lens").addEventListener("webglcontextrestored", () => resolve(), {once:true});
      window.loss.restoreContext();
    }));
  }
  try {
    await page.addInitScript(holdWebGLLink, "parallel");
    await page.goto(url);
    await page.waitForFunction(() => !!window.finishOld);
    await page.context().setOffline(true);
    await lose();
    await page.evaluate(() => window.finishOld());
    await restore();
    await lens.waitFor();
    assert.equal(await attempts(), 2);
    assert.deepEqual(await page.evaluate(() => [window.link.linked, window.link.programs]), [4,2]);
    for (const before of [2, 3]) {
      await lose();
      await page.setViewportSize(before === 2 ? {width:740,height:390} : {width:390,height:740});
      await restore();
      await page.evaluate(async () => {
        for (let i = 0; i < 6; i++) await new Promise(requestAnimationFrame);
      });
      assert.equal(await attempts(), before, "WebGL restarted without user input");
      assert(await lens.isHidden());
      await retry.press("Enter");
      await lens.waitFor();
      assert.equal(await attempts(), before + 1);
      assert.equal(await page.evaluate(() => window.link.linked), 2 * (before + 1));
      assert(await volume.evaluate(el => el === document.activeElement));
    }
    assert.equal(await page.locator("output").innerText(), "53%");
    assert.deepEqual(errors, []);
    return {automaticRestores:1, manualRestores:2, volume:"53%"};
  } finally { await page.close(); }
}

// Hold actual browser resources past the startup deadline, then let
// them arrive on top of a working replacement. Advance only the clock.
export async function checkStartupDeadline(browser, url) {
  const results = {};
  for (const stage of ["device", "pipeline", "shader", "parallel", "fence"]) {
    const link = stage === "parallel" || stage === "fence";
    const page = await browser.newPage({viewport:{width:390,height:740}});
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    page.setDefaultTimeout(15000);
    try {
      await page.clock.install();
      if (stage === "pipeline") await page.addInitScript(holdFirstPipeline);
      else if (link) await page.addInitScript(holdWebGLLink,stage);
      else if (stage === "device") await page.addInitScript(() => {
        const request = GPUAdapter.prototype.requestDevice;
        window.devices = [];
        GPUAdapter.prototype.requestDevice = async function(...args) {
          const device = await request.apply(this,args);
          window.devices.push(device);
          device.lost.then(() => window.released = true);
          await new Promise(resolve => window.finishOld = resolve);
          return device;
        };
      });
      else await page.addInitScript(() => {
        Object.defineProperty(navigator,"gpu",{value:undefined});
        const download = window.fetch;
        window.downloads = 0;
        window.fetch = (resource,options) => {
          if (String(resource).endsWith(".wgsl") && ++window.downloads === 1) {
            window.firstRequest = options.signal;
            return new Promise(resolve => window.finishOld = () => resolve(new Response("stale")));
          }
          return download(resource,options);
        };
      });
      await page.goto(url);
      await page.waitForFunction(() => !!window.finishOld);
      await page.locator("#volume").press("ArrowRight");
      await page.clock.fastForward(16000);
      const retry = page.getByRole("button",{name:"Retry glass"});
      if (stage !== "device") {
        await retry.waitFor();
        assert.match(await page.locator("#diagnostic").innerText(),/timed out/);
        if (stage === "pipeline") await page.waitForFunction(() => window.released);
        else if (!link) assert(await page.evaluate(() => window.firstRequest.aborted));
        const polls = await page.evaluate(() => window.link?.polls);
        await page.clock.fastForward(32000);
        if (link) {
          assert.deepEqual(await page.evaluate(() => window.link),
            {attempts:1,linked:2,programs:2,fences:stage === "fence" ? 1 : 0,polls});
          await page.evaluate(() => window.finishOld());
        } else assert.equal(await page.evaluate(() => window.devices?.length ?? window.downloads),1);
        await retry.press("Enter");
      }
      const backend = stage === "pipeline" ? "WebGPU" : "WebGL 2";
      await page.getByText(backend+" · Shared glass shader", {exact:true}).waitFor();
      if (!link) await page.evaluate(() => window.finishOld());
      if (stage === "device") await page.waitForFunction(() => window.released);
      await page.setViewportSize({width:410,height:710});
      await page.waitForFunction(() => {
        const canvas = document.querySelector("#lens");
        return !canvas.hidden && canvas.width === document.querySelector("#art").width;
      });
      assert.equal(await page.locator("output").innerText(),"51%");
      assert(await retry.isHidden());
      assert.equal(await page.evaluate(() => window.devices?.length ?? window.link?.attempts ?? window.downloads), stage === "device" ? 1 : 2);
      if (link) assert.equal(await page.evaluate(() => window.link.linked),4);
      assert.deepEqual(errors,[]);
      results[stage] = backend;
    } finally { await page.close(); }
  }
  return results;
}

function holdFirstPipeline() {
  const request = GPUAdapter.prototype.requestDevice;
  window.devices = [];
  GPUAdapter.prototype.requestDevice = async function(...args) {
    const device = await request.apply(this,args);
    if (window.devices.push(device) === 1) {
      device.lost.then(() => window.released = true);
      const compile = device.createRenderPipelineAsync.bind(device);
      device.createRenderPipelineAsync = async desc => {
        const pipeline = await compile(desc);
        if (desc.fragment.entryPoint === "fragment") {
          await new Promise(resolve => window.finishOld = resolve);
        }
        return pipeline;
      };
    }
    return device;
  };
}

// A lost device can arrive while the driver's pipeline promise is still
// outstanding. The replacement must be independent of that promise.
export async function checkStartupLoss(browser, url) {
  const page = await browser.newPage();
  page.setDefaultTimeout(12000);
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  try {
    await page.addInitScript(holdFirstPipeline);
    await page.goto(url);
    await page.waitForFunction(() => !!window.finishOld);
    await page.evaluate(() => window.devices[0].destroy());
    await page.getByText("WebGPU · Shared glass shader", {exact:true}).waitFor();
    await page.evaluate(() => window.finishOld());
    await page.setViewportSize({width:399, height:761});
    await page.waitForFunction(() => {
      const lens = document.querySelector("#lens");
      return !lens.hidden && lens.width === document.querySelector("#art").width;
    });
    await page.evaluate(() => window.devices[1].destroy());
    await page.getByText(/lost again after recovery/).waitFor();
    await page.locator("#volume").press("ArrowRight");
    await page.setViewportSize({width:367, height:731});
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert(await page.locator("#lens").isHidden());
    assert.equal(await page.locator("output").innerText(), "51%");
    assert.equal(await page.evaluate(() => window.devices.length), 2);
    assert.deepEqual(errors, []);
    return {devices:2, stalePipelineIgnored:true, opaqueVolume:"51%"};
  } finally { await page.close(); }
}

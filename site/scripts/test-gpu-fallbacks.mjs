import assert from "node:assert/strict";

// Run the standalone app on a phone-sized viewport. Keep a real device and
// shader for the compatibility path, suppressing only the first adapter.
export async function checkGPUFallbacks(browser, url, assets) {
  const report = {};
  const headings = {
    insecure: "Page needs HTTPS", rejected: "Adapter request failed", unsupported: "No adapter offered",
    compatibility: "Graphics ready", canvas: "Canvas check failed", device: "Device refused",
    pipeline: "Glass shader failed", draw: "Canvas check failed",
  };
  for (const [scenario, message, requests] of [
    ["insecure", /secure context.*HTTPS/, []],
    ["rejected", /rejected.*adapter/, ["core"]],
    ["unsupported", /no compatible graphics adapter/, ["core", "compatibility"]],
    ["compatibility", /compatibility adapter/, ["core", "compatibility"]],
    ["canvas", /WebGPU canvas/, ["core"]],
    ["device", /start a WebGPU device/, ["core"]],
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
        if (!navigator.gpu) return;
        const request = navigator.gpu.requestAdapter.bind(navigator.gpu);
        navigator.gpu.requestAdapter = async options => {
          window.attempts.push(options?.featureLevel ?? "core");
          if (scenario === "rejected") throw new Error("private adapter details");
          if (scenario === "unsupported" || (scenario === "compatibility" && !options)) return null;
          return request(options);
        };
        if (scenario === "canvas") {
          const get = HTMLCanvasElement.prototype.getContext;
          HTMLCanvasElement.prototype.getContext = function(kind, ...args) {
            return kind === "webgpu" ? null : get.call(this, kind, ...args);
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
      const live = scenario === "compatibility";
      assert.equal(await page.locator("#lens").isVisible(), live);
      await page.locator("#volume").press("ArrowRight");
      assert.equal(await page.locator("output").innerText(), "51%");
      await page.setViewportSize({width: 360, height: 780});
      await page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
      assert.deepEqual(await page.evaluate(() => window.attempts), requests);
      assert.equal(await page.locator("#lens").isVisible(), live);
      report[scenario] = {adapterRequests: requests, rendered: live, detail: await diagnostic.innerText()};
      // The independent check must distinguish a failed canvas readback
      // from a working device that rejects Glassloom's shader.
      await page.goto(new URL("check-gpu.html", page.url()).href);
      await page.getByRole("heading", {name: headings[scenario], exact: true}).waitFor();
      assert.deepEqual(await page.evaluate(() => window.attempts), requests);
      if (scenario === "pipeline" || live) assert.equal(await page.locator("#pixel").innerText(), "Passed");
      if (live) assert.equal(await page.locator("#shader").innerText(), "Compiled");
      assert.deepEqual(errors, []);
      report[scenario].check = await page.locator("h1").innerText();
    } finally {
      await page.close();
    }
  }
  return report;
}

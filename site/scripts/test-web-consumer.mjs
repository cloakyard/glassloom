import {checkDockLens, checkOverlay} from "./test-overlay-consumer.mjs";
import {checkOverflow, checkRevocation, checkRail, checkInspector, checkDestinations, checkEditorLayouts, checkEditorIntegrity, checkPhoto, checkEditorPackage} from "./test-editor-consumer.mjs";
import {checkContactConsumer} from "./test-contact-consumer.mjs";
import {checkLibraryReturn} from "./test-library-consumer.mjs";
import {checkBackdropReuse, traceSetup} from "./check-backdrop-reuse.mjs";
import {checkForeground} from "./test-foreground-consumer.mjs";
import {checkSurfaceScale, checkSurfaceBudget} from "./check-surface-scale.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {once} from "node:events";
import {mkdtemp, readFile, readdir, rm, writeFile} from "node:fs/promises";
import {createServer} from "node:http";
import {tmpdir} from "node:os";
import {join, relative, resolve, sep} from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {chromium, firefox, webkit} from "playwright";
import {checkCollectionConsumer, checkReleasedRows} from "./test-collection-consumer.mjs";
import {checkTableConsumer} from "./test-table-consumer.mjs";
import {checkCalendarConsumer} from "./test-calendar-consumer.mjs";
import {checkAnimationConsumer} from "./test-animation-consumer.mjs";
import {checkEditingViewport} from "./test-editing-viewport.mjs";
import {checkDocumentConsumer} from "./test-document-consumer.mjs";
import {checkActionConsumer,checkTouchMenus} from "./test-action-consumer.mjs";
import {checkWindowConsumer} from "./test-window-consumer.mjs";
import {checkNavigationColumns} from "./test-navigation-columns.mjs";
import {checkGlassFader, checkMediaSlider, checkSliderTracking, checkSwitchAndPicker, checkTouchConsumer} from "./test-touch-consumer.mjs";
import {checkGPUFallbacks} from "./test-gpu-fallbacks.mjs";
import {checkStandalone} from "./test-standalone-consumer.mjs";
import {checkDockConsumer, checkPaneConsumer} from "./test-pane-consumer.mjs";

const path = file => new URL("../../" + file, import.meta.url);
const measureRecovery = process.argv.includes("--measure-recovery");
const stress = process.argv.includes("--stress");
const measureControls = process.argv.includes("--measure-controls");
const measureStartup = measureControls || process.argv.includes("--measure-startup");
const webglReuse = process.argv.includes("--webgl-reuse");
const surfaceBudget = process.argv.includes("--surface-budget");
const chromiumOnly = webglReuse || surfaceBudget || measureRecovery || measureStartup || process.argv.includes("--chromium-only");
if (chromiumOnly && process.argv.includes("--write")) throw new Error("Record evidence with all three browsers");
const builder = fileURLToPath(path("ports/web/build.mjs"));
const scratch = await mkdtemp(join(tmpdir(), "glassloom-consumer-"));
const shader = await readFile(path("shaders/glass.wgsl"));
const sha256 = createHash("sha256").update(shader).digest("hex");
const flags = ["--enable-unsafe-webgpu", "--use-angle=swiftshader", "--enable-features=Vulkan", "--use-vulkan=swiftshader"];
if (measureRecovery || stress) flags.push("--enable-precise-memory-info");
const assets = new Map();
const reads = [];
let stale = false;
const server = createServer((req, res) => {
  const path = req.url.split("?")[0];
  const data = assets.get(path.endsWith("/") ? path + "index.html" : path);
  if (!data) return res.writeHead(404).end();
  reads.push(req.url);
  const wgsl = req.url.endsWith(".wgsl");
  const types = {wgsl: "text/plain", mjs: "text/javascript", css: "text/css"};
  res.setHeader("Content-Type", types[path.split(".").pop()] ?? "text/html");
  res.setHeader("Cache-Control", "no-store");
  // Valid WGSL with different bytes must fail integrity before compilation.
  res.end(stale && wgsl ? Buffer.concat([data, Buffer.from("\n")]) : data);
});

// Reload between imports to give each entry a fresh browser module map.
// The standalone app must be able to use either Library controller alone.
async function checkEntryIsolation(page, base) {
  const entries = new Map([
    ["index.mjs", []],
    ["library.mjs", ["mountLibrary"]],
    ["library-settings.mjs", ["mountLibrarySettings"]],
  ]);
  const appExports = ["mountLibrary","mountLibrarySettings","mountPreferences","importFromDevices"];
  for (const [entry, expected] of entries) {
    reads.length = 0;
    const names = await page.evaluate(async src => Object.keys(await import(src)), base + entry);
    assert.deepEqual(appExports.filter(name => names.includes(name)), expected, entry);
    const fetched = new Set(reads.map(path => path.split("?")[0]));
    for (const file of [...entries.keys(), "preferences.mjs"]) {
      assert.equal(fetched.has(base + file), file === entry, entry + " loading " + file);
    }
    await page.reload();
  }
}

try {
  const build = folder => execFileSync(process.execPath, [builder, folder], {cwd: scratch, encoding: "utf8"}).trim();
  const version = build("first");
  assert.match(version, /^glassloom-[0-9a-f]{16}$/);
  // In CI the second build comes from the actual release archive.
  const unpacked = process.env.GLASSLOOM_WEB_PACKAGE;
  if (!unpacked) assert.equal(build("repeat"), version);
  const consumer = unpacked ? resolve(unpacked) : join(scratch, "repeat");
  async function readTree(dir) {
    const files = await readdir(dir, {recursive: true, withFileTypes: true});
    const map = new Map();
    for (const file of files) {
      if (file.isDirectory()) continue;
      assert(file.isFile());
      const path = join(file.parentPath, file.name);
      map.set(relative(dir,path).split(sep).join("/"), await readFile(path));
    }
    return map;
  }
  const files = await readTree(consumer);
  if (unpacked) {
    const manifest = files.get("SHA256SUMS");
    files.delete("SHA256SUMS");
    const sums = [...files.keys()].sort().map(name =>
      createHash("sha256").update(files.get(name)).digest("hex") + "  " + name + "\n").join("");
    assert.equal(manifest?.toString(), sums, "Web ZIP checksums must cover every file");
    assert(files.get("README.md")?.toString().includes(version), "Web ZIP instructions name the wrong module");
    files.delete("README.md");
  }
  const fresh = await readTree(join(scratch, "first"));
  assert.deepEqual([...files.keys()].sort(), [...fresh.keys()].sort());
  for (const [name, data] of files) {
    assert(data.equals(fresh.get(name)), "Web build differs at " + name);
    assets.set("/demo/" + name, data);
  }
  const shaderPath = "/demo/" + version + "/glass-" + sha256.slice(0, 16) + ".wgsl";
  assert.deepEqual(assets.get(shaderPath), shader);
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const url = "http://127.0.0.1:" + server.address().port + "/demo/index.html";
  const report = {version, sha256, reproducible: true, browsers: {}};
  for (const engine of chromiumOnly ? [chromium] : [chromium, firefox, webkit]) {
    const gpu = engine === chromium;
    const browser = await engine.launch(gpu ? {args: flags} : {});
    try {
      if (webglReuse || surfaceBudget) {
        const src = "/demo/"+version+"/index.mjs";
        const checks = surfaceBudget ? await checkSurfaceBudget(browser,url,src)
          : await checkBackdropReuse(browser,url,src,12,undefined,["WebGL 2"]);
        console.log(JSON.stringify({version,chromium:browser.version(),trace:process.env.GLASSLOOM_TRACE_WEBGL==="1",checks}));
        continue;
      }
      if (measureStartup) {
        for (const backend of ["WebGPU","WebGL 2"]) {
          const runs = await checkStandalone(browser, url, "/demo/" + version + "/index.mjs", 8, backend === "WebGL 2", measureControls);
          console.log(JSON.stringify({version,chromium:browser.version(),renderer:"SwiftShader",backend,runs}));
        }
        continue;
      }
      const replay = gpu && (measureRecovery || stress)
        ? (await import("./measure-recovery.mjs")).measureRecoveryMemory : checkBackdropReuse;
      if (measureRecovery) {
        await replay(browser, url, "/demo/" + version + "/index.mjs", stress ? 100 : 12);
        continue;
      }
      const results = report.browsers[engine.name()] = {version: browser.version()};
      const tools = await browser.newPage({hasTouch:true, viewport:{width:820,height:720}});
      try {
        await tools.route("**/tools.html",route => route.fulfill({contentType:"text/html",
          body:'<!doctype html><link rel="stylesheet" href="./'+version+'/layout.css"><body></body>'}));
        await tools.goto(new URL("tools.html",url).href);
        const base = "/demo/"+version+"/";
        await checkEntryIsolation(tools,base);
        await checkLibraryReturn(tools,[base+"library.mjs",base+"library-settings.mjs"]);
        await checkTouchMenus(tools,"/demo/"+version+"/index.mjs");
        await checkMediaSlider(tools,"/demo/"+version+"/index.mjs");
        await checkSwitchAndPicker(tools,"/demo/"+version+"/index.mjs");
        results.catalogs = await checkRail(tools,"/demo/"+version+"/index.mjs");
        await checkInspector(tools,"/demo/"+version+"/index.mjs");
        await checkDestinations(tools,"/demo/"+version+"/index.mjs");
        await checkEditorLayouts(tools,"/demo/"+version+"/index.mjs");
        // Returning focus from the dock while it disappears must not
        // create a second resize notification on the same editor.
        assert.deepEqual((await tools.pageErrors()).map(error => error.message), []);
        // Chromium also exercises photo changes through a cached reload
        // in checkEditorPackage. Keep the same flow working without a GPU.
        await tools.addInitScript(disableGlassAPIs);
        await tools.goto(new URL("editor.html",url).href);
        await checkEditorIntegrity(tools);
        if (!gpu) {
          await tools.context().setOffline(true);
          await checkPhoto(tools);
        }
      } finally { await tools.close(); }
      for (const mode of gpu ? ["webgpu", "stale", "opaque"] : ["opaque"]) {
        stale = mode === "stale";
        reads.length = 0;
        const page = await browser.newPage({viewport: {width: 360, height: 640}, hasTouch:mode === "webgpu",
          timezoneId: "America/Los_Angeles"});
        page.setDefaultTimeout(8000);
        const errors = [];
        page.on("pageerror", e => errors.push(e.message));
        if (mode === "opaque") await page.addInitScript(disableGlassAPIs);
        await page.goto(url);
        const expected = mode === "webgpu" ? "WebGPU · Shared glass shader" : "Opaque · WebGPU unavailable";
        await page.getByText(expected, {exact: true}).waitFor();
        const diagnostic = page.locator("#diagnostic");
        if (mode === "webgpu") assert(await diagnostic.isHidden());
        else assert.match(await diagnostic.innerText(), mode === "stale" ? /shader.*verified/ : /did not expose WebGPU/);
        assert.equal(await page.locator("#lens").isVisible(), mode === "webgpu");
        assert.equal(reads.filter(name => name === shaderPath).length, mode === "opaque" ? 0 : 1);
        if (mode === "opaque") {
          assert.deepEqual(reads.filter(name => /\/(?:webgl|glass-glsl|index)\.mjs$/.test(name)),[],
            "The solid slider should not fetch the WebGL renderer or the control catalog");
        }
        await page.getByRole("slider", {name: "Volume"}).press("ArrowRight");
        assert.equal(await page.locator("output").innerText(), "51%");
        assert(reads.includes("/demo/" + version + "/layout.css"));
        const row = await page.locator(".gl-text, output, #volume").evaluateAll(nodes => {
          const [title, output, slider] = nodes.map(node => node.getBoundingClientRect());
          return Math.abs(title.top - output.top) < .5 && title.right < output.left && output.bottom < slider.top
            && Math.abs(title.left - slider.left) < .5 && Math.abs(output.right - slider.right) < .5;
        });
        assert(row, "Volume and its value should align with opposite ends of the slider");
        if (mode === "opaque") {
          await checkCollectionConsumer(page, "/demo/" + version + "/index.mjs");
          if (gpu) await checkReleasedRows(page, "/demo/" + version + "/index.mjs");
          await checkPaneConsumer(page, "/demo/" + version + "/index.mjs");
          await checkDockConsumer(page, "/demo/" + version + "/index.mjs");
          await checkOverflow(page, "/demo/" + version + "/index.mjs");
          results.table = await checkTableConsumer(page, "/demo/" + version + "/index.mjs");
          results.calendar = await checkCalendarConsumer(page, "/demo/" + version + "/index.mjs");
          results.animation = await checkAnimationConsumer(page, "/demo/" + version + "/index.mjs");
          results.document = await checkDocumentConsumer(page, "/demo/" + version + "/index.mjs");
          results.editingViewport = await checkEditingViewport(page, "/demo/" + version + "/index.mjs");
          results.actions = await checkActionConsumer(page, "/demo/" + version + "/index.mjs");
          await checkContactConsumer(page, "/demo/" + version + "/index.mjs");
          results.windows = await checkWindowConsumer(page, "/demo/" + version + "/index.mjs");
          results.columns = await checkNavigationColumns(page, "/demo/" + version + "/index.mjs");
          results.touch = await checkTouchConsumer(page, "/demo/" + version + "/index.mjs");
          results.sliderTracking = await checkSliderTracking(page, "/demo/" + version + "/index.mjs");
          results.surfaceWidths = await checkSurfaceScale(page, "/demo/" + version + "/index.mjs");
          const result = await page.evaluate(async src => {
            const {mountForEach, mountTree} = await import(src);
            const root = document.body.appendChild(document.createElement("div"));
            const list = mountForEach(root, () => document.createElement("input"));
            const a = {id: "a", name: "A"}, b = {id: "b", name: "B"};
            list.update([a, b]);
            const editor = list.get("b");
            editor.value = "draft";
            editor.focus();
            editor.setSelectionRange(1, 3);
            list.update([b, a]);
            const edit = [root.firstChild === editor, document.activeElement === editor, editor.value,
              editor.selectionStart, editor.selectionEnd];
            list.destroy();
            const sections = items => [{id: "library", name: "Library", items}];
            const tree = mountTree(root, {sections: sections([a, b]), selection: b.id});
            const before = root.innerHTML;
            let rejected = false;
            try { tree.update(sections([{...a, children: [b]}, b])); }
            catch (e) { rejected = e instanceof TypeError && root.innerHTML === before; }
            root.focus();
            const focused = document.activeElement.dataset.key;
            tree.update(sections([a]));
            const fallback = [focused, tree.value.selection, document.activeElement.dataset.key];
            tree.update([]);
            const cleared = root === document.activeElement && root.tabIndex === 0 && !tree.value.selection;
            tree.destroy();
            return {edit, rejected, fallback, cleared};
          }, "/demo/" + version + "/index.mjs");
          assert.deepEqual(result, {edit: [true, true, "draft", 1, 3], rejected: true, fallback: ["b", "a", "a"], cleared: true});
          const search = await page.evaluate(async src => {
            const {mountSearch} = await import(src);
            const root = document.body.appendChild(document.createElement("div"));
            root.innerHTML = '<input role="combobox" value="L"><div id="matches" role="listbox"></div>';
            const [field, list] = root.children;
            let data = Array.from({length: 12}, (_, i) => ({name: "Lake " + i, id: String(i)}));
            const submissions = [], edits = [];
            const controller = mountSearch(root, {matches: () => data,
              onChange: ({query}) => edits.push(query), onSubmit: ({item, query}) => submissions.push([item?.id, query])});
            const key = (key, repeat = false) => field.dispatchEvent(new KeyboardEvent("keydown", {key, repeat}));
            field.focus();
            key("ArrowUp");
            const cap = list.children.length;
            const stale = list.lastChild;
            data = [{id: "new", name: "Lake 7"}];
            controller.refresh();
            stale.click();
            const reset = !field.hasAttribute("aria-activedescendant");
            key("ArrowDown");
            key("Enter");
            key("Enter", true);
            field.dispatchEvent(new CompositionEvent("compositionstart"));
            field.value = "hu";
            field.dispatchEvent(new InputEvent("input", {isComposing: true}));
            key("Enter");
            key("Escape");
            const marked = list.hidden && field.value === "hu" && document.activeElement === field;
            field.value = "湖";
            field.dispatchEvent(new CompositionEvent("compositionend"));
            field.dispatchEvent(new InputEvent("input"));
            controller.destroy();
            key("Enter");
            root.remove();
            return {cap, reset, marked, submissions, edits};
          }, "/demo/" + version + "/index.mjs");
          assert.deepEqual(search, {cap: 8, reset: true, marked: true, submissions: [["new", "Lake 7"]],
            edits: ["L", "L", "Lake 7", "湖"]});
          const adaptive = await page.evaluate(async src => {
            const {mountGeometryReader, mountViewThatFits} = await import(src);
            const region = document.body.appendChild(document.createElement("div"));
            region.style.cssText = "position:fixed;inset:40px auto auto 20px;width:200px;height:80px;overflow:auto";
            region.innerHTML = '<div style="width:380px;height:270px;padding:12px"><div style="width:160px;height:44px">' +
              '<div><input style="width:140px;box-sizing:border-box" data-fit-focus="note"></div>' +
              '<div><button data-fit-focus="note">Edit</button></div></div></div>';
            const slot = region.firstChild.firstChild;
            const field = slot.querySelector("input");
            const fit = mountViewThatFits(slot, {axis: "horizontal"});
            const frames = [];
            const reader = mountGeometryReader(slot, (g, parent) => {
              const {x, y} = g.relativeTo(parent);
              frames.push([g.frame.x, g.frame.y, x, y, g.local.x, g.local.y, g.local.width]);
            }, {relativeTo: region});
            const settle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
            field.value = "unsaved";
            field.focus();
            field.setSelectionRange(1, 4);
            region.scrollTo(6, 9);
            await settle();
            const scrolled = frames.at(-1);
            slot.style.transform = "translate(3px, 8px)";
            reader.refresh();
            const moved = frames.at(-1);
            slot.style.width = "139px";
            await settle();
            const compact = fit.selected === document.activeElement && fit.selected.tagName === "BUTTON";
            slot.style.width = "140px";
            await settle();
            const restored = [field === document.activeElement, field.value, field.selectionStart, field.selectionEnd];
            const count = frames.length;
            reader.destroy();
            fit.destroy();
            region.scrollTo(0, 0);
            slot.style.width = "80px";
            await settle();
            const released = count === frames.length && !slot.querySelector("[inert]");
            region.remove();
            return {scrolled, moved, compact, restored, released};
          }, "/demo/" + version + "/index.mjs");
          assert.deepEqual(adaptive, {scrolled: [26, 43, 6, 3, 0, 0, 160], moved: [29, 51, 9, 11, 0, 0, 160],
            compact: true, restored: [true, "unsaved", 1, 4], released: true});
          const toolbar = await page.evaluate(async src => {
            const {mountToolbar} = await import(src);
            const root = document.body.appendChild(document.createElement("div"));
            root.className = "gl-toolbar";
            root.style.cssText = "position:fixed;left:0;top:0;width:340px";
            root.innerHTML = '<span data-toolbar-title>File</span>' +
              '<div class="gl-control-group"><button>A</button></div>' +
              '<div class="gl-control-group" data-priority="-1" data-spacer="flexible" aria-label="Edit"><button>B</button><button>C</button></div>' +
              '<div class="gl-control-group" data-spacer="flexible"><button>D</button></div>' +
              '<button data-more hidden>More</button>';
            const [a, b, c, d, more] = root.querySelectorAll("button");
            root.id = "file-actions";
            more.setAttribute("aria-controls", root.id);
            const bar = mountToolbar(root, {trailing: false, titleWidth: 60});
            const gap = (first, second) => second.getBoundingClientRect().left - first.getBoundingClientRect().right;
            const gaps = [gap(a, b), gap(c, d)];
            root.style.width = "227px";
            bar.refresh();
            const visible = [a, b, c, d, more].filter(el => el.getClientRects().length).map(el => el.textContent);
            more.click();
            const dialog = document.getElementById(more.getAttribute("aria-controls"));
            const linked = dialog?.open && dialog.contains(document.activeElement);
            root.style.width = "340px";
            bar.refresh();
            const promoted = document.activeElement === b;
            bar.destroy();
            const cleaned = !root.querySelector("dialog") && more.hidden && !more.hasAttribute("aria-haspopup") &&
              !more.hasAttribute("aria-expanded") && more.getAttribute("aria-controls") === root.id;
            root.remove();
            return {gaps, visible, linked, promoted, cleaned};
          }, "/demo/" + version + "/index.mjs");
          assert.deepEqual(toolbar, {gaps: [47.5, 47.5], visible: ["A", "D", "More"], linked: true, promoted: true, cleaned: true});
          const paints = await page.evaluate(async src => {
            const {mountSurface, materialLayer, shapeLayer} = await import(src);
            const append = tag => document.body.appendChild(document.createElement(tag));
            const art = append("canvas"), canvas = append("canvas"), panel = append("div");
            panel.className = "gl-material";
            panel.innerHTML = '<span class="gl-material-secondary">Details</span>';
            const state = () => [getComputedStyle(panel).backgroundColor, getComputedStyle(panel.firstChild).color];
            const modes = [];
            let ready;
            const done = new Promise(resolve => ready = resolve);
            const surface = mountSurface({art, canvas, layers: [materialLayer(panel, "thin"), shapeLayer(panel.firstChild)],
              paintBackdrop() {}, onState({mode}) { if (mode.startsWith("Opaque")) ready(); }});
            modes.push(state());
            await done;
            modes.push(state());
            surface.destroy();
            return [...modes, state(), canvas.hidden];
          }, "/demo/" + version + "/index.mjs");
          const thin = ["rgb(228, 228, 228)", "rgb(101, 101, 101)"];
          assert.deepEqual(paints, [thin, thin, thin, true]);
        }
        if (mode === "webgpu") {
          const radii = await page.locator("label").evaluate(async (panel, src) => {
            const {shapeLayer} = await import(src);
            const layer = shapeLayer(panel);
            const resolve = () => layer.material(panel.getBoundingClientRect(), devicePixelRatio).radius;
            panel.style.borderRadius = "1rem";
            const first = resolve();
            panel.style.borderRadius = "9999px";
            const capsule = resolve();
            panel.style.removeProperty("border-radius");
            return [first, capsule, Math.min(panel.offsetWidth, panel.offsetHeight) / 2];
          }, "/demo/" + version + "/index.mjs");
          assert.equal(radii[0], 16);
          assert(Math.abs(radii[1] - radii[2]) <= .25);
        }
        assert.deepEqual(errors, []);
        results[mode] = {status: expected, detail: await diagnostic.textContent(),
          volume: "51%", shaderRequests: reads.filter(name => name === shaderPath).length};
        if (mode === "stale") {
          // An integrity failure must not poison the module. Two new callers
          // share one retry once the server has the correct bytes again.
          stale = false;
          const retry = await page.evaluate(async src => {
            const {loadShader} = await import(src);
            const a = new AbortController(), b = new AbortController();
            const first = loadShader(a.signal).then(() => "resolved",error => error.name);
            const second = loadShader(b.signal);
            a.abort();
            const [cancelled,kept] = await Promise.all([first,second]);
            return cancelled === "AbortError" && kept === await loadShader() && kept;
          }, "/demo/" + version + "/index.mjs");
          assert.equal(retry, shader.toString());
          assert.equal(reads.filter(name => name === shaderPath).length, 2);
        } else {
          results[mode].fader = await checkGlassFader(page,expected,mode === "webgpu");
          // Load the check from a file URL. No server, imports or fetches.
          await page.context().setOffline(true);
          // Switching from HTTP to file: can start another browser process.
          // Match the offline suite for navigation only, keeping the 8s UI deadline.
          await page.goto(pathToFileURL(join(consumer, "check-gpu.html")).href,{timeout:45000});
          const heading = mode === "webgpu" ? "Graphics ready" : "WebGPU API missing";
          await page.getByRole("heading", {name: heading, exact: true}).waitFor();
          assert.equal(await page.locator("#scheme").textContent(), "file:");
          if (mode === "webgpu") assert.equal(await page.locator("#gpuGlass").innerText(), "Passed");
          assert.deepEqual(errors, []);
        }
        await page.close();
      }
      if (gpu) {
        const fallback = await browser.newPage({viewport:{width:360,height:640},hasTouch:true});
        try {
          await fallback.addInitScript(() => Object.defineProperty(navigator,"gpu",{
            value:{requestAdapter:async () => null},
          }));
          await fallback.goto(url);
          results.webglFader = await checkGlassFader(fallback,"WebGL 2 · Shared glass shader",true);
        } finally {
          await fallback.close();
        }
        results.surfaceBudget = await checkSurfaceBudget(browser, url, "/demo/" + version + "/index.mjs");
        await checkEditorPackage(browser,url,assets);
        results.protection = {};
        results.overlay = {};
        results.foreground = {};
        for (const backend of ["WebGPU", "WebGL 2"]) {
          const editor = await browser.newPage();
          try {
            await editor.route("**/editor.html", route => route.fulfill({contentType:"text/html",body:"<body></body>"}));
            await editor.goto(new URL("editor.html",url).href);
            results.overlay[backend] = await checkOverlay(editor, "/demo/" + version + "/index.mjs", backend);
            await checkDockLens(editor, "/demo/" + version + "/index.mjs", backend);
            results.foreground[backend] = await checkForeground(editor, "/demo/" + version + "/index.mjs", backend);
            if (backend === "WebGPU") await editor.evaluate(traceSetup);
            results.protection[backend] = await checkRevocation(editor, "/demo/" + version + "/index.mjs", backend,
              stress ? 100 : 3);
            if (stress) console.log(backend, results.protection[backend].cycles, "artwork revocations passed");
          } finally { await editor.close(); }
        }
        results.standalone = await checkStandalone(browser, url, "/demo/" + version + "/index.mjs");
        results.standaloneWebgl = await checkStandalone(browser, url, "/demo/" + version + "/index.mjs", 0, true);
        results.backdropReuse = await replay(browser, url, "/demo/" + version + "/index.mjs", stress ? 100 : 12);
        results.fallbacks = await checkGPUFallbacks(browser, url, assets);
      }
      console.log(engine.name(), "standalone consumer passed", Object.keys(results).slice(1));
    } finally {
      await browser.close();
    }
  }
  if (process.argv.includes("--write")) {
    await writeFile(path("reference/fixtures/web/consumer.json"), JSON.stringify(report, null, 2) + "\n");
  } else {
    const saved = JSON.parse(await readFile(path("reference/fixtures/web/consumer.json")));
    assert.equal(report.version, saved.version, "Web package changed. Review and refresh the build evidence.");
  }
} finally {
  server.close();
  await rm(scratch, {recursive: true, force: true});
}

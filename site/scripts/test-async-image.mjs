import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {createServer} from "node:http";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium, firefox, webkit} from "playwright";
import sharp from "sharp";

const defaults = path => fileURLToPath(new URL(path, import.meta.url));
const [modules = defaults("../../ports/web"), reference = defaults("../../evidence/verification/async-image/swiftui")] =
  process.argv.slice(2).filter(arg => arg !== "--baseline");
const baseline = process.argv.includes("--baseline");
const source = await readFile(join(modules, "async-image.mjs"));
const native = JSON.parse(await readFile(join(reference, "states.json")));
const first = await readFile(join(reference, "first.png"));
const second = await readFile(join(reference, "second.png"));
const pixels = png => sharp(png).ensureAlpha().raw().toBuffer();
const digest = bytes => createHash("sha256").update(bytes).digest("hex");
assert(!(await pixels(first)).equals(await pixels(second)));

const shell = `<!doctype html><meta charset=utf-8><style>
  :root {color-scheme:light dark}
  body {margin:0;display:grid;place-content:center;height:100vh;gap:8px;font:13px system-ui}
  output {width:160px;height:80px;display:grid;place-items:center}
  img {width:160px;height:80px}
  button {height:44px}
  </style><output>Waiting for content</output><button>Next image</button>`;

// Serve real responses so caching, pending decodes and transport failures
// exercise the browser's image pipeline. Each case owns its own context.
let hits = 0, started;
const server = createServer((req, res) => {
  switch (req.url) {
    case "/": return res.writeHead(200, {"Content-Type":"text/html"}).end(shell);
    case "/async-image.mjs": return res.writeHead(200, {"Content-Type":"text/javascript"}).end(source);
    case "/first.png":
      hits++;
      return res.writeHead(200, {"Content-Type":"image/png", "Cache-Control":"public,max-age=600"}).end(first);
    case "/second.png": return res.writeHead(200, {"Content-Type":"image/png"}).end(second);
    case "/dropped": return res.destroy();
    case "/pending":
      res.writeHead(200, {"Content-Type":"image/png"}).write(first.subarray(0, 8));
      return started();
    default: return res.writeHead(404).end();
  }
});

async function install() {
  const {createAsyncImage} = await import("/async-image.mjs");
  const panel = document.querySelector("output");
  const phases = [];
  const loader = createAsyncImage(({phase, image}) => {
    phases.push(phase);
    if (phase === "failed") panel.textContent = "Image unavailable";
    else if (image) {
      image.alt = "Two tones";
      if (panel.firstChild !== image) panel.replaceChildren(image);
    } else panel.textContent = "Waiting for content";
  });
  const invalid = "data:image/png;base64,AA==";
  const actions = [
    () => loader.load("invalid", invalid),
    () => loader.load("first", "/first.png"),
    () => loader.load("second", async signal => (await fetch("/second.png", {signal})).blob()),
    () => {
      let finish;
      const stale = loader.refresh("discard", () => new Promise(resolve => { finish = resolve; }));
      loader.cancel();
      finish("/first.png");
      return stale;
    },
    () => loader.load("invalid", invalid),
    () => loader.clear()
  ];
  window.study = {loader, phases, createAsyncImage, step:0};
  document.querySelector("button").onclick = async () => {
    await actions[study.step]();
    study.step++;
  };
}

async function compare(page, dark, touch = false) {
  const rows = native.states.filter(row => row.dark === dark);
  const button = page.getByRole("button", {name:"Next image"});
  const panel = page.locator("output");
  assert.equal(rows.length, 7);
  if (!touch) await button.focus();
  const observations = [];
  for (const [i, row] of rows.entries()) {
    assert.equal(row.items.length, 3);
    const [group, content, action] = row.items;
    assert.equal(group.role, "AXGroup");
    assert.equal(row.scale, 2);
    assert.equal(action.role, "AXButton");
    assert.equal(action.label, "Next image");
    if (i) {
      if (touch) await button.tap();
      else await page.keyboard.press(i % 2 === 1 ? "Space" : "Enter");
      await page.waitForFunction(step => study.step === step, i);
    }
    if (!touch) assert(await button.evaluate(b => document.activeElement === b));
    assert.equal(await panel.evaluate(node => node.getAnimations({subtree:true}).length), 0);
    const [phase,key] = await page.evaluate(() => [study.loader.state.phase, study.loader.state.key]);
    const observation = {name:row.name, phase, key};
    if (["first","second","nil"].includes(row.name)) {
      assert.equal(content.role, "AXImage");
      assert.equal(content.label, "Two tones");
      const image = page.getByRole("img", {name:content.label, exact:true});
      const {x,y,width,height} = await image.boundingBox();
      observation.bounds = [x,y,width,height];
      assert.deepEqual(observation.bounds, content.frame);
      const frame = await pixels(await panel.screenshot());
      const referencePNG = await readFile(join(reference, (dark ? "dark-" : "light-") + row.name + ".png"));
      assert(frame.equals(await pixels(referencePNG)), "Image pixels differed at " + row.name);
      assert(frame.equals(await pixels(row.name === "first" ? first : second)));
      observation.rgbaSha256 = digest(frame);
    } else {
      assert.equal(content.role, "AXStaticText");
      assert.equal(await panel.innerText(), content.label);
      assert.equal(await panel.locator("img").count(), 0);
    }
    const tree = await panel.ariaSnapshot();
    assert(tree.includes(content.label), tree);
    observations.push({...observation, tree});
  }
  assert.deepEqual(observations.map(r => r.phase), ["empty","failed","ready","ready","cancelled","failed","empty"]);
  assert.deepEqual(observations.map(r => r.key), [null,null,"first","second","second","second",null]);
  return observations;
}

async function failures() {
  const {loader} = study;
  const ok = (value, name) => { if (!value) throw new Error(name); };
  ok(await loader.load("cached", "/first.png"), "cached load");
  const cached = loader.state.image;
  for (const url of ["/missing", "/dropped"]) {
    ok(!await loader.refresh(url, url), "accepted " + url);
    ok(loader.state.image === cached && loader.state.phase === "failed" && loader.state.error, "discarded pixels");
  }
  ok(await loader.load("again", "/first.png"), "retry");
  const retained = loader.state.image;
  const cancelled = {};
  const nextTask = promise => Promise.race([promise, new Promise(resolve => setTimeout(() => resolve("pending"), 0))]);
  for (const method of ["cancel","replace","clear","destroy"]) {
    const phases = [];
    const copy = study.createAsyncImage(state => phases.push(state.phase));
    let settle, aborts = 0;
    const stale = copy.refresh("old", signal => new Promise((resolve, reject) => {
      signal.addEventListener("abort", () => aborts++);
      settle = () => method === "clear" || method === "replace" ? reject(Error("late")) : resolve("/second.png");
    }));
    ok(!await copy.refresh("blocked", "/first.png"), "concurrent refresh");
    const winner = method === "replace" ? copy.load("new", "/first.png") : copy[method]();
    ok(aborts === 1, "missing abort");
    cancelled[method] = await nextTask(stale);
    settle();
    ok(!await stale, "stale success");
    await winner;
    if (method === "replace") ok(copy.state.key === "new", "replacement lost");
    else ok(copy.state.phase === (method === "cancel" ? "cancelled" : "empty"), "wrong final phase");
    copy.destroy();
    ok(!await copy.load("after", "/first.png"), "destroyed controller loaded");
    ok(!phases.includes("failed"), "stale failure");
  }

  const phases = [];
  const reentrant = study.createAsyncImage(({phase}) => phases.push(phase));
  let winner;
  const stale = reentrant.load("first", signal => {
    signal.addEventListener("abort", () => { winner = reentrant.load("winner", "/first.png"); });
    return Promise.resolve("/second.png");
  });
  reentrant.cancel();
  ok(!await stale && await winner && reentrant.state.key === "winner" && !phases.includes("cancelled"), "reentrant load");
  reentrant.destroy();
  const self = study.createAsyncImage(() => {});
  ok(!await self.load("self", () => {
    self.clear();
    return Promise.reject(Error("producer abandoned itself"));
  }) && self.state.phase === "empty", "synchronous clear");
  self.destroy();
  ok(loader.state.image === retained, "retained image lost");
  return cancelled;
}

async function pending(page) {
  const request = new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(Error("Image request never arrived")), 6000);
    started = () => { clearTimeout(timer); resolve(); };
  });
  await page.evaluate(() => { study.slow = study.loader.refresh("held", "/pending"); });
  await request;
  const frame = await pixels(first);
  for (let i = 0; i < 3; i++) {
    assert.equal(await page.evaluate(() => study.loader.state.phase), "loading");
    assert(frame.equals(await pixels(await page.locator("output").screenshot())));
  }
  const cancelDecode = await page.evaluate(() => {
    study.loader.cancel();
    return Promise.race([study.slow, new Promise(resolve => setTimeout(() => resolve("pending"),100))]);
  });
  assert.equal(await page.evaluate(() => study.loader.state.phase), "cancelled");
  assert(frame.equals(await pixels(await page.locator("output").screenshot())));
  await page.evaluate(() => study.loader.destroy());
  return cancelDecode;
}

const rows = [];
await new Promise(resolve => server.listen(0,"127.0.0.1",resolve));
try {
  for (const engine of [chromium, webkit, firefox]) {
    const browser = await engine.launch();
    try {
      for (const dark of [false,true]) {
        hits = 0;
        const page = await browser.newPage({viewport:{width:208,height:164},deviceScaleFactor:2,
          colorScheme:dark ? "dark" : "light", reducedMotion:dark ? "reduce" : "no-preference", hasTouch:true});
        const errors = [];
        page.on("pageerror", e => errors.push(e.message));
        page.setDefaultTimeout(6000);
        await page.goto("http://127.0.0.1:" + server.address().port);
        await page.evaluate(install);
        const states = await compare(page, dark);
        await page.evaluate(() => { study.step = 0; });
        assert.deepEqual(await compare(page, dark, true), states);
        const phases = await page.evaluate(() => study.phases);
        const cycle = ["loading","failed","loading","ready","loading","ready","loading","cancelled","loading","failed","empty"];
        assert.deepEqual(phases, [...cycle,...cycle]);
        const cancelled = await page.evaluate(failures);
        cancelled.decode = await pending(page);
        assert.deepEqual(errors, []);
        if (!baseline) assert(Object.values(cancelled).every(v => v === false), JSON.stringify(cancelled));
        rows.push({engine:engine.name(), version:browser.version(), dark, inputs:["keyboard","touch"],
          states, phases, cancelled, cacheRequests:hits});
        await page.close();
      }
    } finally { await browser.close(); }
  }
} finally {
  server.closeAllConnections();
  server.close();
}
console.log(JSON.stringify({sha256:digest(source), rows}, null, 2));

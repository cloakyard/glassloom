import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp, readFile, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const url = new URL("/showcase/daybreak/", process.env.SITE_URL || "http://localhost:4321");
const file = name => fileURLToPath(new URL("../../" + name, import.meta.url));
const steps = (await readFile(file("ports/daybreak.steps"), "utf8")).trim().split("\n").map(s => s.split(":"));
const pulls = {partial: 352, armed: 704, retreat: 242, aborted: 0, ready: 704, pulled: 0};

async function replay(page, folder, scale, backend) {
  await page.goto(url.href);
  // Align the recorded 704×304 viewport with the desktop reference grid.
  await page.addStyleTag({content: "#daybreak .board{position:fixed;inset:0 auto auto 0;width:704px;border-radius:0;z-index:9999}"});
  await page.waitForFunction(() => /^(WebGPU|WebGL|Opaque)/.test(document.querySelector("#renderer").textContent));
  const root = page.locator("#daybreak");
  const renderer = await page.locator("#renderer").textContent();
  assert(renderer.startsWith(backend), renderer);
  const controls = root.locator("button"), sky = page.locator("#sky");
  const glass = page.locator("#deck canvas").last();
  if (backend !== "Opaque") await glass.waitFor();
  const report = {renderer, pullWidthsPt: {}};
  const phases = {dawn: "First light", rising: "First light", noon: "High noon", falling: "Afterglow",
    dusk: "Afterglow", midway: "First light", settled: "Afterglow", manual: "High noon"};
  let panel;
  for (const [step,,,action] of steps) {
    const [op,x,y] = action.split(",");
    if (op === "wait") await page.waitForTimeout(+x);
    else if (op === "move") await page.mouse.move(+x, +y);
    else if (op === "up") await page.mouse.up();
    else if (op === "down") { await page.mouse.move(+x,+y); await page.mouse.down(); }
    else if (op) await page.mouse.click(+op, +x);
    const phase = {coast: "ready", loading: "loading", cancelled: "cancelled", broken: "failed", retry: "ready",
      pending: "loading", replaced: "ready", pulled: "ready"}[step];
    if (phase) await page.locator('#daybreak[data-state="' + phase + '"]').waitFor();
    if (step === "paused" || step === "held" || step === "settled" || step === "jump") {
      assert.equal(await root.getAttribute("data-playing"), "false", step);
    }
    if (phases[step]) assert.equal(await page.locator("#phase").textContent(), phases[step], step);
    if (step === "late") assert.equal(await page.locator("#scene").textContent(), "Peaks");
    if (step === "pulled") assert.equal(await page.locator("#scene").textContent(), "Coast");
    if (step in pulls) {
      const width = await page.locator("#pull").evaluate(el => el.getBoundingClientRect().width);
      assert(Math.abs(width - pulls[step]) <= 1, step + " " + width);
      report.pullWidthsPt[step] = width;
    }
    const disabled = await controls.evaluateAll(list => list.filter(b => b.disabled).map(b => b.textContent));
    assert.deepEqual(disabled, ["loading","pending"].includes(step) ? ["Slow","Missing","Refresh"] : ["Cancel"], step);
    if (step === "clear" || step === "frost") {
      const selected = root.getByRole("button", {name: step === "clear" ? "Clear" : "Frost", pressed: true});
      const visible = await selected.evaluate(button => {
        const style = getComputedStyle(button);
        const luminance = rgb => {
          const [r,g,b] = rgb.match(/[\d.]+/g).map(channel => Number(channel)/255)
            .map(c => c <= .04045 ? c/12.92 : ((c+.055)/1.055)**2.4);
          return .2126*r + .7152*g + .0722*b;
        };
        const a = luminance(style.color), b = luminance(style.backgroundColor);
        return !style.backgroundColor.startsWith("rgba(") && (Math.max(a,b)+.05)/(Math.min(a,b)+.05) >= 4.5;
      });
      assert(visible, "The selected finish needs a contrasting fill even when glass is active");
    }
    await sky.screenshot({path: join(folder, step + ".png")});
    // Use unselected controls, avoiding the accent on Clear and Frost.
    if (backend !== "Opaque" && ["clear","frost"].includes(step)) {
      const crop = await page.screenshot({clip: {x: 4, y: 308, width: 510, height: 108}});
      if (panel) assert(!panel.equals(crop), "Glass buttons did not respond to the strength setting");
      panel = crop;
    }
  }
  const measured = JSON.parse(execFileSync(process.env.PYTHON || "python3",
    [file("scripts/verify-daybreak.py"), "--web", folder, String(scale), backend.toLowerCase()], {encoding: "utf8"}));
  return {...report, ...measured};
}

// Real browser touch dispatch exercises cancellation, native scrolling and a
// second contact. The browser remains in control of gestures outside the sky.
async function touch(browser) {
  const page = await browser.newPage({hasTouch: true, isMobile: true, viewport: {width: 390, height: 630}});
  try {
    await page.addInitScript(disableGlassAPIs);
    await page.goto(url.href);
    await page.locator("#daybreak").waitFor();
    await page.locator("#sky").evaluate(el => el.scrollIntoView({block: "center"}));
    const {x,y} = await page.locator("#sky").boundingBox();
    const session = await page.context().newCDPSession(page);
    const point = (dy, dx=0, id=0) => ({x: x+120+dx, y: y+40+dy, id});
    const send = (type, ...touchPoints) => session.send("Input.dispatchTouchEvent", {type, touchPoints});
    const width = () => page.locator("#pull").evaluate(el => el.getBoundingClientRect().width);
    for (const end of ["cancel", "retreat", "second", "release"]) {
      await send("touchStart", point(0));
      await send("touchMove", point(80));
      assert((await width()) > 260, end);
      if (end === "retreat") await send("touchMove", point(18));
      if (end === "second") await send("touchStart", point(80), point(60, 75, 1));
      await send(end === "cancel" ? "touchCancel" : "touchEnd");
      assert.equal(await width(), 0, end);
      if (end !== "release") assert.equal(await page.locator("#daybreak").getAttribute("data-state"), "empty", end);
    }
    await page.locator('#daybreak[data-state="ready"]').waitFor();
    assert.equal(await page.locator("#scene").innerText(), "Coast");
    const before = await page.evaluate(() => scrollY);
    await send("touchStart", point(74));
    for (const dy of [46,12,-25]) await send("touchMove", point(dy));
    await send("touchEnd");
    await page.waitForFunction(y => scrollY > y, before, {timeout: 3000});
    return {cancelled: true, retreat: true, secondContact: true, release: "Coast", nativeScroll: true};
  } finally { await page.close(); }
}

export async function checkDaybreak(browser, accelerated) {
  const results = {version: browser.version()}, errors = [];
  for (const deviceScaleFactor of [1,2]) {
    const backend = accelerated ? (deviceScaleFactor === 1 ? "WebGPU" : "WebGL 2") : "Opaque";
    const folder = await mkdtemp(join(tmpdir(), "glassloom-daybreak-"));
    const page = await browser.newPage({viewport: {width: 1000, height: 940}, deviceScaleFactor});
    try {
      page.setDefaultTimeout(8000);
      page.on("pageerror", e => errors.push(e.message));
      if (backend === "Opaque") await page.addInitScript(disableGlassAPIs);
      if (backend === "WebGL 2") await page.addInitScript(() => Object.defineProperty(navigator, "gpu", {value: undefined}));
      results[deviceScaleFactor + "x"] = await replay(page, folder, deviceScaleFactor, backend);
      console.log(browser.browserType().name(), deviceScaleFactor, backend, "Daybreak replay passed");
    } finally {
      await page.close();
      await rm(folder, {recursive: true, force: true});
    }
  }
  if (accelerated) results.emulatedTouch = await touch(browser);
  assert.deepEqual(errors, []);
  return results;
}

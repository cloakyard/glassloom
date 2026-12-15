import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdir, mkdtemp, readFile, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";

const url = new URL("/showcase/scroll-bars/", process.env.SITE_URL || "http://localhost:4321");
const file = path => new URL("../../" + path, import.meta.url);
const grader = fileURLToPath(file("scripts/measure-scroll-bars.py"));
const steps = (await readFile(file("ports/scroll_bars.steps"), "utf8")).trim().split("\n");
const keys = {left: "ArrowLeft", right: "ArrowRight", minimum: "Home", maximum: "End",
  dismiss: "Escape", close: "Escape"};

async function replay(page, theme, folder, live) {
  const history = JSON.parse(await readFile(file("evidence/interaction/scroll-bars/linux/wayland/" + theme + "/1/tree.json")));
  const controls = new Map(history.map(row => [row.step, row.controls]));
  await mkdir(folder);
  await page.goto(url.href);
  await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").textContent));
  const layout = page.locator("#layout"), samples = page.locator("#samples");
  // Align the outer crop without changing the inner bar or panel dimensions.
  await layout.evaluate(node => {
    const y = node.getBoundingClientRect().y;
    node.style.position = "relative";
    node.style.top = Math.round(y) - y + "px";
  });
  const clip = await layout.boundingBox();
  assert.equal(clip.width, 720);
  assert.equal(clip.height, 400);
  const click = id => page.locator("#" + id).click();
  const point = (x, y) => page.mouse.move(clip.x + Number(x), clip.y + Number(y));
  const settle = () => page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
  const focus = {};
  for (const line of steps) {
    const [step, ...args] = line.split(":");
    if (keys[step]) await page.keyboard.press(keys[step]);
    else if (["middle", "select", "across"].includes(step)) await click("middle");
    else if (step === "end" || step === "far") await click("last");
    else if (["hard", "hidden", "soft"].includes(step)) await page.locator("#style").selectOption(step);
    else if (["mirror", "ltr"].includes(step)) await click("rtl");
    else if (["horizontal", "vertical"].includes(step)) await click("horizontal");
    else if (step === "back") await click("top");
    else if (step === "done") await click("done");
    else if (["solid", "clear"].includes(step)) {
      await click("details");
      await click("opaque");
      assert.equal(await page.locator("#strength").isDisabled(), step === "solid");
      await click("done");
    } else if (args.length === 2 || args.length === 4) {
      await point(...args);
      await page.mouse.down();
      if (args.length === 4) await point(...args.slice(2));
      await page.mouse.up();
    } else assert.equal(step, "start");
    await settle();
    if (["selected", "covered", "inspect", "drag", "leading", "rtl-drag"].includes(step)) {
      assert.equal(await page.locator("#name").textContent(), "Sample 17", step + " leaked a pointer event");
    }
    const rule = controls.get(step).find(c => c.name === "Resize inspector");
    if (rule || ["done", "dismiss", "close"].includes(step)) {
      const active = controls.get(step).find(c => c.focused).name;
      const role = active === "Resize inspector" ? "separator" : "button";
      assert(await page.getByRole(role, {name: active, exact: true}).evaluate(el => el === document.activeElement), step);
      focus[step] = active;
      if (rule) {
        const divider = page.getByRole("separator");
        assert.equal(await divider.getAttribute("aria-valuenow"), String(rule.width));
        assert.equal(await divider.getAttribute("aria-valuemin"), String(rule.minimum));
        assert.equal(await divider.getAttribute("aria-valuemax"), String(rule.maximum));
      }
    }
    assert.equal(await page.locator("#frame canvas").last().isVisible(), live && step !== "solid", step);
    await page.screenshot({clip, path: join(folder, step + ".png")});
  }

  let reduced;
  if (live) {
    const session = await page.context().newCDPSession(page);
    const media = value => session.send("Emulation.setEmulatedMedia", {features: [
      {name: "prefers-color-scheme", value: theme}, {name: "prefers-reduced-transparency", value},
    ]});
    await click("middle");
    await media("reduce");
    const glass = page.locator("#frame canvas").last();
    await glass.waitFor({state: "hidden"});
    // The SwiftUI reference was recorded with Reduce Transparency on.
    // All three treatments should reveal the same rows under solid controls.
    const capture = async style => {
      await page.locator("#style").selectOption(style);
      await settle();
      return page.screenshot({clip});
    };
    const bare = await capture("hidden");
    for (const style of ["hard", "soft"]) assert(bare.equals(await capture(style)), style + " changed reduced pixels");
    await media("no-preference");
    await glass.waitFor({state: "visible"});
    await settle();
    assert(!bare.equals(await page.screenshot({clip})));
    await session.detach();
    reduced = "Identical hidden, hard and soft frames, WebGPU restored";
  }
  // Vary the real heights. A center jump should use the new clear area.
  await page.locator("#start").evaluate(node => { node.style.height = "80px"; });
  await click("middle");
  await settle();
  assert.equal(await samples.evaluate(node => node.scrollTop), 522);
  const row = page.getByRole("option", {name: "Sample 17", exact: true});
  assert.equal((await row.boundingBox()).y - clip.y, 198);
  await click("details");
  const divider = page.getByRole("separator");
  const width = () => divider.getAttribute("aria-valuenow");
  const saved = await width();
  await point(720 - Number(saved), 185);
  await page.mouse.down();
  await point(460, 185);
  assert.notEqual(await width(), saved);
  await page.keyboard.press("Escape");
  await page.mouse.up();
  assert.equal(await width(), saved, "Escape must cancel an active drag");
  assert(await page.locator("#panel").isVisible());
  await page.keyboard.press("Escape");
  assert.equal(await page.locator("#details").getAttribute("aria-expanded"), "false");
  return {renderer: await page.locator("#renderer").innerText(), states: steps.length, focus,
    resizedStart: 80, centeredTop: 198, dragCancelled: true, reduced};
}

export async function checkScrollBars(browser, accelerated) {
  const dir = await mkdtemp(join(tmpdir(), "glassloom-scroll-bars-"));
  const report = {version: browser.version()};
  const errors = [];
  try {
    for (const colorScheme of ["light", "dark"]) {
      const page = await browser.newPage({viewport: {width: 1040, height: 1040}, colorScheme});
      const live = accelerated && colorScheme === "light";
      page.setDefaultTimeout(10000);
      page.on("pageerror", error => errors.push(error.message));
      if (!live) await page.addInitScript(disableGlassAPIs);
      try {
        report[colorScheme] = await replay(page, colorScheme, join(dir, colorScheme), live);
      } finally { await page.close(); }
    }
    assert.deepEqual(errors, []);
    report.scores = JSON.parse(execFileSync(process.env.PYTHON || "python3", [grader, "--web", dir]));
    console.log(browser.browserType().name(), "pinned bars, scroll edges, mirrored inspector focus and drag passed");
    return report;
  } finally { await rm(dir, {recursive: true, force: true}); }
}

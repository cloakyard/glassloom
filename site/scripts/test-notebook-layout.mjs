// Real commands and DOM input, independent of WebGPU availability.
import assert from "node:assert/strict";
import {chromium,firefox,webkit} from "playwright";
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import {waitForPresentation} from "./presentation-ready.mjs";

const url = new URL("/showcase/notebook/",process.env.SITE_URL || "http://localhost:4321");
const live = process.argv.includes("--webgpu");
const key = "glassloom.notebook.toolbar";

async function check(browser,width,colorScheme) {
  const touch = width <= 820;
  const page = await browser.newPage({colorScheme,viewport:{width,height:932},hasTouch:touch});
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.setDefaultTimeout(5500);
  if (!live) await page.addInitScript(disableGlassAPIs);
  const byId = id => page.locator("#"+id);
  const use = locator => touch ? locator.tap() : locator.click();
  const hit = id => use(byId(id));
  const visible = id => byId(id).isVisible();
  const focus = async id => assert.equal(await page.evaluate(() => document.activeElement.id),id);
  const opener = byId("details");
  const menu = () => use(byId("commands").getByRole("button",{name:"View",exact:true}));
  const item = label => page.locator(".gl-command-popup button").filter({hasText:label});
  async function choose(label) {
    await menu();
    await waitForPresentation(page.locator(".gl-command-popup"));
    await use(item(label));
  }
  async function launch() {
    await page.goto(url.href);
    await byId("notebook").waitFor();
    await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").textContent));
    assert.equal(await page.locator(".gl-doc-board canvas").last().isVisible(),live);
    await page.evaluate(() => document.fonts.ready.then(() => undefined));
    await focus("title");
  }
  async function layout(leading,label,pin) {
    assert.equal(await opener.innerText(),label);
    assert.equal(await visible("pin"),pin);
    const order = await byId("tools").evaluate(el => Array.from(el.children,x=>x.id));
    assert.deepEqual(order,leading?["details","","pin"]:["","pin","details"]);
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth+1));
  }
  try {
    await launch();
    await layout(false,"Details",true);
    await hit("location");
    await choose("Toggle Inspector");
    await focus("tune");
    const inspectorOnly = await byId("desk").evaluate(el => el.hasAttribute("data-gl-inspector-only"));
    assert.equal(inspectorOnly,width===390);
    assert.equal(await visible("main-note"),!inspectorOnly);
    await page.keyboard.press("ArrowRight");
    assert.equal(await byId("strength").inputValue(),await byId("tune").inputValue());
    await page.keyboard.press("Escape");
    await focus("location");
    assert(await visible("main-note"));
    await choose("Toggle Toolbar");
    assert(!await visible("tools"));
    await menu();
    await waitForPresentation(page.locator(".gl-command-popup"));
    assert(await item("Customize Toolbar").isDisabled());
    await page.keyboard.press("Escape");
    await choose("Toggle Toolbar");
    await choose("Customize Toolbar");
    const sizes = await page.locator("#custom button").evaluateAll(items =>
      items.map(el=>[el.offsetWidth,el.offsetHeight]));
    assert.equal(sizes.length,6);
    if (touch) assert(sizes.every(size => Math.min(...size)>=44),JSON.stringify(sizes));
    await hit("move");
    await layout(true,"Details",true);
    const actions = await page.locator("#custom button").evaluateAll(items => items.map(el => ({
      name:el.textContent, glass:el.hasAttribute("data-gl-lens"), color:getComputedStyle(el).backgroundColor,
    })));
    assert(actions.every(item=>item.glass && (!live || item.color==="rgba(0, 0, 0, 0)")));
    await hit("system");
    await hit("visibility");
    assert(!await visible("details"));
    assert(await byId("move").isDisabled());
    await hit("visibility");
    await layout(true,"Inspector",true);
    await hit("change");
    await hit("finish");
    await focus("location");
    await launch();
    await layout(true,"Inspector",false);
    await hit("details");
    await focus("tune");
    await hit("done");
    await focus("title");
    await choose("Customize Toolbar");
    await hit("reset");
    await hit("finish");
    await launch();
    await layout(false,"Details",true);
    await hit("pin");
    await page.waitForFunction(() => document.getElementById("pin").textContent === "Unpin");
    assert.equal(await byId("pin").innerText(),"Unpin");
    await page.evaluate(k=>localStorage.setItem(k,'{"hidden":"bad"}'),key);
    await launch();
    await layout(false,"Details",true);
    await page.addInitScript(() => Object.defineProperty(window,"localStorage",{get(){throw new DOMException("Denied","SecurityError");}}));
    await launch();
    await choose("Customize Toolbar");
    await hit("move");
    await hit("finish");
    await layout(true,"Details",true);
    assert.deepEqual(errors,[]);
    return {browser:browser.browserType().name(),live,version:browser.version(),width,colorScheme,touch,inspectorOnly,
      minTarget:Math.min(...sizes.flat()),locationRestored:true,inspectorRetained:true,reset:true,storageFallback:true};
  } finally { await page.close(); }
}

const flags = ["--enable-unsafe-webgpu","--use-angle=swiftshader","--enable-features=Vulkan","--use-vulkan=swiftshader"];
for (const engine of live ? [chromium] : [chromium,webkit,firefox]) {
  const browser = await engine.launch(live ? {args:flags} : {});
  try {
    for (const width of [390,820,1152]) for (const theme of ["light","dark"]) {
      console.log(JSON.stringify(await check(browser,width,theme)));
    }
  } finally { await browser.close(); }
}

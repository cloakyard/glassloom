// Run with a freshly built showcase served on loopback. No credentials or real user profiles.
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {mkdir, writeFile} from "node:fs/promises";
import {chromium, firefox, webkit} from "playwright";

const origin = new URL(process.env.SITE_URL || "http://127.0.0.1:4321");
assert(["127.0.0.1", "localhost"].includes(origin.hostname));
const report = {};
async function replay(browser) {
  const errors = [];
  const context = await browser.newContext({viewport:{width:1120,height:960},hasTouch:true});
  await context.addInitScript(disableGlassAPIs);
  context.on("weberror", event => errors.push(event.error().message));
  context.setDefaultTimeout(12000);
  const page = await context.newPage();
  const open = async (route, target = page) => {
    await target.goto(new URL("/showcase/" + route + "/", origin).href);
    await target.locator("#renderer").filter({hasText:"Opaque"}).waitFor();
  };
  const storage = name => page.evaluate(key => JSON.parse(localStorage.getItem(key)), "glassloom." + name + ".layout");
  const divider = name => page.getByRole("separator", {name});
  const width = async el => Number(await el.getAttribute("aria-valuenow"));
  const resize = async width => {
    await page.setViewportSize({width, height:960});
    await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
  };
  const journals = divider("Resize journals"), pages = divider("Resize pages");
  const remember = page.locator("#remember");
  const record = {};
  async function edit(separator, id, value, cancel = false) {
    const field = page.locator("#" + id);
    await separator.press("Enter");
    assert(await field.evaluate(node => node === document.activeElement));
    const initial = await width(separator);
    assert.equal(Number(await field.inputValue()),initial);
    await field.fill(String(value));
    assert.equal(await width(separator),initial);
    await field.press(cancel ? "Escape" : "Enter");
    assert(await separator.evaluate(node => node === document.activeElement));
    assert.equal(await width(separator),cancel ? initial : value);
    assert.equal(Number(await field.inputValue()),await width(separator));
  }
  await open("waypoints");
  await journals.press("ArrowRight");
  assert.equal(await storage("waypoints"), null);
  await remember.tap();
  await pages.press("ArrowRight");
  const pair = {version:1, sidebarWidth:190, contentWidth:248};
  assert.deepEqual(await storage("waypoints"), pair);
  await page.locator("#draft").fill("Transient note");
  const bounds = await journals.boundingBox();
  const x = bounds.x + bounds.width/2, y = bounds.y + bounds.height/2;
  await page.mouse.move(x,y);
  await page.mouse.down();
  await page.mouse.move(x+42,y);
  assert.equal(await width(journals), 231);
  assert.deepEqual(await storage("waypoints"), pair);
  await page.keyboard.press("Escape");
  await page.mouse.up();
  assert.equal(await width(journals), 189);
  await page.locator("#journals-width").fill("212");
  await resize(365);
  assert(await page.locator("#journals-width").isDisabled());
  assert(await page.locator("#pages-width").isDisabled());
  assert.deepEqual(await storage("waypoints"), pair);
  await open("waypoints");
  assert.equal(await page.locator("#columns [role=separator]:visible").count(), 0);
  assert(await remember.isChecked());
  await resize(1120);
  assert.deepEqual([await width(journals),await width(pages)], [189,247]);
  assert.notEqual(await page.locator("#draft").inputValue(), "Transient note");
  record.navigation = await storage("waypoints");
  assert.deepEqual(record.navigation, pair);
  await edit(journals,"journals-width",197.5);
  await edit(pages,"pages-width",242);
  record.exactNavigation = await storage("waypoints");
  assert.deepEqual(record.exactNavigation,{version:1,sidebarWidth:198.5,contentWidth:243});
  await open("waypoints");
  assert.deepEqual([await width(journals),await width(pages)], [197.5,242]);
  await page.locator("#reset").tap();
  assert.deepEqual(await storage("waypoints"), {version:1,sidebarWidth:182,contentWidth:240});
  const stale = await context.newPage();
  await open("waypoints",stale);
  await remember.tap();
  await stale.getByRole("separator",{name:"Resize pages"}).press("ArrowRight");
  assert.equal(await storage("waypoints"), null);
  assert.match(await stale.locator("#memory").innerText(), /Could not/);
  await stale.close();

  await open("splits");
  const list = divider("View list width"), preview = divider("Preview height");
  await list.press("ArrowRight");
  await preview.press("ArrowDown");
  await page.locator("#note").fill("Do not persist");
  await resize(355);
  assert(await width(list) < 204);
  await page.locator("#save").tap();
  record.split = await storage("notebook");
  assert.deepEqual(record.split, {version:1,listWidth:204,previewHeight:304});
  await resize(1120);
  await open("splits");
  assert.equal(await page.locator("#note").inputValue(), "");
  assert.deepEqual([await width(list),await width(preview)], [204,304]);
  await edit(list,"list-width",184.5);
  await edit(preview,"preview-height",258);
  assert.deepEqual(await storage("notebook"),record.split);
  await page.locator("#save").tap();
  await open("splits");
  record.exactSplit = [await width(list),await width(preview)];
  assert.deepEqual(record.exactSplit,[184.5,258]);
  await page.locator("#reset").tap();
  await page.locator("#status").filter({hasText:"equally"}).waitFor();
  await page.locator("#save").tap();
  record.equal = await storage("notebook");
  assert.deepEqual(record.equal, {version:1,listWidth:null,previewHeight:null});
  await resize(740);
  await open("splits");
  // clientWidth rounds away fractional CSS pixels. Check the actual
  // content box, both rendered columns and the 1 px separator instead.
  const equal = await page.locator("#workspace").evaluate(el => {
    const style=getComputedStyle(el);
    const inset=side=>parseFloat(style["padding"+side])+parseFloat(style["border"+side+"Width"]);
    const content=el.getBoundingClientRect().width-inset("Left")-inset("Right");
    return {expected:(content-1)/2, widths:[...el.children].map(node=>node.getBoundingClientRect().width)};
  });
  const [left,rule,right]=equal.widths;
  assert.equal(rule,1);
  for (const measured of [await width(list),left,right]) {
    assert(Math.abs(measured-equal.expected)<0.02, JSON.stringify({measured,equal}));
  }
  await page.locator("#forget").tap();
  assert.equal(await storage("notebook"), null);
  assert(await page.locator("#restore").isDisabled());

  await resize(1120);
  await open("scroll-bars");
  await remember.tap();
  await page.locator("#details").tap();
  const inspector = divider("Resize inspector");
  await inspector.press("ArrowLeft");
  record.inspector = await storage("inspector");
  assert.deepEqual(record.inspector, {version:1,width:208});
  const layout = page.locator("#layout");
  const panel = page.locator("#panel");
  const active = () => page.evaluate(() => document.activeElement.id);
  // Keep pointer capture while just the parent shrinks. Changing the
  // browser viewport would exercise window blur/resize cancellation instead.
  await page.locator("#rtl").check();
  const grip = await inspector.boundingBox();
  const gx = grip.x + grip.width/2, gy = grip.y + grip.height/2;
  await page.mouse.move(gx,gy);
  await page.mouse.down();
  await page.mouse.move(gx+28,gy);
  assert.equal(await width(inspector),236);
  await layout.evaluate(el => el.style.width = "320px");
  await page.locator("#layout[data-gl-inspector-only]").waitFor();
  assert.equal(await active(),"done");
  assert.equal((await panel.boundingBox()).width,320);
  assert(await page.locator("#frame").isHidden());
  assert.equal(await inspector.count(),0);
  await page.mouse.up();
  await layout.evaluate(el => el.style.removeProperty("width"));
  await inspector.waitFor();
  assert.equal(await width(inspector),208);
  assert.deepEqual(await storage("inspector"),record.inspector);
  await resize(330);
  await page.locator("#layout[data-gl-inspector-only]").waitFor();
  await page.keyboard.press("Escape");
  assert.equal(await active(),"details");
  assert(await page.locator("#frame").isVisible());
  await open("scroll-bars");
  await page.locator("#details").tap();
  await page.locator("#layout[data-gl-inspector-only]").waitFor();
  await page.locator("#done").tap();
  assert(await panel.isHidden());
  assert.equal(await active(),"details");
  await page.locator("#details").tap();
  await resize(1120);
  await inspector.waitFor();
  assert.equal(await width(inspector),208);
  record.compactInspector = {preview:236, panel:320, focus:["Done","Details"], restored:await width(inspector)};
  await edit(inspector,"inspector-width",212,true);
  await edit(inspector,"inspector-width",2000,true);
  assert.deepEqual(await storage("inspector"),record.inspector);
  await edit(inspector,"inspector-width",222.5);
  await open("scroll-bars");
  await page.locator("#details").tap();
  record.exactInspector = await width(inspector);
  assert.equal(record.exactInspector,222.5);
  await remember.tap();
  assert.equal(await storage("inspector"),null);

  // Invalid layouts must leave both panes usable and the source intact.
  const key = "glassloom.waypoints.layout";
  for (const text of ["{", JSON.stringify({...pair,version:2}), JSON.stringify({...pair,contentWidth:0})]) {
    await page.evaluate(([k,v]) => localStorage.setItem(k,v),[key,text]);
    await open("waypoints");
    assert.deepEqual([await width(journals),await width(pages)], [181,239]);
    await remember.tap();
    await journals.press("ArrowRight");
    assert.equal(await width(journals),189);
    assert.equal(await page.evaluate(k => localStorage.getItem(k),key),text);
    assert(!await remember.isChecked());
  }
  await page.evaluate(k => localStorage.removeItem(k),key);
  await page.addInitScript(() => {
    Storage.prototype.setItem = () => { throw new DOMException("Storage full", "QuotaExceededError"); };
  });
  await open("splits");
  await list.press("ArrowRight");
  await page.locator("#save").tap();
  assert.match(await page.locator("#status").innerText(), /page only/);
  await page.locator("#reset").tap();
  await page.locator("#restore").tap();
  assert.equal(await width(list),204);
  assert.equal(await storage("notebook"),null);
  assert.deepEqual(errors, []);
  await context.close();
  return {version:browser.version(), ...record, protected:["stale tab","malformed","future","invalid width","quota"]};
}

for (const engine of [chromium, firefox, webkit]) {
  const browser = await engine.launch();
  try {
    report[engine.name()] = await replay(browser);
    console.log(engine.name(), "restored navigation, nested panes and inspector and protected unsaved data");
  } finally { await browser.close(); }
}
if (process.argv.includes("--write")) {
  await mkdir(new URL("../../evidence/web/", import.meta.url), {recursive:true});
  await writeFile(new URL("../../evidence/web/pane-persistence.json", import.meta.url), JSON.stringify(report,null,2)+"\n");
}

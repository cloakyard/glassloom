// Replay the paired SwiftUI Settings return script in two real Library tabs.
import assert from "node:assert/strict";
import {readFile,writeFile} from "node:fs/promises";
import {chromium,firefox,webkit} from "playwright";
import {checkLibrary} from "./test-library.mjs";
import {tabKey} from "./tab-key.mjs";

const url = new URL("/showcase/library/",process.env.SITE_URL || "http://localhost:4321");
const reference = JSON.parse(await readFile(new URL(
  "../../evidence/interaction/library-settings-return/results.json",import.meta.url)));
const find = page => page.getByRole("searchbox",{name:"Find places"});
async function replay(browser,colorScheme) {
  const context = await browser.newContext({colorScheme,deviceScaleFactor:2,hasTouch:true,
    viewport:{width:1180,height:960},reducedMotion:colorScheme==="dark"?"reduce":"no-preference"});
  context.setDefaultTimeout(8000);
  const states = {};
  const errors = [];
  context.on("weberror",event=>errors.push(event.error().message));
  try {
    const first = await context.newPage();
    const tab = await tabKey(first);
    const expected = reference[colorScheme].swiftui.states;
    async function capture(page,key) {
      const state = states[key] = await page.evaluate(()=>{
        const dialog = document.querySelector("[data-settings]");
        const field = document.querySelector("input[type=search]");
        const focus = document.activeElement;
        const rows = document.querySelectorAll('[role="option"]:not([hidden])');
        const selected = [...rows].find(el=>el.getAttribute("aria-selected")==="true");
        return {open:dialog.open,query:field.value,selected:selected?.getAttribute("aria-label") ?? null,
          visible:dialog.open ? [] : [...rows].map(el=>el.getAttribute("aria-label")).sort(),
          target:focus === field ? "Find places" : focus.getAttribute("name") ||
            focus.getAttribute("role") || focus.localName,
          summary:document.querySelector("[data-summary]").textContent};
      });
      state.window = state.open ? "panel" : page===first ? "first" : "second";
      assert.equal(state.window,expected[key].window);
      assert.deepEqual(state.visible,expected[key].visible);
    }
    await first.goto(url.href);
    await first.waitForFunction(()=>!document.querySelector("[data-renderer]").textContent.startsWith("Checking"));
    const renderer = await first.locator("[data-renderer]").textContent();
    await find(first).fill("p");
    await first.getByRole("option",{name:"Pine"}).click();
    await find(first).focus();
    await capture(first,"first-filtered");
    const [second] = await Promise.all([context.waitForEvent("page"),
      first.getByRole("link",{name:"New library tab"}).press("Enter")]);
    await find(second).fill("la");
    await capture(second,"second-filtered");
    await second.keyboard.press("Control+,");
    await capture(second,"settings");
    const dialog = second.getByRole("dialog",{name:"Library Settings"});
    const profile = dialog.getByRole("textbox",{name:"Profile"});
    await second.keyboard.press("Shift+"+tab);
    assert(await dialog.getByRole("button",{name:"Done"}).evaluate(el=>el===document.activeElement));
    await second.keyboard.press(tab);
    assert(await profile.evaluate(el=>el===document.activeElement));
    await second.keyboard.type("atlas");
    await second.keyboard.press("Escape");
    await capture(second,"second-return");
    await second.keyboard.press("z");
    await capture(second,"second-typed");
    await find(second).focus();
    await second.keyboard.press("End");
    await second.keyboard.press("k");
    await capture(second,"second-refocused");
    await first.waitForFunction(()=>document.querySelector("[data-summary]").textContent.startsWith("atlas ·"));
    await second.close();
    await first.bringToFront();
    await capture(first,"first-return");
    await first.keyboard.press("z");
    await capture(first,"first-typed");
    assert.equal(states["first-typed"].selected,"Pine");
    assert.equal(states["second-typed"].target,"listbox");
    assert.deepEqual(errors,[]);
    return {renderer,states};
  } finally { await context.close(); }
}
const report = {};
for (const engine of [chromium,webkit,firefox]) {
  const browser = await engine.launch();
  try {
    if (process.argv.includes("--opaque")) {
      const {version,surface,navigation,settings,sharedSettings} = await checkLibrary(browser,false);
      report[engine.name()] = {version,surface,navigation,settings,sharedSettings};
      continue;
    }
    const runs = report[engine.name()] = {version:browser.version()};
    for (const theme of ["light","dark"]) runs[theme] = await replay(browser,theme);
  } finally { await browser.close(); }
}
const output = process.argv.indexOf("--out");
if (output >= 0) await writeFile(process.argv[output+1],JSON.stringify(report,null,2)+"\n");
else console.log(JSON.stringify(report,null,2));

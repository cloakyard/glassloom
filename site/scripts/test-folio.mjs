import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const url = new URL("/showcase/folio/", process.env.SITE_URL || "http://localhost:4321");
const file = name => readFile(new URL("../../" + name, import.meta.url), "utf8");
const steps = (await file("ports/folio.steps")).trim().split("\n").map(row => row.split(":")[0]);
const disk = new Map(steps.map(key => [key, {}]));
for (const row of (await file("evidence/interaction/folio/mac/disk.tsv")).trim().split("\n")) {
  const [step, path, bytes] = row.split("\t");
  disk.get(step)[path] = bytes;
}

async function download(page, path) {
  const shelf = page.locator(".gl-library");
  await shelf.locator("summary").click();
  const pending = page.waitForEvent("download");
  await shelf.getByRole("button", {name: "Download " + path, exact: true}).click();
  const result = await pending;
  assert.equal(result.suggestedFilename(), path.split("/").pop());
  const bytes = await readFile(await result.path());
  await result.delete();
  await shelf.locator("summary").click();
  return bytes;
}

async function replay(page, live) {
  await page.goto(url.href);
  await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").innerText));
  assert.equal(await page.locator(".gl-doc-board canvas").last().isVisible(), live);
  const root = page.locator("#launcher"), dialog = root.locator("dialog");
  const recent = root.locator(".gl-recent");
  const status = root.locator(".gl-file-status");
  const split = await root.locator(".gl-launch-actions button").evaluateAll(buttons=>buttons.filter(button=>{
    const range = document.createRange();
    range.selectNodeContents(button);
    return range.getClientRects().length>1;
  }).map(button=>button.textContent));
  assert.deepEqual(split,[]);
  const report = {steps: steps.length, downloads: {}, focus: {}};
  const actions = {
    plan:"Plan", export:"Export", cancel:"Cancel", again:"Export", saved:"Save to Shelf", repeat:"Export",
    conflict:"Save to Shelf", rename:"Rename", retry:"Rename", move:"Move", stay:"Cancel", relocate:"Move",
    archived:"Move file", reader:"Read", returned:"Close", import:"Import", mixed:"Import", text:"River.txt",
    invalid:"Map.csv", rejected:"Import files", choose:"Import", river:"River.txt", ridge:"Ridge.md",
    imported:"Import files", edit:"Edit", mark:"River.txt", forget:"Forget selected", done:"Done",
    recent:"Ridge.md", copy:"Copy", paste:"Paste", clip:"Export", clipped:"Save to Shelf",
    notes:"Notes", restore:"Clipping.txt",
  };
  const mutations = {saved:"Shelf/Plan.txt", renamed:"Shelf/2.txt", archived:"Archive/2.txt", clipped:"Shelf/Clipping.txt"};
  for (const step of steps) {
    if (step === "escape" || step === "abort") await page.keyboard.press("Escape");
    else if (step === "typed") await page.keyboard.press("2");
    else if (step === "renamed") await page.keyboard.press("Enter");
    else if (step !== "start") {
      const scope = await dialog.isVisible() ? dialog : ["mark","recent","restore"].includes(step) ? recent : root;
      await scope.getByRole("button", {name: actions[step], exact: true}).click();
    }
    const paths = await root.locator(".gl-library div > button:first-child").allTextContents();
    assert.deepEqual(paths.sort(), Object.keys(disk.get(step)).sort(), step);
    const focus = await page.evaluate(() => document.activeElement.getAttribute("aria-label") ||
      document.activeElement.labels?.[0]?.textContent || document.activeElement.textContent);
    if (["rename","retry","typed"].includes(step)) {
      assert.equal(focus, "File name");
      const field = dialog.locator("input");
      if (step === "typed") assert.equal(await field.inputValue(), "2");
      else assert.deepEqual(await field.evaluate(e => [e.value,e.selectionStart,e.selectionEnd]), ["Plan",0,4]);
    }
    if (["cancel","escape","renamed","reader","returned","import","abort","edit","forget","done"].includes(step)) {
      const target = {cancel:"Export",escape:"Rename",renamed:"Rename",reader:"Close",returned:"Read",
        import:"Cancel",abort:"Import",edit:"Done",forget:"Done",done:"Edit"};
      assert.equal(focus, target[step], step);
      report.focus[step] = focus;
    }
    if (["plan","recent","paste","notes","restore"].includes(step)) {
      assert.equal(focus, actions[step], step);
    }
    if (step === "reader") assert.equal(await dialog.locator("pre").textContent(), "Route, timing and supplies");
    if (step === "conflict" || step === "rejected") assert.equal(await status.getAttribute("data-kind"), "error");
    if (step === "rejected") assert.deepEqual(await recent.locator("button").allTextContents(), ["2.txt"]);
    if (step === "imported") {
      assert.deepEqual(await recent.locator("button").allTextContents(), ["River.txt","Ridge.md","2.txt"]);
      assert(await root.getByRole("button", {name:"Rename"}).isDisabled());
    }
    if (step === "forget") assert.deepEqual(await recent.locator("button").allTextContents(), ["Ridge.md","2.txt"]);
    if (step === "recent" || step === "copy") {
      assert.equal(await root.getByRole("button", {name:"Paste"}).isEnabled(), step === "copy");
    }
    if (["recent","paste","clipped","restore"].includes(step)) {
      assert.equal(await root.locator(".gl-paper p").innerText(), "Watch for the stone marker.");
    }
    if (step in mutations) {
      const path = mutations[step], bytes = await download(page, path);
      assert.equal(bytes.toString("hex"), disk.get(step)[path], step);
      report.downloads[step] = {path, bytes: bytes.length};
    }
  }
  // Exercise actual File objects in addition to the desktop Inbox.
  const pick = async files => {
    await root.getByRole("button", {name:"Import", exact:true}).click();
    const chooser = page.waitForEvent("filechooser");
    await dialog.getByRole("button", {name:"Choose from device"}).click();
    await (await chooser).setFiles(files);
    await dialog.waitFor({state:"hidden"});
  };
  const upload = {name:"report.md", mimeType:"text/markdown", buffer:Buffer.from("\ufeffCafé 🌊\r\n<em>review</em>")};
  await pick([upload, {...upload, name:"invalid.txt", buffer:Buffer.from([0xff])}]);
  assert.equal(await status.getAttribute("data-kind"), "error");
  assert.equal(await root.locator(".gl-library").getByText("Inbox/report.md").count(), 0);
  await pick([upload]);
  assert.deepEqual(await download(page, "Inbox/report.md"), upload.buffer);
  await root.getByRole("button", {name:"Read",exact:true}).click();
  assert.equal(await dialog.locator("em").count(), 0);
  assert((await dialog.locator("pre").textContent()).includes("<em>review</em>"));
  await page.keyboard.press("Escape");
  await page.setViewportSize({width: 360,height: 800});
  await root.getByRole("button", {name:"Edit",exact:true}).tap();
  await recent.getByRole("button", {name:"report.md"}).tap();
  await root.getByRole("button", {name:"Forget selected"}).tap();
  await root.getByRole("button", {name:"Done",exact:true}).tap();
  assert.deepEqual(await download(page, "Inbox/report.md"), upload.buffer);
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth+1));
  return {...report, bytePreservingImport:true, rejectedBatch:true, touchForget:true};
}

export async function checkFolio(browser, accelerated) {
  const errors = [], results = {version: browser.version()};
  for (const colorScheme of ["light","dark"]) {
    const live = accelerated && colorScheme === "light";
    const page = await browser.newPage({viewport:{width:1050,height:990},colorScheme,hasTouch:true});
    try {
      page.setDefaultTimeout(7500);
      page.on("pageerror", error => errors.push(error.message));
      if (!live) await page.addInitScript(disableGlassAPIs);
      results[colorScheme] = await replay(page, live);
      console.log(browser.browserType().name(), colorScheme, "Folio passed");
    } finally { await page.close(); }
  }
  assert.deepEqual(errors, []);
  return results;
}

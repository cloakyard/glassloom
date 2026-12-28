// Exercise the shipped .gl-text rules, using the SwiftUI library's two text runs.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdir, readFile, readdir, writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";
import {fileURLToPath} from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const {chromium, webkit, firefox} = createRequire(join(root, "site/package.json"))("playwright");
const [folder, out] = process.argv.slice(2);
assert(folder && out, "Pass an unpacked glassloom-web directory and empty destination");
const modules = (await readdir(folder)).filter(f => /^glassloom-[a-f0-9]+$/.test(f));
assert.equal(modules.length, 1);
const css = await readFile(join(folder, modules[0], "layout.css"), "utf8");
const digest = data => createHash("sha256").update(data).digest("hex");
await mkdir(out, {recursive:true});
assert.deepEqual(await readdir(out), []);
const os = execFileSync("sw_vers", ["-buildVersion"], {encoding:"utf8"}).trim();

async function capture(browser, theme) {
  const engine = browser.browserType().name();
  const dest = join(out, engine, theme);
  await mkdir(dest, {recursive:true});
  const native = join(root, "evidence/interaction/library", theme, "swiftui");
  const {states} = JSON.parse(await readFile(join(native, "observations.json")));
  const expected = JSON.parse(await readFile(join(native, "readback.json")));
  const page = await browser.newPage({viewport:{width:680,height:400}, deviceScaleFactor:2, colorScheme:theme});
  page.setDefaultTimeout(5000);
  await page.setContent(`<!doctype html><meta charset="utf-8"><style>${css}
    body { margin:0; background:light-dark(white,#242424); color:light-dark(#272727,#dedede);
           font:13px/16px system-ui; color-scheme:light dark }
    article { padding:4px 9px 0; width:calc(100% - 238px) }
    #selected { font-size:20px; line-height:24px }
    #excerpt { width:460px; font-size:1rem; line-height:1.5 }
  </style>
  <input id="before" style="position:absolute;top:230px" aria-label="Before">
  <article><div class="gl-text" id="selected"></div><div class="gl-text" id="count"></div></article>
  <p class="gl-text" id="excerpt">The <strong>first light</strong> reaches the <em>ridge</em> before it touches the water. <bdi>שמים</bdi></p>
  <input id="after" aria-label="After">`);
  const report = {engine, version:browser.version(), os, module:modules[0], css:digest(css), theme, rows:[]};
  const before = page.locator("#before"), after = page.locator("#after");
  const active = () => page.evaluate(() => document.activeElement.id);
  const frames = new Map();
  for (const {state, size} of states) {
    const labels = expected[state].lines;
    await page.setViewportSize({width:size[0], height:400});
    await before.focus();
    await page.locator("article .gl-text").evaluateAll((nodes, values) => {
      nodes.forEach((node, i) => { node.textContent = values[i]; });
    }, labels);
    const ax = await page.locator("article").ariaSnapshot();
    for (const label of labels) assert(ax.includes(label), ax);
    assert.equal(await active(), "before");
    await page.keyboard.press("Tab");
    assert.equal(await active(), "after");
    await page.keyboard.press("Shift+Tab");
    assert.equal(await active(), "before");
    await page.locator("#count").click();
    assert(!["selected", "count"].includes(await active()));
    const png = await page.screenshot({clip:{x:0, y:0, width:245, height:44}});
    const sha256 = digest(png);
    if (!frames.has(sha256)) {
      frames.set(sha256, state);
      await writeFile(join(dest, state+".png"), png);
    }
    report.rows.push({state, ax, image:frames.get(sha256), sha256});
  }
  const excerpt = page.locator("#excerpt");
  const measure = () => excerpt.evaluate(node => {
    const style = getComputedStyle(node);
    return {lines:node.clientHeight/parseFloat(style.lineHeight), font:parseFloat(style.fontSize),
            overflow:node.scrollWidth>node.clientWidth, ellipsis:style.textOverflow==="ellipsis",
            animations:node.getAnimations().length};
  });
  const wide = await measure();
  await excerpt.evaluate(node => node.style.width = "180px");
  const narrow = await measure();
  assert(narrow.lines > wide.lines && !narrow.overflow);
  await excerpt.evaluate(node => node.setAttribute("data-truncate",""));
  const truncated = await measure();
  assert(truncated.lines === 1 && truncated.overflow && truncated.ellipsis);
  await excerpt.selectText();
  const selected = await page.evaluate(() => getSelection().toString());
  assert.equal(selected, await excerpt.textContent());
  await excerpt.evaluate(node => {
    getSelection().removeAllRanges();
    node.removeAttribute("data-truncate");
  });
  assert.deepEqual(await measure(), narrow);
  await page.evaluate(() => {
    document.documentElement.style.fontSize = "200%";
    document.documentElement.dir = "rtl";
  });
  const large = await measure();
  assert(large.lines > narrow.lines && large.font === 2*narrow.font && !large.overflow);
  const styles = await excerpt.evaluate(node => [getComputedStyle(node.querySelector("strong")).fontWeight,
                                                 getComputedStyle(node.querySelector("em")).fontStyle]);
  assert(Number(styles[0]) >= 600 && styles[1] === "italic");
  await after.focus();
  await page.keyboard.press("Shift+Tab");
  assert.equal(await active(), "before");
  report.excerpt = {wide, narrow, truncated, large, selected, styles};
  await writeFile(join(dest, "events.json"), JSON.stringify(report,null,2)+"\n");
  console.log(engine, theme, "13 appearance, static accessibility and traversal stops", frames.size, "images");
  await page.close();
}

for (const engine of [chromium, webkit, firefox]) {
  const browser = await engine.launch({headless:true});
  try {
    for (const theme of ["light", "dark"]) await capture(browser, theme);
  } finally {
    await browser.close();
  }
}

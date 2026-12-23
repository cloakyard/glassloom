// Run against a built showcase. This samples layout at rest, including
// offscreen cells. test-touch.mjs exercises actual activation and gestures.
// SITE_URL=http://localhost:4321 node scripts/audit-touch.mjs > touch.json
import {readdir} from "node:fs/promises";
import {chromium} from "playwright";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const pages = await readdir(new URL("../src/pages/showcase/", import.meta.url));
const routes = pages.filter(name => name.endsWith(".astro") && name !== "index.astro").sort()
  .map(name => "/showcase/" + name.slice(0, -6) + "/");
const base = process.env.SITE_URL || "http://localhost:4321";
const devices = [[320,640,"dark"], [390,844,"light"], [820,1180,"dark"], [1180,820,"light"]];

async function measure() {
  await document.fonts.ready;
  await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
  const main = document.querySelector("main");
  const controls = main.querySelectorAll("button,input:not([type=hidden]),select,textarea," +
    "[role=tab],[role=switch],[role=button],[role=checkbox],[role=radio],[role=slider],[role=option],[role=menuitem]");
  const small = [], markers = [];
  let count = 0;
  for (const el of controls) {
    if (el.matches(":disabled") || el.closest("[hidden],[inert],[aria-hidden=true],[aria-disabled=true]")) continue;
    const style = getComputedStyle(el);
    if (style.visibility !== "visible" || style.pointerEvents === "none") continue;
    let box = el.getBoundingClientRect();
    const label = el.labels?.[0] ?? el.closest("label");
    const outer = label?.getBoundingClientRect();
    if (outer && outer.left <= box.left && outer.top <= box.top &&
        outer.right >= box.right && outer.bottom >= box.bottom) box = outer;
    if (!box.width || !box.height) continue;
    count++;
    if (box.width >= 44 && box.height >= 44) continue;
    const name = el.id || el.getAttribute("aria-label") || el.textContent.trim().slice(0,60) || el.type;
    // These buttons measure fixed SwiftUI geometry and overlap. Keep the
    // small markers in the report, separate from regular application controls.
    const group = el.matches("#markers button,#stacks button,.proposal button[data-hit]") ? markers : small;
    group.push({name, width:box.width, height:box.height});
  }
  return {count, overflow:document.documentElement.scrollWidth - innerWidth, small, markers};
}

const browser = await chromium.launch();
const report = {browser:browser.version(), platform:process.platform, renderer:"opaque", pages:[]};
try {
  for (const [width,height,colorScheme] of devices) {
    const page = await browser.newPage({viewport:{width,height}, hasTouch:true, isMobile:true, colorScheme});
    await page.addInitScript(disableGlassAPIs);
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    for (const route of routes) {
      const response = await page.goto(new URL(route,base).href);
      if (!response.ok()) throw Error(route + " returned " + response.status());
      const result = await page.evaluate(measure);
      report.pages.push({route,width,height,colorScheme,...result,errors:errors.splice(0)});
    }
    await page.close();
  }
} finally {
  await browser.close();
}
console.log(JSON.stringify(report,null,2));
const review = report.pages.filter(p => p.small.length || p.errors.length || p.overflow > 0);
console.error(report.pages.length, "layouts sampled,", review.length, "need review");
if (!routes.length || review.length) process.exitCode = 1;

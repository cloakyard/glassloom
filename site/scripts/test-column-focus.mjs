// Replay redirected focus and type the next character into its destination.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import {checkNavigationColumns} from "./test-navigation-columns.mjs";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Expected an extracted Web archive or the output of ports/web/build.mjs");
const versions = (await readdir(folder)).filter(s=>/^glassloom-[a-f0-9]{16}$/.test(s));
assert.equal(versions.length,1);

async function setup({mode,action}) {
  const {mountNavigationColumns} = await import("/index.mjs");
  const host = document.querySelector("article");
  const scope = mode==="light" ? host : host.attachShadow({mode});
  scope.innerHTML = `<section style="width:800px">
    <nav data-gl-column="sidebar"><input id="origin" data-gl-initial aria-label="Filter"></nav>
    <main id="detail" data-gl-column="detail">
      <button data-gl-focus-target>Selected item</button>
      <input id="editor" aria-label="Title">
      <input id="initial" data-gl-initial aria-label="Default">
    </main>
  </section>`;
  const get = selector=>scope.querySelector(selector);
  const root = get("section"), target = get("button"), outside = document.getElementById("outside");
  const commits = [];
  const nav = mountNavigationColumns(root,{preferred:"sidebar",onChange:state=>commits.push(state.preferred)});
  if (action==="fallback") target.style.display = "none";
  target.addEventListener("focus",()=>{
    if (action==="reroute") return nav.show("sidebar");
    if (action==="destroy") nav.destroy();
    if (action==="outside") outside.focus();
    else get(action==="return" ? "#origin" : "#editor").focus();
  });
  get("#origin").focus();
  nav.show("detail");
  window.read = ()=>{
    const active = scope===host ? document.activeElement : scope.activeElement ?? document.activeElement;
    const typed = [...scope.querySelectorAll("input"),outside].filter(el=>el.value==="Q").map(el=>el.id);
    return {focused:active.id,typed,commits};
  };
}

async function run(engine) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage();
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      return path==="/" ? route.fulfill({contentType:"text/html",body:
        '<!doctype html><link rel="stylesheet" href="/layout.css"><article></article><input id="outside" aria-label="Notes">'})
        : route.fulfill({path:join(folder,versions[0],path)});
    });
    const destinations = {editor:"editor",outside:"outside",return:"origin",reroute:"origin",destroy:"editor",fallback:"initial"};
    for (const mode of ["light","open","closed"]) {
      for (const [action,expected] of Object.entries(destinations)) {
        await page.goto("http://localhost/");
        await page.evaluate(setup,{mode,action});
        await page.keyboard.type("Q");
        const result = await page.evaluate(()=>window.read());
        console.log(JSON.stringify({module:versions[0],engine:engine.name(),version:browser.version(),mode,action,...result}));
        if (baseline) continue;
        const commits = action==="destroy" ? [] : [action==="reroute"?"sidebar":"detail"];
        assert.deepEqual(result,{focused:expected,typed:[expected],commits});
        assert.deepEqual(await page.pageErrors(),[]);
      }
    }
    if (!baseline) {
      await page.goto("http://localhost/");
      await checkNavigationColumns(page,"/index.mjs");
    }
  } finally { await browser.close(); }
}
for (const engine of [chromium,firefox,webkit]) await run(engine);

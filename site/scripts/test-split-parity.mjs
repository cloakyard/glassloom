// Run the shipped split panes through the same hit positions as SwiftUI.
import {chromium, firefox, webkit} from "playwright";
import {execFileSync} from "node:child_process";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {fileURLToPath} from "node:url";
import {mkdtemp, mkdir, readFile, readdir, rm} from "node:fs/promises";
import {measure} from "./test-splits.mjs";
import assert from "node:assert/strict";

const base = fileURLToPath(new URL("../../",import.meta.url));
const pkg = process.argv[2];
const [version] = (await readdir(pkg)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
const dir = join(pkg,version);
const files = new Set(await readdir(dir));
const scene = await readFile(join(base,"site/src/pages/showcase/splits.astro"),"utf8");
const style = scene.slice(scene.indexOf("#benchmark {"),scene.indexOf("@media(max-width: 880px)"));
const html = `<!doctype html><link rel="stylesheet" href="/layout.css">
<style>:root{color-scheme:light dark} *{box-sizing:border-box} ${style}</style>
<div id="benchmark"><div id="columns"><div></div><div></div></div>
<div id="rows"><div></div><div></div></div></div>
<input id="width" type="number"><input id="height" type="number">`;
const work = await mkdtemp(join(tmpdir(),"split-parity-"));
const reports = {};
try {
  for (const engine of [chromium,webkit,firefox]) {
    const browser = await engine.launch();
    try {
      const root = join(work,engine.name());
      await mkdir(root);
      const held = {};
      for (const colorScheme of ["light","dark"]) for (const deviceScaleFactor of [1,2]) {
        const page = await browser.newPage({viewport:{width:600,height:500},colorScheme,deviceScaleFactor});
        const errors = [];
        page.on("pageerror",e => errors.push(e.message));
        await page.route("**/*",route=>{
          const file = new URL(route.request().url()).pathname.slice(1);
          if (!file) return route.fulfill({body:html,contentType:"text/html"});
          if (!files.has(file)) return route.abort();
          return route.fulfill({path:join(dir,file),contentType:file.endsWith(".css") ? "text/css" : "text/javascript"});
        });
        await page.goto("http://127.0.0.1/");
        await page.evaluate(async ()=>{
          const {mountSplitPanes} = await import("/index.mjs");
          const el = id=>document.getElementById(id);
          mountSplitPanes(el("columns"),{min:88,secondMin:112,label:"Column width",sizeInput:el("width")});
          mountSplitPanes(el("rows"),{axis:"vertical",min:48,secondMin:64,label:"Row height",sizeInput:el("height")});
        });
        const key = colorScheme+"-"+deviceScaleFactor;
        held[key] = {};
        await measure(page,join(root,key),async(state,phase,dividers)=>{
          if (state!=="grip" && state!=="grip-vertical") return;
          const axis = state==="grip" ? "column" : "row";
          held[key][axis+"-"+phase] = await dividers.evaluateAll(elements=>elements.map(el=>Number(el.ariaValueNow)));
        });
        assert.deepEqual(errors,[]);
        await page.close();
      }
      const scores = JSON.parse(execFileSync(process.env.PYTHON||"python3",[join(base,"scripts/verify-splits.py"),root,"--web"]));
      reports[engine.name()] = {version:browser.version(),scores,held};
    } finally { await browser.close(); }
  }
  console.log(JSON.stringify({version,reports},null,2));
} finally { await rm(work,{recursive:true,force:true}); }

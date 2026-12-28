// Build the hardware replay from the same checked files as the desktop run.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,readdir,writeFile} from "node:fs/promises";
import {fileURLToPath} from "node:url";
import {join,resolve} from "node:path";
import {build} from "esbuild";

const [folder,destination] = process.argv.slice(2);
assert(folder && destination,"Pass an extracted glassloom-web folder and a new HTML file");
const versions = (await readdir(folder)).filter(name=>/^glassloom-[0-9a-f]{16}$/.test(name));
assert.equal(versions.length,1);
const [version] = versions;
const digest = bytes=>createHash("sha256").update(bytes).digest("hex");
const list = await readFile(join(folder,"SHA256SUMS"),"utf8");
let check = "";
for (const name of (await readdir(folder,{recursive:true})).sort()) {
  if (name===version || name==="SHA256SUMS") continue;
  check += digest(await readFile(join(folder,name)))+"  "+name+"\n";
}
assert.equal(check,list);
const shaders = (await readdir(join(folder,version))).filter(name=>name.endsWith(".wgsl"));
assert.equal(shaders.length,1);
const api = resolve(folder,version);
const {outputFiles:[script]} = await build({
  entryPoints:[fileURLToPath(new URL("./device-replay.mjs",import.meta.url))],
  alias:{"glassloom-surface":join(api,"surface.mjs"),"glassloom-shader":join(api,shaders[0])},
  define:{PACKAGE_ID:JSON.stringify(version),CHECKSUMS:JSON.stringify(digest(list))},
  loader:{".wgsl":"text"},bundle:true,format:"iife",minify:true,write:false,
});
assert.doesNotMatch(script.text,/<\/script/i);
const license = await readFile(join(api,"LICENSE"),"utf8");
const icon = await readFile(new URL("../public/brand/glassloom-108.png",import.meta.url),"base64");
const page = `<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>Glassloom · Device replay</title>
<style>
:root { color-scheme:light dark; font: 100%/1.5 system-ui; background: light-dark(#f4f5f8,#101116); color: light-dark(#121727,#f9faff) }
main { max-width:32rem; margin:4vh auto; padding:0 12px }
h1 { font-size:1.8rem; margin:.5rem 0 }
header { display:flex; align-items:center; gap:.55rem; font-weight:600; letter-spacing:-.015em }
header small { font-size:.82rem; color:light-dark(#515769,#c0c9d6) }
header img { border-radius:22% }
button { width:100% }
#results { border-radius:1.25rem; background:light-dark(white,#202329) }
#results:has(output:empty) { display:none }
#results output { padding:.9rem 1rem; line-height:1.4 }
#results strong { display:block; font-size:1.0625rem }
#results p { margin:0; font-size:.94rem; color:light-dark(#464c60,#d2d8e2) }
#results p+strong { padding-top:.8rem; margin-top:.8rem; border-top:1px solid light-dark(#e4e7ee,#393b41) }
summary { padding:.6rem 0; cursor:pointer }
section p { margin:.5rem 0; color:light-dark(#464c60,#d2d8e2); font-size:.94rem }
section canvas { position:absolute; pointer-events:none }
#sample:empty { display:none }
section small { overflow-wrap:anywhere }
button { font:inherit; font-weight:600; border:0; color:white; background:#0057be; padding:.6rem 1.3rem; border-radius:2rem; min-height:44px }
button:disabled { opacity:.65 }
#sample { position:relative; margin:1rem auto; width:168px }
#sample:has(canvas) { height:96px }
output { display:block; white-space:pre-wrap; font-variant-numeric:tabular-nums; margin:1rem 0; overflow-wrap:anywhere }
label { display:flex; align-items:center; gap:.75rem; min-height:44px }
input { min-width:0; flex:1; height:44px }
textarea { box-sizing:border-box; width:100%; height:10rem; margin:.75rem 0; font-size:1rem }
</style></head>
<body><main>
<header><img width="40" height="40" alt="" src="data:image/png;base64,${icon}">Glassloom <small>0.3 Preview</small></header>
<h1>Check this device</h1>
<p>Keep this page visible. The test reverses two layers, changes scale and restarts its own graphics resources. Results stay on this device.</p>
<button id="run">Run checks</button>
<div id="sample"></div>
<div id="results"><output role="status"></output></div>
<section hidden><div id="solid"></div><label>Opaque control <input type="range" value="50"><span aria-hidden="true">50%</span></label>
<p>Move the slider to check input without glass. Timings include pixel readback. Record the device and OS separately.</p>
<details><summary>View report</summary><small>${version}</small><textarea readonly aria-label="Device report"></textarea></details></section>
</main><!-- ${license.trim()} --><script>${script.text}</script></body></html>`;
await writeFile(destination,page,{flag:"wx"});
console.log(version,digest(page),destination);

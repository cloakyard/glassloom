// Package the built showcase, including its own WebGPU and WebGL shaders.
// A file opened by a phone's Downloads app cannot import sibling modules.
import assert from "node:assert/strict";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {build} from "esbuild";
import {parse,render} from "ultrahtml";
import {querySelector,querySelectorAll} from "ultrahtml/selector";

const demos = {interaction:672, calibration:1060, shapes:750, almanac:730, web:1060, quill:730, search:1060, notebook:860, studio:790, table:980, palette:1050,
  library:1060, folders:980, splits:920, "scroll-bars":800, dispatch:750, daybreak:750, atlas:750, waypoints:1040};
const read = path => readFile(path,"utf8");

function asset(path) {
  assert.match(path,/^\/_astro\/[\w.-]+\.(css|js)$/);
  return join("dist",path);
}

async function bundle(name,width,base,logo,license) {
  const page = parse(await read(`dist/showcase/${name}/index.html`));
  const main = querySelector(page,"main");
  const title = querySelector(page,"title").children[0].value;
  for (const selector of [".air-page-actions",".study-links","noscript a"]) {
    for (const item of querySelectorAll(main,selector)) {
      const parent = item.parent;
      // Place search reports its renderer alongside the study links.
      const status = querySelector(item,"#renderer");
      parent.children = parent.children.filter(child => child !== item);
      if (status) parent.children.push(status);
    }
  }
  if (name === "calibration") {
    const attributes = querySelector(main,"[data-captures]").attributes;
    const paths = JSON.parse(decodeURIComponent(attributes["data-captures"]));
    for (const [key,path] of Object.entries(paths)) {
      assert.match(path,/^\/_astro\/[\w.-]+\.png$/);
      paths[key] = "data:image/png;base64," + (await readFile(join("dist",path))).toString("base64");
    }
    attributes["data-captures"] = encodeURIComponent(JSON.stringify(paths));
  }
  // In a download the new tab must reopen this document even after a rename.
  const self = name === "library" && querySelector(main, 'a[href="/showcase/library/"][target="_blank"]');
  if (self) delete self.attributes.href;
  assert.equal(querySelectorAll(main,"[href], [src], script").length,0,`${name} needs external assets`);
  if (self) self.attributes.href = "";

  // Replace the site's navigation and font assets with a local header.
  const css = [base];
  for (const link of querySelectorAll(page,'link[rel="stylesheet"]')) {
    const {href} = link.attributes;
    if (!href.startsWith("/_astro/Frame.")) css.push(await read(asset(href)));
  }
  for (const style of querySelectorAll(page,"style")) css.push(style.children[0].value);
  const entries = querySelectorAll(page,"script[src]").map(el => el.attributes.src)
    .filter(src => src.startsWith("/_astro/"+name+".astro_"));
  assert.equal(entries.length,1,`Expected one showcase entry for ${name}`);
  const {outputFiles} = await build({
    entryPoints:[asset(entries[0])], bundle:true, format:"iife", minify:true, write:false,
    define:{"import.meta.url":"location.href", "import.meta.resolve":"undefined"},
  });
  assert.equal(outputFiles.length,1);
  const js = outputFiles[0].text;
  assert.doesNotMatch(js,/<\/script/i);
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<!-- ${license.trim()} -->
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${title}</title>
<style>
${css.join("\n")}
.air-page-width { max-inline-size: ${width}px; }
.brand { display: flex; align-items: center; gap: 10px; padding-top: 1.4rem; font-size: 1.15rem; font-weight: 600; }
.air-page .air-page-intro { padding-block: 1.75rem .25rem; }
.air-page .air-page-lede { margin-bottom: 0; }
.air-page h1 { margin: 6px 0 14px; }
</style>
</head>
<body class="air-page">
<div class="air-page-width brand"><img src="data:image/png;base64,${logo}" alt="" width="36" height="36">Glassloom</div>
${await render(main)}
<script>${js}</script>
</body>
</html>
`;
}

export async function buildOffline(directory) {
  const assets = await Promise.all([
    read("src/styles/air.css"), readFile("public/brand/glassloom-72.png", "base64"), read("../LICENSE"),
  ]);
  await mkdir(directory);
  for (const [name,width] of Object.entries(demos)) {
    const html = await bundle(name,width,...assets);
    await writeFile(join(directory,name+".html"),html,{flag:"wx"});
  }
  return Object.keys(demos);
}

if (import.meta.main) {
  assert.equal(process.argv.length,3,"Run npm run build:offline -- <new directory> after npm run build");
  const names = await buildOffline(process.argv[2]);
  console.log(`Built ${names.length} offline demos in ${process.argv[2]}`);
}

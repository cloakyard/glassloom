// Package the built showcase, including its own WebGPU and WebGL shaders.
// A file opened by a phone's Downloads app cannot import sibling modules.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdir,mkdtemp,readFile,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {build} from "esbuild";
import {parse,render} from "ultrahtml";
import {querySelector,querySelectorAll} from "ultrahtml/selector";
import {darkIcons,icons} from "./brand.mjs";

const demos = {interaction:672, calibration:1060, shapes:750, almanac:730, web:1060, quill:730, search:1060, notebook:860, studio:790, table:980, palette:1050,
  library:1060, folders:980, splits:920, toolbar:980, "scroll-bars":800, dispatch:750, daybreak:750, atlas:750, waypoints:1040};
const read = path => readFile(path,"utf8");

function asset(path) {
  assert.match(path,/^\/_astro\/[\w.-]+\.(css|js)$/);
  return join("dist",path);
}

async function bundle(name,width,base,logo,darkLogo,license) {
  const page = parse(await read(`dist/showcase/${name}/index.html`));
  const main = querySelector(page,"main");
  const title = querySelector(page,"title").children[0].value;
  for (const selector of [".site-actions",".study-links","noscript a"]) {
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
.site-width { max-inline-size: ${width}px; }
.brand { display: flex; align-items: center; gap: 10px; padding-top: 1.4rem; font-size: 1.15rem; font-weight: 600; }
.site-page .site-intro { padding-block: 1.75rem .25rem; }
.site-page .site-lede { margin-bottom: 0; }
.site-page h1 { margin: 6px 0 14px; }
</style>
</head>
<body class="site-page">
<div class="site-width brand"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="data:image/png;base64,${darkLogo}">
  <img src="data:image/png;base64,${logo}" alt="" width="36" height="36">
</picture>Glassloom</div>
${await render(main)}
<script>${js}</script>
</body>
</html>
`;
}

// Field Notes comes from the standalone Web package, outside Astro. Keep
// its controls and the exact matching shader together in a single download.
export async function buildOfflineEditor(destination,{deviceCheck = false} = {}) {
  const temp = await mkdtemp(join(tmpdir(),"glassloom-editor-"));
  try {
    const app = join(temp,"app");
    const version = execFileSync(process.execPath,["../ports/web/build.mjs",app],{encoding:"utf8"}).trim();
    const fromPackage = file => read(join(app,version,file));
    const shader = await readFile("../shaders/glass.wgsl");
    const digest = createHash("sha256").update(shader).digest("hex").slice(0,16);
    const source = await fromPackage("glass-"+digest+".wgsl");
    assert.equal(source,shader.toString());
    // Supply the inline shader at the same API boundary as the HTTP loader.
    await writeFile(join(app,"inline.mjs"),`export async function loadShader() { return ${JSON.stringify(source)}; }`);
    const entry = await read(join(app,"editor.mjs"));
    let contents = entry.replace(`./${version}/shader.mjs`,"./inline.mjs");
    assert.notEqual(contents,entry);
    if (deviceCheck) {
      await writeFile(join(app,"device-check.mjs"),await read("scripts/device-check.mjs"));
      contents += `\nimport {mountDeviceCheck} from "./device-check.mjs";mountDeviceCheck("${version}",mountEditorSurface);`;
    }
    const {outputFiles:[script]} = await build({
      stdin:{contents,resolveDir:app}, bundle:true, format:"iife", minify:true, write:false,
      define:{"import.meta.url":"location.href"},
    });
    assert.doesNotMatch(script.text,/<\/script/i);
    let html = await read(join(app,"editor.html"));
    for (const name of ["layout.css","editor.css"]) {
      const css = await fromPackage(name);
      html = html.replace(`<link rel="stylesheet" href="./${version}/${name}">`,() => `<style>${css}</style>`);
    }
    const license = await fromPackage("LICENSE");
    html = html.replace('<script type="module" src="./editor.mjs"></script>',
      () => `<!-- ${license.trim()} -->\n<script>${script.text}</script>`);
    assert.doesNotMatch(html,/<(?:script|link)\b[^>]*(?:src|href)=/i);
    await writeFile(destination,html,{flag:"wx"});
  } finally { await rm(temp,{recursive:true,force:true}); }
}

export async function buildOffline(directory) {
  const assets = await Promise.all([
    read("src/styles/showcase.css"), readFile(`public/brand/${icons[72]}`, "base64"),
    readFile(`public/brand/${darkIcons[72]}`, "base64"), read("../LICENSE"),
  ]);
  await mkdir(directory);
  for (const [name,width] of Object.entries(demos)) {
    const html = await bundle(name,width,...assets);
    await writeFile(join(directory,name+".html"),html,{flag:"wx"});
  }
  await buildOfflineEditor(join(directory,"editor.html"));
  return [...Object.keys(demos),"editor"];
}

if (import.meta.main) {
  const args = process.argv.slice(2);
  if (args.length === 2 && ["--editor","--editor-check"].includes(args[0])) {
    await buildOfflineEditor(args[1],{deviceCheck:args[0] === "--editor-check"});
    console.log(`Built the offline editor at ${args[1]}`);
  } else {
    assert(args.length === 1 && !args[0].startsWith("--"),
      "Run npm run build:offline -- <new directory> or npm run build:offline -- --editor|--editor-check <new file>");
    const names = await buildOffline(args[0]);
    console.log(`Built ${names.length} offline demos in ${args[0]}`);
  }
}

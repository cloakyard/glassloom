// Exercise the packed README in an empty project. No workspace imports,
// React, copied assets or dependency optimizer exclusions.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdtemp, readFile, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join, resolve} from "node:path";
import {chromium} from "playwright";
import {build, createServer, preview} from "vite";

const archive = process.argv[2];
assert(archive, "Pass the .tgz built by scripts/package-web --npm");
const root = await mkdtemp(join(tmpdir(),"glassloom-npm-"));
const base = "/nested/app/";
const config = {root, base, configFile:false, publicDir:false, logLevel:"error"};
const listen = {host:"127.0.0.1",port:0};
const sha = createHash("sha256").update(await readFile(new URL("../../shaders/glass.wgsl",import.meta.url))).digest("hex");

async function exercise(server, stage) {
  const browser = await chromium.launch({args:["--enable-unsafe-webgpu","--use-angle=swiftshader",
    "--enable-features=Vulkan","--use-vulkan=swiftshader"]});
  try {
    const page = await browser.newPage({viewport:{width:390,height:844},hasTouch:true});
    const errors = [];
    page.on("pageerror",error=>errors.push(error.message));
    page.on("response",r=>{if (!r.ok() && r.status()!==304) errors.push(r.url());});
    await page.goto(server.resolvedUrls.local[0]);
    await page.waitForSelector("#play span[data-gl-live]",{timeout:15000});
    assert.equal(await page.locator("#play span").evaluate(el=>getComputedStyle(el).minHeight),"44px");
    const code = await page.evaluate(()=>window.ready);
    assert.equal(createHash("sha256").update(code).digest("hex"),sha);
    const cells = await page.locator("#grid span").evaluateAll(nodes=>nodes.map(n=>n.getBoundingClientRect().x));
    assert(cells[1]>cells[0],"Wasm grid failed to lay out two columns");
    const volume = page.getByRole("slider");
    await volume.press("ArrowRight");
    assert.equal(await volume.inputValue(),"51");
    await page.getByRole("button",{name:"Play"}).tap();
    assert.equal(await page.evaluate(()=>window.taps),1);
    assert.deepEqual(errors,[]);
    console.log(stage, "passed with npm, bundled CSS, verified WGSL, Wasm grid, keyboard and touch");
  } finally {
    await browser.close();
    await server.close();
  }
}

try {
  await writeFile(join(root,"package.json"),'{"private":true,"type":"module"}');
  execFileSync("npm",["install","--offline","--ignore-scripts","--no-fund","--no-audit",resolve(archive)],{cwd:root});
  const installed = JSON.parse(await readFile(join(root,"package-lock.json"),"utf8"));
  const name = "@cloakyard/glassloom";
  assert.deepEqual(Object.keys(installed.packages).sort(),["","node_modules/"+name]);
  const pkg = join(root,"node_modules",name);
  const manifest = JSON.parse(await readFile(join(pkg,"package.json"),"utf8"));
  // Server-rendered apps may import controls before a document exists.
  // Resolve the package from the empty app, without either React peer.
  const imports = Object.entries(manifest.exports)
    .filter(([,entry])=>typeof entry==="string" && entry.endsWith(".mjs"))
    .map(([path])=>"import "+JSON.stringify(name+path.slice(1))+";");
  execFileSync(process.execPath,["--input-type=module","-e",imports.join("\n")],{cwd:root});
  const readme = await readFile(join(pkg,"README.md"),"utf8");
  const snippets = language=>[...readme.matchAll(new RegExp("```"+language+"\\n([\\s\\S]*?)```","g"))]
    .map(match=>match[1]).join("\n");
  await writeFile(join(root,"index.html"),`<!doctype html><meta name="viewport" content="width=device-width">
    ${snippets("html")}
    <div id="grid"><div><span>A</span><span>B</span></div></div>
    <script type="module" src="./main.js"></script>`);
  await writeFile(join(root,"main.js"),`${snippets("js")}
    import {loadIntrinsicGrid} from "@cloakyard/glassloom";
    window.taps = 0;
    button.onclick = () => window.taps++;
    window.ready = loadIntrinsicGrid().then(mount=>{
      mount(document.querySelector("#grid"), {columns:2});
      return loadShader();
    });`);
  const dev = await createServer({...config,server:listen});
  await exercise(await dev.listen(),"Vite dev");
  process.env.NODE_ENV = "production";
  await build(config);
  await exercise(await preview({...config,preview:listen}),"Vite production");
} finally {
  await rm(root,{recursive:true,force:true});
}

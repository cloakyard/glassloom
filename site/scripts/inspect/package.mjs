// Snapshot every packager input, including the unversioned host. Build from
// these bytes so that even a second save partway through the build cannot
// produce a mixture of generations.
import {execFile} from "node:child_process";
import {createHash} from "node:crypto";
import {watch} from "node:fs";
import {mkdir, mkdtemp, realpath, readFile, readdir, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {promisify} from "node:util";

const run = promisify(execFile);
const fixtures = "site/scripts/inspect/fixtures";
const inputs = {
  [fixtures]: /^(player|scroll)\.(?:html|mjs)$/,
  ".": /^LICENSE$/,
  shaders: /^glass\.wgsl$/,
  "crates/glassloom/src": /^calibration\.rs$/,
  "ports/web": /^(?:[\w.-]+\.(?:mjs|mts|css)|grid-core\.wasm)$/,
  "ports/web/example": /^[\w.-]+\.(?:html|mjs|css|tsx)$/,
};
// Only Aperture uses the built-in photographs. Include their bytes in the
// generation ID, without exposing additional routes to inspected pages.
const apertureInputs = {
  "site/src/aperture": /^(app\.mjs|style\.css)$/,
  "crates/glassloom/examples/fieldwork": /^(river|coast)\.jpg$/,
  "crates/glassloom/examples/aperture": /^prism\.jpg$/,
};
export const sha256 = bytes => createHash("sha256").update(bytes).digest("hex");

function fingerprint(files) {
  const hash = createHash("sha256");
  for (const path of [...files.keys()].sort()) {
    hash.update(path).update("\0").update(sha256(files.get(path)));
  }
  return hash.digest("hex");
}

async function snapshot(root, directories) {
  const paths = [];
  for (const [dir, pattern] of Object.entries(directories)) {
    for (const entry of await readdir(join(root,dir), {withFileTypes:true})) {
      if (!pattern.test(entry.name)) continue;
      if (!entry.isFile()) throw new Error("Expected a regular package input");
      paths.push(dir === "." ? entry.name : dir + "/" + entry.name);
    }
  }
  const files = new Map(await Promise.all(paths.map(async path => [path,await readFile(join(root,path))])));
  return {files,id:fingerprint(files)};
}

// App registrations are local pairs in the trusted workspace. Never follow
// a path into another project or add user fixtures to the shipped Web ZIP.
export async function sources(root, app) {
  if (app==="aperture") return snapshot(root,{...inputs,...apertureInputs});
  const base = await snapshot(root,inputs);
  if (!app) return base;
  if (!/^[a-z][a-z0-9-]{0,47}$/.test(app)) throw Error("Invalid fixture name");
  const path = join(await realpath(root),"examples","inspect",app);
  if (await realpath(path)!==path) throw Error("Registration must be a directory in the workspace");
  const local = await snapshot(path,{".":/^(index\.html|app\.mjs)$/});
  if (local.files.size!==2) throw Error("Incomplete fixture");
  base.files.set("inspect.html",local.files.get("index.html"));
  base.files.set("inspect.mjs",local.files.get("app.mjs"));
  return {files:base.files,id:fingerprint(base.files)};
}

export function watchSources(root, changed, error) {
  const watchers = [];
  const close = () => watchers.forEach(w => w.close());
  try {
    for (const [dir, pattern] of Object.entries(inputs)) {
      // Watch the containing directory so atomic renames keep working.
      watchers.push(watch(join(root,dir), (_,file) => {
        if (!file || pattern.test(file)) changed();
      }).on("error",error));
    }
    return close;
  } catch (cause) {
    close();
    throw cause;
  }
}

export async function build(source, signal) {
  const cwd = await mkdtemp(join(tmpdir(),"glassloom-inspect-"));
  try {
    const viewer = source.files.has("site/src/aperture/app.mjs");
    for (const dir of Object.keys(viewer ? {...inputs,...apertureInputs} : inputs))
      await mkdir(join(cwd,dir),{recursive:true});
    await Promise.all([...source.files].map(([path,bytes]) => writeFile(join(cwd,path),bytes)));
    const {stdout} = await run(process.execPath,["ports/web/build.mjs","web"],{cwd,signal,timeout:15000});
    const version = stdout.trim();
    if (!/^glassloom-[a-f0-9]{16}$/.test(version)) throw new Error("Unrecognized Web package");
    const bundle = await snapshot(join(cwd,"web"),{".":/\./,[version]:/.*/});
    // Only the inspector augments its in-memory routes. Keep the fixture
    // out of the standalone package and include its bytes in the build ID.
    for (const name of ["player.html","player.mjs","scroll.html","scroll.mjs"]) {
      const text = source.files.get(fixtures+"/"+name).toString();
      bundle.files.set(name,Buffer.from(text.replaceAll("./glassloom/","./"+version+"/")));
    }
    if (viewer) {
      const {aperture} = await import("../build-aperture.mjs");
      const {html,script} = await aperture(cwd);
      bundle.files.set("inspect.html",Buffer.from(html));
      bundle.files.set("inspect.mjs",Buffer.from(script));
    } else if (source.files.has("inspect.html")) {
      for (const name of ["inspect.html","inspect.mjs"]) {
        const text = source.files.get(name).toString();
        bundle.files.set(name,Buffer.from(text.replaceAll("./glassloom/","./"+version+"/")));
      }
    }
    return {files:bundle.files,version,id:fingerprint(bundle.files)};
  } finally {
    await rm(cwd,{recursive:true,force:true});
  }
}

// Only the single inline stylesheet of the range fixture may change. A
// different module, shader, linked sheet, script, attribute or adjacent host
// invalidates the fast path even when the range itself looks identical.
export function stylePatch(before, after, file = "index.html") {
  if (before.files.size !== after.files.size) return;
  for (const [name,bytes] of before.files) {
    if (name !== file && !after.files.get(name)?.equals(bytes)) return;
  }
  const extract = bundle => bundle.files.get(file)?.toString().match(/^([^]*?<style>)([^]*?)(<\/style>[^]*)$/);
  const old = extract(before), next = extract(after);
  if (!old || !next || old[1] !== next[1] || old[3] !== next[3] || old[2] === next[2]) return;
  if ([old[2],next[2]].some(css => /<\/style/i.test(css))) return;
  return {previous:old[2],css:next[2]};
}

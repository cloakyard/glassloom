// Count direct named imports in app source, never tests, docs or the library itself.
// One file is one signal. A single page can use several files and vice versa.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, writeFileSync} from "node:fs";
import {registerHooks} from "node:module";
import {tmpdir} from "node:os";
import {dirname, join, relative, resolve} from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {parseSync} from "vite";

const root = fileURLToPath(new URL("../../", import.meta.url));
const web = join(root, "ports/web");
const report = join(root, "evidence/performance/control-usage/web.json");
const read = path => readFileSync(path, "utf8");
function statements(filename, code) {
  const {errors, program} = parseSync(filename, code);
  assert.deepEqual(errors, [], filename);
  return program.body;
}

function consumers(symbols) {
  const signals = new Map();
  for (const dir of ["site/src", "ports/web/example"]) {
    for (const file of readdirSync(join(root, dir), {recursive:true}).sort()) {
      if (!/\.(?:astro|mjs|js|ts|tsx)$/.test(file) || file.endsWith(".d.ts")) continue;
      const path = join(dir, file), source = read(join(root, path));
      const astro = file.endsWith(".astro");
      const header = astro && source.match(/^---\r?\n([\s\S]*?)\n---/);
      const bodies = astro ? [
        header?.[1] ?? "",
        ...Array.from(source.slice(header?.[0].length).matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/g), m => m[1]),
      ] : [source];
      for (const body of bodies) {
        if (dir === "site/src" && !body.includes("ports/web/")) continue;
        for (const node of statements(astro ? path+".ts" : path, body)) {
          if (node.type !== "ImportDeclaration" || node.importKind === "type") continue;
          const spec = node.source.value;
          const target = dir === "ports/web/example" && spec.startsWith("./glassloom/")
            ? spec.slice("./glassloom/".length)
            : relative(web, resolve(root, dirname(path), spec));
          if (target.includes("/") || !target.endsWith(".mjs")) continue;
          for (const item of node.specifiers) {
            if (item.type !== "ImportSpecifier" || item.importKind === "type") continue;
            const name = item.imported.name;
            if (!symbols.has(name) || (target !== "index.mjs" && target !== symbols.get(name))) continue;
            if (!signals.has(name)) signals.set(name, new Set());
            signals.get(name).add(path);
          }
        }
      }
    }
  }
  return Object.fromEntries([...symbols].sort(([a],[b]) => a < b ? -1 : 1)
    .map(([name, module]) => [name, {module, files:[...(signals.get(name) ?? [])]}]));
}

async function audit(folder) {
  const entry = join(folder, "index.mjs");
  const symbols = new Map();
  for (const node of statements(entry, read(entry))) {
    assert.equal(node.type, "ExportNamedDeclaration");
    for (const spec of node.specifiers) symbols.set(spec.exported.name, node.source.value.slice(2));
  }
  const imports = new Set();
  const size = () => ({eagerModules:imports.size,
    rawBytes:[...imports].reduce((n, file) => n + readFileSync(join(folder,file)).length, 0)});
  const common = ["surface.mjs","slider.mjs","button.mjs","picker.mjs","switch.mjs","shader.mjs"];

  const graph = new Map();
  const hooks = registerHooks({resolve(specifier, context, next) {
    const result = next(specifier, context);
    if (context.parentURL?.startsWith("file:") && result.url.startsWith("file:")) {
      const parent = relative(folder, fileURLToPath(context.parentURL));
      if (!graph.has(parent)) graph.set(parent, new Set());
      graph.get(parent).add(relative(folder, fileURLToPath(result.url)));
    }
    return result;
  }});
  try {
    assert.deepEqual(Object.keys(await import(pathToFileURL(entry))).sort(), [...symbols.keys()].sort());
  } finally {
    hooks.deregister();
  }
  function visit(file) {
    if (imports.has(file)) return;
    imports.add(file);
    for (const dependency of graph.get(file) ?? []) visit(dependency);
  }
  for (const file of common) {
    assert(graph.get("index.mjs").has(file));
    visit(file);
  }
  const commonImports = {files:common,...size()};
  imports.clear();
  visit("index.mjs");
  for (const file of ["preferences.mjs", "library.mjs", "library-settings.mjs"]) {
    assert(!imports.has(file), file+" loaded by default");
  }
  assert(!existsSync(join(folder, "preferences.mjs")));
  for (const name of ["mountPreferences", "mountLibrary", "mountLibrarySettings", "importFromDevices"]) {
    assert(!symbols.has(name), name+" is specific to one application");
  }
  const {controls} = JSON.parse(read(join(root, "docs/control-catalog.json")));
  for (const [role, {web}] of Object.entries(controls)) {
    if (web) assert(symbols.has(web), role+" links to an unknown Web export "+web);
  }
  if (process.argv[2] === "--check-entry") return {entry:size(), commonImports};
  const direct = consumers(symbols);
  const counts = Object.values(direct).map(({files}) => files.length);
  return {
    scope:"Static named value imports from the Web entry or its defining modules in site/src and ports/web/example. Counts are files, not customers.",
    entry:{exports:symbols.size, ...size()}, commonImports,
    repeated:counts.filter(n=>n>1).length, single:counts.filter(n=>n===1).length,
    unmatched:counts.filter(n=>n===0).length, direct,
  };
}

if (process.argv[2] === "--check-entry") {
  console.log(await audit(realpathSync(process.argv[3])));
} else {
  const scratch = mkdtempSync(join(tmpdir(), "glassloom-usage-"));
  try {
    const out = join(scratch, "build");
    const version = execFileSync(process.execPath, [join(web,"build.mjs"), out], {encoding:"utf8"}).trim();
    const results = await audit(realpathSync(join(out, version)));
    const data = JSON.stringify(results, null, 2)+"\n";
    if (process.argv.includes("--write")) {
      mkdirSync(dirname(report), {recursive:true});
      writeFileSync(report, data);
    } else assert(existsSync(report) && read(report) === data, "Review the Web inventory and refresh with --write");
    const {direct,...summary} = results;
    console.log(summary);
  } finally {
    rmSync(scratch, {recursive:true, force:true});
  }
}

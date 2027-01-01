// Check the installation paths advertised by the crate and the landing page.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {parse} from "ultrahtml";
import {querySelector, querySelectorAll} from "ultrahtml/selector";
import {registryVersion as version} from "./registry-version.mjs";

const production = "https://glassloom.cloakyard.com";
const origin = new URL(process.env.SITE_URL || production).origin;
const document = path => readFile(new URL("../../" + path, import.meta.url), "utf8");
const readme = await document("crates/glassloom/README.md");
const root = await document("README.md");
const guide = await document("docs/integration.md");
const pending = guide.includes(version + " is awaiting publication");
const published = process.argv.includes("--published");
assert(!published || !pending, "The guide still says the release is awaiting publication");

const paths = new Set([...readme.matchAll(/\]\((https:\/\/glassloom\.cloakyard\.com\/[^)]+)\)/g)]
  .map(([, href]) => new URL(href).pathname));
const sample = "/source/registry-slider.rs.txt";
assert(paths.delete(sample) && root.includes(production + sample), "Both READMEs need the standalone slider");
const preview = "/showcase/preview/";
const setup = "/docs/start-a-standalone-app/";
assert(paths.has(preview) && paths.has(setup), "The crate needs film and installation links");

async function get(url, headers) {
  const response = await fetch(url, {headers, signal: AbortSignal.timeout(45000)});
  assert.equal(response.status, headers?.Range ? 206 : 200, url.href + " returned " + response.status);
  assert.equal(response.url, url.href, "Unexpected redirect from " + url.href);
  return response;
}

async function page(path) {
  const response = await get(new URL(path, origin));
  assert.match(response.headers.get("content-type") || "", /^text\/html\b/, path);
  const html = await response.text();
  const doc = parse(html);
  assert(querySelector(doc, "h1"), "Missing heading on " + path);
  return {html, doc};
}

// Read the payload of the copy button. Syntax-highlighted text can still
// look correct when a deploy serves an older command or drops a line.
function shellCommands(doc) {
  return querySelectorAll(doc, "main button[data-code]")
    .map(button => button.attributes["data-code"].replaceAll("\x7f", "\n").replaceAll("&quot;", '"'));
}

// Only the release archives and upgrade instructions should pin a version.
// Audit inline examples as well as the copyable commands on the rendered pages.
const install = "cargo add glassloom";
for (const text of [root, readme, guide, await document("docs/roadmap.md")]) {
  assert.doesNotMatch(text, /cargo add\b[^\n`]*\bglassloom@|(?:crates\.io\/crates|docs\.rs)\/glassloom\/\d/);
}
for (const text of [root, readme]) {
  for (const command of [install, install + " --features windows-glass"]) {
    assert(text.split("\n").includes(command), "Missing README command " + command);
  }
}

// The crate must show the same Aperture capture as the repository.
const poster = readme.match(/\]\((https:\/\/raw\.githubusercontent\.com\/cloakyard\/glassloom\/[\da-f]{40}\/artwork\/aperture-web\.webp)\)/);
assert(poster && root.includes('src="artwork/aperture-web.webp"'), "Missing Aperture preview");
const bytes = await (await get(new URL(poster[1]))).arrayBuffer();
const artwork = await readFile(new URL("../../artwork/aperture-web.webp", import.meta.url));
assert(artwork.equals(Buffer.from(bytes)), "Stale crate poster");

const pages = new Map();
for (const path of paths) pages.set(path, await page(path));
const starter = pages.get(setup);
for (const platform of ["macOS", "Windows", "Linux"]) {
  assert(starter.html.includes(platform), "Missing prerequisites for " + platform);
}
console.log("Checked", pages.size, "crate README routes on", origin);

const docs = pages.get("/docs/") ?? await page("/docs/");
assert(querySelector(docs.doc, `main a[href="${setup}"]`), "Missing Cargo setup link");
const registry = await page("/docs/install-from-cratesio/");
const api = await page("/docs/rust-api/");
assert.equal(registry.html.includes(version + " is awaiting publication"), pending, "Stale release notice");
if (pending) {
  assert(querySelector(registry.doc, 'main a[href="/docs/try-glassloom-02/"]'), "Missing source starter");
  assert(shellCommands(api.doc).includes("cargo doc --package glassloom --no-deps --open"),
    "Missing local Rust API command");
} else {
  assert(querySelector(registry.doc, `main a[href="https://crates.io/crates/glassloom"]`),
    "Stale crates.io link");
  const rustdoc = "https://docs.rs/glassloom/latest/glassloom/";
  for (const suffix of ["", "struct.GlassSlider.html", "struct.GlassSurface.html"]) {
    const url = rustdoc + suffix;
    assert(querySelector(api.doc, `main a[href="${url}"]`), "Missing Rust API link to " + url);
    const reference = await page(url);
    assert(reference.html.includes('data-current-crate="glassloom"'), "Missing rustdoc at " + url);
    if (published) assert(reference.html.includes("glassloom-" + version + "<"), "Unexpected version at " + url);
    if (suffix === "struct.GlassSurface.html") {
      for (const method of ["at_strength", "with_adaptive_foreground"]) {
        assert(reference.html.includes(`id="method.${method}"`), "Missing GlassSurface::" + method + " on docs.rs");
      }
    }
  }
}
console.log("Verified", version, pending ? "local Rust API instructions" : "docs.rs pages");

const existing = await page("/docs/install-into-an-existing-app/");
const manifestPage = await page("/docs/add-the-crate-to-an-app/");
const windows = "/docs/try-windows-d3d11/";
for (const href of [windows, sample]) {
  assert(querySelector(starter.doc, `a[href="${href}"]`), "Missing starter link to " + href);
}
for (const [doc, command] of [
  [registry.doc, install],
  [starter.doc, install],
  [existing.doc, install],
  [existing.doc, "cargo add --package my-app glassloom"],
  [manifestPage.doc, "cargo update -p glassloom"],
  [starter.doc, install + " --features windows-glass"],
  [(await page(windows)).doc, "cargo add --path vendor/glassloom --features windows-glass"],
]) {
  const commands = shellCommands(doc).flatMap(block => block.split("\n"));
  assert.doesNotMatch(commands.join("\n"), /cargo add\b[^\n]*\bglassloom@/);
  assert(commands.includes(command), "Missing copyable command " + command);
}
const source = await get(new URL(sample, origin));
const slider = await readFile(new URL(`../../release/${version}/slider.rs`, import.meta.url));
assert(slider.equals(Buffer.from(await source.arrayBuffer())), "Stale starter at " + source.url);
console.log("Verified", version, "install commands, D3D11 feature and standalone slider");

// An old cut can still return 200 at the same URL. Check both the player
// attributes and the bytes, including the seek behavior of the film worker.
const fallback = querySelector(pages.get(preview).doc, 'a[href="/#film"]');
assert(fallback, "Existing package links must lead to the homepage player");
const landing = await page("/");
const development = "/docs/try-glassloom-03/";
assert(querySelector(docs.doc, `main a[href="${development}"]`), "Missing development starter");
const starterPage = (await page(development)).doc;
const starterCommands = shellCommands(starterPage);
for (const name of ["macos-03","windows-03","linux-03"]) {
  assert(querySelector(docs.doc, `main a[href="${development}#${name}"]`) &&
    querySelector(starterPage, "#"+name), "Unreachable setup for "+name);
}
if (!pending) {
  assert.doesNotMatch(landing.html, /release candidate|awaiting publication/i);
  assert(querySelector(landing.doc, `.release a[href="https://crates.io/crates/glassloom"]`),
    "The landing page must link to the published crate");
  assert(querySelector(landing.doc, `.closing a[href="${setup}"]`), "Missing first app link");
}
// The published crate still links to its own setup guide.
const sourceGuide = (await page("/docs/try-glassloom-02/")).doc;
const browserSetup = "/docs/run-the-web-preview/";
const desktopCommands = shellCommands(sourceGuide);
const web = (await page(browserSetup)).doc;
const webCommands = shellCommands(web);
const npmSetup = "install-glassloom-web-with-npm";
assert(querySelector(docs.doc, `main a[href="${browserSetup}#${npmSetup}"]`) &&
  querySelector(web, "#"+npmSetup) && webCommands.includes("npm install @cloakyard/glassloom"),
  "Missing npm setup or copyable command");
if (published) {
  const name = `Glassloom-Web-${version}.zip`;
  const href = `https://github.com/cloakyard/glassloom/releases/download/v${version}/${name}`;
  assert(querySelector(web, `main a[href="${href}"]`), "Missing versioned Web download");
  // GitHub redirects public release assets to temporary download URLs.
  const zip = await fetch(href, {signal: AbortSignal.timeout(45000)});
  assert.equal(zip.status, 200, "Web archive is not public");
  const sum = createHash("sha256").update(Buffer.from(await zip.arrayBuffer())).digest("hex");
  const manifest = new URL(`../../release/${version}/WEB-SHA256SUMS`, import.meta.url);
  assert.equal((await readFile(manifest, "utf8")).trim(), `${sum}  ${name}`, "Wrong public Web archive");
  console.log("Verified the public Web ZIP against the release checksum");
}

// The previous site serves the same film and installation commands. Exercise
// the new entry points too, including anchors that would otherwise return 200.
assert(querySelector(landing.doc, "[data-defer-captures] #split"),
  "Homepage is missing the deferred SwiftUI comparison");
const timing = "/docs/measure-frame-times/";
assert(querySelector(landing.doc, `#performance a[href="${timing}"]`), "Missing measurement guide");
await page(timing);
const reuse = "reuse-a-background-while-the-glass-moves";
const motion = "/showcase/interaction/";
for (const href of [timing, browserSetup + "#" + reuse, motion]) {
  assert(querySelector(docs.doc, `main a[href="${href}"]`), "Missing docs link to " + href);
}
assert(querySelector(web, "#" + reuse), "Missing Web backdrop reuse instructions");
const study = (await page(motion)).doc;
assert(querySelector(study, "#study button#compare") && querySelector(study, '#comparison[role="status"]'),
  "Motion demo is missing the Clear and Frosted comparison or its result");
console.log("Verified the SwiftUI comparison, motion demo and performance guides");
for (const python of ["python3", "python"]) {
  const dev = [python + " scripts/install ../glassloom-slider", "cd ../glassloom-slider", "cargo run"];
  if (python==="python") dev.push("cargo run --locked --features windows-glass");
  assert.equal(starterCommands.filter(command=>command===dev.join("\n")).length, python==="python" ? 1 : 2,
    "Unexpected development slider commands for "+python);
  const block = [python + " scripts/install ../glassloom-02", "cd ../glassloom-02", "cargo run"].join("\n");
  assert(desktopCommands.includes(block), "Missing standalone install sequence for " + python);
  assert(webCommands.includes("node ports/web/build.mjs ../glassloom-web\n" +
    python + " -m http.server 8080 --bind 127.0.0.1 --directory ../glassloom-web"),
    "Missing Web build and server sequence for " + python);
}
// The macOS and Windows installers do not ship the Linux renderer tree.
const manifests = desktopCommands.filter(block => /^glassloom\s*=.*vendor\/glassloom/m.test(block));
assert(manifests.some(block => !/windows-glass|gpui_linux/.test(block)), "Missing portable path dependency");
assert(manifests.some(block => block.includes("windows-glass") && !block.includes("gpui_linux")),
  "The D3D11 dependency must work without the Linux renderer");
assert(manifests.some(block => block.includes("zed-linux/crates/gpui_linux") && !block.includes("windows-glass")),
  "The Linux source install needs the direct gpui_linux path");
assert(shellCommands((await page(windows)).doc).includes("cargo run --locked --features windows-glass"),
  "The generated Windows app must enable glass without adding the registry dependency");
assert(querySelector(sourceGuide, `main a[href="${browserSetup}"]`), "Missing Web instructions");
for (const link of ["build-a-table", "adapt-a-toolbar-to-available-width", "size-controls-for-touch"]) {
  const href = "/docs/" + link + "/";
  assert(querySelector(sourceGuide, `main a[href="${href}"]`), "Missing example " + link);
  await page(href);
}
console.log("Verified the desktop and Web setup commands and linked examples");
const studio = querySelector(landing.doc, "#glass-studio video");
assert(studio, "Missing Glass Studio comparison");
for (const [name, source, type] of [
  ["glassloom-0.3-studio.mp4", querySelector(studio, "source")?.attributes.src, "video/mp4"],
  ["glassloom-0.3-studio.webp", studio.attributes.poster, "image/webp"],
  ["glassloom-0.3-studio.vtt", querySelector(studio, 'track[kind="captions"]')?.attributes.src, "text/vtt"],
]) {
  const path = "/media/" + name;
  assert(source, "Missing " + path);
  const url = new URL(source, origin);
  assert.equal(url.origin, origin);
  assert.equal(url.pathname, path, "Preview uses " + source + " instead of " + path);
  const response = await get(url);
  assert.equal(response.headers.get("content-type")?.split(";")[0], type, path);
  const expected = await readFile(new URL("../public" + path, import.meta.url));
  assert(expected.equals(Buffer.from(await response.arrayBuffer())), "Stale media at " + url.href);
  if (type === "video/mp4") {
    const seek = await get(url, {Range: "bytes=4096-8191"});
    assert.equal(seek.headers.get("content-range"), "bytes 4096-8191/" + expected.length);
    assert(expected.subarray(4096, 8192).equals(Buffer.from(await seek.arrayBuffer())), "Invalid seek");
  }
  console.log("Verified", name);
}

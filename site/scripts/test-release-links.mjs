// Check the exact destinations advertised by the candidate crate before publishing.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {parse} from "ultrahtml";
import {querySelector, querySelectorAll} from "ultrahtml/selector";

const production = "https://glassloom.cloakyard.com";
const origin = new URL(process.env.SITE_URL || production).origin;
const readme = await readFile(new URL("../../crates/glassloom/README.md", import.meta.url), "utf8");
const paths = new Set([...readme.matchAll(/\]\((https:\/\/glassloom\.cloakyard\.com\/[^)]+)\)/g)]
  .map(([, href]) => new URL(href).pathname));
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
    .map(button => button.attributes["data-code"].replaceAll("\x7f", "\n"));
}

const pages = new Map();
for (const path of paths) pages.set(path, await page(path));
const starter = pages.get(setup);
for (const platform of ["macOS", "Windows", "Linux"]) {
  assert(starter.html.includes(platform), "Missing prerequisites for " + platform);
}
console.log("Checked", pages.size, "crate README routes on", origin);

// A preview film can ship before the matching crates. Check the commands a
// reader actually copies against the published version in the install guide.
const guide = await readFile(new URL("../../docs/integration.md", import.meta.url), "utf8");
const version = guide.match(/^cargo add glassloom@(\d+\.\d+\.\d+)$/m)?.[1];
assert(version, "Missing versioned install command in docs/integration.md");
const install = "cargo add glassloom@" + version;
const windows = "/docs/try-windows-d3d11/";
const sample = "/source/registry-slider.rs.txt";
for (const href of [windows, sample]) {
  assert(querySelector(starter.doc, `a[href="${href}"]`), "Missing starter link to " + href);
}
for (const [doc, command] of [
  [starter.doc, install],
  [(await page(windows)).doc, install + " --features windows-glass"],
]) {
  const commands = shellCommands(doc).flatMap(block => block.split("\n"));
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
const upgrade = "/docs/try-glassloom-02/";
for (const doc of [landing.doc, (await page("/docs/")).doc]) {
  assert(querySelector(doc, `a[href="${upgrade}"]`), "Missing candidate guide link");
}
const candidate = (await page(upgrade)).doc;
const browserSetup = "/docs/run-the-web-preview/";
const desktopCommands = shellCommands(candidate);
const webCommands = shellCommands((await page(browserSetup)).doc);
for (const python of ["python3", "python"]) {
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
assert(!desktopCommands.some(block => /^cargo add glassloom@0\.2/m.test(block)), "Unpublished install command");
assert(shellCommands((await page(windows)).doc).includes("cargo run --locked --features windows-glass"),
  "The generated Windows app must enable glass without adding the registry dependency");
assert(querySelector(candidate, `main a[href="${browserSetup}"]`), "Missing Web instructions");
for (const link of ["build-a-table", "adapt-a-toolbar-to-available-width", "size-controls-for-touch"]) {
  const href = "/docs/" + link + "/";
  assert(querySelector(candidate, `main a[href="${href}"]`), "Missing candidate example " + link);
  await page(href);
}
console.log("Verified the desktop and Web setup commands and linked examples");
const player = querySelector(landing.doc, "#film video");
assert(player, "Missing preview player");
for (const [name, source, type] of [
  ["glassloom-0.2-preview.mp4", querySelector(player, "source")?.attributes.src, "video/mp4"],
  ["glassloom-0.2-poster.webp", player.attributes.poster, "image/webp"],
  ["glassloom-0.2.vtt", querySelector(player, 'track[kind="captions"]')?.attributes.src, "text/vtt"],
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

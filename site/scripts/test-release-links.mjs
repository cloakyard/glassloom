// Check the exact destinations advertised by the candidate crate before publishing.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {parse} from "ultrahtml";
import {querySelector} from "ultrahtml/selector";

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

const pages = new Map();
for (const path of paths) {
  const response = await get(new URL(path, origin));
  assert.match(response.headers.get("content-type") || "", /^text\/html\b/, path);
  const html = await response.text();
  assert(querySelector(parse(html), "h1"), "Missing heading on " + path);
  pages.set(path, html);
}
for (const platform of ["macOS", "Windows", "Linux"]) {
  assert(pages.get(setup).includes(platform), "Missing prerequisites for " + platform);
}
console.log("Checked", pages.size, "crate README routes on", origin);

// An old cut can still return 200 at the same URL. Check both the player
// attributes and the bytes, including the seek behavior of the film worker.
const player = querySelector(parse(pages.get(preview)), "video");
assert(player, "Missing preview player");
for (const [name, source, type] of [
  ["glassloom-0.2-preview.mp4", querySelector(player, "source")?.attributes.src, "video/mp4"],
  ["glassloom-0.2-poster.webp", player.attributes.poster, "image/webp"],
  ["glassloom-0.2.vtt", querySelector(player, 'track[kind="captions"]')?.attributes.src, "text/vtt"],
]) {
  const path = "/media/" + name;
  assert(source, "Missing " + path);
  const url = new URL(source, origin + preview);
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

import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";

const manifest = await readFile(new URL("../../crates/glassloom/Cargo.toml", import.meta.url), "utf8");
export const registryVersion = manifest.match(/^version\s*=\s*"(\d+\.\d+\.\d+)"$/m)?.[1];
assert(registryVersion, "Missing release version in the Glassloom manifest");

const guide = await readFile(new URL("../../docs/integration.md", import.meta.url), "utf8");
export const pending = guide.includes(registryVersion + " is awaiting publication");
for (const [, version] of guide.matchAll(/cargo add (?:--package \S+ )?glassloom@(\d+\.\d+\.\d+)/g)) {
  assert.equal(version, registryVersion, "Mixed registry versions in docs/integration.md");
}

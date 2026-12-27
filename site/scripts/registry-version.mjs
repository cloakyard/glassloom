import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";

// Public downloads and examples follow the published crate across development builds.
export const registryVersion = (await readFile(new URL("../../release/stable-version", import.meta.url), "utf8")).trim();
assert.match(registryVersion, /^\d+\.\d+\.\d+$/, "Expected a stable Glassloom release");

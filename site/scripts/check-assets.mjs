import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";

const root = new URL("../", import.meta.url);
const bundle = JSON.parse(await readFile(new URL("design/bundle.json", root), "utf8"));
// Only the publisher's marks come from another repository. Glassloom owns
// its controls, styles and page templates on every distribution path.
const marks = ["public/cloakyard-mark.svg", "public/cloakyard-mark-dark.svg"];
assert.deepEqual(bundle.assets.map(([path]) => path).sort(), marks.sort(),
  "Only publisher marks belong in the external asset manifest");
for (const [localPath, sourcePath, hash] of bundle.assets) {
  assert.equal(sourcePath, localPath);
  const bytes = await readFile(new URL(localPath, root));
  assert.equal(createHash("sha256").update(bytes).digest("hex"), hash,
    `${localPath} differs from ${sourcePath} at ${bundle.revision}`);
}
console.log(`Verified ${bundle.assets.length} showcase assets at ${bundle.revision.slice(0,8)}.`);

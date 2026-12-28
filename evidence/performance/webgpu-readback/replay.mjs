// Exercise the real renderer and count WebGPU API calls forwarded to Dawn.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {resolve} from "node:path";
import {mock} from "node:test";
import {pathToFileURL} from "node:url";
import {parseArgs} from "node:util";

const {values} = parseArgs({options:{baseline:{type:"string"}, "check-recorded":{type:"boolean"}}});
const modulePath = values.baseline
  ? pathToFileURL(resolve(values.baseline, "offscreen.mjs"))
  : new URL("../../../scripts/webgpu/offscreen.mjs", import.meta.url);
// Pick up the exact WebGPU module used by the selected checkout.
const {globals} = createRequire(modulePath)("webgpu");
const {chart, heldLens, withRenderer} = await import(modulePath);
const buffers = mock.method(globals.GPUDevice.prototype, "createBuffer");
const encoders = mock.method(globals.GPUDevice.prototype, "createCommandEncoder");
const submissions = mock.method(globals.GPUQueue.prototype, "submit");
const digests = [];
let pixelBytes = 0;
try {
  await withRenderer(async render => {
    for (const scale of [2, 3]) {
      const size = [128 * scale, 52 * scale];
      for (const dark of [true, false]) {
        const pixels = chart(...size, scale, dark);
        for (const [name, center] of [["slider", 66.25], ["switch", 70], ["picker", 56]]) {
          const lens = heldLens(name, scale, dark, center, 26);
          for (const lensOpacity of [0, .5, 1]) {
            const out = await render({...lens, lensOpacity}, size, pixels);
            assert.equal(out.byteLength, size[0] * size[1] * 4);
            pixelBytes += out.byteLength;
            digests.push(createHash("sha256").update(out).digest("hex"));
          }
        }
      }
    }
  });
} finally {
  mock.restoreAll();
}

const reads = buffers.mock.calls.filter(({arguments:[d]}) => d.usage & globals.GPUBufferUsage.MAP_READ);
const result = {
  frames:digests.length, pixelBytes,
  sha256:createHash("sha256").update(digests.join("\n")).digest("hex"),
  buffers:buffers.mock.callCount(), stagingBuffers:reads.length,
  stagingBytes:reads.reduce((n, {arguments:[d]}) => n + d.size, 0),
  encoders:encoders.mock.callCount(), submissions:submissions.mock.callCount(),
};
console.log(JSON.stringify(result));
const recorded = JSON.parse(await readFile(new URL("./results.json", import.meta.url), "utf8"));
const expected = values.baseline ? recorded.baseline : recorded.direct;
for (const [name, value] of Object.entries(expected)) {
  if (name !== "sha256" || values["check-recorded"]) assert.equal(result[name], value, name);
}

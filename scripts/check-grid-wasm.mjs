// Compare the bundled Web module with the current Rust source. Compiler versions
// may change the binary encoding, so exercise the ABI and compare the boxes.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";

async function load(file) {
  const {instance} = await WebAssembly.instantiate(await readFile(file));
  return instance.exports;
}

const [fresh, shipped] = await Promise.all([
  load(process.argv[2]), load(new URL("../ports/web/grid-core.wasm", import.meta.url))
]);

function boxes(core, rows, columns, cells, frame) {
  const offset = core.prepare(cells.length, columns, rows);
  assert.ok(offset);
  const words = new Uint32Array(core.memory.buffer, offset, 9 * cells.length);
  const floats = new Float32Array(words.buffer, offset, words.length);
  for (const [i, [r, c, span, flags, w, h, guide]] of cells.entries()) {
    words.set([r, c, span, flags], 9 * i);
    floats.set([w, h, guide, NaN, NaN], 9 * i + 4);
  }
  if (!core.place(...frame)) return null;
  return cells.map((_, i) => Array.from(floats.slice(9 * i + 4, 9 * i + 9)));
}

let cases = 0;
for (const rtl of [0, 1]) for (const bottom of [0, 1]) {
  for (let k = 1; k <= 32; ++k) {
    const frame = [140 + k * 10.5, 90 + k, k % 10, k % 7, rtl, bottom];
    const cells = [
      [0, 0, 1, 8, 64.5, 34, k],
      [0, 1, 1, 12, 7.5 * k, 20, 4],
      [0, 2, 1, 2, 6, 200, 0],
      [1, 0, 2, 0, 134 + k, 36, 0],
      [2, 0, 3, 1, 1000, 1, 0],
    ];
    const expected = boxes(fresh, 3, 3, cells, frame);
    assert.ok(expected.flat().every(Number.isFinite));
    assert.equal(expected[0][4] + k, expected[1][4] + 4);
    assert.equal(expected[2][1], 34);
    assert.deepEqual(boxes(shipped, 3, 3, cells, frame), expected, frame.join(","));
    cases++;
  }
}
for (const core of [fresh, shipped]) {
  for (const dims of [[1, 0, 1], [65536, 1, 1], [1, 65536, 1], [1, 1, 65536]]) {
    assert.equal(core.prepare(...dims), 0);
  }
  for (const bad of [[0, 0, 2, 0, 1, 1, 0], [0, 0, 1, 0, NaN, 1, 0]]) {
    assert.equal(boxes(core, 1, 1, [bad], [10, 10, 0, 0, 0, 0]), null);
  }
}
console.log(cases, "shared grid layouts matched, invalid sizes and spans rejected");

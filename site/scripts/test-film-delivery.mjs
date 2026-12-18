import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

for (const version of ["0.1", "0.2"]) {
  const path = `media/glassloom-${version}-preview.mp4`;
  const url = new URL(path, process.env.SITE_URL || "http://127.0.0.1:8787");
  const film = await readFile(new URL("../dist/" + path, import.meta.url));
  const head = await fetch(url, { method: "HEAD" });
  assert.equal(head.status, 200);
  assert.equal(head.headers.get("content-length"), String(film.length));
  const full = await fetch(url);
  assert.equal(full.status, 200);
  assert.equal(full.headers.get("accept-ranges"), "bytes");
  assert.equal(full.headers.get("content-length"), String(film.length));
  assert.deepEqual(Buffer.from(await full.arrayBuffer()), film);

  const etag = full.headers.get("etag");
  assert.ok(etag);
  for (const [range, start, end] of [
    ["bytes=0-127", 0, 127],
    ["bytes=4096-8191", 4096, 8191],
    ["bytes=-512", film.length - 512, film.length - 1],
    [`bytes=${film.length - 16}-`, film.length - 16, film.length - 1],
  ]) {
    const partial = await fetch(url, { headers: { Range: range, "If-Range": etag } });
    assert.equal(partial.status, 206, range);
    assert.equal(partial.headers.get("content-range"), `bytes ${start}-${end}/${film.length}`);
    assert.equal(partial.headers.get("content-length"), String(end - start + 1));
    assert.deepEqual(Buffer.from(await partial.arrayBuffer()), film.subarray(start, end + 1));
  }
  const beyondEnd = await fetch(url, { headers: { Range: `bytes=${film.length}-` } });
  assert.equal(beyondEnd.status, 416);
  assert.equal(beyondEnd.headers.get("content-range"), `bytes */${film.length}`);
  const stale = await fetch(url, { headers: { Range: "bytes=0-12", "If-Range": '"previous-cut"' } });
  assert.equal(stale.status, 200);
  await stale.body.cancel();
  console.log(`Glassloom ${version} passed HEAD, download, byte range, unsatisfiable range and If-Range checks.`);
}

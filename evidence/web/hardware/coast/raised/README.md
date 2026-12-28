# Restoring glass in the Web preview

The [Chromium](chromium-validation.json) and [WebKit](webkit-validation.json) recordings use the same extracted ZIP as the [iPhone and iPad Search checks](../../../../interaction/convergence/search-mobile/README.md#search-after-the-tab-end-and-keyboard-fixes). The SHA-256 of the ZIP is `eefaa306098ed6c47a6bf7a9ef1f968a26b2181c6ad90b2e3348872147b464e5`. All 83 file checksums passed. A second build produced the same bytes.

On December 28, 2026, Chromium 161.0.8219.4 and WebKit 27.2 ran on an Apple M2 Max with macOS 27.3.1 (26C91). Both used the Apple GPU for WebGPU and WebGL 2. The [test](../../../../../site/scripts/check-backdrop-reuse.mjs) changes orientation and visibility programmatically. Page suspension and tab visibility use synthetic events. This checks restoration independently of physical touch and browser back/forward cache policy.

Each combination of engine and renderer compared the first frame after 200 orientation changes, 100 panel restores, 100 tab restores and 100 page restores with a fresh reference. **All 2,000 comparisons passed.** Each combination fetched the shader once. During the separate Chromium allocation checks, tracked buffers and textures returned to their initial sizes after each cycle group. Both counts fell to zero on suspension and destruction. This does not measure driver memory.

| Chromium, first restored frame | WebGPU p95 | WebGL 2 p95 |
| --- | ---: | ---: |
| Orientation | 7.8 ms | 8.4 ms |
| Panel | 13.5 ms | 14.3 ms |
| Tab | 13.4 ms | 13.6 ms |
| Page | 24.0 ms | 48.3 ms |

These elapsed times include pixel readback. WebGL page return still takes the longest. Other tests were running on the host. Measure display latency separately before using these numbers for a performance target.

Recheck the saved results without a browser from the repository root.

```sh
node site/scripts/check-apple-gpu.mjs evidence/web/hardware/coast/raised --validation-only
```

For a new ZIP, extract it and run the [hardware probe](../../../../../site/scripts/test-apple-gpu.mjs) on an Apple GPU. Use a separate output directory.

```sh
mkdir -p target/restore
for engine in chromium webkit; do
  node site/scripts/test-apple-gpu.mjs glassloom-web "$engine" validation "target/restore/$engine-validation.json"
done
node site/scripts/check-apple-gpu.mjs target/restore --validation-only
```

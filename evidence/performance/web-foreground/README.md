# Reading adaptive label colors on the Web

The [foreground sampler](../../../ports/web/foreground.mjs) now reads an opaque pixel’s four channels together. All full text boxes in a completed transfer share a single temporary view of the bytes. Ordinary five-point hints keep their smaller byte reads and allocate no extra view. Both paths use the same contrast rule and preserve the previous ink in the overlap around middle gray.

## Results

On December 30, 2026, two headless runs on an M2 Max with macOS 27.3.1 (26C91) compared `5b7701d72` with the updated module. Each run matched **3,792 ink and backing choices**. Tests used photographic and synthetic inputs with no pointer or touch events.

| Browser | Before, ms | After, ms | Time saved | Faster pairs |
| --- | ---: | ---: | ---: | ---: |
| Chromium 161.0.8219.4 | 27.4 | 18.9 | 31.0% | 48/48 |
| Firefox 162.0.1 | 36 | 31 | 13.9% | 48/48 |
| WebKit 27.2 | 19 | 18 | 5.3% | 39/48 |

Each timing covers 1,920 full 151 × 30 px labels. That saves about 4.4 µs per label in Chromium, 2.6 µs in Firefox and 0.5 µs in WebKit. The five-point path took 6.2 → 6.0 ms in Chromium, 10 → 10 ms in Firefox and 6 → 6 ms in WebKit per 7,200 hints. The smallest differences vary with browser timer resolution and scheduling.

The [driver](../../../site/scripts/test-foreground-scan.mjs) moves across six positions in each of [Camera](../../../reference/groups/camera.png), [Chelsea](../../../reference/groups/chelsea.png), [Coffee](../../../reference/groups/coffee.png) and [Rocket](../../../reference/groups/rocket.png). It supplies staged pixels in WebGL’s packed RGBA layout and WebGPU’s padded RGBA and BGRA layouts. Timing includes the sample plan, scan, DOM ink and backing updates and reading the resulting inline color. It excludes layout, image decoding, GPU computation, transfer latency and frame delivery. Physical mobile devices and end-to-end animation timing remain unverified.

Each browser compares 316 decisions per layout, including the five-point layout. These cover 24 crops, all 256 gray levels, saturated red and blue, two transparency cases and 32 split fields. A [mixed-label regression test](../../../site/scripts/test-foreground-history.mjs) checks a five-point hint and a full box in one transfer with a nonzero byte offset, white row padding and only one fully opaque box pixel. The comparison also rejected three deliberately faulty variants that swapped channels, admitted alpha 254 or ignored WebGPU padding.

## Repeat

Use Node with the site dependencies, Playwright’s three browsers and the baseline commit available locally. The saved runs used Node 26.15.1 and Playwright 1.66.1. Omit `--time` to compare decisions alone.

```sh
node site/scripts/test-foreground-history.mjs
node site/scripts/test-adaptive-reuse.mjs
node site/scripts/test-foreground-scan.mjs --time > /tmp/scan-first.json
node site/scripts/test-foreground-scan.mjs --time > /tmp/scan-repeat.json
```

The [initial](initial.json) and [repeat](repeat.json) runs alternate which module goes first, discard four warm-up pairs per layout and record eight pairs as `[before, after]` in milliseconds. The table pools the three full-box layouts across both runs and takes separate medians for each revision. The five-point figures pool only the hint layout.

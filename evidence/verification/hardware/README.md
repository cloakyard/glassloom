# Web package validation on Apple M2 Max

On December 28, 2026, we tested the extracted 0.3 development ZIP on macOS 27.3.1 (26C91). Two builds produced identical ZIPs with SHA-256 `b5d4e6b4d6b56690b9e0bf8213bd3cdaff617964a0492fd101037d94c395173e`. All 84 checksums passed. The [standalone consumer](../../web/consumer.json) tested module `glassloom-d47075c66f395a34` in Chromium, WebKit and Firefox.

## Recovery

[Chromium 161.0.8219.4](chromium-validation.json) and [WebKit 27.2](webkit-validation.json) used the physical Apple GPU for WebGPU and WebGL 2. Both browsers passed the order checks at automatic, 1×, 1.25×, 1.5× and 2× resolution. The opaque fallback remained editable. All 2,000 rotation, panel, tab and page recovery checks passed. Each renderer also passed 150 keyed frames per browser. These are automated browser events. They do not measure physical device rotation or touch.

## Frame times

We ran the two browsers sequentially. Across 52 cases covering 1, 8 and 24 lenses and opaque controls at two resolutions, every case submitted zero idle draws and zero idle paints. The table shows p95 milliseconds from a change to observed GPU completion at 24 lenses over 60 frames. Each pair shows independent lenses first, then shared rows.

| Browser | Renderer | 1920 × 1080 | 3840 × 2160 |
| --- | --- | ---: | ---: |
| [Chromium](chromium-timing.json) | WebGPU | 18.2 → 13.3 | 17.0 → 12.6 |
| Chromium | WebGL 2 | 18.5 → 15.6 | 18.6 → 17.1 |
| [WebKit](webkit-timing.json) | WebGPU | 26 → 21 | 27 → 22 |
| WebKit | WebGL 2 | 33 → 32 | 39 → 39 |

Shared rows helped in seven of these eight comparisons. In the eighth, WebKit at 4K on WebGL 2, the two p95 values were equal. Browser scheduling affects these [measurements](../../web/hardware/README.md#measurement-boundaries). They exclude presentation and waiting for a free slot. The Metal latency target, hardware touch and mobile WebGPU still need independent checks.

## Repeat

Run the [hardware study](../../web/hardware/README.md#repeat) with the unpacked ZIP to collect new results. To check these four reports without launching browsers, use the following command from the repository root.

```sh
node site/scripts/check-apple-gpu.mjs evidence/verification/hardware
```

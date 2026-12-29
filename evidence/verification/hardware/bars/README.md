# Packaged Web controls on Apple M2 Max

On December 29, 2026 we ran Chromium 161.0.8219.4 and WebKit 27.2 sequentially on macOS 27.3.1 (26C91), with the virtual machines and mobile simulators off. Both used the [extracted development ZIP](../../../performance/control-usage/README.md#web), module `glassloom-f25a67f8ae3caa35`. The [badge](../../badge/README.md) and [toolbar](../../toolbar-spacer/README.md) checks exercise the controls themselves. These measurements exercise the package's shared renderer.

[Chromium](chromium-validation.json) and [WebKit](webkit-validation.json) each passed 1,000 recovery cycles. Each browser checked renderer ordering and scaling, WebGPU, WebGL 2 and the editable opaque fallback. All 52 timing cases recorded zero draws and paints while idle.

## Timing at 24 lenses

Each cell gives the p95 time in milliseconds from an update until observed GPU completion for individual surfaces followed by shared rows. Each case ran for 60 frames at 2× scale.

| Browser | Renderer | 1920 × 1080 | 3840 × 2160 |
| --- | --- | ---: | ---: |
| [Chromium](chromium-timing.json) | WebGPU | 16.3 → 11.2 | 16.6 → 12.3 |
| Chromium | WebGL 2 | 18.4 → 15.8 | 19.9 → 15.3 |
| [WebKit](webkit-timing.json) | WebGPU | 26 → 20 | 25 → 21 |
| WebKit | WebGL 2 | 27 → 28 | 39 → 36 |

Shared rows took less time in seven cases. The WebKit WebGL 2 result at 1080p increased by 1 ms in this sample. Browser scheduling and timer precision affect these results. The [measurement](../../../web/hardware/README.md#measurement-boundaries) excludes time waiting for a slot and display presentation. It does not establish native Metal latency or physical mobile behavior.

Use the [same collection procedure](../README.md#repeat) for the next extracted package. Recheck this archive from the repository root with the following command.

```sh
node site/scripts/check-apple-gpu.mjs evidence/verification/hardware/bars
```

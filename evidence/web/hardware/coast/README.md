# Redrawing Coastline on contact

Coastline keeps the opaque landscape visible under the glass. Only the area sampled by the controls needs to cross from the artwork canvas to the GPU texture. Across **200 full-resolution comparisons**, the merged art and glass matched the full-frame version pixel for pixel.

## Backdrop transfers

On December 28, 2026, Chromium 161.0.8219.4 ran the [Web preview](metal.json) on an M2 Max with macOS 27.3.1. The test confirmed the Apple WebGPU adapter and ANGLE Metal for WebGL 2. Each row shows the requested backdrop pixels per backend over 25 draws of the scene at 2×. It excludes initial setup.

| Viewport in CSS pixels | Appearance | Full frame | Overlay | Fewer pixels |
| --- | --- | ---: | ---: | ---: |
| 820 × 1180 | Light and dark, each | 46,444,800 | 2,063,199 | 95.6% |
| 390 × 844 | Light | 32,916,000 | 5,210,403 | 84.2% |
| 390 × 844 | Dark | 32,916,000 | 5,224,443 | 84.1% |

The wide layout took 13 transfers instead of 12. The compact layout used 25 in both cases. WebGL draw calls fell from 141 to 71 on the tablet layout and from 219 to 68 on the phone layout. The WebGPU draw counts were unchanged. These are API requests. A driver may stage a larger copy. The test does not measure peak memory, elapsed GPU time, DOM compositing or display latency.

[Replay the comparison](../../../../site/scripts/measure-coast.mjs) with the extracted ZIP and the site's Playwright installation. Each pair uses the same page, with only the overlay option changed. Step through a press, hold and cancellation on the selected tab, reverse the Search expansion twice and close it. Before presentation, draw the two canvases in order and hash all RGBA pixels. Require matching hashes, moving frames, live glass and less than half the original backdrop traffic. Omit the hardware flag to exercise SwiftShader.

```sh
node site/scripts/measure-coast.mjs path/to/glassloom-web --apple-gpu
```

## A press without a change of tab

The tab bar used to wait for a placement update to wake its glass. When pressing the selected tab, the first pressure callback only scheduled a surface draw for the following frame. Now the surface wakes immediately after the grip is ready. It can also unmount the view inside its redraw callback.

In the [before and after replay](pickup.json), Chromium, Firefox and WebKit each received touch, pen and mouse events on a stationary tab. With a prescribed 16 ms step, the first callback to read positive pressure moved from 32 ms to 16 ms in all nine cases. Each cancellation after a settled hold also lowered pressure on the first tick. No work remained after the hold or return. This checks callback ordering. For visible response, use the [iPad simulator captures](../../../interaction/convergence/search-web/tablet/drag/presented/README.md#first-touch).

## Replaying a tap after garbage collection

One WebKit run at 120 Hz varied by 9.03 CSS px in center and 2.68 px in width. The [landing test](../../../../site/scripts/test-tab-landing.mjs) had set the frame time on a temporary `document.timeline` wrapper. When WebKit collected the wrapper, the dock read the real frame time alongside the simulated delivery time. Requesting garbage collection before [tap 5 in light mode from `uea8Dr`](../../../interaction/convergence/desktop/ordinary/independent.json) reproduced both differences in five out of five WebKit runs.

The test now retains and checks the clock on every frame. On macOS 27.3.1 with `glassloom-84ed4bbe65a7583e`, Chromium 161, Firefox 162 and WebKit 27.2 each passed the separate 23-pose collection check. Across 24 synthetic touch replays, all three browsers stayed within the original 0.1 px limit for center and width at all 492 samples per schedule, with intermediate paints omitted or stepped at 60 or 120 Hz.

These comparisons measure consistency across replay schedules. Against the [227 independent SwiftUI poses](../../../interaction/convergence/desktop/ordinary/README.md#web-replay), mean absolute errors were still 1.55 pt for center and 3.87 pt for width. Physical touch latency remains unmeasured.

```sh
GLASSLOOM_WEB_PACKAGE=path/to/glassloom-web node site/scripts/test-tab-landing.mjs \
  --compare path/to/earlier/glassloom-web pickup.json
```

## Checking the shaders used on launch

The [hosted startup check](https://github.com/cloakyard/glassloom/actions/runs/52198625856/job/161414979257) still expected three programs after Coastline began painting over the visible landscape. On macOS 27.3.1, Chromium 161 with SwiftShader reproduced all three failures in the `glassloom-5c8637166b952d8e` preview. The dock submitted two programs before the first completion query.

The [startup test](../../../../site/scripts/test-dock-startup.mjs) now checks the program roles. Coastline needs glass and artwork, Volume needs glass and a backdrop copy, and the standalone switch, picker and slider need all three. All seven startup cases passed, including cancellation and delayed compilation without the parallel shader extension. Switching off the overlay in a scratch copy brought back an unwanted copy program. All three dock cases detected it. The current preview also repeated all 200 M2 Max pixel comparisons above and passed the tab landing and collection checks in all three browsers.

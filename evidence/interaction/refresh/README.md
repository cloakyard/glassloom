# Glassloom 0.3 control audit

On December 28, 2026, we checked controls that looked or behaved differently between Aperture, the shared browser components and the site. The build is `0.3.0-dev.1`. The design references are SwiftUI Liquid Glass, iOS 27 and iPadOS 27.

The [iPhone and iPad tests](mobile.md) cover the updated Web controls in WKWebView. Both tests ran sequentially with the Windows and Ubuntu guests stopped.

## Control choices

| Finding | Change | Check |
| --- | --- | --- |
| Nine mutually exclusive choices behaved like independent actions on Mac. Scene and shape also used pressed buttons on Web. | Three radio groups share the selection spring. The capsule tracks a drag, leaves the old choice committed and selects on lift. Text segments use the normal text lens. Web photos and symbols stay in the DOM during pickup. | [43 Mac checkpoints](native.md) and [offline browser tests](../../../site/scripts/test-aperture.mjs) include cancellation and keyboard preview. Each group has one Tab stop. |
| Escape could leave a Mac selection armed when the canvas still had focus. | Listen within the window for the lifetime of the gesture. A delayed lift after cancellation has no effect. | Hidden Metal replay with GPUI mouse, touch and keyboard input. |
| Search refreshed two suggestions with seven mutations. Unrelated keys rescanned the tab list. | Replace the list in one operation. Ignore unrelated shortcuts, canceled events, unavailable scopes and marked text. | [Control tests](../../../site/scripts/test-control-input.mjs) observed one replacement, zero tab scans on 100 unrelated keys and zero mutations on 100 identical picker updates. |
| The mobile site menu pushed content down 238 CSS px. Shared action links on 19 of 25 sampled pages measured less than 44 px high. | Anchor the panel below its trigger. Keep focus on the same destination through a layout change. Use the shared opening curve and retain the native disclosure when scripts are off. Enlarge shared action targets. | The menu opened with no page shift. The compact shell passed on 38 routes at 320 px with doubled text in Chromium, Firefox and WebKit. Chromium also passed at 390 px. |
| A Linux row replay tapped an open menu before it accepted input. | Use the existing menu fixture’s reveal and layout wait. Leave the production guard intact. | The same 157 states matched each of six saved X11 and Wayland scale runs. This is a trace check. A live run must confirm the timing fix. |

Play, Reset and Close remain actions. Switches represent independent settings, and a range adjusts lens size. Native input semantics and opaque fallbacks are intentional. Frosted remains a Glassloom composition. The shell audit excludes the geometry of dedicated measurement fixtures.

## Browser and agent replay

The host was macOS 27.3.1 on Apple M2 Max. The three Playwright engines were Chromium 161, Firefox 162 and WebKit 27.2. We tested the [offline build](../../../docs/aperture.md) with WebGL 2 in all three engines, Chromium opaque controls, Chromium reduced motion, and Chromium and WebKit emulated touch. The production site built 109 pages. Video seeking timed out on a Python static server. All three engines passed the film, chapter, caption and material replay against Astro preview. The full site suite did not finish on that static server.

A reduced-motion Chromium trial alternated 20 isolated eight-pixel arrow moves. A wrapper counted WebGL 2 draw calls on the lens canvas after the first animation callback. Previously the DOM moved on all 20 callbacks while the glass submitted on none. Booking layout before invalidation brought the glass into all 20 callbacks. The [draw counts](submission.json) stayed at 440 total and zero in the six idle callbacks. This checks command submission. A display recording is required to measure visible latency.

[The saved gesture](../aperture/gesture.jsonl) ran in the [headless driver](../../../docs/agent-protocol.md) at 390 × 844 CSS px, scale 1. The snapshot exposed 106 nodes, three radio groups and nine radio buttons. Spectrum, Clear and Tile were checked in each replay. The 11 commands covered target verification, selection, pickup, reversal, release, shape change, snapshot, settings and quit. The [first run](agents.json) includes other build and browser activity. Browser callback intervals are sensitive to host load.

In a [second, serial run](serial.json) after shutting down both simulators, peak lift was 16.265–16.281 CSS px across all four paths. With hardware WebGPU requested, the p95 intervals during pickup, release and the shape change were 17.8, 17.9 and 18.4 ms. The software WebGPU shape change had a 212 ms p95 interval. These are short browser traces with different frame counts. Slow callbacks remain a concern, especially on software adapters.

```sh
npm --prefix site run test:aperture
npm --prefix site run test:control-input
node site/scripts/test-inspect-drive.mjs
node site/scripts/inspect.mjs drive app/aperture --renderer webgpu --adapter hardware \
  --viewport 390x844 --scale 1 --capture never < evidence/interaction/aperture/gesture.jsonl
```

For the software paths repeat with `--renderer webgpu`, `--renderer webgl` or `--renderer opaque` and omit `--adapter hardware`.

## Remaining comparisons

The [Metal study](metal/README.md) recorded all 3,840 updates with zero idle submissions and missed both latency budgets. The [previous guest runs](../aperture/README.md) predate the new selector. We cross-compiled the updated Windows ARM64 archive from `816faafe6` and verified the ZIP, ARM64 executable, manifest, D3D11 and DXGI imports. Its SHA-256 is `cd4d95451e85135596fe0e8770516e5fdd604bbead193e66bda3c7c701c0fdc5`. It is unsigned. The 14 editable starter manifests passed metadata checks on all three desktop targets.

[The native catalog sequence](../apple-27/catalog/0.3/sequence/README.md) regraded 122 reported targets in both appearances on both simulators. Across all plans, 123 of 134 entries have directed simulator tests. The other 11 are HelpLink, ImportFromDevicesCommands, HSplitView, VSplitView, Window, UtilityWindow, WindowVisibilityToggle, MenuBarExtra, Settings, SettingsLink and AlertScene. Use the [desktop reference notes](../apple-27/catalog/desktop.md) for their available comparisons. No catalog count verifies the final appearance of every control or screen reader announcements.

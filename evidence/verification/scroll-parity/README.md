# ScrollView

On December 28, 2026 we reran the Web controls and regraded the desktop captures. The supported cases are nested vertical and horizontal scroll views, pinned controls, keyboard reveal, focus retention in a clipped pane, and touch starting on a switch, segmented picker or slider. Momentum curves, bounce, arbitrary snap positions, deeper nesting, system indicator styles, speech and physical trackpad timing remain open.

## Nested views on desktop

The [SwiftUI fixture](../../../reference/interaction/ScrollGlassReference.swift) and [Rust scene](../../../crates/glassloom/examples/scroll_glass/scene.rs) put a vertical column and a horizontal rail inside one page. The reader measures three offsets from colored bands in the captured pixels. It samples the two Regular capsules separately from the bare content. The reference ran at 2× on macOS 27.2.1 (26B131) with standard motion and transparency. The comparison includes both page directions in Light and Dark.

| Target and recorded input | Matching wheel events | Paired images | Peak interior / rim RGB error |
| --- | ---: | ---: | ---: |
| [Mac](../../interaction/scroll-glass/regular-rim/mac/results.json), system precise and discrete wheel events | 284/284 | 16 | 10.66 / 19.02 |
| [Linux](../../interaction/scroll-glass/regular-rim/results.json), X11 detents and Wayland precise virtual pointer at 1× and 2×, software Vulkan | 568/568 | 56 | 11.05 / 19.25 |
| [Windows Server 2022](../../interaction/scroll-glass/windows/vertical/light/results.json), 96 DPI, single Win32 detents | 68/68 | 20 | 11.02 / 18.42 |

The December 30 [Windows Server 2022 run](https://github.com/cloakyard/glassloom/actions/runs/52682745719/job/163050669646) failed before the dark vertical scroll comparison could finish. One [client capture](../../interaction/scroll-glass/windows/readback/inner-overrun-incomplete.png) contained a black strip from x=246 through 519 on row 11. It crossed the parent measurement at x=494. The general scanline check permits short edge rules, and the eight background colors still occupied over 80% of the frame.

The [capture check](../../../ports/windows/window_pixels.py) now rejects pure black inside the colored scroll fixture, leaving a six-pixel margin for rounded corners. The existing loop can take another capture without repeating the wheel event. The [regression test](../../../scripts/test_windows_readback.py) rejects the saved failure and accepts the 72 archived scroll frames. A local replay of the job’s 72 frames accepted the other 71 and rejected only the damaged image. No pixels or alignment thresholds changed. A new hosted run is needed to verify capture recovery.

Each event had the same parent and child offsets as SwiftUI. For example, a 78 pt step left 2 pt of travel in the child. The next step moved only those 2 pt. Only a subsequent step moved the page. In the precise diagonal case the parent moved from 32 to 46 pt and back to 32. The table reports the highest mean absolute RGB error per channel out of 255 across paired capsule crops. The outer 2 pt remain visibly different. The wheel events contained no momentum phase.

- [Ubuntu 26.10 ARM](../../interaction/ubuntu-arm/wayland-nested.json) on Wayland and XWayland matched all 28 checkpoints of the six Linux desktop touch configurations. A fling reached the child and parent limits. A touch catching a reversed fling stopped it without activating the row. The next tap activated it.
- The [Windows 11 ARM guest](../../windows/arm64/desktop/contacts/rows/rows.json) provided 64 UI Automation states and 37 callbacks for a separate scrolling table. Injected contacts tested a fling, catch, intermediate stop and unchanged next frame. The thumb stayed 60 pixels high. This is supporting evidence for the scroll behavior of the table.
- [External focus observers](../../interaction/preferences-focus/README.md) followed a slider through pane scrolling, clipping, text size and mirroring. Tab and Shift-Tab returned to the expected controls in all six configurations. The observations use AX, UI Automation and AT-SPI. The historical Mac observer ran on a macOS 26 runner. These captures check application focus, not visual design.

## Web

[Three browsers](scroll.json) ran the built scroll-bars showcase on macOS 27.3.1 (26C91) in Light and Dark. The 31-state pointer and keyboard sequence passed in each configuration. The first, centered and final rows occupied y = 56–96, 186–226 and 316–356 CSS px. The inspector never took selection away from Sample 17 during a divider drag. Escape cancelled the drag before a second Escape closed the panel. Chromium in Light used WebGPU with the software browser flags. Under Reduce Transparency, soft, hard and hidden yielded identical pixels, then glass returned. The other five runs explicitly used the opaque fallback. These are layout and state checks. The [older pinned-bar geometry fixture](../../interaction/scroll-bars/README.md) predates Apple 27 and does not establish Apple 27 glass fidelity.

We also sent **72 keyboard commands** to the listbox. Page Down revealed Sample 8 vertically and Sample 5 horizontally. End revealed Sample 48. The reverse arrow moved to 47 without scrolling. Page Up and Home moved back. Each step checked the selected option, active descendant, list size, position in the full set, retained focus and clearance from both pinned edges. The browser mounted only a subset of the 48 options.

### Touch arbitration

Chromium 161.0.8219.4 sent browser-routed touch events to the extracted `glassloom-29f29d2cd2b30d44` in a 414 × 760 CSS px viewport. [Start positions](origins.json), [travel distances](distance.json) and [tracking](tracking.json) contributed 16, 16 and 12 matched cases. The 44 Web paths were each compared with four XCTest outcomes from iPhone 17 and iPad A16 simulators on iOS and iPadOS 27.3 (24C64) in Light and Dark. The [SwiftUI origin](../../interaction/apple-27/catalog/scroll-origins/iPhone.json) and [tracking](../../interaction/apple-27/catalog/scroll-tracking/iPad.json) receipts include the original contact coordinates. Setup and recovery taps, extra slider-rail trials and pinch checks are outside this count.

All 176 comparisons agreed on who kept the contact, the initial and final values and whether the page moved. No Web action fired before lift. A fast 148 px upward stroke over the switch moved the page by 137 px. After a 720 ms hold the same stroke kept the page still and activated the switch once. Neither upward stroke over the slider thumb scrolled the page. The largest travel difference from SwiftUI was 6 logical units. This Chromium replay does not cover physical Safari touch, compositor latency or equal animation curves.

## Reproduce

With the repository's Python environment and Playwright browsers installed, run the following checks from the repository root. They regrade saved data without launching a guest.

```sh
python3 scripts/verify-scroll-parity.py
python3 -m unittest scripts.test_scroll_parity
```

For a new browser run, serve the built site locally, set `SITE_URL` to its origin and export `GLASSLOOM_WEB_PACKAGE` pointing at the extracted `glassloom-web` directory.

```sh
out=$(mktemp -d)
node site/scripts/test-scroll-parity.mjs "$out/scroll.json"
node site/scripts/test-touch-scroll.mjs --origins > "$out/origins.json"
node site/scripts/test-touch-scroll.mjs --distance > "$out/distance.json"
node site/scripts/test-touch-scroll.mjs > "$out/tracking.json"
python3 scripts/verify-scroll-parity.py --web "$out" --web-only
```

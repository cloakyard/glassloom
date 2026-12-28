# Glass Button and Toggle

On December 28, 2026 we compared the large glass button and switch against SwiftUI and regraded the desktop captures. The switch is the Toggle presentation covered on all four platforms. Desktop checkbox and toggle-button checks extend to macOS and Linux. The Windows Button comparison covers the glass toolbar command. Freestanding Windows buttons and other Windows and Web toggle styles still need their own comparisons.

## Touch and keyboard on Web

The [SwiftUI fixture](../../../reference/interaction/Controls.swift) ran on iPhone 17 and iPad A16 simulators with iOS and iPadOS 27.3 (24C64) under Xcode 27.3. Each device supplied three XCTest gestures per motion setting. We retained the original contacts and 320 × 78 pt crops for Soundings, Depth alerts on and Depth alerts off from the [six-gesture recordings](../../interaction/apple-27/README.md).

[Chromium](web/chromium.json), [Firefox](web/firefox.json) and [WebKit](web/webkit.json) ran the assembled `glassloom-cfdbd87030267e15` on macOS 27.3.1 (26C91). The module directory matched the extracted release candidate byte for byte. Each engine replayed 168 synthetic touch pointer samples across 12 native paths. The [shared replay clock](../../../site/scripts/replay-control-frames.mjs) aligns movie markers with recorded contact timestamps at the original viewport and scale. It advances animation callbacks at 60 Hz and frame checkpoints. The browser rendered actual WebGL 2 layers in Light appearance over the same uniform backdrop. We sized the large button to the native 122 × 50 pt layout, with 17 px system type. The switch used the public defaults.

| Comparison | Observed result | Remaining difference |
| --- | --- | --- |
| [Native button](iPad/standard/button/held.png) and [Web held button](web/chromium/iPad/standard/button/held.png), 60 pairs | Maximum width error 2.33 pt and center error 0.17 pt. The layout face gained 16 pt in standard motion and kept its size in Reduce Motion. | The Web tint is paler while held and darkens sooner on lift. Peak mean RGB error reached 26.88/255 over the 142 × 54 pt crop. |
| [Native switch](iPhone/standard/switch-on/held.png) and [Web switch](web/firefox/iPhone/standard/switch-on/held.png), 96 pairs at rest, held, fully dragged and released | Maximum width error 1.33 pt. Held centers were within 1.5 pt. At full extension the largest center difference was 3.33 pt. Peak mean RGB error was 7.48/255 over the 92 × 46 pt crop. | The lifted Web rim is lighter. |
| Standard switch, 12 mid-drag pairs | The track and moving face stayed visible. Peak mean RGB error was 8.47/255. | At crossing the track and lens edges can merge. We checked the instrumented center and the crop instead of reporting a pixel rim width. |
| [Native](iPhone/reduced/switch-off/mid.png) and [Web](web/webkit/iPhone/reduced/switch-off/mid.png) reduced-motion switch, 12 mid-drag pairs | Both kept a solid cap, within 0.5 pt in width. Both changed the value just once, at release. | **Open motion difference.** Web followed the finger directly. The SwiftUI cap trailed it by as much as 15.5 pt. Peak mean RGB error reached 32.22/255. |

The grader reports the tint and timing differences separately. It rejects missing labels, early edits, wrong landings, incorrect lift and missing accessibility state. Playwright read each named switch or button, moved focus, sent Space, checked exactly one new action, disabled it and verified another Space had no effect. Synthetic pointer events alone cannot produce a trusted button click. The [separate browser input suite](../button-ownership/README.md) reproduced all 98 blocked stale releases and 42 accepted submissions on this build. The clock does not measure display latency or physical finger timing.

## Reduced-motion switch travel

Roughly 99 ms after the first move, the SwiftUI cap had travelled 4.17–5.83 pt. The Web thumb had moved the full distance to the current contact. The following displacements start at each control's own held center. That removes the small difference in resting position from the comparison. The raw center difference above still includes it.

| Simulator and gesture | Last sampled touch | SwiftUI cap | Web cap |
| --- | ---: | ---: | ---: |
| iPhone, off → on | +18.33 pt | +5.83 pt | +18.33 pt |
| iPhone, on → off | −18.33 pt | −4.17 pt | −18.33 to −18.34 pt |
| iPad, off → on | +18.00 pt | +5.00 pt | +18.00 pt |
| iPad, on → off | −18.00 pt | −5.00 pt | −18.00 pt |

The phone and tablet traces each have a single moving checkpoint per direction at one requested speed. Event delivery matters here. On the replay clock, the last sampled move in both off gestures has a later dispatch timestamp than the nominal checkpoint. The previous delivered displacements were −14.67 and −14.50 pt respectively. The movie markers cannot locate dispatch within a frame. These samples leave the amount and duration of native filtering unresolved. Web keeps the solid cap under the finger and stops when movement stops. Comparing reversal and pause traces at additional speeds remains open.

The [scale regression](../../../site/scripts/test-touch-consumer.mjs) exercises left-to-right and right-to-left panels at 0.75×, 1×, 1.5× and 2× in three engines. On the earlier build a 16 px drag at 2× in Chromium moved the cap 32 px and incorrectly toggled the switch. Travel now uses the visible width at pickup. The touch threshold stays in viewport pixels.

After each reduced-motion switch replay, the [browser probe](../../../site/scripts/test-press-parity.mjs) also checks a 2× parent on the browser's own frame clock. The finger travels 34 px, reverses to 16 px, pauses for a second frame and lifts. Across 12 paths the cap travelled 34, 16, 16 and 0 px. The track changed sides twice without mixing. No lift, extra checkbox changes or drift during the pause occurred. These checks cover positive uniform scaling and synthetic touch on the assembled Web package. They do not establish behavior on physical screens or rotated panels.

## Desktop and VM archives

- **macOS.** SwiftUI and Glassloom 2× windows on macOS 27.2.1 supplied [20 button face pairs](../../interaction/button/results.json) and [72 focus stages](../../interaction/button/focus/results.json) with Keyboard Navigation on and off. Posted mouse and keyboard input covered drag, exit, return, release, cancellation and default actions. We rechecked the [bordered, plain, destructive and default variants](../../interaction/button/variants/results.json). The [switch grader](../../interaction/switch/results.json) checks 36 stages per appearance including AXPress, enabled state, Space, release and reversal. The [27.3.1 comparison](../../interaction/apple-27/ordered-input/controls/README.md) recorded seven changes per appearance, maximum mean center error 0.806 pt and a first crossing about 19 ms late.
- **Linux.** Software Vulkan on X11 and Wayland at 1× and 2× supplied [136 button focus stages](../../interaction/button/focus/linux/light/results.json), [AT-SPI button actions](../../interaction/button/linux-atspi.json) and [336 switch checkpoints](../../interaction/switch/travel/linux/light/drag-results.json) in two appearances. The [Ubuntu 26.10 ARM guest](../../interaction/ubuntu-arm/README.md) also recorded four switch changes on each of Wayland and XWayland and two external AT-SPI changes per client. Early Wayland frames can differ from the settled state.
- **Windows.** The [Next command](../../../crates/glassloom/examples/library/scene.rs) uses GlassButton. On Windows Server 2022 at 96 DPI, dragging out and releasing kept Lake selected. [Re-entry](../../interaction/library-toolbar-capsule/windows/light/results.json) selected Lagoon once, with no window movement. The [related keyboard probe](../../interaction/adaptive-toolbar/focus/windows/results.json) checked 68 stages across both appearances. The [light form switch](../../interaction/forms/windows/light/drag-width.json) had a 51 pt raised rim and 32 pt resting cap versus SwiftUI's 50.5 and 32 pt. The [Windows 11 Pro 26H2 ARM guest](../../windows/arm64/README.md) supplies a second 13-step command run and [21 switch frames](../../windows/arm64/desktop/contacts/switch/toggle.json) with UI Automation and seven callbacks. Injected touch previewed a change while the committed value stayed off. Reversal, Escape, second contact, disabling, tap and Space in both directions passed.
- The [compact checkbox](../../interaction/checkbox/navigation/results.json) and [glass toggle button](../../interaction/toggle-button/navigation/results.json) were also regraded on macOS and Linux. On the posted disabled Space step, SwiftUI can still change a focused mixed checkbox. Glassloom blocks it. This remains a recorded difference.

No guest was started for this replay. The archives span earlier revisions. Windows dark switch drag, physical input, spoken state changes, rapid reversals and moving-rim timing remain open. These observations establish representative behavior, not perceptual identity.

## Reproduce

Run the first two checks with Python, NumPy and Pillow. To repeat the Web run, install the site's Playwright browsers and set `GLASSLOOM_WEB_PACKAGE` to the extracted `glassloom-web` directory.

```sh
python3 scripts/verify-press-parity.py
python3 -m unittest scripts.test_press_parity
out=$(mktemp -d)
node site/scripts/test-press-parity.mjs "$out"
python3 scripts/verify-press-parity.py --web "$out" --web-only
node site/scripts/test-button-ownership.mjs "$GLASSLOOM_WEB_PACKAGE"/glassloom-* > "$out/ownership.json"
cmp "$out/ownership.json" evidence/verification/button-ownership/after.json
```

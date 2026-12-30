# Calendar Help motion on Mac

On December 30, 2026 the [SwiftUI reference](../../../../reference/interaction/HelpReference.swift) and [Almanac](../../../../crates/glassloom/examples/almanac/scene.rs) ran on an M2 Max with macOS 27.3.1 (26C91), Xcode 27.3 (27C47) and a 2× display. The [driver](../../../../reference/interaction/HelpMotion.swift) recorded only the fixture application with ScreenCaptureKit. This includes the separate SwiftUI popover window. It used Quartz mouse and Escape events plus AXPress. The 44 pt layout also used a mouse.

The [Windows ARM comparison](windows/README.md) samples a single client column through opening, dismissal and an interrupted reveal. The [Windows face](windows/face/README.md) and [Ubuntu replay](linux/README.md) use both SwiftUI appearances to compare foreground contrast, circular press feedback and panel transitions.

## Observations

Each appearance strip shows the button under the pointer, during a held press and after release. SwiftUI's resting face was darker than Glassloom's over the two different toolbar backgrounds. In light appearance, the face darkened while held. A second SwiftUI process with `GLASS_HELP_REFERENCE_DARK=1` used Dark Aqua without changing desktop preferences. Its face brightened on press, changing 462 pixels on a 24 pt disk. Both references opened only on release. The measured changed region stayed within 2 pt of each accessible diameter.

| Layout and frames | Face during press | AX diameter | First entry | Escape | AXPress entry | Done |
| --- | --- | --- | --- | --- | --- | --- |
| [SwiftUI](swiftui/events.json) | ![SwiftUI](swiftui/faces.png) | 24 pt | 117 ms | 75 ms | 108 ms | 75 ms |
| [SwiftUI Dark Aqua](dark/events.json) | ![Dark SwiftUI](dark/faces.png) | 24 pt | 125 ms | 75 ms | 133 ms | 75 ms |
| [Earlier desktop](before/events.json) | ![Earlier desktop](before/faces.png) | 24 pt | 0 ms | 0 ms | 0 ms | 0 ms |
| [Desktop](desktop/events.json) | ![Desktop](desktop/faces.png) | 24 pt | 117 ms | 83 ms | 142 ms | 0 ms |
| [Touch layout](touch/events.json) | ![Touch layout](touch/faces.png) | 44 pt | 117 ms | 92 ms | 108 ms | 0 ms |
| [Desktop with reduce_motion(true)](reduced/events.json) | ![Reduced motion](reduced/faces.png) | 24 pt | 0 ms | 0 ms | 0 ms | 0 ms |

Times cover 10% to 90% of the measured visual change. Zero means the stream saw no intermediate positions in that interval. The [shared popover](../../../../crates/glassloom/src/popover.rs) uses a [bounded lift](../../../../crates/glassloom/src/popover/motion.rs) with 195 ms entry and 135 ms interactive exit. A reversal keeps the current level and speed. The content, arrow and glass fade together while control geometry stays stable. Imperative dismissal remains synchronous for callers such as editors. Done therefore still differs from SwiftUI.

On a second pointer release the driver sent Escape after about 90 ms. Desktop and touch layouts peaked at 63% and 55% of the settled signal. SwiftUI briefly reached 100% before fading. A separate Glassloom check reactivated Help during dismissal. Neither layout reached the closed state or delivered a stale dismissal. Focus returned to Done, then to Calendar help when Done was pressed. SwiftUI exposed window focus. See also the [nested focus comparison](../README.md#nested-calendar-and-session-help).

## Measurement and replay

Each row of a `samples.png` file is one complete frame sampled every 4 pt, flattened from a 125 × 85 grid. `times.json` records presentation timestamps relative to the input clock. The [grader](../../../../scripts/verify-help-motion.py) projects the RGB change in the panel area onto the difference between the closed and settled frames of that same app. A separate region measures button feedback. The strips retain 1 pt horizontal and 2 pt vertical samples, with duplicate rows to preserve aspect ratio. The earlier desktop baseline used AXPress for its interruption. Only the uninterrupted transitions are directly comparable to that baseline.

The checks require intermediate samples for animated paths and allow a 65 ms difference from the reference across separate captures. This tolerance is a regression guard. The study does not measure physical input latency, verify spoken VoiceOver output or establish identical material, overshoot or geometry. The reduced run used the developer override with standard system settings. Other platforms need their own recordings.

Use Python, Pillow and NumPy to regrade the saved frames. Live capture needs a prepared Mac checkout, a 2× display, standard appearance accessibility settings, Xcode and access to Accessibility, event posting and screen recording. Leave foreground input idle.

```sh
python3 scripts/verify-help-motion.py
cargo build --locked -p glassloom --example almanac
out=$(mktemp -d)
bin="${CARGO_TARGET_DIR:-target}/debug/examples/almanac"
python3 scripts/verify-help-motion.py --capture "$bin" "$out/replay"
```

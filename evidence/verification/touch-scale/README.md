# Switch travel and sheet focus in WKWebView

We used the [same XCTest gestures](../../../reference/search-web/TouchScaleTests.swift) on the previous and revised Web modules in a single session per simulator. The [page](../../../reference/search-web/TouchScale.html) mounts the public checkbox and sheet controllers. It records primary touch events in the capture phase, before a handler can restore focus or start a release spring.

## The switch moved twice as far as the finger

Applying a 2× CSS transform to the whole wrapper made the 22 px thumb travel span 44 screen points. The old controller divided screen travel by the unscaled length. A 16 pt drag crossed the midpoint and committed an unintended change. The revised controller measures travel in the same coordinate system as the finger.

| Gesture, starting off | Previous | Revised |
| --- | --- | --- |
| Drag 16 pt | Thumb moved 32 pt and switched on | Thumb moved 16 pt and stayed off |
| Drag 32 pt | Thumb passed the end of the track and switched on | Thumb moved 32 pt and switched on once |

These measurements come after a 400 ms hold, a drag at a requested 240 pt/s and a 650 ms pause before lifting. They test direct tracking and release decisions. The separate [SwiftUI comparison](../press-parity/README.md#reduced-motion-switch-travel) still finds up to 15.5 pt of difference during motion with Reduce Motion enabled.

## The sheet lost keyboard focus after a pull

A 42 pt downward pull returned to the small stop on both builds. The earlier trace shows a click landing on the moving dialog after the grip received pointer-up. This moved focus off the grip. The next press put it back, hiding the problem if we sampled only after the second press. The revised grip owns that touch through release. The next press starts with focus still on the grip. Close remains clickable and returns focus to the opener.

The second pull travels up by 55% of the screen height. It commits the large stop once. With `expandToEdges: true`, the [iPhone 17](iPhone-17.json) keeps the small sheet at y = 564–866 pt and expands to y = 62–874 pt. The previous large position was 54–866 pt. Bottom padding increases from 26 to 34 pt as the 8 pt outer margin disappears. The [iPad A16](iPad-A16.json) retains the 20 pt lower gap at both stops. These measured edges are within 1 pt of the [SwiftUI catalog](../sheet-parity/README.md) in both appearances.

## Conditions and repetition

The host ran on macOS 27.3.1 with Xcode 27.3 and simulator runtime 27.3, portrait, light appearance, default motion. Phone resolution was 402 × 874 pt at 3× and tablet resolution was 820 × 1180 pt at 2×. The light Web layout is compared to both sets of native bounds. These traces cover DOM geometry, trusted simulator contacts, change callbacks and focus. They do not measure optical rendering, physical latency, VoiceOver or browser chrome.

The baseline module was `glassloom-29f29d2cd2b30d44`. The revised one was `glassloom-892cd4966abbb091`. The generated phone module was identical, file for file, to the module extracted from `Glassloom-Web-dev-5ae1e7905a83.zip`. The tablet test reads the extracted ZIP contents directly.

The first two commands regrade the saved reports with Python 3.10 or newer. To capture again, install XcodeGen, Node and the simulator runtime. Use fresh output directories. The runner deletes each disposable simulator before starting the next.

```sh
python3 scripts/check-webkit-touch-scale --check-recorded
python3 scripts/test_webkit_touch_scale.py

root=$(mktemp -d)
git archive e225c406d LICENSE ports/web shaders crates/glassloom/src | tar -x -C "$root"
node "$root/ports/web/build.mjs" "$root/previous"
node ports/web/build.mjs "$root/current"
python3 scripts/check-webkit-touch-scale "$root/previous" "$root/current" "$root/results"
```

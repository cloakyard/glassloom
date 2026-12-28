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

## Search on the same Web package

The [phone](search-phone/controls.webp) and [tablet](search-pad/controls.webp) strips start with an opaque dock. Glass appears on selection and stays visible through return. Both [phone](search-phone/rest.json) and [tablet](search-pad/rest.json) fail the resting pixel match. The initial Search rectangles have median RGB (247, 248, 250). After return they measure (127, 193, 225) and (132, 169, 198) respectively. The strips show settled states and do not measure time to first live frame. Keep startup open.

The [phone](search-phone/frames.json) and [tablet](search-pad/frames.json) recorded 49 rectangles in 11 states. Compared with the [earlier captures](../../interaction/convergence/search-mobile/README.md#compact-search-contrast-and-keyboard-return), only the three empty-result labels changed. Each moved down 1 pt and grew from 121 × 20 to 125 × 21 pt. Both software keyboards submitted Lake Cove. The phone field ends at y = 470 pt, leaving 8 pt above the measured WebKit accessory. Its 68 pt height accounts for the vertical difference from SwiftUI. The iPad field matches the SwiftUI bounds at (530, 32), 280 × 44 pt.

Run `python3 -m unittest scripts.test_webkit_search.SearchRestingPixels` to remeasure the strips. For a fresh comparison, run [the simulator checks](../../interaction/convergence/search-mobile/README.md#reproduce) with `--require-matched-rest` to fail when the dock starts opaque.

### Input during WebGL startup

The same package (`glassloom-892cd4966abbb091`) ran in separate disposable
simulators on macOS 27.3.1, Xcode 27.3 (27C47), iOS and iPadOS 27.3 (24C64).
XCTest used portrait touch and the software keyboard. The profiling code lives
in the test host. The package retained its original files and HTTP caching.

All 49 accessibility rectangles matched the uninstrumented runs. Both
keyboards submitted Lake Cove. The returned Search crops matched their
uninstrumented references pixel for pixel. The [iPhone](profile-phone/controls.webp)
still started opaque. The [iPad](profile-pad/controls.webp) had glass by the
first sample this time. The earlier opaque iPad sample shows why a single
matching still cannot rule out a flash.

| Page visit | Enabled (ms) | Live (ms) | Pointer down (ms) | Selected (ms) | Last link to first status check (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| [iPhone expansion](profile-phone/startup.json) | 242 | 2,241 | 2,600 | 2,912 | 1,599 |
| iPhone submission | 48 | 207 | 1,250 | 1,462 | 39 |
| [iPad expansion](profile-pad/startup.json) | 319 | 1,948 | 2,636 | 2,859 | 1,310 |
| iPad submission | 49 | 212 | 1,441 | 1,631 | 37 |

Each visit has its own navigation clock. Enabled means the dock and Search
button left the inert state. Live marks an unhidden WebGL 2 canvas and a
live target in the dock. Selected marks a DOM state change. None of those
events timestamps a presented frame. The last column measures an interval
that includes waiting for a status check. It cannot isolate GPU work. The
two launches on each simulator required just one request apiece for the
module and both shader resources. Only expansion captures screenshots.
XCTest waits 800 ms and queries accessibility before taking each sample.
Both first taps arrived after the live mark.

### Tapping before the shader arrives

We held the first GLSL response for three seconds on a fresh simulator of
each model. Both taps landed and reached the selected state **before the
response completed**. The controls retained all 49 original rectangles.

| Expansion | GLSL request to response (ms) | Touch down to up (ms) | Selected (ms) | Lead over response (ms) |
| --- | ---: | ---: | ---: | ---: |
| [iPhone](delayed-phone/startup.json) | 3,314–6,333 | 5,707–5,767 | 5,980 | 353 |
| [iPad](delayed-pad/startup.json) | 553–3,592 | 2,801–2,862 | 3,030 | 562 |

The [iPhone strip](delayed-phone/controls.webp) and [iPad strip](delayed-pad/controls.webp)
show opaque controls through selection, then glass during editing, typing and
return. Both selected fields measured median RGB (247, 248, 250). The typed
fields matched their original median colors. After Close, the largest mean
channel difference from the original return was 0.030 out of 255 on iPhone
and zero on iPad. The separate submission visits used cached shader resources
and reached Lake Cove. These checks cover continuity of input and recovery.
First-frame appearance, motion during the handoff and physical device timing
remain open.

Regrade the [raw page traces, screenshots and bounds](../../../scripts/compare-webkit-search-startup.py)
from the repository root. The optional `--require-matched-rest` flag independently
requires the first and returned Search crops to match in all compared runs.
That stricter check fails on this package.

```sh
d=evidence/verification/touch-scale
python3 scripts/compare-webkit-search-startup.py "$d/profile-phone" "$d/profile-pad"
python3 scripts/compare-webkit-search-startup.py --delayed "$d/delayed-phone" "$d/delayed-pad"
python3 -m unittest scripts.test_webkit_search_startup
```

For fresh runs, use the same extracted Web ZIP and new output directories.
Stop the VMs first. Run each command to completion before starting the next.

```sh
for device in iPhone-17 iPad-A16; do
  python3 scripts/check-webkit-search "$package" "$device" "$out/profile-$device" --profile-startup
  python3 scripts/check-webkit-search "$package" "$device" "$out/delayed-$device" --profile-startup --delay-glsl-ms 3000
done
```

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

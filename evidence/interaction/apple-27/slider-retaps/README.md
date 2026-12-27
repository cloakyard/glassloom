# Catching the SwiftUI slider on another tap

On all **24 immediate re-grips**, the first recorded frame of the new
press showed the blue rail through a raised lens. The rim measured
55.5–59.5 pt wide. The 24 independent sequences all started with the
opaque white cap, 35.33–36 pt wide. The same [native slider after a
long hold](../touch-0.3/README.md#width-in-the-sampled-hold-frame) measured
57–57.5 pt in an earlier standard-motion study.

Xcode 27.3 (27C47) ran the [SwiftUI fixture](../../../../reference/interaction/TouchApp.swift)
at `b662c875b` on December 27, 2026. The fresh portrait simulators ran
iOS and iPadOS 27.3 (24C64) with standard contrast, transparency and
motion. Each [XCTest case](../../../../reference/interaction/TouchTests.swift)
used the same 252 pt slider, starting halfway along the striped chart.
The tester pressed for 700 ms, tapped once, then ran double, triple,
double and triple taps. It waited 850 ms after each command. The measured
delivery gaps between independent sequences were 2.23–2.82 s.

## What the next press looked like

Each appearance supplied six first contacts and six re-grips. These are
the first red frames, before any timed sample of that press. Width is
in points. The rail column reports blue minus red on the 0–255 RGB scale.

| Measurements and native frames | First width | Re-grip width | Re-grip rail | Delivery gap, ms |
| --- | ---: | ---: | ---: | ---: |
| [iPhone 17 light](iPhone-light/results.json) · [3×](iPhone-light/frames.png) | 35.67 | 56–59 | 227.64–240.64 | 1.137–16.444 |
| [iPhone 17 dark](iPhone-dark/results.json) · [3×](iPhone-dark/frames.png) | 35.33–35.67 | 55.67–58.33 | 232.69–241.22 | 1.171–1.422 |
| [iPad A16 light](iPad-light/results.json) · [2×](iPad-light/frames.png) | 36 | 56.5–59.5 | 230.5–241 | 1.276–1.515 |
| [iPad A16 dark](iPad-dark/results.json) · [2×](iPad-dark/frames.png) | 36 | 55.5–59 | 235.12–242.5 | 1.366–1.994 |

The 16 second presses had a median starting width of 56.41 pt. The eight
third presses had a median of 59 pt. The first independent frames all
measured zero rail contrast. The four long holds reached 56–58 pt with
241.19–242.50 contrast at their last sampled press. The final observed
release samples of the 24 independent sequences were 401–423 ms after
lift. Rail contrast had fallen to 0–10.

All four XCTest cases passed. The 48 stationary contacts and 750
scheduled readings supplied 846 binding observations, including both
ends of every contact. Every reading had value 0.5 and editing false.
The brief taps lasted 49.33–67.34 ms according to the touch timestamps.
The 22 immediate handoffs with identical up and next-down timestamps
and the two others with gaps of 0.00554 and 0.01025 ms were separate
contacts. The corresponding post-dispatch gaps had median 1.332 ms.
Twenty-three were below 2 ms.

All 24 interrupted releases ended before their first timed sample. Only
the first iPhone light double tap showed an intervening blue release
marker. Movie frames 481 and 482 repeated the same unstamped marker and
55.67 pt width. The next press measured 57.67 pt on frame 483. The
images establish a visible raised state on re-contact. They cannot
resolve a shrinking interval during those gaps, infer a spring constant
or show whether SwiftUI restarted its animation. A reversal without
lifting, a deliberately delayed re-grip, Reduce Motion, physical devices
and desktop or Web parity remain open.

## Regrading the observations

The [reader](../../../../scripts/measure-slider-retaps.py) matches the cyan
contact number, red or blue phase and magenta sample index on the same
decoded frame. It retains the first frame of each distinct combination.
Frame zero of the dark iPhone movie showed the previous launch’s final
blue marker. A clean unmarked interval preceded the new hold. The reader
excludes that leading frame and rejects an out-of-order marker within
the active sequence.

| Capture | Timed frames | Untimed transitions | Missing stamps | Widths excluded |
| --- | ---: | ---: | ---: | ---: |
| iPhone light | 183 | 19 | 8 | 1 |
| iPhone dark | 179 | 17 | 10 | 0 |
| iPad light | 163 | 18 | 22 | 36 |
| iPad dark | 168 | 18 | 17 | 0 |
| Total | 693 | 72 | 57 | 37 |

The 765 poses retain every measurable rail patch. The [optical
check](../../../../scripts/sample-touch.py) averages a 4 × 2 pt patch
centered 8 pt left of the thumb center. The [rim scan](../../../../scripts/verify-interaction.py)
uses the strongest gradient on either side 4 pt above the rail. Width is
`null` when the inferred midpoint misses center by 2 pt or more. All
48 first red frames passed that centering check. The striped background
and compression affect gradient measurements. No missing time or pose
is interpolated.

Each folder contains the untouched contact fields in order in
`contacts.json`. The `origin` and `seconds` fields supply the touch clock.
`origin + delivered` gives the post-dispatch clock. In `results.json`,
stamp −1 means the marker has no indexed reading, so elapsed time is
`null`. `index.json` lists conditions, movie SHA-256 and source frame
indices. The corresponding PNG cells are in row-major order, 12 per
row. Each has 16 **pixel** rows of wrapped marker data above an unscaled
88 × 56 **point** crop. All cells matched their decoded source pixels
and marker rows on a second read.

From the repository root, use Python with NumPy and Pillow to verify
the archived sheets and run the clock regressions.

```sh
for folder in evidence/interaction/apple-27/slider-retaps/i*; do
  python3 scripts/measure-slider-retaps.py "$folder" --check
done
python3 -m unittest scripts.test_slider_retaps scripts.test_touch_motion scripts.test_touch_rims
```

For a fresh recording, run `./scripts/compare-touch --slider-retaps iPhone`
and repeat with `iPad`. Set `capture` to each printed output directory.
With FFmpeg and ffprobe installed, write and check separate archives.

```sh
for mode in light dark; do
  python3 scripts/measure-slider-retaps.py "$capture/$mode" --output "$capture/readings/$mode"
done
```

## Web replay

The [Web replay](web.txt) preserved lift on all 24 immediate contacts in
Chromium, Firefox and WebKit. Each case exercised four different phases of
a virtual refresh clock at 60 and 120 Hz. Each of the 24 independent starts
began at the configured 37 CSS px rest width. Just before a repeat contact,
the thumb still measured 47.80–56.93 CSS px. Its lift flag and expanded width
survived the first animation tick. Every press emitted one begin and one
end, with no input, change or cancel event. The last release settled with
no pending animation.

Run the following from the repository root with the site dependencies and
three Playwright browsers installed. Set `GLASSLOOM_WEB_PACKAGE` to the
extracted `glassloom-web` directory to check a packaged build. The local
source build and the extracted 0.3 development ZIP produced identical reports.

```sh
node site/scripts/replay-slider-returns.mjs --retaps
```

The [driver](../../../../site/scripts/replay-slider-retaps.mjs) sends
synthetic touch pointer events using the original input and delivery
intervals. It keeps one mounted slider for all contacts in a sequence.
The native width comes from the first visible rim after contact. The Web
width comes from layout just before dispatch. Those measurements establish
whether the thumb stayed raised. Exact geometry at the same instant, trusted
pointer capture and physical display timing still need separate checks.

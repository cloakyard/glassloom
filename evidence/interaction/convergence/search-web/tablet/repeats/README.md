# iPad returns from Search

**The live lens now stays narrower during the switch and opens as it arrives.** We adjusted the automatic width against two recordings, then tested a third without changing the response. The [held presses](../hold/README.md#width-during-a-hold) also show this effect before the finger lifts.

## Width at the same position

The [tab dock](../../../../../../ports/web/editor-dock.mjs) uses the velocity of the same critically damped spring that moves the selection. It measures this speed in destination radii per dock time constant and keeps the pulse going through release. The [glass layer](../../../../../../ports/web/dock-lens.mjs) resists extra width while the lens is travelling quickly. It uses the free outline before clipping so a hold has a distinct crest. Scaling a translated face also scales the translation, so the layer compensates for that displacement. No second layout measurement or animation loop is needed.

We compared `glassloom-ee23b82b94815bfd` with `glassloom-8bb8b2bd99fa8b2d`. For each tap, measure the first crossing of x 450, 430, 410, 390, 370, 350, 330 and 310. Interpolate only between adjacent measured poses. Mean and peak values below are absolute width errors in points.

| iPadOS 27.3 taps | Crossings | Previous mean | Current mean | Previous peak | Current peak |
| --- | ---: | ---: | ---: | ---: | ---: |
| Four used for adjustment, [one](one/transit.json) and [two](two/transit.json) | 32 | 5.61 | 0.75 | 11.22 | 3.09 |
| Two [independent taps](fresh/lens.csv), [before](fresh/candidate.json) and [after](fresh/transit.json) | 16 | 6.30 | 1.15 | 10.70 | 3.79 |

At x 350 on the first four taps, SwiftUI measured 84.3–84.9 pt. WebGPU went from 91.7–93.6 to 84.1–85.8 pt. On the independent taps SwiftUI measured 83.6–84.7 pt and WebGPU reached 85.6–85.8 pt. At x 310 both independent Web poses remained too wide by 2.32 and 3.79 pt. This was the largest mean discrepancy of the eight positions.

Comparing at the recorded times gives a different result. The first 39 early poses still have a mean center error of 11.25 pt and a peak of 46.12 pt. Their width error fell from 5.57 to 2.92 pt. The next 152 poses kept a 0.94 pt center error and reduced width error from 1.31 to 1.29 pt. The independent recording had 18 early and 68 later comparisons. Center error stayed at 9.42 and 1.05 pt respectively, and width error fell from 5.29 to 2.61 pt early and 1.70 to 1.64 pt later. The [instrumented take](clock/transit.json) remains separate.

The independent [frame times](fresh/frames.json) and [reduced strips](fresh/tabs.png) come from the same XCTest setup described below. The two taps lasted an inferred 56.7 and 61.7 ms. The third take is a hold, excluded from the tap scores. The simulator resolves 151 of 176 frames with both edges. These checks compare SwiftUI contours to submitted geometry, leaving screen presentation, physical input and blended optical edges open.

## Unmodified SwiftUI fixture

[One](one/lens.csv) and [two](two/lens.csv) each use iPadOS 27.3, Xcode 27.3, portrait 820 × 1180 pt at 2×, light appearance and the same SwiftUI build. [XCTest](../../../../../../reference/search-tabs/SearchBackTests.swift) tapped Search and then Listen at (303.75, 54) twice, then held Listen for 300 ms on a third return. It verified the selection and that the keyboard stayed closed. The hold is retained for inspection. The Web replay covers the taps.

Playwright sent trusted touch events to Guide in packaged Coastline at the corresponding slot. Chromium 161.0.8219.4 used WebGPU on an M2 Max, Metal 3, macOS 27.3.1, the same viewport and scale. We used the [controlled landing replay](../README.md#full-landing-and-recovery), including the raised bevel draws and the underlying selection fill. The larger opacity parameter selects the rectangle to compare, with ties going to the bevel. These are submitted shapes. The SwiftUI widths come from visible contours, so exact pixel equivalence remains open.

| Clean taps pooled by sample | Poses | Baseline center / width | Candidate center / width |
| --- | ---: | ---: | ---: |
| Early through 66.7 ms after inferred lift | 39 | 11.03 / 5.58 | 11.25 / 5.57 |
| Later through the last recorded frame | 152 | 0.95 / 1.31 | 0.94 / 1.31 |

Values are mean absolute errors in points from the retained two-decimal Web samples. Each CSS px corresponds to one point. The [first](one/baseline.json) and [second](two/baseline.json) baseline use `glassloom-0e13aa3f48e8caa2`. The [first](one/candidate.json) and [second](two/candidate.json) candidate use `glassloom-ee23b82b94815bfd`. The small landing difference is within rounding. Both versions settle at x 304.5 with width 81.

As before, the first changed lettering marks down and the last detached Search button marks lift. The four inferred intervals are 66.7, 58.3, 80.0 and 51.7 ms. We advance through every recorded timestamp and score only frames after down with both SwiftUI edges resolved. At frame 416 in one, SwiftUI has held x 444.5 for 13.3 ms while Web reaches 402.20. At frame 579 in two, SwiftUI has reached 458 while Web is at 504.12. These opposing differences of −42.30 and +46.12 pt occur in both packages.

### Comparing shape at matched positions

The verifier interpolates width between the last measured pose above a given center x and the first at or below it, separately for each trajectory. This avoids assuming that Web and SwiftUI reach a point at the same time. The ranges span all four clean taps.

| First crossing | SwiftUI width | Baseline width | Candidate width |
| --- | ---: | ---: | ---: |
| x 410 | 68.5–69.8 | 74.4–74.6 | 74.4–74.6 |
| x 350 | 84.3–84.9 | 91.7–93.5 | 91.7–93.6 |

Interpolation leaves uncertainty between sampled poses. On full-resolution movie scans, the largest differences from the reduced images were 0.75 pt in center and 2 pt in width across the 290 clean frames with both edges at both resolutions. Optical rim contrast and the blend of the two Web layers may explain part of the width gap.

## Separate timing diagnostic

A third simulator used [TimingProbe.swift](TimingProbe.swift) in a disposable fixture copy. A passive window gesture recognizer observes touches near x 304. It allows simultaneous processing and neither delays nor cancels touches. A small strip below the bar displays four 12-bit millisecond counters. The [clock take](clock/lens.csv) and its [baseline](clock/baseline.json) and [candidate](clock/candidate.json) replays are excluded from the numbers above. Extra drawing and observation can change timing.

| [Recorded intervals](clock/timing.csv) in ms | Tap 1 | Tap 2 | Hold |
| --- | ---: | ---: | ---: |
| App receipt of touch began to touch ended | 79 | 82 | 306 |
| First changed lettering to last detached button | 65 | 55 | 298.3 |

The selection moved from x 492 to 444.5 across frames 509–510 with the same 29 ms callback stamp, and from 433.5 to 391.5 across frames 675–677 with the same 65 ms stamp. The stamp cannot identify when each lens pose reached the screen. These captures leave physical input latency, device frame pacing, interruptions and the exact early curve unverified.

[Timing samples](clock/timing.png) store the mean luminance from the inner half of each cell, least significant bit first, four rows per movie frame after the idle sample. The rows give elapsed time since the original touch timestamp, elapsed time since receipt, display-link target time relative to receipt and the received release interval. Blank CSV fields represent the sentinel 4095. The initial stamp is written at touch receipt, later stamps on display-link callbacks.

## Reproduce

Run `python3 scripts/check-tablet-repeats.py --compare transit --check --viewer target/search/returns.html` for the first four taps and clock diagnostic. Run `python3 -m unittest scripts.test_tablet_repeats` for the independent taps, original landing reports and invalid input cases. The tests rebuild the native measurements from the saved strips. For a new package, set `GLASSLOOM_WEB_PACKAGE` and capture into a separate directory.

```sh
mkdir -p target/new-returns
for name in one two clock fresh; do
  node site/scripts/test-search-tablet.mjs \
    --reference "evidence/interaction/convergence/search-web/tablet/repeats/$name/lens.csv" \
    --measure-hardware "target/new-returns/$name.json"
done
python3 scripts/check-tablet-repeats.py --compare transit --compare target/new-returns --check --viewer target/new-returns/index.html
```

The [offline viewer](../../../../../../scripts/tablet-returns.html) compares the previous build with the last package specified. It includes the two independent taps in the headline average and excludes the instrumented clock. Across all 48 crossings, the saved builds averaged 5.84 and 0.88 pt. The check compares each replay to `candidate.json`. Compare the printed values to `transit` for the narrower lens.

Check the retained crops, timestamps, native edges, clock bits and browser summaries with Python, NumPy and Pillow. Each 60-row strip in `tabs.png` joins 350 pt of the central rail with 30 pt from the detached button. `lens-tail.png` keeps the rail alone from after the 430 ms sample to at least 650 ms. Each `frames.json` includes the source movie digest and 600 Hz timestamps.

```sh
python3 scripts/check-tablet-repeats.py
```

To capture fresh data with Xcode, XcodeGen, the 27.3 simulator runtime and FFmpeg, use new output folders. The optional `back-timed` mode is specific to iPad A16. All three devices are disposable. The second recording here reused the first build with a fresh simulator. These commands rebuild the unchanged source for each clean recording.

```sh
trial=target/fresh-tablet
scripts/capture-search-tabs iPad-A16 "$trial/one" back
scripts/capture-search-tabs iPad-A16 "$trial/two" back
scripts/capture-search-tabs iPad-A16 "$trial/clock" back-timed
python3 scripts/check-tablet-repeats.py --directory "$trial/check" \
  --capture "$trial/one" "$trial/two" "$trial/clock"
```

For WebGPU use the site's Playwright Chromium and unpacked Web packages. Set `BASELINE` and `CANDIDATE` to the respective package directories. The measurement command accepts different numbers of native frames. It leaves the original calibrated regression limits in the standard `--landing` command.

```sh
for name in one two clock; do
  out="$trial/check/$name"
  GLASSLOOM_WEB_PACKAGE="$BASELINE" node site/scripts/test-search-tablet.mjs \
    --reference "$out/lens.csv" --measure-hardware "$out/baseline.json"
  GLASSLOOM_WEB_PACKAGE="$CANDIDATE" node site/scripts/test-search-tablet.mjs \
    --reference "$out/lens.csv" --measure-hardware "$out/candidate.json"
done
python3 scripts/check-tablet-repeats.py --directory "$trial/check"
```

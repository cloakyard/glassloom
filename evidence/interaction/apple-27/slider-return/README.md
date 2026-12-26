# Letting go of a stretched slider

On macOS 27.3.1 (26C91), the previous GPUI thumb narrowed too soon when released during a drag. Over the first 180 ms the mean absolute width error against SwiftUI fell from **0.823 to 0.442 pt**. All four matched continuous releases improved. In a separate trial, catching the moving thumb also brought the next 220 ms closer in all eight groups.

The [thumb](../../../../crates/glassloom/src/slider.rs) measures the remaining stretch at release. Each extra point of width adds the time to travel one point of the nominal 7 pt lift in 125 ms. The animation uses that one duration for lift, strain and both derivatives. A second press inherits the current shape and velocity. A stationary or compressed release still takes 125 ms. The same path serves touch, mouse, continuous and stepped controls. Reduced Motion still settles immediately. The switch and toolbar share the bounded lift function but have their own observed travel and timing.

## Shared reference

The [paired runs](paired/results.json) compare the same two probe binaries with one native window between them. Launch order alternates across light and dark appearances and reverses on the second pass. These 24 recordings used scripted mouse commands, 2× ScreenCaptureKit crops and normal motion, contrast and transparency. GPUI used smooth tracking with two Metal drawables. Both executables include the replay fixture in `f84cf3a7`. The runtime change from the previous `bb595f17` checkout is `e7dd145c`. The checksums are in [builds.json](paired/builds.json).

| Continuous moving release | SwiftUI | Earlier GPUI | Revised GPUI |
| --- | ---: | ---: | ---: |
| Mean width at release, pt | 27.63 | 27.25 | 27.25 |
| First observed width at or below 22.5 pt, ms | 105.65 | 93.72 | 107.63 |
| Mean absolute difference at that crossing, ms | — | 11.93 | 7.99 |
| Mean absolute width error, pt | — | 0.823 | 0.442 |
| Mean absolute center error, pt | — | 0.470 | 0.552 |

The last drag preceded release by 20–23 ms. The [measurements](release.json) retain every crossing and the effect of moving the rim threshold from 15 to 10 or 20 RGB levels. Means integrate the absolute difference between the most recently visible frames on the two clocks. The 400-pixel row lies 4 pt above the track. Lighting and pixel rounding affect its edges. The capture measures visible behavior and cannot establish Apple's internal spring coefficients.

The stationary continuous and stepped width errors moved from 0.407 to 0.347 pt and 0.379 to 0.304 pt. The model did not change that path. Presentation variance also affects center error during travel, which changed from 6.014 to 5.739 pt on the continuous track and from 4.148 to 4.358 pt on the stepped track. These results do not establish a tracking improvement.

## Catching the thumb

In [24 additional windows](regrip/results.json), six 58 pt drags alternated direction. Requested pauses after the drag were 18, 50, 105, 160, 230 and 420 ms. A new press at the same position followed the release by a requested 44, 80 or 110 ms. Each run checks 31 host values, six settled holds after the catch, the final stream and an independent still. All 16 GPUI windows made exactly 24 changes each with no declined edits.

| Mean absolute width error, pt | Three drawables before → after | Two drawables before → after |
| --- | ---: | ---: |
| Drop until the earlier actual catch | 0.590 → 0.596 | 0.543 → 0.569 |
| First 220 ms from the new press | 0.527 → 0.440 | 0.651 → 0.555 |
| Minimum width across the drop and recovery | 1.188 → 0.854 | 1.188 → 0.771 |
| First 220 ms after the final stationary release | 0.253 → 0.256 | 0.304 → 0.308 |

The largest change followed the two shortest pauses. Post-catch error fell from 0.579 to 0.338 pt with three drawables and from 0.682 to 0.370 pt with two. Early stretch before release remains too large in some trials. The short initial drop was slightly worse. All comparisons use recorded command times. The display does not stretch either gap to make them equal.

## Wider regression sweep

The [continuous sweep](continuous/results.json) recorded all 104 half-step crossings for each mode. The [stepped sweep](stepped/results.json) recorded 256 value changes for 32 drags per standard mode and two additional GPUI Reduced Motion runs. The [release measurements](full.json) include both smooth schedules.

| GPUI smooth tracking | Three drawables | Two drawables |
| --- | ---: | ---: |
| Continuous center error, pt | 2.986 | 6.322 |
| Stepped center error, pt | 2.811 | 4.803 |
| Moving release width error, pt | 0.617 | 0.395 |

The [original first light group](interrupted/first/light) is excluded. In [direct tracking](interrupted/first/light/normal/timeline.json) the frame clock jumped from 355 to 843 ms across the entire 408–816 ms press. The 45 callbacks, final value and independent still agreed. No frame established that the press was visible. The verifier rejects that gap. All five windows in that group were repeated with the same executable. The recording alone cannot distinguish an app stall from missing capture output.

## Recheck

Run from the repository root with Python, NumPy and Pillow. For fresh Mac captures replace `--check-recorded DIRECTORY` with `--probes BEFORE AFTER` on either paired command. Use `scripts/compare-slider-motion --travel PROBE` and `--stepped` for the full runs.

```sh
s=evidence/interaction/apple-27/slider-return
p=evidence/interaction/apple-27/slider-pacing
scripts/compare-slider-pacing --check-recorded "$s/paired"
scripts/compare-slider-pacing --regrip --check-recorded "$s/regrip"
python3 scripts/verify-slider-release.py --sensitivity --paired "$s/paired" --check-recorded "$s/release.json"
python3 scripts/verify-slider-travel.py "$s/continuous" --check-recorded
python3 scripts/verify-stepped-swiftui.py "$s/stepped" --check-recorded
python3 scripts/verify-slider-release.py --sensitivity --continuous "$s/continuous" --stepped "$s/stepped" --check-recorded "$s/full.json"
python3 scripts/review-slider-motion.py --paired "$s/paired" --regrip "$s/regrip" \
    --continuous "$p/continuous" --stepped "$p/stepped" \
    --candidate-continuous "$s/continuous" --candidate-stepped "$s/stepped"
```

Open `target/slider-motion.html`. Shared reference starts on the moving release. Choose either re-grip study to compare the measured rows around a second press. The simulator tests did not reproduce this precise catch during visible recoil. Physical touch, display scanout and 120 Hz remain open.

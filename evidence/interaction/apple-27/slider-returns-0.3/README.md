# SwiftUI slider return strokes

On December 27, 2026, Xcode 27.3 (27C47) ran the [slider fixture](../../../../reference/interaction/TouchTests.swift)
once in each appearance on fresh iPhone 17 and iPad A16 simulators. Both
used 27.3 (24C64), portrait orientation and standard motion, contrast and
transparency. XCTest delivered 28 contacts with [1,520 touch samples](contacts.json).
All four tests and all four stationary optical checks passed.

| Device and appearance | Continuous value after return | Released white cap center, pt | Timed drags | Missing video poses |
| --- | ---: | ---: | ---: | --- |
| [iPhone light](iPhone-light.json) · [strips](iPhone-light.png) | 0.188 | −66.83 | 3/4 | Stepped return |
| [iPhone dark](iPhone-dark.json) · [strips](iPhone-dark.png) | 0.188 | −66.83 | 4/4 | None |
| [iPad light](iPad-light.json) · [strips](iPad-light.png) | 0.257 | −53.00 | 4/4 | None |
| [iPad dark](iPad-dark.json) · [strips](iPad-dark.png) | 0.256 | −51.50 | 3/4 | Stepped outward |

A 700 ms stationary press left the continuous slider at 0.500. A 154 pt
drag at a requested 100 pt/s reached 1.000. A new contact started 108 pt
right of center and traveled left 173 pt at a requested 620 pt/s. The
settled values above persisted through a tap and an 800 ms hold on the
bare rail. Two 274 pt strokes at 75 and 560 pt/s moved the five-stop
slider from 0 to 4 and back. Each drag included a 500 ms initial press
and a 450 ms target hold. The measured interval from the final move
sample to lift ranged from 450 to 467 ms.

The [SwiftUI display](../../../../reference/interaction/TouchApp.swift) reports
the continuous value in thousandths and the step as an integer. XCTest
read each label after waiting 500 ms. The two devices settled at different
values on the same nominal return path. This small sample cannot establish
the cause. These are separate strokes with a pause at each end. Reversal
within one contact, interruption during recoil, Reduce Motion, hardware
latency and agreement with the ports remain unverified here.

The [independent repeat](repeat/README.md) recorded all 16 drags, including the two stepped motions missing here. The [Web comparison](web/README.md) separates the samples used to tune pickup from this later recording.

## Reading the captures

The JSON files retain the fixture revision, conditions, label readings,
movie hashes and gesture timings. The keys in `contacts.json` match the
file stems and gesture names. Each touch has window coordinates in points
and seconds from touch down. Only the final sample of a delivered packet
has a `delivered` time. Movie times have their own origin. The
[sampler](../../../../scripts/sample-touch.py) rejected two drags where the
movie clock ran backwards during contact. Their input and label readings
remain available. No frame from a different clock filled those gaps.

Each PNG stacks native pixels at the scale in `conditions.scale`.
`stripTopPx` indexes the top of each pose. The first three 312 × 206 pt
captures show the resting, lifted and released controls. The stationary
check requires the white cap, exposed blue rail, transmitted stripes and
raised rim. Each accepted drag contributes five 312 × 72 pt strips around
the active track, showing hold, half travel, end hold, lift and release.
The release frames fall 340–398 ms after the lift marker.

For the 14 accepted releases, `whitePx` gives the half-open interval on
the center scanline where every RGB channel exceeds 240. Its midpoint
relative to the strip center gives `centerPt`. Widths ranged from 35 to
37 pt. A simple check with a nominal 36 pt cap on a 252 pt rail predicts
`216 × (fraction − 0.5)` pt, using step divided by four for the lower
control. The largest absolute difference was 1.204 pt. Compression,
pixel boundaries and label rounding limit precision.

## Retrying the two missing poses

From the repository root, run each family separately to limit simulator
load. Keep the preceding contacts so the stepped control starts in the
same state. The driver records both appearances and prints its output
folder. Set `capture` to the corresponding fresh folder before each
sampler call. Keep each retry separate from this first run.

```sh
./scripts/compare-touch --sliders iPhone
# Set capture to the iPhone output and inspect steps-return.
python3 scripts/sample-touch.py "$capture/light.mp4" "$capture/light"
./scripts/compare-touch --sliders iPad
# Set capture to the iPad output and inspect steps.
python3 scripts/sample-touch.py "$capture/dark.mp4" "$capture/dark"
```

Check the requested entry in `movieSeconds` in that appearance’s
`timeline.json` for all five poses. The driver can pass while a particular
movie entry is excluded. To repeat the independent stationary check, add
`--slider-hold` to the sampler command.

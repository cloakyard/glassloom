# Short presses on the glass button

On fresh simulator recordings, the revised spring matched visible growth on **12 of 12 single taps**, up from 8. A match means both faces grew more than 1 pt from rest, or neither did. Only one native single tap crossed that threshold. Its peak on the light iPad long label was 5.00 pt above rest. The earlier spring predicted 1.54 pt and the new one 1.02 pt. The threshold agreement therefore hides a substantial remaining error.

## What changed

A lightly loaded button can still be moving upward when contact ends. The [Rust](../../../../../../crates/glassloom/src/button/pressure.rs) and [Web](../../../../../../ports/web/spring.mjs) springs now compare that speed with the lift already stored. When speed exceeds four times the natural return frequency times the lift, the return stiffens smoothly by up to one additional base frequency. The spring retains position and speed at the turn. This is an empirical model. The [timing audit](../onset/) explains why we avoided a rule keyed to the simulator's frame phase.

We used the initial, repeat and validation sets for this calibration and fixed the new response before capturing the four runs below. The same controls, simulator configuration and tap order were used throughout. XCTest sent one, two and three taps to Go, Soundings and Save selected locations in each appearance. Xcode 27.3 (27C47) ran iOS and iPadOS 27.3 (24C64) in portrait on iPhone 17 and iPad A16 with standard motion, contrast and transparency.

| Recording | Stamped widths | Of those, second or third press |
| --- | ---: | ---: |
| [iPhone light](phone-light.json) | 255 | 16 |
| [iPhone dark](phone-dark.json) | 260 | 21 |
| [iPad light](tablet-light.json) | 259 | 21 |
| [iPad dark](tablet-dark.json) | 254 | 19 |

The analytical lift model on the 312 single-tap samples reduced mean absolute width error from 0.266 to 0.154 pt and the 95th percentile from 1.159 to 0.770 pt. Across 8,815 samples in six studies the Rust and Web lift models differed by at most 0.000000477 pt of width.

## Mounted Web control

WebKit 27.2 on macOS 27.3.1 replayed the native inputs against `c904d302` and `ab0f03c4`. These results include browser rounding. The combined row includes all four phases.

| Phase | Frames | Mean absolute error in pt | 95th percentile in pt |
| --- | ---: | ---: | ---: |
| First press | 124 | 0.268 → 0.268 | 2.603 → 2.603 |
| Second press | 45 | 2.890 → 2.887 | 11.610 → 11.614 |
| Third press | 32 | 3.756 → 3.770 | 14.476 → 14.522 |
| Final release | 827 | 0.780 → 0.738 | 3.553 → 3.576 |
| Combined | 1,028 | 0.903 → 0.870 | 3.762 → 3.844 |

Across second and third presses alone the mean rose from 3.250 to 3.254 pt. Two double-tap sequences still missed visible growth. Chromium 161, Firefox 162 and WebKit 27.2 each matched 34 of 36 sequences, up from 30, and reproduced every stamped width and tint when the handler ran late. All 72 native taps activated once.

The movies contained 201 of 208 press stamps and 827 of 828 release stamps. No stamp appeared within the 36 interrupted releases, whose delivered gaps were only 1.154–1.853 ms. Physical touch, wider gaps and motion between samples remain unverified.

## Replay

Repeat the [capture protocol](../validation/README.md) and set `phone` and `tablet` to the two capture directories. Use the matching measurements for any new movies. The review includes all three tap counts with `--all`. Omitting it keeps the earlier triple-tap view.

```sh
data=evidence/interaction/apple-27/buttons/retaps/brief
node site/scripts/replay-button-input.mjs --retaps "$data"
out=$(mktemp -d)
python3 scripts/extract-button-retaps.py --all --measurements "$data" \
  --phone "$phone" --tablet "$tablet" --output "$out"
git show c904d302:ports/web/spring.mjs > "$out/earlier.mjs"
node scripts/review-button-retaps.mjs "$out" "$out/earlier.mjs" "$out/buttons.html"
```

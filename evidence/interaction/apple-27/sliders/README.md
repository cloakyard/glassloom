# Continuous slider pickup and release

XCTest dragged the SwiftUI slider along a 252 pt rail in light and dark appearances on the [iPhone 17](iPhone/dark/conditions.json) and [iPad A16](iPad/dark/conditions.json) simulators running iOS and iPadOS 27.3 (24C64). Each appearance has two directions at each requested speed, 120 and 320 pt/s, with immediate lift. This archive keeps the original samples and delivery times, the preceding picker hold and the following switch press. The next contact supplies an independent reading of the settled slider value.

The [Web controller](../../../../ports/web/slider.mjs) can opt into both delivered pickup and delivered momentum. The [replay](../../../../site/scripts/replay-control-input.mjs) checks every landing at 15, 30 and 60 Hz, using the recorded packet boundaries and clocks. Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 agreed on the figures below. The table counts each stroke once. Release error is the mean absolute difference in rail points across the recorded post-lift readings, with no interpolation.

| Simulator | Timed readings | Release error before | Release error after | Landings within 0.5 pt before | After |
| --- | ---: | ---: | ---: | ---: | ---: |
| iPhone | 276 | 0.147 pt | 0.147 pt | 8/8 | 8/8 |
| iPad | 250 | 0.962 pt | 0.181 pt | 7/8 | 8/8 |
| Both | 526 | 0.534 pt | 0.163 pt | 15/16 | 16/16 |

On the [fast forward tablet stroke](iPad/dark/11-slider-repeat-forward.json), the crossing at 14.5 pt arrived with the 20.5 pt contact. The next delivered move reached 26.5 pt. SwiftUI started measuring travel there. The earlier controller started 6 pt too soon. The revised controller allows one additional outward move no larger than the step inside that packet. A reversal, jump, lift or another coalesced packet ends the allowance. This recording informed the change. The [independent repeat](repeat/README.md) matched all 16 landings but delivered the two contacts separately. This packet pattern and physical touch still need independent validation.

When a move and lift arrive together, projection subtracts the travel already applied to the value. The [browser tests](../../../../site/scripts/test-touch-consumer.mjs) cover a coalesced reversal where 10 px of finger motion move the value by 7.5 px. That reversal is synthetic. The recorded drags all moved in one direction.

## When the binding changes

The [pickup diagnostic](../../../../site/scripts/slider-pickup.mjs) subtracts travel already visible in the SwiftUI binding from the preceding delivered contact’s displacement. This yields 10 pt across all eight iPhone strokes, even when the first recorded crossing is at 15 pt. The old diagnostic used a nearby sample as the origin, which could overstate pickup by 5 pt.

Comparing the 247 moving SwiftUI readings with Web’s preceding packet gave a peak difference below 0.00001 pt. Comparing both bindings after the same packet gave a peak gap of 12.5 pt. This timing difference remains visible even when both land at the same position. The diagnostic does not change the landing checks.

## Reproduce

With the site dependencies and Playwright browsers installed, run from the repository root. The baseline is `54b16221` and the revised slider is `f58b41be`. The measured Web build was `glassloom-62af17a1527f1772`. The commands below replay only the original recordings. Passing the parent directory also includes the independent repeat.

```sh
capture=evidence/interaction/apple-27/sliders
node site/scripts/test-slider-pickup.mjs
for engine in chromium firefox webkit; do
  for device in iPhone iPad; do
    node site/scripts/replay-control-input.mjs "$capture/$device" "$engine" --delivered-landings
  done
done
```

This check requires less than 0.5 pt error both at rest and on the next press. The separate lift measurement is still about 1 pt off on fast drags. SwiftUI published the final movement on the first post-lift reading. The Web controller had already applied it at lift.

Omit `--delivered-landings` to run the original precise-seeking check. It still fails all eight fast drags in every engine. Precise seeking commits at lift and SwiftUI continues moving, by up to 21.57 pt on iPhone and 19.24 pt on iPad relative to the Web value. The [pickup and momentum options](../../../../ports/web/README.md#let-a-slider-coast-after-lift) keep that choice explicit.

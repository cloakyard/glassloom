# Independent slider repeat

XCTest dragged a SwiftUI slider on [iPhone 17 at 3×](iPhone/light/conditions.json) and [iPad A16 at 2×](iPad/light/conditions.json) in light and dark appearances, with standard motion on iOS and iPadOS 27.3 (24C64). The [study](../../../../../reference/interaction/TouchTests.swift) requested 66 pt drags in both directions at 120 and 320 pt/s with immediate lift. The replay preserved the recorded positions, including 65.5 pt drags. These 16 strokes were recorded after freezing the Web controller. No repeat recording informed the pickup or momentum rules.

[Web replay](../../../../../site/scripts/replay-control-input.mjs) used the original packets, sample times, delivery times and starting values. Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 on macOS 27.3.1 agreed on the measurements for `glassloom-a13b28c186dbc727`. A landing requires a single commit and less than 0.5 pt error at both the final inactive reading and the next touch, at 15, 30 and 60 Hz. Each stroke counts once. Each folder retains the preceding picker hold and following switch press as well as the four drags.

Errors are absolute differences between the bindings multiplied by 252 pt, the slider width. The thumb center travels 215 pt. Mean release error weights every recorded post-lift reading equally, without interpolation.

| Simulator | Release readings | Mean lift error (pt) | Mean release error (pt) | Peak same-contact error (pt) | Landings |
| --- | ---: | ---: | ---: | ---: | ---: |
| iPhone | 282 | 0.500 | 0.144 | 12.333 | 8/8 |
| iPad | 281 | 0.500 | 0.146 | 6.500 | 8/8 |
| Both | 563 | 0.500 | 0.145 | 12.333 | 16/16 |

## Pickup and delivery timing

The [pickup diagnostic](../../../../../site/scripts/slider-pickup.mjs) tests whether SwiftUI’s moving bindings follow the preceding delivered contact. Subtracting the change in binding from that contact’s travel estimates the distance consumed before tracking began. The estimate requires at least two distinct moving values and consistent distances across the stroke. Coalesced samples without a binding cannot supply an observation.

Across 258 moving readings the peak gap was below 0.00001 pt when comparing SwiftUI with Web’s value just before dispatching that packet. The same-contact column above compares the reading with Web’s value immediately after dispatch. Only the timing diagnostic shifts one packet. At rest and at the next press every gap was below 0.00001 pt without alignment.

| Recording | Requested pt/s | Pickup (pt) | Moving readings | Lift error (pt) | Release readings | Mean release error (pt) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [iPad dark](iPad/dark/09-slider-forward.json) | 120 forward | 12.50 | 24 | &lt;0.001 | 35 | 0.110 |
| [iPad dark](iPad/dark/10-slider-return.json) | 120 return | 13.00 | 25 | &lt;0.001 | 35 | 0.143 |
| [iPad dark](iPad/dark/11-slider-repeat-forward.json) | 320 forward | 20.50 | 8 | 1.000 | 35 | 0.173 |
| [iPad dark](iPad/dark/12-slider-repeat-return.json) | 320 return | 21.00 | 8 | 1.000 | 36 | 0.150 |
| [iPad light](iPad/light/09-slider-forward.json) | 120 forward | 12.50 | 25 | &lt;0.001 | 35 | 0.107 |
| [iPad light](iPad/light/10-slider-return.json) | 120 return | 13.00 | 22 | &lt;0.001 | 35 | 0.165 |
| [iPad light](iPad/light/11-slider-repeat-forward.json) | 320 forward | 20.50 | 8 | 1.000 | 35 | 0.158 |
| [iPad light](iPad/light/12-slider-repeat-return.json) | 320 return | 21.00 | 8 | 1.000 | 35 | 0.163 |
| [iPhone dark](iPhone/dark/09-slider-forward.json) | 120 forward | 10.00 | 26 | &lt;0.001 | 35 | 0.133 |
| [iPhone dark](iPhone/dark/10-slider-return.json) | 120 return | 10.00 | 24 | &lt;0.001 | 35 | 0.128 |
| [iPhone dark](iPhone/dark/11-slider-repeat-forward.json) | 320 forward | 10.00 | 6 | 1.000 | 35 | 0.175 |
| [iPhone dark](iPhone/dark/12-slider-repeat-return.json) | 320 return | 10.00 | 9 | 1.000 | 35 | 0.156 |
| [iPhone light](iPhone/light/09-slider-forward.json) | 120 forward | 10.00 | 21 | &lt;0.001 | 36 | 0.156 |
| [iPhone light](iPhone/light/10-slider-return.json) | 120 return | 10.00 | 26 | &lt;0.001 | 35 | 0.128 |
| [iPhone light](iPhone/light/11-slider-repeat-forward.json) | 320 forward | 10.00 | 9 | 1.000 | 35 | 0.130 |
| [iPhone light](iPhone/light/12-slider-repeat-return.json) | 320 return | 10.00 | 9 | 1.000 | 36 | 0.143 |

Both [light](iPad/light/11-slider-repeat-forward.json) and [dark](iPad/dark/11-slider-repeat-forward.json) fast iPad drags delivered the 14.5 and 20.5 pt contacts separately. Neither reproduced the [original packet](../iPad/dark/11-slider-repeat-forward.json) that led to 26.5 pt pickup. The earlier controller at `54b16221` also landed all 16 repeats and had the same 0.145 pt mean release error. These results leave the grouped crossing rule unconfirmed on independent data.

All eight fast strokes still had a 1 pt gap at lift. In the default precise mode all eight slow strokes passed, while all eight fast strokes failed in each engine. Precise seeking stopped at lift, leaving gaps of up to 21.57 pt on iPhone and 19.20 pt on iPad at rest.

These simulator inputs and synthetic browser events test the binding. Physical contacts, display latency, optical behavior, reversals and travel near the stops remain unverified here.

## Reproduce

Run the following from the repository root with site dependencies and Playwright installed.

```sh
node site/scripts/test-slider-pickup.mjs
capture=evidence/interaction/apple-27/sliders/repeat
for engine in chromium firefox webkit; do
  node site/scripts/replay-control-input.mjs "$capture" "$engine" --delivered-landings
done
```

Omit `--delivered-landings` to test the default precise-seeking behavior separately.

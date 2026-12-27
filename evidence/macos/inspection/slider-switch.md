# Slider and switch bindings through lift

December 27, 2026 · Xcode 27.3 (27C47) · iPhone 17 on iOS 27.3 and iPad A16 on iPadOS 27.3 (24C64). Both simulators used portrait orientation, Light and Dark appearances, and standard motion, transparency and contrast.

All four tests passed. Across [32 contacts and 705 recorded positions](slider-switch.json), the slider binding changed during all 16 drags. The switch kept its starting value through the up event in all 16 contacts, then toggled by the first follow-up reading. This included the short drag in each run.

The [XCTest study](../../../reference/interaction/TouchTests.swift) drives a [SwiftUI slider and switch](../../../reference/interaction/Controls.swift) over a striped backdrop. The slider starts at 0.25 on a 252 pt rail. Each pair of drags requests 66 pt right then left with immediate lift. XCTest requests 120 pt/s for the first pair and 320 pt/s for the second. These are input settings. The switch receives a 34 pt drag in each direction, a 10 pt rightward drag and a tap.

## Slider movement after lift

All 16 slider strokes still reported editing at lift. The final reading differed from the lift value by at most 0.40 percentage points in the first pair of each run. In the faster pair the binding continued in the direction of travel, changing by another 7.07–8.75 percentage points. An inspector that stops at lift would miss that movement.

| Faster pair | Rightward, lift → final | Leftward, lift → final |
| --- | ---: | ---: |
| iPhone Light | 46.83% → 54.84% | 33.01% → 25.22% |
| iPhone Dark | 46.83% → 54.84% | 33.01% → 25.00% |
| iPad Light | 42.46% → 51.06% | 33.40% → 25.39% |
| iPad Dark | 42.46% → 49.53% | 34.45% → 25.71% |

## Reading the samples

The [fixture](../../../reference/interaction/TouchApp.swift) reads the binding after UIKit dispatches each event. Only the last position in a coalesced packet has an independent reading. The first movement with a changed value therefore gives an observed displacement. The recognition threshold remains unknown.

`lift` records the value after the up event. `afterRelease` is the first follow-up reading at least 100 ms later. For sliders, `lastRelease` is the last sample in a sequence covering at least 600 ms. The switch has only one follow-up reading. A changed switch value between those samples cannot identify the exact commit instant.

Both simulators ran concurrently on the same Mac. These observations cannot establish input latency, display cadence, hardware behavior or parity with a rendered Glassloom control. All measured contacts ended with an up event. Cancellation and interruption remain unverified here.

## Held glass

The [movie sampler](../../../scripts/sample-touch.py) measures the apparent distance between stripe edges above and below the center of the held lens. These are interior distances. They do not measure thumb width.

| iPhone Light examples | Original span | Measured range across appearances and devices | Usable frames |
| --- | ---: | ---: | ---: |
| [Slider](slider-switch-held-slider.png) | 30 pt | 29.94–30.12 pt | 7 of 16 |
| [Switch](slider-switch-held-switch.png) | 20 pt | 18.20–18.86 pt | 8 of 8 |

Five slider frames put the stripes too close to the bevel and four had inconsistent contact and movie markers. The iPad Dark run yielded no usable slider measurements. The switch samples cover the on and short drags. The green track obscures the chart during the off stroke, and a stationary tap gives no drag marker.

## Repeat

Follow the [simulator setup](../../../docs/integration.md#compare-tab-motion-on-mac) and run from the repository root with Xcode, XcodeGen, Python, NumPy, Pillow and FFmpeg. Check `device.txt` and both `conditions.json` files for each capture. The [runner](../../../scripts/compare-touch) selects the newest eligible runtime. The [summarizer](../../../scripts/summary-slider-switch.py) requires OS 27 and successful Light and Dark tests.

```sh
phone=$(scripts/compare-touch --study iPhone | sed -n 's/^Exploratory SwiftUI captures: //p')
tablet=$(scripts/compare-touch --study iPad | sed -n 's/^Exploratory SwiftUI captures: //p')
for run in "$phone" "$tablet"; do
  for mode in light dark; do
    python3 scripts/sample-touch.py "$run/$mode.mp4" "$run/$mode"
  done
done
python3 scripts/summary-slider-switch.py "$phone" "$tablet" --optics > target/slider-switch.json
```

To review just the bindings from completed studies, skip the movie sampling loop and omit `--optics`. This path uses only the Python standard library.

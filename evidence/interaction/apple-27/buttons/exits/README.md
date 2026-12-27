# Side exits after short and long holds

**The SwiftUI glass stayed raised on all 24 outside lifts.** The iPhone fired on all 12 and the iPad declined all 12. Both activated on the eight inside lifts. Treat lift and action delivery as separate observations.

## Recordings

The [XCTest fixture](../../../../../reference/interaction/TouchTests.swift) pressed the center of Soundings for a requested 200 or 540 ms. Each set starts with a 15 pt slide inside. The next three drags end 36, 56 and 64 pt beyond the resting accessibility frame, with requested velocity 225 pt/s and another 450 ms at the endpoint. Both simulators ran build 24C64 with standard contrast, transparency and motion. Each run has eight gestures.

| SwiftUI simulator | Right in light | Left in dark | Actions inside | Actions outside |
| --- | --- | --- | ---: | ---: |
| iPhone 17, iOS 27.3, 3× | [Recording data](iPhone-light.json) | [Recording data](iPhone-dark.json) | 4/4 | 12/12 |
| iPad A16, iPadOS 27.3, 2× | [Recording data](iPad-light.json) | [Recording data](iPad-dark.json) | 4/4 | 0/12 |

The [reader](../../../../../scripts/measure-button-press.py) checks the requested path against delivered travel and aligns video markers with the touch trace. All 32 gestures yielded readable frames. First movement arrived 216.7–233.3 ms or 550.0–566.7 ms after contact. At the last frame before each outside lift the visible plate was 15.5–16.7 pt wider than at rest. Every final sample returned within one third of a point of rest. Direction and appearance vary together. The longest tested excursion establishes no maximum distance.

## Replaying the first movement

The [Rust replay](../drag/replay.rs) on macOS 27.3.1 uses the observed first movement and release times. To test a dropped intermediate move it substitutes the endpoint as the first delivery. The control run starts with a 10 pt step. The table gives mean absolute width errors at 32 endpoints and 726 measured release timestamps.

| First movement delivered to Glassloom | Raised faces | End of drag | Release |
| --- | ---: | ---: | ---: |
| Endpoint, earlier 500 ms and 60 pt rule | 16/32 | 8.3855 pt | 2.3093 pt |
| Endpoint, 200 ms and 64 pt side rule | 32/32 | 0.4896 pt | 0.7583 pt |
| Intermediate step, then endpoint | 32/32 | 0.4896 pt | 0.7583 pt |

All three activated only on the eight inside lifts, matching 20 of 32 SwiftUI decisions. With scrolling enabled the pan took all 32 drags in both delivery patterns. The [hidden Mac window](../../../../macos/inspection/command/README.md#first-movement-outside-after-a-hold) separately checks pixels and action counts. The [Web test](../../../../../site/scripts/test-contact-consumer.mjs) checks both side limits, return and hit testing with simulated pointer events.

The [spring check](../../../../../scripts/check-button-load.mjs) also scores the 564 stamped press and 726 stamped release widths, excluding the unstamped endpoints. Across these 1,290 frames the predicted width had 0.951 pt mean absolute error against SwiftUI. Across all 10,105 samples from taps, holds and exits, Rust and Web differed by at most 0.000000477 pt. This comparison covers the plate motion alone.

The desktop cutoffs are Glassloom feedback choices. The recordings include intermediate input and do not determine the exact SwiftUI threshold or prove behavior on physical devices. The desktop action target stays fixed. Web retains native click handling.

## Repeat

Run each capture on a Mac with Xcode and the simulator runtime installed. For each output folder replace `RUN` with its path.

```sh
./scripts/compare-touch --button-exits iPhone
./scripts/compare-touch --button-exits iPad
python3 scripts/measure-button-press.py RUN/light --button-exits
python3 scripts/measure-button-press.py RUN/dark --button-exits
python3 -m unittest discover -s scripts -p 'test_button_press.py'
./scripts/check-springs
```

The [desktop replay commands](../drag/README.md#repeat) run both the 96 original and 32 follow-up gestures.

# Slider binding changes around lift

[SwiftUI observations](traces.json) · December 27, 2026 · Xcode 27.3 (27C47) · iPhone 17 on iOS 27.3 and iPad A16 on iPadOS 27.3 (24C64). Both simulators used portrait orientation, Light and Dark appearances, and standard motion, transparency and contrast.

The [XCTest study](../../../../reference/interaction/TouchTests.swift) grips the [252 pt slider](../../../../reference/interaction/Controls.swift), holds for half a second, drags 66 pt and lifts immediately. Each appearance includes a right and left stroke at requested speeds of 120 and 320 pt/s. Those speeds are XCTest settings.

Compare the [full slider replay from touch-down](scrubbing.md), [Metal interruptions during travel](metal.md), [thumb and rail hits](edge/README.md), [picker and switch readings](controls.md) [short switch drags before and after the fix](switch/README.md) and [eight to ten point switch movements](boundary/README.md). The [spring benchmark](../../../performance/springs/slider/README.md) isolates the cost of evaluating the response.

## When the last point appeared

All four XCTest runs passed. Across 16 strokes, the fixture logged 385 delivered events, 17 additional coalesced positions and 226 display-link callbacks around lift. The binding differed between successive dispatches 268 times. No move or up event showed a different value immediately after UIKit returned than immediately before dispatch.

The final delivered move covered one point in every stroke. In seven strokes the binding included that point before the up event. In the other nine, the binding still matched the last move reading at lift. It included the point by the second display-link callback after lift.

| Final point visible in the binding | Strokes | Host gap | Callbacks in gap | First changed callback after up |
| --- | ---: | ---: | ---: | ---: |
| Before up dispatch | 7 | 15.97–27.31 ms | 1 per stroke | 46.04–52.38 ms |
| After up dispatch | 9 | 0.09–0.17 ms | 0 | 11.56–12.44 ms |

The host gap runs from the reading after the last move to the reading before up. The two clocks gave different information. On the iPad Dark return at 120 pt/s, the final move and up shared a touch timestamp, yet 27.31 ms separated their host readings. A callback in between had already observed the final point. On the iPhone Dark forward stroke at 120 pt/s the touch timestamps differed by only 0.028 ms, and the host gap was 0.17 ms. The point appeared after up. Both final packets contained two positions. This small sample establishes neither a timing threshold nor a cause.

## Reading a stroke

The [fixture](../../../../reference/interaction/TouchApp.swift) reads the binding before and after UIKit dispatch, without sending new events or invalidating the view. Times are in milliseconds relative to the touch timestamp of the initial down event, except for the two release probes.

- The first row in `contacts` is down and the last is up. Each intervening row is a delivered move. `timestampMs` is touch time. `deliveredMs` is the host clock reading after UIKit returned and the fixture read the binding.
- Each `beforeDispatch` row corresponds to one `contacts` row. It records the host clock reading immediately before sampling the binding, the fraction, the editing flag and the number of positions in the packet.
- `coalesced` holds the extra positions indexed by their zero-based destination row. They have no independent binding or delivery time.
- `frames` records the binding during display-link callbacks from 120 ms before the up reading through the first callback at least 100 ms afterward. A callback observes model state. It cannot identify which thumb position reached the display.
- `after100` and `after600` are the existing release probes. Their elapsed times start just after the up event's marker update. Use the actual recorded intervals.

Both simulators ran concurrently on the same Mac. Event grouping and callback scheduling can vary. These readings cannot establish hardware latency, physical touch behavior or frame rate.

## Repeat

With the [simulator setup](../../../../docs/integration.md#compare-tab-motion-on-mac) and OS 27.3 available, run the [study](../../../../scripts/compare-touch) and [exporter](../../../../scripts/summary-slider-handoff.py) from the repository root.

```sh
mkdir -p target/handoff/apple
out=target/handoff/apple
scripts/compare-touch --study iPhone > "$out/phone.log" & phone_pid=$!
scripts/compare-touch --study iPad > "$out/tablet.log" & tablet_pid=$!
wait "$phone_pid" && wait "$tablet_pid"
phone=$(sed -n 's/^Exploratory SwiftUI captures: //p' "$out/phone.log")
tablet=$(sed -n 's/^Exploratory SwiftUI captures: //p' "$out/tablet.log")
python3 scripts/summary-slider-handoff.py "$phone" "$tablet" > "$out/traces.json"
python3 scripts/summary-slider-handoff.py --check "$out/traces.json"
```

To validate the observations and reproduce the timing ranges on any platform with Python 3.9 or later, run `python3 scripts/summary-slider-handoff.py --check evidence/macos/inspection/handoff/traces.json`.

# Touching a second tab while the lens is moving

The Rust motion model replayed 32 [delivered XCTest paths](contacts.txt) from the [SwiftUI turn study](../README.md). Each appearance has six reversals and two continuing strokes on each simulator, iPhone 17 with iOS 27.3 and iPad (A16) with iPadOS 27.3, build 24C64. The comparisons use the original light and dark crops with standard motion, transparency and contrast. Each check identifies one matched [iPhone](../iPhone-turns.json) or [iPad](../iPad-turns.json) frame by appearance, gesture, phase, packet and delivery time.

During a switch, the center now joins the moving grip over about 120 ms for a 36 pt slot or 180 ms for a 54 pt slot. The approach ends at the grip's speed. The trailing edge can still shrink after the center has caught up. These are calibration measurements of horizontal bounds in points, from `99d33ee45` to the size-scaled approach.

| Matched frames | Count | Mean absolute center error | Mean absolute width error |
| --- | ---: | ---: | ---: |
| Press | 138 | 19.046 → 8.017 | 3.449 → 2.999 |
| Drag | 443 | 15.257 → 5.443 | 7.795 → 6.632 |
| iPad reversals | 183 | 19.233 → 4.734 | 6.974 → 6.410 |
| iPhone reversals | 184 | 10.670 → 6.137 | 5.880 → 5.880 |
| iPad continuations | 39 | 17.573 → 6.305 | 23.944 → 13.379 |
| iPhone continuations | 37 | 15.957 → 4.585 | 4.358 → 4.358 |
| Release | 186 | 2.275 → 1.865 | 4.061 → 4.134 |

The four device rows partition the drag row. Release width worsened slightly on the tablet, from 4.236 to 4.402 pt. The separate [five-study release replay](../../release-replay.json) retained identical bounds for all 1,944 observations in 216 gestures. The movie reader could match only 186 of 288 requested release frames in the turn study. These comparisons exclude unmatched frames, physical input, rendering cost, pixel fidelity and display latency.

Run from the repository root after preparing the current GPUI checkout. The command instruments disposable Git archives and compares committed revisions.

```sh
python3 scripts/check-tab-releases --turns 99d33ee45 HEAD
```

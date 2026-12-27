# Slider thumb boundary

[Two Metal replays](replays.json) · December 27, 2026 · macOS 27.3.1 · Apple M2 Max · 2× · Light appearance · standard motion, transparency and contrast.

The [timeline fixture](../../../../../reference/inspection/timeline.rs) centers a 20 pt thumb at x = 180 on a 252 pt rail. The [hit test](../../../../../crates/glassloom/src/touch.rs) includes the left edge and excludes the right edge. A contact at x = 189 grips the thumb. At x = 190 it hits the rail. Lifting the glass can enlarge the thumb after that decision.

Only the initial x coordinate differs between the two contact streams. Both move to x = 222 after 500 ms of synthetic contact time, move to x = 232 another 33 ms later and lift at that same timestamp. The table shows measured thumb center positions in logical points.

| Case | First move | Lift | First glide frame | Rest | Value callbacks |
| --- | ---: | ---: | ---: | ---: | ---: |
| `pickup-inside` | [203](images/pickup-inside-drag.png) | [213](images/pickup-inside-lift.png) | [225.5](images/pickup-inside-glide.png) | [233](images/pickup-inside-final.png) | 4 |
| `pickup-edge` | [222](images/pickup-edge-drag.png) | [232](images/pickup-edge-lift.png) | None | [232](images/pickup-edge-final.png) | 2 |

The inside grip uses 10 pt of pickup before changing the binding. Its edit stays open through the first glide frame, sampled between 104.77 and 109.35 ms after lift. The rail contact follows the absolute finger position and ends the edit at lift. Both cases emitted one editing start and one end.

All 124 checks passed. Independent decoding of the 13 frame references confirmed all four final cap regions. The largest difference between the rendered center and the binding position was 0.058 pt. The runs share the [initial frame](images/initial.png), leaving 12 unique PNGs.

These synthetic contacts exercise the Glassloom boundary rule in a hidden GPUI window with simulated activation. The same edge positions remain unverified against SwiftUI and physical touch hardware.

## Verify

Run the portable receipt checks from the repository root with Python 3.

```sh
python3 scripts/check-inspect-captures.py evidence/macos/inspection/handoff/edge/replays.json
```

For a fresh capture on a logged-in Mac with Metal and standard motion, run `python3 scripts/inspect-macos.py suite native/timeline --capture frames`. Compare the recorded sample interval when checking glide positions across runs.

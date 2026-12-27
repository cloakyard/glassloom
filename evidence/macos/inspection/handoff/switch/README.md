# Short switch drags

[Before and after replays](replays.json) · December 27, 2026 · macOS 27.3.1 · Apple M2 Max · 2× · Light appearance · standard motion, transparency and contrast.

The [SwiftUI study](../controls.md#matching-the-short-switch-drag) recorded four 10 pt rightward drags on iPhone 17 and iPad A16 simulators. Each contact started 12 pt left of center and ended 2 pt left. The binding was still off immediately after UIKit handled lift. The first follow-up, 105–110 ms later, showed on.

The [Glassloom replay](../../../../../reference/inspection/scenes.rs) matched those endpoints and 500 ms holds before and after movement. It sent one synthetic move through GPUI’s macOS recognizer in a hidden Metal window. All three cases crossed the 8 pt drag threshold. The leftward and return paths are Glassloom regression tests. A [later SwiftUI study](../boundary/README.md) measured the leftward path too. The return still lacks a matched reference.

| Scenario | Contact x in points | Original preview x | Updated preview x | Updated value after lift | Value callbacks |
| --- | --- | ---: | ---: | --- | ---: |
| `touch-short` | 168 → 178 | 171 | 189.10 | Off → On | 1 |
| `touch-short-return` | 168 → 178 → 168 | 171 → 171 | 189.10 → 170.90 | Off → Off | 0 |
| `touch-short-left` | 192 → 182 | 189 | 170.90 | On → Off | 1 |

The switch center is at x = 180 pt. The original code compared the finger to that center, leaving the [held lens](images/held-off.png) in place. The [updated switch](../../../../../crates/glassloom/src/switch.rs) preserves the 3 pt offset between the grip and thumb center. At x = 178 the implied thumb center reaches 181 pt. That selects the [right preview](images/after-short-preview.png). Returning to x = 168 [moves the lens back](images/after-short-return-return.png) and leaves the [original pixels](images/rest-off.png) intact after release.

Both runs captured 23 frames. The original failed 17 of 174 checks. The updated run passed all 174. All 14 held lens positions across both runs were also checked against the visible span at y = 87 pt in the PNGs. The midpoint was within 0.10 pt of the reported lens center. The 46 frames share 16 distinct images.

Glassloom keeps the old binding through preview and commits during release dispatch. The forward result agrees with the SwiftUI follow-up. The readings cannot establish identical commit timing, gesture classification or lens appearance. The hidden window uses simulated activation and an explicit draw for each step.

## Verify

The [portable checker](../../../../../scripts/check-inspect-captures.py) checks the original failures, input sequence, lens centers, callback counts, matching resting images, hashes and dimensions.

```sh
python3 scripts/check-inspect-captures.py evidence/macos/inspection/handoff/switch/replays.json
```

On a logged-in Mac with Metal, run the current switch suite with `python3 scripts/inspect-macos.py suite native/soundings --capture frames` and compare the three named scenarios.

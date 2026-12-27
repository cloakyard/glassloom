# Switch drags that bring the thumb to center

**Both 9 pt drags now toggle once on lift.** The [earlier 10 pt drags](../switch/README.md) moved the implied thumb center past the midpoint. Here the grip starts 3 pt from the thumb center. Moving the finger 9 pt inward puts the implied thumb center exactly at x = 180 pt from either side.

| Scenario | Contact x in points | Original preview x | Updated preview x | Original result | Updated result |
| --- | --- | ---: | ---: | --- | --- |
| `touch-short-tie` | 168 → 177 | 189.10 | [189.10](images/after-short-tie-preview.png) | Off → On | Off → On |
| `touch-short-tie-left` | 192 → 183 | [189.00](images/held-on.png) | [170.91](images/after-short-tie-left-preview.png) | Stayed on | On → Off |

The [SwiftUI boundary study](../boundary/README.md) observed both 9 pt drags toggle on iPhone 17 with iOS 27.3 and iPad A16 with iPadOS 27.3 in Simulator. The binding still showed the original value just after UIKit handled lift and the opposite value at the first follow-up. These observations establish the outcome for those paths. SwiftUI’s exact threshold, preview geometry and commit timing remain unverified.

The [Glassloom replays](replays.json) ran on December 27, 2026 on macOS 27.3.1 with an Apple M2 Max at 2× in Light appearance with standard motion, transparency and contrast. Each replay sent a single synthetic move through GPUI’s macOS recognizer with 500 ms holds on both sides of the move. A hidden Metal window rendered the frames with simulated activation.

The original [switch](../../../../../crates/glassloom/src/switch.rs) favored the on state at equality. Seven of 106 checks failed on the leftward stroke. All 106 now pass. In both updated replays the binding stays unchanged through preview, changes once at release and matches the resting pixels of the opposite state. Each revision captured 14 frames. The archive stores 13 distinct PNGs.

Verify the archive from the repository root. The second command replays the live suite on macOS.

```sh
python3 scripts/check-inspect-captures.py evidence/macos/inspection/handoff/midpoint/replays.json
python3 scripts/inspect-macos.py suite native/soundings --capture frames
```

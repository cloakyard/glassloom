# Dragging a desktop tab during a pause

The [shared tab lens](../../../../crates/glassloom/src/navigation/lens.rs) follows horizontal touch movement. A small vertical shift keeps the latest lift point while the existing frame clock advances pressure, stretch and spring travel. Pointer feedback still updates its speed on every packet. A zero-duration lens steps between destinations, including the return to the selected tab when the finger leaves the row.

## Two layouts on Metal

The [hidden GPUI replay](results.json) compares the lens from `df62a9085` and `6b2ec1168` in the same checkout. Each revision ran four synthetic touch gestures over each of the flat tab bar and dock on macOS 27.3.1, Apple M2 Max, Metal, dark appearance, 2×.

After dragging from Today to Notes, each gesture sent 120 one-point vertical moves at fixed x, 120 horizontal moves within Notes, then a crossing to Map and back before the next paint. Exact repeats would be discarded by touch routing, so each input changes at least one coordinate. Endings covered a release over Notes, a reversal to Today, cancellation and a release after switching the lens to zero duration. The last case uses the public lens setting during the drag. System Reduce Motion stays off.

| Work inside the eight bursts | Earlier | Revised |
| --- | ---: | ---: |
| Routed moves | 1,936 | 1,936 |
| Calls to `Motion::track` | 1,936 | 978 |
| Calls to `cx.notify` from the lens | 1,936 | 738 |
| Notifications on destination crossings | 16 | 16 |

Both live duration changes refreshed tracking on the next move. All 734 checks per revision passed. The selected destination and callback count matched at every checkpoint, and all eight final RGBA images matched by digest. GPUI can batch notifications into a single paint. These counts measure input work, without estimating frames saved, elapsed time or hardware performance.

## Continuous movement

A [second comparison](contacts.json) ran the movement handler on 216 archived [SwiftUI XCTest contacts](../../../interaction/apple-27/tabs/README.md) from the iOS and iPadOS 27.3 simulators. The two revisions agreed on all 5,794 samples of follower center, width, speed, stretch and first movement time and all 1,944 release bounds. Both requested 5,767 updates on these strokes. The measured savings above apply to drift and stepped previews. This comparison checks Rust behavior across revisions. Visual agreement with Apple during every moving frame remains unverified.

## Reproduce

Run in a prepared checkout containing both commits. The live replay needs macOS, GPUI and Pillow. The saved Metal report can be checked offline.

```sh
set -e
study=evidence/performance/tab-lens/drag-hold
python3 "$study/replay.py" --check
python3 "$study/replay.py"
python3 "$study/contacts.py" | diff -u "$study/contacts.json" -
cargo test --locked -p glassloom --lib navigation::
```

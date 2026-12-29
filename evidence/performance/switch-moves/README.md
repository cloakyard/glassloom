# Switch motion during repeated input

[GlassSwitch](../../../crates/glassloom/src/switch.rs) stores which side the thumb is moving toward. A captured pointer or touch can now stay on that side without another mutable state update or clock read. The first pointer movement still turns a click into a drag, even if it stays on the starting side. A change of direction across the midpoint immediately retargets the thumb. Active-window, focus and button checks run before a held sample can be skipped. The existing spring keeps running on its frame clock.

## Paired replay

The [recorded comparison](results.json) used macOS 27.3.1 (26C91), Apple M2 Max, Metal, a 360 × 200 pt hidden window at 2×, dark appearance and standard motion and contrast. Activation, mouse and touch were simulated through the native inspector. Only the switch source differed between builds.

Each input committed once and reversed once in separate runs. After the initial drag, each side received 120 moves at a fixed x with alternating y, followed by 120 moves varying both axes and returning to the original lift point. The two reversal runs each added a crossing and a second set of moves.

| Measured input | Moves | Switch state updates before → after | Switch notifications before → after |
| --- | ---: | ---: | ---: |
| Fixed x | 720 | 720 → 0 | 0 → 0 |
| Varying x within one side | 720 | 720 → 0 | 0 → 0 |
| Crossing back | 2 | 2 → 2 | 2 → 2 |
| Total | 1,442 | 1,442 → 2 | 2 → 2 |

All 36 checkpoints matched for the value and cumulative callback count. The host received one change on each committed lift and none on either reversal. The final RGBA bytes matched between revisions for all four scenarios. The [shared replay harness](../drag_replay.py) also reproduced the [slider report](../slider-moves/results.json) byte for byte.

The counters cover calls to `State::track` and switch notifications during the injected moves only. Each tracked move entered one GPUI switch entity update. Press, initial drag, release, host notifications and painting are outside the counts. These results measure avoided work. Display timing, physical touch and visual parity on other platforms remain unverified by this comparison.

The ordinary Soundings suite also passed all 55 scenarios and 3,110 checks per build. Both runs agreed at 402 value and callback checkpoints, including cancellation, focus transfer, host changes and disabled drags.

## Reproduce

Regrade the saved results with Python 3.

```sh
python3 evidence/performance/switch-moves/replay.py --check
```

For a fresh comparison use macOS with Metal, Pillow, the [native inspector environment](../../../docs/agent-inspection.md) and Git history containing `d35792268` and `ca2049ed6`. The script locks the inspector cache and restores the staged sources after each comparison. Pixel hashes can vary by display settings.

```sh
python3 evidence/performance/switch-moves/replay.py
cargo test --locked -p glassloom --lib switch
python3 scripts/inspect-macos.py suite native/soundings --capture failure
```

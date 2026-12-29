# Quiet slider holds and single-update drags

The [shared desktop slider](../../../crates/glassloom/src/slider_control.rs) now updates thumb motion and the value in the same GPUI entity update. A mouse moving vertically over the same horizontal position can skip the update after checking for lost focus and a released button. Touch still processes the timestamp so pickup and momentum can detect a hold or a reset clock. A [two-point movement](../../../crates/glassloom/src/slider.rs) within the same step still stretches the thumb. Reduce Motion retains the grip without accumulating stretch.

## Paired replay

The [replay](replay.py) sent 246 mouse moves and 246 simulated touch moves through the GPUI inspector on macOS 27.3.1 (26C91), Apple M2 Max, Metal, Dark, 2×, standard motion and contrast. It used the 360 × 200 pt Strength window with simulated activation. The two builds used the same host, inspection patches and renderer. Only the three slider and value range sources came from the revisions under test.

| Input across both drags | Moves | Slider entity updates before → after | Slider notifications before → after |
| --- | ---: | ---: | ---: |
| Crossing to a new stop | 4 | 8 → 4 | 8 → 4 |
| Mouse, fixed x | 240 | 480 → 0 | 240 → 0 |
| Touch, fixed x | 240 | 480 → 240 | 240 → 0 |
| Moving 2 pt and returning within a stop | 8 | 16 → 8 | 8 → 8 |
| Total | 492 | 984 → 252 | 496 → 12 |

Each burst crosses to a new stop, alternates y for 120 samples at that x, then moves 2 pt right and back. The second burst returns to the original stop. [Both builds](results.json) matched at all 18 checkpoints for the value and cumulative callback count. The final RGBA images matched exactly for both inputs. The mouse path returned to 50 after two changes and the touch path after three.

Counts measure calls during those bursts only. GPUI can combine multiple notifications into one paint. The replay excludes host notifications, ongoing spring frames and display timing. It cannot establish physical touch behavior or a frame-rate gain.

## Reproduce

With Python 3, regrade the recorded counts and comparisons offline.

```sh
python3 evidence/performance/slider-moves/replay.py --check
```

For fresh work counts, use the [native inspector environment](../../../docs/agent-inspection.md) on macOS with Pillow, Metal and Git history containing `250e72321` and `4595574e6`. The script locks the inspector cache, stages its counters and extra inputs there and restores the normal staged sources on exit. Each run compares its two builds on the same display settings. Different settings can change the final pixel hash.

```sh
python3 evidence/performance/slider-moves/replay.py
cargo test --locked -p glassloom --lib slider
python3 scripts/inspect-macos.py suite native/strength --capture failure --jobs 2
python3 scripts/inspect-macos.py suite native/timeline --capture failure --jobs 2
```

The unmodified inspector passed all 31 Strength cases and 30 Timeline cases. These cover loss of focus, keyboard takeover, rollback, relocation, pickup, stepped tracking, reduced motion, re-gripping a moving thumb and restoring a host correction.

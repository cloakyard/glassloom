# Segmented picker and toolbar motion cost

The [pair motion code](../../../crates/glassloom/src/pair_motion.rs) handles spring retargeting and the shared picker capsule. This replay compares `81e88634c` with `d16b59433`. **All 4,096 commands matched bit for bit** on logical target, presented position, velocity and launch velocity. The replay isolates scalar CPU work. Window layout, platform preference lookup, rendering and input latency are outside its scope.

## Time per operation

The December 28, 2026 run used Rust 1.101.0 with optimization on an Apple M2 Max running macOS 27.3.1 (26C91). Other release checks ran concurrently. Each time column is the median of 12 rounds in nanoseconds. The ratio is the median of the 12 paired before/after ratios.

| Operation | Before, ns | Revised, ns | Paired ratio | Faster rounds |
| --- | ---: | ---: | ---: | ---: |
| direct | 25.93 | 1.15 | 21.30× | 12/12 |
| repeat | 23.95 | 0.64 | 36.35× | 12/12 |
| alternate | 24.56 | 25.78 | 0.98× | 3/12 |
| reduced | 95.78 | 51.43 | 1.86× | 12/12 |

Skipping the clock and launch calculation helped direct drag placement. Repeating the destination of a running spring also avoids the clock. Changing the destination every time still requires the clock and was slightly slower here. Concurrent activity and the small absolute difference limit interpretation of that result.

## Reproduce

From a Git checkout containing both commits, the first command summarizes [saved samples](paired.csv). The second compiles the [replay](bench.rs) in a temporary directory, checks motion state, writes fresh samples and prints their summary.

```sh
python3 evidence/performance/pair-motion/run.py
python3 evidence/performance/pair-motion/run.py /tmp/glassloom-pair-motion.csv
```

[The runner](run.py) reads both pair modules from Git and confirms that the spring source is identical. It appends one private-state probe per module and uses an equivalent transparent pixel wrapper, a supplied motion preference and a frame request trap. No GPUI window or simulator is needed.

Each case starts with a requested move from 0 to 80 points. The correctness pass samples 1,024 commands per case at 12, 16 and 20 ms in rotation, except for the repeated target whose elapsed time increases by 0.5 ms per sample. It also checks exact landing and zero speed for direct and reduced motion.

- **direct** moves in quarter-point steps from 0 through 63.75. Timing compares the picker's previous `set_target` plus `finish` with `place`.
- **repeat** times only `set_target(80)` while the spring is in progress.
- **alternate** times only `set_target` alternating between 16 and 80, without a paint between commands.
- **reduced** alternates those targets and reads `gap` with Reduce Motion enabled on every command.

Timing uses the real Rust clock, with the mutable motion passed through `black_box` per operation. After two warm-up rounds, each measured round interleaves 32 before/after batch pairs. The leading revision switches each batch and each round. Each batch repeats the 1,024 inputs 32 times. The CSV records the median batch time per operation on each side.

# CPU work during a button press

The Rust button now computes only the visible height when a finger presses a resting face. Lift from rest grows monotonically, so once it rounds to full height in the renderer it stays there until another event. At that event the controller still calculates its unrounded position and velocity from the input timestamp. A press that catches a moving face uses the full response throughout.

## Controller cost

On December 28, 2026 the [optimized Rust benchmark](cpu.rs) ran locally on an Apple M2 Max with macOS 27.3.1 (26C91) and rustc 1.101.0. Each pair used the same synthetic 120 Hz clock, 24,000 sequences per implementation, alternating which one ran first. After two warm-up pairs the [20 measured pairs](cpu.txt) gave the following medians.

| Input | Before, ns per sequence | After, ns per sequence | Reduction |
| --- | ---: | ---: | ---: |
| Press from rest until idle | 471.90 | 315.57 | 33.1% |
| Press, lift and catch twice, then hold | 1,375.46 | 1,322.96 | 3.8% |

The two re-grips start 1.2 ms after release at ticks 9 and 15. Each result line gives the re-grip flag, the two times and both accumulated widths. All pairs produced equal sums. This isolates CPU work in the controller. It excludes rendering, event delivery and display latency. The Metal frame budgets still need a separate measurement.

## Motion guard

[Replaying the input clocks](press.json) for 324 archived and fresh SwiftUI sequences at 60 and 120 Hz matched every one of 117,288 scheduled ticks and 1,368 input transitions between the two Rust builds. Another 2,534 ticks and 38 transitions covered scripted cases. The check compares painted f32 values, internal f64 position and velocity, and the number of requested updates. The [latest simulator run](../../interaction/apple-27/buttons/retaps/holdout/README.md) also measures the remaining differences from SwiftUI.

Run from the repository root with Git history available. The first command rebuilds the motion comparison. The second group measures elapsed CPU work on your host.

```sh
d=evidence/performance/button-lift
python3 "$d/measure.py" --before f5c04fff8 --after aaa219f8e --include-holdout
work=$(mktemp -d)
cp "$d/cpu.rs" "$work/"
git show f5c04fff8:crates/glassloom/src/button/pressure.rs > "$work/old.rs"
git show aaa219f8e:crates/glassloom/src/button/pressure.rs > "$work/new.rs"
git show aaa219f8e:crates/glassloom/src/spring.rs > "$work/spring.rs"
rustc --edition 2024 -O "$work/cpu.rs" -o "$work/cpu"
"$work/cpu"
```

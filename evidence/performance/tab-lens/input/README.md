# Rust tab movement during touch

Each input packet used to sample the follower spring to decide if a drag was restarting, then solve the same position and velocity again to set the next target. The [follower](../../../../crates/glassloom/src/navigation/elasticity.rs) now makes both decisions from the same sample. When one movement changes width and direction together, the [lens](../../../../crates/glassloom/src/navigation/lens.rs) also shares its incoming stretch between both calculations. Neither result is retained across input packets.

The [paired replay](results.json) used 216 XCTest contacts from the [SwiftUI tab recordings](../../../interaction/apple-27/tabs/README.md) on iOS and iPadOS 27.3 simulators in light and dark appearances. It compared `9840fc919` with `88091f5b7`.

| Work inside the move handler | Earlier | Revised | Reduction |
| --- | ---: | ---: | ---: |
| Positive-time spring evaluations | 14,114 | 8,499 | 39.8% |
| Stretch evaluations | 8,499 | 5,615 | 33.9% |

All **5,794 movement records** matched in follower center, width, signed speed, incoming stretch and the first movement timestamp. All **1,944 release records** matched in analytical lens bounds. The measurements check Rust state across revisions. They do not measure pixels, elapsed time or agreement with SwiftUI's visible motion.

## Reproduce

From a prepared checkout containing both commits, the [counter](measure.py) links the GPUI dependency and compiles each numerical controller in a temporary folder. It wraps only the movement calls in the [existing replay](../../../interaction/apple-27/tabs/trajectory/gpui/replay.rs). The extra observations after each movement run with counters disabled. The report lists counts in earlier and revised order and a SHA-256 digest of the matched output for each study.

```sh
set -e
study=evidence/performance/tab-lens/input
python3 "$study/measure.py" | diff -u "$study/results.json" -
cargo test --locked -p glassloom --lib navigation::
```

The Rust tests also exercise same-time turns, a restart after settling, a cancelled drag caught over unequal labels, zero-duration motion and mouse input.

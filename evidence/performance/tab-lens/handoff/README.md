# Sharing a tab's pressure at lift

The Rust [tab controller](../../../../crates/glassloom/src/navigation/lens.rs) now solves the incoming spring once when a press branches into separate returns for height, width and backing. The last held frame can reuse the same position and velocity if the two timestamps agree. A short tap still has a later turn, and a re-grip can carry different velocities in each layer. Those samples stay independent.

The [paired replay](results.json) compared `be50a4695` with `738bd8dc2` on 216 archived [SwiftUI tab gestures](../../../interaction/apple-27/tabs/README.md). XCTest supplied the touch inputs on iPhone 17 and iPad (A16) simulators running iOS and iPadOS 27.3 in light and dark appearances.

| Inside the touch release handler | Before | After | Reduction |
| --- | ---: | ---: | ---: |
| Positive-time spring evaluations | 1,184 | 624 | 47.3% |
| Of those, rising pressure evaluations | 776 | 216 | 72.2% |

The [counter](measure.py) wraps only the call to `Motion::finish` in the [recorded input replay](../../../interaction/apple-27/tabs/trajectory/gpui/replay.rs). Across all 216 releases and 1,944 subsequent samples, the following values matched bit for bit.

* Full-precision position and velocity for each active pressure layer and the signed travel speed
* Tab slot, optical bounds, lift, stretch, strain, flattening, lean and coast
* Backing displacement and size using the first slot as a fixed test rectangle

The archived releases are single contacts. Rust unit tests cover separate histories on re-grip, cancellation, unpainted turns, short taps and sleeping holds. These are analytical controller checks. They do not measure elapsed time, presented pixels or error against the SwiftUI movies.

## Reproduce

Run in a prepared checkout containing both commits. The counter links the local GPUI dependency, builds temporary instrumented copies of the controllers and fails if the paired samples differ. It records counts in earlier and revised order and a SHA-256 digest for each study. Exact floating-point digests can depend on the target math library.

```sh
set -e
study=evidence/performance/tab-lens/handoff
python3 "$study/measure.py" | diff -u "$study/results.json" -
cargo test --locked -p glassloom --lib navigation::lens
```

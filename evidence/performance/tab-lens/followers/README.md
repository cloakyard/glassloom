# Tab follower work during a drag

The [shared response](../../../../crates/glassloom/src/navigation/elasticity.rs) now prepares its spring and rounded settling time when the period changes. The center, width and backing pull each retain their own time origin, position and velocity. A turn still samples the old curve before applying the new period. Each follower grew from 64 to 96 bytes on this Mac, adding 96 bytes for three followers in one bar. There are no new heap allocations.

## Paired CPU replay

The [driver](bench.rs) compared `c42ee5a58` and `efbe7e0a9` in a single optimized Rust process per run on an Apple M2 Max, macOS 27.3.1 (26C91), Rust 1.101.0. Inputs were 216 archived [XCTest tab contacts](../../../interaction/apple-27/tabs/README.md) in both appearances on iPhone 17 and iPad (A16) simulators running iOS and iPadOS 27.3. Each pass processes 5,794 move packets. The [controller replay](run.rs) includes setting up a contact and tracking its movements. The second workload also queries the held bounds 8,333,333 ns after each movement, without advancing the next input timestamp.

| Median ns per movement | Before | Revised | Median paired ratio |
| --- | ---: | ---: | ---: |
| [Input, first run](first.csv) | 81.68 | 78.33 | 1.038× |
| [Input, repeat](repeat.csv) | 80.40 | 77.77 | 1.037× |
| [With bounds, first run](first.csv) | 118.67 | 104.26 | 1.139× |
| [With bounds, repeat](repeat.csv) | 117.93 | 102.86 | 1.139× |

Both workloads alternate execution order, with two warmup pairs followed by 12 timed pairs of 32 passes each. The revised code was faster in every timed pair. CSV columns are workload, round, order in pair, version (0 earlier, 1 revised), move count and elapsed ns. Ratios divide earlier by revised time in each pair.

Before timing, the two versions matched bit for bit on **121,674 scalar outputs**. Each movement contributes one signed speed and the center and width positions and velocities projected at 0, 8.33, 16.67, 155 and 500 ms. These projections include uninterrupted continuation past subsequent packets. No pulls were active in those recordings. The Rust deadline test covers pull, changes of period, interruptions and zero duration.

The timed loop excludes parsing, release, painting, frame scheduling and GPU work. The projections are synthetic queries on recorded input. Timings describe this host and workload only. They do not measure visible latency, physical iPhone or iPad performance or agreement with SwiftUI pixels.

## Reproduce

The first command grades the saved pairs. The others use a checkout containing both commits with one built release GPUI library under the profile directory. Substitute the build's actual release directory if needed. The [script](measure.py) links the existing library, compiles both numerical controllers with `rustc -O` and removes temporary outputs.

```sh
study=evidence/performance/tab-lens/followers
python3 "$study/measure.py"
python3 "$study/measure.py" --check target/release
python3 "$study/measure.py" --time target/release
```

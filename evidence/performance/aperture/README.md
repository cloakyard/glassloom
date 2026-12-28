# Native Aperture movie scheduling

When the lens is stationary, a 30 fps movie can supply at most one new image for every four 120 Hz display ticks. The previous [Aperture example](../../../crates/glassloom/examples/aperture.rs) at `bcc9ab6a3` requested another full render on every tick while Whitewater was active, even when its image was still current.

The movie now asks for a wake at the next source frame or automatic material change, whichever comes first. At most one timer is pending. Changing scenes or starting automatic lens movement cancels it. During movement the lens still requests a frame on every display tick. Controls retain their own animation requests.

## Ten seconds with a stationary lens

| Source fps | Display Hz | Previous display polls | New scheduled draws | Reduction |
| ---: | ---: | ---: | ---: | ---: |
| 30 | 120 | 1,200 | 300 | 75% |
| 30 | 60 | 600 | 300 | 50% |
| 24 | 120 | 1,200 | 240 | 80% |
| 29.97 | 120 | 1,200 | 300 | 75% |
| 120 | 60 | 600 | 600 | 0% |

The Rust replay advances a virtual display clock for ten seconds. The previous column counts one poll per tick. The new column counts calls to the real movie scheduler at the first display opportunity at or after each deadline. The queue supplies synthetic single-pixel images. Each scheduled draw selected one image for upload. An independent integer clock checked the due source position at every display tick, including ticks the scheduler skipped. Computing positions from elapsed nanoseconds also avoids slipping one slot at exact boundaries such as 4.1 seconds at 30 fps.

Separate tests withhold the first decoded image, inject an early input render, jump ten seconds ahead with three queued images, and disconnect the decoder. An empty queue schedules a 16 ms retry. The next successful sample returns to the original timeline. The 1.5 fps test crosses the three-second material change between movie frames and verifies that a manual choice disables the automatic sequence.

## Reproduce

Run on a prepared Mac from the repository root.

```sh
cargo test --locked -p glassloom --example aperture -- --nocapture
```

All three tests passed on macOS 27.3.1 (26C91), Apple silicon, Rust 1.101.0. The counts describe scheduling opportunities with a ready decoder and no other movement. No window or video recording was used. Actual task wake times, decoder throughput, physical input, GPU submissions, frame latency, power use and playback on other operating systems remain unmeasured in this replay.

## Release windows with ocean footage

Two trials with a stationary lens and automatic material changes used **378 and 379 view renders**, down from 840 in each baseline trial. Between changes the count dropped from 120 to 30 per second. The material picker and lens continued to animate at each transition. With automatic lens travel enabled, the view rendered 840 times, compared with 838 before.

| Measured second | Material | Fixed lens before, both orders | Fixed after, first | Fixed after, reverse |
| --- | --- | ---: | ---: | ---: |
| 1–2 | Clear | 120 | 30 | 30 |
| 2–3 | Clear | 120 | 30 | 30 |
| 3–4 | Regular transition | 120 | 85 | 85 |
| 4–5 | Regular | 120 | 30 | 30 |
| 5–6 | Frosted transition | 120 | 84 | 85 |
| 6–7 | Frosted | 120 | 30 | 30 |
| 7–8 | Clear transition | 120 | 89 | 89 |

All six focused windows reached every source-clock slot from 31 through 240 inclusive. The [counter](instrument.py) reads the selected slot and state in the actual GPUI render method. It excludes the first second of each launch. A slot records how far playback advanced. It cannot identify a decoded JPEG, count GPU submissions or establish when an image reached the screen. Browser checks ran in parallel.

The 1280 × 720 pt windows ran at 2× on an M2 Max with a 120 Hz display and macOS 27.3.1. Both builds used the same Metal planner at `8baffcf65`. The comparison changes only the example between `bcc9ab6a3` and `1ddf0c41f`. The subsequent empty-queue retry test at `0cc2aecae` passed on macOS and Linux ARM64. A pointer redraw can reuse an outstanding retry until its deadline. Once an image is ready, the original clock takes precedence.

Run `python3 evidence/performance/aperture/check.py` to check the [archived counters](renders). For new runs, prepare a [30 fps JPEG sequence](../../../docs/aperture.md) and set `GLASSLOOM_SURF` to its directory. Use a fresh working directory on a Mac with a 120 Hz display and leave the app in front. The harness writes counters only.

```sh
set -eu
study="$PWD/evidence/performance/aperture"
work="$(mktemp -d)"
mkdir "$work/repo"
git archive bcc9ab6a3 Cargo.toml Cargo.lock LICENSE artwork build.rs crates patches ports reference rust-toolchain.toml scripts shaders src | tar xf - -C "$work/repo"
git show 8baffcf65:patches/glass_region.rs > "$work/repo/patches/glass_region.rs"
export CARGO_TARGET_DIR="$work/cargo" CARGO_BUILD_BUILD_DIR="$work/cargo"
export GLASS_DEPS_DIR="$work/repo/.deps" CARGO_INCREMENTAL=0
(cd "$work/repo" && ./scripts/prepare)
file=crates/glassloom/examples/aperture.rs
for build in before after
do
  revision=bcc9ab6a3
  if [ "$build" = after ]; then revision=1ddf0c41f; fi
  git show "$revision:$file" | python3 "$study/instrument.py" > "$work/repo/$file"
  (cd "$work/repo" && cargo build --locked --release -p glassloom --example aperture)
  cp "$work/cargo/release/examples/aperture" "$work/$build"
done
python3 "$study/check.py" "$work/results" --capture "$work/before" "$work/after" "$GLASSLOOM_SURF"
(cd "$work/repo" && cargo clean --target-dir "$work/cargo")
```

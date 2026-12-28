# Reusing stepper arrows

On an M2 Max running macOS 27.3.1, preparing both arrows for a stationary stepper fell from 4.72 µs to 0.096 µs. This measures CPU path preparation alone. It excludes input, layout, rasterization and display latency.

| Layout | Rebuild both paths, median ns | Reuse when stationary, median ns |
| --- | ---: | ---: |
| Fixed | 4,719.90 | 96.26 |
| Move one point every fourth paint | 4,752.42 | 2,478.51 |
| Move every paint | 4,710.13 | 4,686.42 |

The [release benchmark](bench.rs) alternated execution order over [12 pairs](paired.csv) per layout after one warmup pair. Each sample prepared and consumed 20,000 pairs of paths. The moving results are close enough to treat as neutral.

The first paint and each move build directly. A repeat of the same layout can retain one pair per live stepper. Reuse requires identical bounds, glyph scale and both offsets. The painter still applies the current ink and state, and skips fills with zero opacity. There is no shared cache across windows.

The [Mac replay](../../verification/stepper-relocation/README.md) compared all 238 encoded frames before and after both paint changes. [Linux](../../verification/stepper-linux-move/README.md) compared 28 window captures. All matched their respective baselines.

## Reproduce on macOS

Run from this checkout. The isolated example imports the production path builder and cache.

```sh
set -eu
work="$(mktemp -d)"
mkdir "$work/repo"
git archive HEAD Cargo.toml Cargo.lock LICENSE artwork build.rs crates patches ports reference rust-toolchain.toml scripts shaders src | tar xf - -C "$work/repo"
mkdir -p "$work/repo/examples"
cp evidence/performance/stepper-arrows/bench.rs "$work/repo/examples/stepper_cost.rs"
cp crates/glassloom/src/stepper_arrows.rs "$work/repo/examples/stepper_arrows.inc"
(
  cd "$work/repo"
  export CARGO_TARGET_DIR="$work/cargo" CARGO_BUILD_BUILD_DIR="$work/cargo"
  export GLASS_DEPS_DIR="$PWD/.deps" CARGO_INCREMENTAL=0
  scripts/prepare
  cargo run --locked --release --features presentation-trace --example stepper_cost > "$work/paired.csv"
  cargo clean --target-dir "$work/cargo"
)
```

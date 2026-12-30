# Observing the first position after a pause

Two of eight runs without a capture stream missed position 73. All eight streamed runs displayed it. The [16 runs](live/results.json) use the same queue depth, motion and restart schedule. Capture changes the workload, so the two groups stay separate. The sample cannot show whether capture caused the difference. The latency check stays open.

| Window stream | First positions presented | Measured positions presented | Median of window p95s after restart | Idle submissions |
| --- | ---: | ---: | ---: | ---: |
| Off | 6/8 | 958/960 | 37.002 ms | 0 |
| On | 8/8 | 960/960 | 29.120 ms | 0 |

The first independent 1920-wide run and the reverse-order independent 3840-wide run both completed the first GPU draw, respectively 4.868 and 6.648 ms after enqueue. Both drawables reported zero for their presentation timestamp. No pixels were recorded in those runs. We cannot tell what the user saw from completion alone.

## What the stream showed

The [observer](../../../../reference/WindowStream.inc) requests only the probe’s own window at up to 120 Hz. It saves timestamps and 704 green-channel samples centered on row 160, above the controls. The moving photograph supplies the displacement without an overlay.

The [grader](check.py) requires a stable row over the final 220 ms before enqueue, with at least eight identical samples and the last within 25 ms. It matches the first changed sample over 688 pixels against shifts of 0–16 px, requiring less than one third the error of the runner-up. All eight first changes measured 2 px, the displacement for one update. Their sample timestamps fell 11.153–17.988 ms after enqueue. Metal reported 23.331–23.937 ms for the corresponding first presentations. A captured window timestamp is not a measurement of physical scanout.

## Method

On an M2 Max running macOS 27.3.1, the [gesture study](../gesture-depth/README.md) ran with three synchronized drawables, 24 moving circles, regular glass, Light appearance and 2× scale. Each workload ran in both launch orders at 1920 and 3840 px with independent and shared glass. The wider render exceeded the built-in 3456 × 2234 display. Both probes kept the original 72 updates at 120 Hz, the 300 ms decision and 120 ms pause, then another 72 updates at 120 Hz. The first 24 initial updates are warmup. All returning updates count. The p95 uses enqueue to presentation for positions that appeared.

Keep production pacing unchanged. Compare future fixes without the stream first, then examine failures under capture separately. Preserve the first returned position in the grade.

## Reproduce

Regrade the archive with Python and NumPy.

```sh
study=evidence/performance/metal/window-restart
python3 "$study/check.py" "$study/live" --check-recorded
```

To repeat on a Mac with a foreground display, use a scratch checkout with the original probe. Keep other activity off the display during capture.

```sh
set -eu
study="$PWD/evidence/performance/metal/window-restart"
work="$(mktemp -d)"
mkdir "$work/repo"
git archive 67d83d6c3 Cargo.toml Cargo.lock LICENSE artwork build.rs crates patches ports reference rust-toolchain.toml scripts shaders src | tar xf - -C "$work/repo"
(
  cd "$work/repo"
  export CARGO_TARGET_DIR="$work/cargo" CARGO_BUILD_BUILD_DIR="$work/cargo"
  export GLASS_DEPS_DIR="$PWD/.deps" CARGO_INCREMENTAL=0
  patch -p1 < "$study/../idle-launch/probe.patch"
  patch -p1 < "$study/../travel/motion.patch"
  patch -p1 < "$study/../gesture-depth/probe.patch"
  patch -p1 < "$study/stream.patch"
  cp "$study/../../../../reference/WindowStream.inc" reference/
  unset GLASS_STUDY_FLEX GLASS_OBSERVE
  for build in before after
  do
    if [ "$build" = after ]; then export GLASS_OBSERVE=1; fi
    scripts/prepare
    cargo build --locked --release --features presentation-trace
    cp "$work/cargo/release/glassloom-probe" "$work/$build"
  done
  cargo clean --target-dir "$work/cargo"
)
python3 "$study/check.py" "$work/live" --capture "$work/before" "$work/after"
```

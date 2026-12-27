# Direct selection before the next host render

Repeated taps and fast re-grips should produce the same changes whether or
not GPUI rendered between contacts. In the [earlier run](ae3e900c.txt),
the second tap reused the previous switch value and picker index. An
acknowledgment of the first change also cancelled the next drag. The
[recheck](a11ef208.txt) passed all five cases with both standard and
expanded targets. The control remembers only its latest touch request until
the next host render. The host can still decline or replace it.

All cases start Off and on Near (index 0). Arrays record callbacks in order.

| Input | Switch before → after | Picker before → after |
| --- | --- | --- |
| Toggle twice, Mid twice then Near, render after first taps | [on, off] unchanged | [1, 0] unchanged |
| Same taps queued before render | [on, on] → [on, off] | [1, 1] → [1, 0] |
| Toggle then drag left, Mid then Near then drag to Mid | [on] → [on, off] | [1, 0] → [1, 0, 1] |
| Same drags cancelled | [on] unchanged | [1, 0] unchanged |
| Decline the first requests and retry after render | [on, on] unchanged | [1, 1] unchanged |

The [probe](pending_selection.rs) checks the actual render counter,
callbacks and final host values. The drag begins before the host renders its
preceding tap and ends after that render. The 120 ms waits allow a redraw.
A missed render fails the test. No latency is inferred from these waits.

## Reproduce

Run from a prepared checkout with an active macOS desktop. The probe uses
the repository's AppKit direct-contact fixture in a temporary copy of the
Rust package. Keep its window frontmost. Substitute `ae3e900c` for the old
build, where both invocations are expected to exit 1.

```sh
(
  set -eu
  revision=a11ef208
  scratch=$(mktemp -d)
  trap 'rm -rf "$scratch"' EXIT
  git archive "$revision" Cargo.toml Cargo.lock build.rs src crates/glassloom |
    tar -xf - -C "$scratch"
  ln -s "$PWD/.deps" "$scratch/.deps"
  cp evidence/interaction/touch/macos/pending-selection/pending_selection.rs \
    "$scratch/crates/glassloom/examples/"
  xcrun clang -DGLASSLOOM_CONTROL_PROBE -fobjc-arc -fmodules -c \
    reference/interaction/DirectTouch.m -o "$scratch/DirectTouch.o"
  export CARGO_TARGET_DIR="$scratch/target" CARGO_INCREMENTAL=0
  cargo rustc --manifest-path "$scratch/Cargo.toml" --locked -j6 \
    -p glassloom --example pending_selection -- -C link-arg="$scratch/DirectTouch.o"
  probe="$CARGO_TARGET_DIR/debug/examples/pending_selection"
  result=0
  "$probe" || result=1
  "$probe" --expanded || result=1
  exit "$result"
)
```

Recorded on arm64 macOS 27.3.1 (26C91), Xcode 27.3 (27C47), Rust 1.101.0.
Synthetic direct contacts enter the foreground AppKit GPUIView. The expanded
targets are 80 × 44 pt per switch or segment. The switch uses its local
reduced-motion option. This checks event ordering in a standalone window.
Physical touchscreen input, animation fidelity, scroll arbitration, keyboard
and pointer interactions, other platforms and SwiftUI parity are outside
this test.

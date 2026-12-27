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

## Repeated steps and toggles

The [second probe](repeated_inputs.rs) compares contacts delivered in one
burst or separated by a host render. Twelve of 24 cases passed before the
fix and all 24 passed afterward. Both target sizes use a stepper from 0 to
7 in steps of 3. The checkbox and glass toggle start Mixed except in the
`reverse` and `upper` cases, which start Off and On respectively.

| Input | [Before](c6dce65d.txt) | [After](36668b7e.txt) |
| --- | --- | --- |
| Four queued increments, expanded target | [3, 3, 3, 3] | [3, 6, 7] |
| Reverse at 0 or 7, expanded target | [3] or [6] | [3, 0] or [6, 7] |
| Step away from either endpoint, immediately hold the opposite half | Return step delayed until lift | Return step while held |
| Tap checkbox or glass toggle twice from Mixed or Off | [on, on] | [on, off] |
| Tap either twice from On | [off, off] | [off, on] |

Each row of the recordings checks callback order, final host values and the
render counter. The `held` array samples the stepper callbacks after 740 ms,
before lifting. It catches a missed repeat even if the eventual value is
right. The `plain` case disables touch repeat. The tests also cover
a cancelled second contact, disabled controls, and rejected requests with
and without a host notification. Expanded targets are 44 × 88 pt for the
stepper, 44 × 44 pt for the checkbox and 120 × 44 pt for the glass toggle.

## Slider edit observers

The [slider probe](slider_edits.rs) checks who receives the end of each
edit. The [earlier build](3655ed30.txt) passed 2 of 22 cases. The
[recheck](2e5498bd.txt) passed all 22. Both runs used eleven cases each
with direct touch and GPUI mouse events. Observer 1 starts the edit, except
in `attach`, where no observer is present at first. The host then redraws
with the same observer, a new observer (2), or none.

- Swapping or removing the observer during a drag leaves the original one
  responsible for its end. Attaching one during a drag gives it no events.
- A correction, a resized track, disabling or removing the slider ends the
  edit before lift. Removal keeps the last published value or correction.
- A fresh drag immediately after lift belongs to the new observer, even
  before a redraw. A cancellation restores the original direct-touch
  value if still owned. Mouse interruption keeps the last pointer value.

The step is 10. The first motion goes from 50 to 80. A regular lift goes
to 20 and a host correction sets 40. Each line records the complete observer
and value callback sequences, whether the host redrew before lift and
whether the final inputs were delivered before another redraw.

## Reproduce

Run from a prepared checkout with an active macOS desktop. Each probe uses
the repository's AppKit direct-contact fixture in a temporary copy of the
Rust package. Keep its window frontmost. Use the matching example and
revision below. Both invocations exit 1 on each earlier revision.

| Example | Earlier revision | Recheck |
| --- | --- | --- |
| `pending_selection` | `ae3e900c` | `a11ef208` |
| `repeated_inputs` | `c6dce65d` | `36668b7e` |
| `slider_edits` | `3655ed30` | `2e5498bd` |

```sh
(
  set -eu
  example=repeated_inputs
  revision=36668b7e
  scratch=$(mktemp -d)
  trap 'rm -rf "$scratch"' EXIT
  git archive "$revision" Cargo.toml Cargo.lock build.rs src crates/glassloom |
    tar -xf - -C "$scratch"
  ln -s "$PWD/.deps" "$scratch/.deps"
  source_dir=evidence/interaction/touch/macos/pending-selection
  cp -R "$source_dir/appkit" "$source_dir/$example.rs" "$scratch/crates/glassloom/examples/"
  xcrun clang -DGLASSLOOM_CONTROL_PROBE -fobjc-arc -fmodules -c \
    reference/interaction/DirectTouch.m -o "$scratch/DirectTouch.o"
  export CARGO_TARGET_DIR="$scratch/target" CARGO_INCREMENTAL=0
  cargo rustc --manifest-path "$scratch/Cargo.toml" --locked -j6 \
    -p glassloom --example "$example" -- -C link-arg="$scratch/DirectTouch.o"
  probe="$CARGO_TARGET_DIR/debug/examples/$example"
  result=0
  "$probe" || result=1
  if [ "$example" = slider_edits ]; then
    "$probe" --mouse || result=1
  else
    "$probe" --expanded || result=1
  fi
  exit "$result"
)
```

Recorded on arm64 macOS 27.3.1 (26C91), Xcode 27.3 (27C47), Rust 1.101.0.
Synthetic direct contacts enter the foreground AppKit GPUIView. The expanded
targets are 80 × 44 pt per switch or segment. The switch uses its local
reduced-motion option. These probes check event ordering in a standalone window.
Physical touchscreen input, animation fidelity, scroll arbitration, keyboard
and physical pointer interactions, other platforms and SwiftUI parity are outside
these tests.

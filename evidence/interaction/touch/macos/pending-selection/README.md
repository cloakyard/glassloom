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

## Between contact down and the first movement

The [pending contact probe](pending_origin.rs) puts two host renders
between down and the first movement or lift. The [earlier build](2e5498bd-origin.txt)
passed 24 of 52 cases. The [recheck](6aa5cd44.txt) passed all 52.
An interrupted contact used to start an edit on a restored or replacement
control. For example, correcting the slider from 50 to 40 during a hold
was followed by a change back to 50 on lift.

The switch starts Off, the picker starts on Near and the slider starts at
50. Each case ends in either a stationary lift or a drag. The probe records
callbacks through that lift and checks the resulting state of a fresh tap
sent before the next host render. It checks render counts at both ends.

| Host change before the first movement | Expected effect |
| --- | --- |
| Redraw with the same value | Keep the contact |
| Accept the previous tap while the next contact is down (`ack`) | Keep the second contact |
| Disable then enable, or remove then mount with the same ID | Discard the old contact |
| Set the switch On, picker to Mid or slider to 40 from outside the control | Keep the host value |
| Narrow the slider track from 240 to 200 pt, then restore it | Discard the old contact |

Both target sizes are exercised for the switch and picker. The slider
uses its normal target. A case can pass before the fix if the requested
value already matches the host value. The probe checks observable effects.

## Before a button, toggle or stepper activates

The [pending action probe](pending_actions.rs) starts a direct contact,
changes the host, renders it twice and lifts. A new tap at the same point
must still work before another render. The [earlier build](cdd96e24.txt)
passed 24 of 78 cases and the [recheck](32540ed2.txt) passed all 78.
In the expanded run, every contact lands in the padding outside the face.

| Host change during the press | Expected result on lift |
| --- | --- |
| Redraw or acknowledge the previous tap | The current contact finishes once |
| Remove then remount with the same ID | The new control waits for its own down |
| Enable a control that was disabled at down | No action |
| Disable then enable the same mounted control | Glass buttons and glass toggles can finish. Checkboxes and steppers cancel |
| Correct a binding, even if it returns to its original value | No change from the old contact |
| Switch the repeat mode and back, or move away from a limit where the pressed arrow was unavailable | No step |

The count starts at 2 in the range 0 to 10 except for the upper-limit case.
A correction sets 6 and the fresh increment must then reach 7. Checkboxes
and glass toggles start Off and the host correction sets On. A normal tap
waits about 180 ms. The repeat interruption cases wait about 740 ms,
past the standalone first-repeat deadline. The callback field includes
all events through lift. The retry field checks the final binding or
action count with no intervening host render.

These are GPUI event-order checks. The same-button exception preserves the
[established Mac pointer behavior](../../../../../docs/research.md#interrupted-button-presses).
The interruption decisions have not been compared to physical touch.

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
| `pending_origin` | `2e5498bd` | `6aa5cd44` |
| `pending_actions` | `cdd96e24` | `32540ed2` |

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

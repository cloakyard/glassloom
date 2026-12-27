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

## Split dividers and calendar days

The [drag probe](pending_drags.rs) changes the host either before the
first move or just after it, then waits for two verified renders before
continuing. The [earlier build](b540f97c.txt) passed 22 of 42 cases. The
[recheck](6a781857.txt) passed all 42. All 18 interruptions before the
first move had allowed an old drag to continue. The same interruptions
after the first move already cancelled it.

- The pane starts at 168 pt. An uninterrupted 50 pt drag followed by a
  fresh 24 pt drag gives [218, 242]. Even a reset that keeps 168 pt but
  increments `resize_revision` must discard the first drag, giving [192].
  The initial touch lands in the 44 pt grip outside the mouse strip.
- The calendar starts on January 31, 2024. A 128 pt swipe pages forward
  without editing the binding. A tap reads the visible month, repeated
  after a fresh swipe. Months [2, 3] indicate uninterrupted paging and
  [1, 2] indicate cancellation followed by successful paging.
- The `right` and `escape` cases focus the control and dispatch a GPUI
  key-down. Right adds 8 pt or moves the day cursor to February 1. The
  older drag must not overwrite either result. Escape discards the drag.
- In the last two cases the host changes January to April between pressing
  and releasing the 17th. Both months start on Monday, so the cell stays
  put. Replacing the month, even briefly, must discard the old tap. The
  next tap must select the displayed date exactly once.

## Menus and table dividers

The [target probe](pending_targets.rs) checks what a direct contact can
still activate after two verified renders. The [earlier build](a5384af3.txt)
passed 17 of 34 cases. The [recheck](82f62314.txt) passed all 34. Each line
shows the callbacks through the interrupted input (`old`) and the complete
sequence after a fresh retry (`values`).

| Contact | Earlier | Recheck | What changed |
| --- | --- | --- | --- |
| Menu trigger | 1/8 | 8/8 | Inserting, moving, disabling or emptying the menu can no longer transfer the press to the restored trigger. |
| Open command | 3/6 | 6/6 | A row that moved, changed its label or became unavailable requires a fresh press, even if restored before lift. |
| Table before motion | 4/11 | 11/11 | A layout change, new snapshot, replacement table or focused Escape cancels a pending resize. |
| Table after motion | 9/9 | 9/9 | The same checks on an active resize still pass. |

For trigger cases, a tap at the first command position checks whether
the old press opened a usable menu. Command cases begin with the menu
already open. Each retry dismisses any remaining popup and chooses
Contours from a fresh opening. A callback change with identical visible
command metadata is outside this check.

The three table columns start at 160, 100 and 63 pt. A 30 pt drag of
the first divider should give 190, 85 and 48 pt. Each retry shrinks the
first column by 24 pt. The second divider stops at the last column's
48 pt minimum. A stationary tap 8 pt beyond the first divider still sorts
Length. A horizontal drag starting there resizes. The Escape cases
dispatch a GPUI key-down after focusing the table.

### Adaptive toolbar overflow

A separate run of the same probe presses More and changes the overflow
commands before lift. The toolbar keeps the menu alive while fitting
commands inline. Previously the closed menu also kept its pending press.
The [earlier run](ff279055-toolbar.txt) passed 1 of 3 checks and the
[recheck](fa1130a9-toolbar.txt) passed all 3. Both moving the commands
inline and swapping the first command ID now discard the press even
when the original layout returns. An ordinary redraw keeps it.

To repeat this run, set `example=pending_targets` and `revision=ff279055`
or `revision=fa1130a9` in the script below. Replace the commands from
`result=0` through `exit "$result"` with `"$probe" --toolbar`.

## Swipe rows, sheets and popovers

The [layer probe](pending_layers.rs) checks direct contacts in a 390 × 420 pt
window. Every case checks two host renders between down and lift. No row
callback may fire while held (`quiet`). The log separates callbacks through
lift from the final list after fresh taps.

| Direct contact | [Earlier](84f6b323.txt) | [Recheck](3570754b.txt) |
| --- | --- | --- |
| Swipe row, including exposed commands | 10/21 | 21/21 |
| Popover | 3/8 | 8/8 |
| Sheet | 3/10 | 10/10 |

- The 320 × 72 pt row sits in a vertical `GlassScrollView`. A left drag
  from x = 332 to 55 pt archives on lift. A right drag pins. Reversing
  layout mirrors these commands. In `finish` only the lift reaches the
  full-swipe threshold. A short reveal or opting out of full swipe requires
  a separate command tap. The vertical pan must move content by over 30 pt.
- A new, moved or restored row cannot inherit an earlier press. Escape,
  touch cancellation and retreat must prevent a commit. The command cases
  use a GPUI Right key-down to expose Archive. Replacing it with Remove
  during the press previously ran Remove on lift. Even a brief replacement
  now requires a fresh tap. A changed callback with identical command
  metadata is outside this check.
- Only a tap starting and ending outside the same presentation may dismiss
  it. The 230 × 144 pt popover and reduced-motion sheet both test insertion,
  reopening across renders or immediately before lift, cancellation, moving
  the content and crossing 6 pt into it at lift. The sheet also tests changes
  in dismissal permission. A fresh outside tap must still dismiss.

The [mouse checks](layers-mouse.txt) passed all 13 ordinary cases on both
revisions. They replace only the tested input with GPUI mouse events.
Setup and retries still use the AppKit direct-contact bridge.

## Sheet handles and pull to refresh

The [pull probe](pending_pulls.rs) uses the same window size and compares
synthetic direct contacts to GPUI mouse events. Each check covers the whole
sequence, including any retry. The earlier refresh implementation never
received direct drags, so missing a retry could fail an otherwise quiet case.

| Study and input | [Earlier](21534529.txt) | [Recheck](718323ad.txt) |
| --- | --- | --- |
| Sheet handle, direct | 3/21 | 21/21 |
| Sheet handle, mouse | 18/20 | 20/20 |
| Refresh, direct | 3/19 | 19/19 |
| Refresh, mouse | 11/13 | 13/13 |

The reduced-motion sheet starts at 240 pt between 120 and 360 pt stops.
Pressing its handle at (195, 194) and moving up 32 pt previously stepped
to 360 and called the host before lift. It now reports a 272 pt layout
while held and returns to 240 on release, without a callback. Moving up
92 pt then reversing to 92 pt below the start now commits 120 once.
A final movement delivered only at lift can also change the selected stop.

Escape, cancellation and a repeated selection discard the preview. A new
selection or Down key must survive the old lift. The `immediate` case
dismisses and reopens the sheet just before lift. The `queued` case sends
an entire drag after reopening. Both verify that the old painted frame is
still in use. Neither may change the replacement sheet. The later `regrip`
on a painted handle must produce [360, 240].

All 41 sheet results on `718323ad` were unchanged with the local
reduced-motion override turned off. To repeat this check, change
`.reduce_motion(true)` to `.reduce_motion(false)` and both `wait(120)`
and `wait(90)` to `wait(258)` in the temporary example before compiling.
Run the two sheet commands. These extra waits allow settling.

The 320 × 280 pt vertical scroll view starts at the top. A 32 pt pull
shows 50% progress and an 84 pt pull arms the 64 pt threshold. A release
outside, retreat, sideways turn or interrupted host must cancel the pull.
A quick upward pan must scroll more than 30 pt. In the last three direct
cases, a nested swipe row accepts a tap (2) or horizontal swipe (3), while
the refresh wrapper receives the downward pull (1).

The probe reads host layout, progress and callbacks. It does not measure
rendered pixels or animation time. Physical trackpad scrolling, pull to
dismiss, native detent physics and automatic detection of an idle scroll
view are outside the test. The host still controls when refresh is enabled.

## Reproduce

Run from a prepared checkout with an active macOS desktop. Each probe uses
the repository's AppKit direct-contact fixture in a temporary copy of the
Rust package. Keep its window frontmost. Use the matching example and
revision below. The earlier runs exit 1 when a regression is reproduced.

| Example | Earlier revision | Recheck |
| --- | --- | --- |
| `pending_selection` | `ae3e900c` | `a11ef208` |
| `repeated_inputs` | `c6dce65d` | `36668b7e` |
| `slider_edits` | `3655ed30` | `2e5498bd` |
| `pending_origin` | `2e5498bd` | `6aa5cd44` |
| `pending_actions` | `cdd96e24` | `32540ed2` |
| `pending_drags` | `b540f97c` | `6a781857` |
| `pending_targets` | `a5384af3` | `82f62314` |
| `pending_layers` | `84f6b323` | `3570754b` |
| `pending_pulls` | `21534529` | `718323ad` |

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
  elif [ "$example" = pending_drags ]; then
    "$probe" --calendar || result=1
  elif [ "$example" = pending_targets ]; then
    "$probe" --menu || result=1
  elif [ "$example" = pending_layers ]; then
    "$probe" --popover || result=1
    "$probe" --sheet || result=1
    for mode in --row --popover --sheet; do
      "$probe" "$mode" --mouse || result=1
    done
  elif [ "$example" = pending_pulls ]; then
    "$probe" --sheet --mouse || result=1
    "$probe" --pull --direct || result=1
    "$probe" --pull --mouse || result=1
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
Physical touchscreen, keyboard and pointer inputs, animation fidelity, other
scroll hosts, other platforms and SwiftUI parity are outside these tests.

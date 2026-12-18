# File operations in Folio

Run the [example](../../../crates/glassloom/examples/folio/scene.rs) with a fresh folder. If set, `GLASS_FOLIO_DIR` must name a directory that does not yet exist. Otherwise the example creates a temporary directory and prints its path. It seeds three files in Inbox and creates an empty Shelf and Archive. Browse… opens real host dialogs. Use a disposable location for exports.

## What to check

The [40 actions](../../../ports/folio.steps) use Folio’s sample picker and real files. Each run includes 40 PNGs, a window trace and 158 path and byte records in `disk.tsv`. Columns are the action, relative path and hexadecimal bytes. Records are sorted by path within each action. The [verifier](../../../scripts/verify-folio.py) computes the expected contents at every step, checks window identity, compares preview text and action regions and inspects focus and availability on Linux.

| Action | Observable result |
| --- | --- |
| Export Plan twice | The first export writes Shelf/Plan.txt. The second reports a conflict and leaves its bytes unchanged. |
| Cancel rename and retry | Escape restores focus. Typing 2 and pressing Return changes the stem and keeps .txt. |
| Cancel move and retry | Only the confirmed move changes Shelf/2.txt to Archive/2.txt. A separate reader opens and closes. |
| Select River and Map | The CSV causes rejection of the whole batch. Selecting River and Ridge instead imports both. |
| Forget River | The shortcut disappears. All three files remain in Inbox. |
| Copy and paste Ridge | Exporting the new draft writes Shelf/Clipping.txt with the bytes of Ridge.md. |

## Hosts

- [Mac](mac/results.json) and [Windows](windows/results.json) came from [run 49339829999](https://github.com/cloakyard/glassloom/actions/runs/49339829999) at `5f383751`. The macOS 26.7.3 host used GPUI event dispatch at 1× with Reduce Transparency. Mac frames retain the 32-point title bar. The Windows Server 2022 host used desktop pointer and keyboard input at 96 DPI.
- [Linux](linux/results.json) ran on X11 and Wayland at 1× and 2×. All 160 AT-SPI snapshots include one enabled focused control. The reader can become active before the file read completes. The recorder waits for the body before taking the measured frame.
- A separate [X11 recording](linux/portal/panels.tsv) used the GTK portal and an isolated home directory. Each operation has a request frame, a real chooser and a return frame. The [portal verifier](../../../scripts/verify-folio-portal.py) checks the active window, outcomes, preview text and disk snapshots across cancellation and completion of open, save and move.

## Reproduce

Run `scripts/compare-studio-linux --folio` in the Linux capture environment with the GTK portal and xdotool available. The desktop workflow builds and records both Folio and Writing Desk. Regrade saved data with `python3 scripts/verify-folio.py` and `python3 scripts/verify-folio-portal.py`.

The sample reads UTF-8 text up to 64 KiB. Recents and the clipboard are local to the session. The recordings leave native Mac and Windows choosers, cloud providers, persistent grants, system paste, spoken feedback and SwiftUI parity unverified.

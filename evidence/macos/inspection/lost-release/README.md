# Losing a release between two presses

A split divider or table row could remain attached to the pointer after the application missed a mouse-up. The next left press in blank space could then resize a pane or reorder the row on release. The [split](../../../../crates/glassloom/src/split.rs) and [table](../../../../crates/glassloom/src/table/gesture.rs) now retire the old grab in the capture phase, before the new press reaches its target.

The [probe](main.rs) opened hidden 600 × 300 pt GPUI windows on macOS 27.3.1 (26C91), M2 Max. It dispatched synthetic left-button input after the initial draw. A drag ended without an up event. A new press at (580, 280) ended over the original drag destination. Nothing should commit. A fresh drag and duplicate release should commit exactly once. No intervening paint, focus loss or unpressed movement could clear the old grab.

| Control | Unwanted commits on `3341fdcbc` | Unwanted commits after fix | Fresh drag after fix |
| --- | ---: | ---: | --- |
| Horizontal split | 1 | 0 | 359.5 pt once |
| Mirrored horizontal split | 1 | 0 | 239.5 pt once |
| Vertical split | 1 | 0 | 209.5 pt once |
| Table row | 1 | 0 | Row 1 before row 5 once, selection stayed on row 1 |

This checks public callbacks and selection requests. Physical capture loss, visible frames, direct touch, pen input, screen reader output and other operating systems remain unverified by this probe.

## Repeat

From the repository root on a Mac with a logged-in desktop session, run `./scripts/prepare` to prepare GPUI. The following command builds the probe in a temporary workspace using the checkout’s locked dependencies. A mismatch exits with status 1.

```sh
(
  set -eu
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  mkdir "$work/src"
  cp Cargo.toml Cargo.lock "$work/"
  cp evidence/macos/inspection/lost-release/main.rs "$work/src/"
  ln -s "$PWD/.deps" "$work/.deps"
  ln -s "$PWD/crates" "$work/crates"
  cargo run --locked --manifest-path "$work/Cargo.toml"
)
```

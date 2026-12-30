# Desktop menu focus recovery

When a context popup becomes unavailable, the [menu](../../../../crates/glassloom/src/menu.rs) now saves the return path before dropping its temporary focus and restores the previous owner. When an inline trigger becomes disabled or empty, the shared [focus helper](../../../../crates/glassloom/src/focus.rs) looks for a surviving control in the original tab order. An explicit host focus change takes priority.

## Live Mac comparison

**Four failures before the change, seven of seven checks passing after it.** The [baseline](before.txt) used the menu implementation from `855c9773c` with the same study as the [new run](after.txt). Both ran on December 30, 2026 with Rust 1.101.0 on ARM64 macOS 27.3.1 (26C91). The Mac reported keyboard navigation mode 0. The study assigned focus programmatically and sent GPUI Down keystrokes in the active window. It checked both the focused handle and its presence in the rendered focus tree after each change.

| Change | Previous owner | Current owner |
| --- | --- | --- |
| Disable the focused, closed trigger | Edit, no longer rendered | After field |
| Disable the open menu | Edit, no longer rendered | After field |
| Remove all items from the open menu | Edit, no longer rendered | After field |
| Disable the selected row while keeping its trigger | Edit | Edit |
| Disable the open context popup | None | Before field, the previous editor |
| Redirect focus while disabling the popup | After field | After field |
| Redirect focus while disabling the inline trigger | Before field | Before field |

The 606 library tests and 29 public API tests passed on Mac. The [separate accessibility study](../../row-actions/README.md#nested-focus-during-reveal) covers menu exposure and nested row focus. This replay checks the shared desktop keyboard owner. It does not measure screen-reader announcements, external accessibility actions, physical input or SwiftUI appearance. These seven transitions have yet to run on Windows and Linux or with Mac keyboard navigation enabled.

## Reproduce the check

The [study](../../../../crates/glassloom/examples/menu/focus.rs) places Edit between two GlassTextFields named Before and After. It runs in the foreground and closes automatically. Leave that window active during the run.

```sh
cargo run --offline --locked -p glassloom --example menu -- --focus-study > menu-focus.txt
python3 evidence/verification/menu-focus/desktop/verify.py menu-focus.txt
cargo test --offline --locked -p glassloom --lib
cargo test --offline --locked -p glassloom --test api_0_3
```

Use the Linux manifest with `cargo run --offline --locked --manifest-path ports/linux/Cargo.toml --example menu -- --focus-study` after preparing that workspace. Run the [grader](verify.py) without arguments to check the archived report.

### Windows

Run the example from Windows PowerShell or PowerShell 7 with the interactive desktop unlocked. Keep the menu window in front until the study exits.

```powershell
cargo run --locked -p glassloom --features windows-glass --example menu -- --focus-study > menu-focus.txt
if ($LASTEXITCODE -ne 0) { throw "Menu focus study failed" }
py -3 evidence/verification/menu-focus/desktop/verify.py menu-focus.txt
```

The grader reads UTF-8 and byte-order-marked UTF-16. It skips only leading `neptune: ` diagnostics from the UTM graphics driver. A missing step, an unexpected line within the trace or extra output after the completion line fails the check.

# Keeping a glass button raised through a drag

On the [SwiftUI recordings](../README.md#earlier-drag-study), the face stayed raised through travel. Both devices activated every inside lift. GPUI previously turned every move past 8 pt into a pan, including a 15 pt slide inside a fixed button.

[Standalone glass labels](../../../../../crates/glassloom/src/button/touch_lift.rs) now keep the original press clock when the first movement offered by GPUI stays inside the button. A scrolling ancestor or an immediate exit still gets the pan. After capture the finger can leave and return. Only lifting inside the original visible target activates it. An outside lift still lets the spring compress. Cancellation, focus loss or a second contact retire the drag. Reduced motion and opaque faces can track without a spring. Padded taps, toolbar actions, toggles and mouse drags keep their separate rules.

## Replay on macOS 27.3.1 (26C91), ARM64

The [CPU replay](replay.rs) feeds the Mac GPUI contact recognizer the 96 recorded displacements from XCTest on iPhone 17 and iPad A16 simulators running iOS and iPadOS 27.3 (24C64). The studies cover three widths, both appearances and standard motion. The fixture compares the previous unclaimed route with the current Rust grip and spring. Mean absolute width errors use 94 usable end-of-drag frames and 2,200 recorded release timestamps.

| Delivery | Grips | Actions | Matching SwiftUI actions or cancellations | End of drag | Release |
| --- | ---: | ---: | ---: | ---: | ---: |
| Previous pan | 0 | 0 | 30/96 | 15.9380 pt | 3.9928 pt |
| First movement at 10 pt | 96 | 12 | 42/96 | 0.7075 pt | 1.2808 pt |
| Only the endpoint delivered | 12 | 12 | 42/96 | 14.3989 pt | 3.7193 pt |

**The first movement is reconstructed.** The archive has endpoints and release stamps. The fixture starts at the center of a 28 pt high target using each recorded resting width, a 500 ms hold and 450 ms at the endpoint. The two missing widths use a neighboring trial on the same row for hit testing only. A separate check setting the scroll flag kept all 96 pans. The [scrolling SwiftUI button](../../handoff/README.md#vertical-drags-and-reversals) also yielded after a long hold.

All 12 inside releases now activate. SwiftUI accepted another 42 outside releases on iPhone and 12 on iPad. Glassloom declines all 54 to keep the desktop target fixed. Matching those margins, physical input, presented pixels, real scroll routing and Windows and Linux gesture delivery remain unverified by this replay.

## Repeat

Run from a prepared Mac checkout containing the change. The replay uses a disposable copy of the source and GPUI’s existing source tree.

```sh
cargo test --locked -p glassloom --lib -- button:: touch:: toolbar_highlight:: checkbox::
python3 - <<'PY'
import os, subprocess, tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    archive = "git archive HEAD Cargo.toml Cargo.lock build.rs src crates/glassloom"
    subprocess.run(["tar", "-x", "-C", tmp], input=subprocess.check_output(archive.split()), check=True)
    (root / ".deps").symlink_to(Path.cwd() / ".deps")
    data = Path.cwd() / "evidence/interaction/apple-27/buttons"
    with (root / "crates/glassloom/src/button/touch_lift.rs").open("a") as out:
        out.write((data / "drag/replay.rs").read_text())
    os.environ["BUTTON_DRAGS"] = str(data)
    cmd = "cargo test --locked -p glassloom --lib recorded_button_drags -- --nocapture"
    subprocess.run(cmd.split(), cwd=root, check=True)
PY
```

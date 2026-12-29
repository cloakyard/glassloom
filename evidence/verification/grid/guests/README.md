# Grid and GridRow on Windows and Ubuntu ARM64

On December 29, 2026, both UTM guests ran the same [Rust scene](../../../../crates/glassloom/examples/intrinsic_grid/scene.rs) as the [Mac probe](../shared/README.md). Both matched all 36 SwiftUI grid images exactly at 1×. This checks how Glassloom 0.3 places children, routes clicks and preserves editable fields during a change of layout or presentation profile.

| Test environment | Grid captures | Pointer input | Native editor observations |
| --- | ---: | ---: | ---: |
| [Windows 11 ARM64, build 26300.10251](windows/results.json) at 96 dpi | 36/36 | 360/360 | [16/16 via UI Automation](windows/fields.json) |
| [Ubuntu 26.10 ARM64](ubuntu/results.json) with Xvfb and Mesa lavapipe | 36/36 | 360/360 | [16/16 via AT-SPI](ubuntu/fields.json) |

## What the scenes exercise

- The 440 × 312 pt content area covers light and dark, left-to-right and right-to-left, three alignments, and initial, inserted and restored rows. The cells include spanning and unsized children and a baseline that extends above the row. Insertion and removal are immediate.
- The [verifier](../../../../scripts/verify-grid-guests.py) first checks that every 2 × 2 block of the [2× SwiftUI reference](../web/swiftui/) has a single color. It then compares each logical pixel with the 1× guest image. The tolerance is one RGB channel level. Both maximum differences were zero. The numbered PNGs follow the order in each results file.
- The input coordinates come from the SwiftUI cell colors. Each guest delivered 348 cell hits and left 12 gaps inactive. The replay checks the full ordered sequence of layout and hit events.
- Two editors retained their labels, enabled state, focus and typed values through row insertion, Tab, row removal and Shift-Tab. F2 switched to Touch while the first field was focused and back to Desktop while the second was focused. All field attributes and bounds stayed unchanged across both profile switches. Windows reports the editable area 1 pt inside each edge, as on Mac. AT-SPI reports the outer bounds.

These results cover bounded cells and supplied guides. They leave multiline measurement, fractional scale, touch gestures, screen reader speech and frame pacing open. The Ubuntu run used a private X11 display. The VM runs establish no physical GPU timing.

## Check the saved runs

From the repository root, use Python 3.10 or newer with NumPy and Pillow. Both commands read the archived pixels and event logs directly.

```sh
python3 scripts/verify-grid-guests.py --captures evidence/verification/grid/guests/windows
python3 scripts/verify-grid-guests.py --captures evidence/verification/grid/guests/ubuntu
```

## Capture again

**Windows**. On a [prepared build host](../../../../scripts/build-windows-arm64), build the ARM64 example and generate the click coordinates from the reference images.

```sh
scripts/build-windows-arm64 -o target/grid.zip intrinsic_grid
python3 scripts/verify-grid-guests.py --points target/points.json
```

Copy the extracted executable, points.json and [grid-panel.ps1](../../../../ports/windows/grid-panel.ps1) to one directory on an unlocked test desktop at 100% scale. The script moves the pointer, sends keys and captures the grid window. Leave it in front until the command exits. Use a new output path.

```powershell
.\grid-panel.ps1 -Executable "$PWD\intrinsic_grid.exe" -Points "$PWD\points.json" -OutputDirectory "$PWD\captures"
```

Copy the captures directory back to the host and pass it to `--captures` as above.

**Linux**. From a prepared checkout with the [Linux build and window dependencies](../../../../ports/linux/Dockerfile), run the following as a regular user. The launcher starts its own Xvfb and accessibility bus. It uses xdotool to send clicks and keys, and limits software Vulkan to the test processes.

```sh
cargo build --manifest-path ports/linux/Cargo.toml --locked --example intrinsic_grid
scripts/capture-grid-linux target/grid-linux ports/linux/target/debug/examples/intrinsic_grid
python3 scripts/verify-grid-guests.py --captures target/grid-linux
```

For a custom Cargo target directory, pass the actual example path as the second argument. The Ubuntu run used the staged executable and a self-contained copy of the replay. The checked-in launcher also passed on Debian 13 ARM64 with the same 36 images, 360 contacts and 16 observations.

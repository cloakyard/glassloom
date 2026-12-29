# Table moves on Windows and Ubuntu

On December 29, 2026 the [public table](../../../../crates/glassloom/examples/table.rs) ran on two ARM64 desktops in UTM, one at a time. Both used the Light fixture at 1×. The [Mac replay](../mac/README.md) and the guest study share the starting data and manual row order. Each guest recorded 57 client images, 570 visible rows and 51 distinct consecutive model states across six sequences.

| Guest and input | Column width error | Single drop | Shift-Down pair | Shift-Up pair |
| --- | ---: | ---: | ---: | ---: |
| [Windows 11 build 26300.10251](windows/results.json), 96 dpi, pointer and SendKeys | 0 pt | 24 px | 24 px | 24 px |
| [Ubuntu 26.10](ubuntu/results.json), Xvfb, xdotool and lavapipe | 0.000565 pt | 24 px | 24 px | 24 px |

The drop columns show the minimum painted height across the selected rows. Both rows are visible in the [Windows](windows/reversed/drop.png) and [Ubuntu](ubuntu/reversed/drop.png) reverse-selection captures. The grader checks the whole selection stripe and the colored markers independently of model order, focus and accessible bounds. Each accepted release issued one move to the expected anchor. The Escape sequence issued none.

- The [24 core steps](../../../../reference/interaction/table.steps) cover selection, clipping, keyboard scroll, resizing and sort changes. The first visible center comes from the [SwiftUI outline](../../../interaction/table/mac/light/swiftui/states.json).
- The first 21 [column steps](../../../../ports/table_columns.steps) check preview, cancellation, release outside the header, reorder and keyboard focus. The last 12 [drop steps](../../../../ports/table_drop.steps) cover three quick releases and Escape. Expected order, selection and clipping come from the matching Mac sequences.
- AT-SPI exposes full row boxes and individual focused rows. UI Automation clips the bounds and keeps keyboard focus on the tree grid during row navigation. The Windows selection check uses the host model and painted pixels. Header focus is checked on both desktops.

The first attempts captured blank startup pixels before the first presentation. Both drivers now wait for the painted background before sending any actions. No recorded step retries a missed frame. Windows waited 220 ms after input and Ubuntu 190 ms before reading the state. These are settled checks. First-redraw timing, Dark guest drops, overlay scrollbars, spoken output and physical dragging remain open.

An Ubuntu diagnostic [X11 event trace](function-key.txt) shows that asking xdotool for F6 by name sent Alt+F6. The table correctly kept focus on Cascade. Sending the physical keycode alone moved focus to Title. The shared driver now looks up each function key on the private display and sends that keycode once. It also maps the client origin directly to the X11 root window for Pillow captures, avoiding a second window decoration offset under Openbox.

## Repeat

With Python, Pillow and NumPy, check the saved client images, model logs and accessibility snapshots from the repository root.

```sh
for guest in windows ubuntu; do
  python3 scripts/verify-table-drops.py --captures "evidence/verification/table-reflow/guests/$guest"
done
```

For a new Linux capture use the [Linux dependencies](../../../../ports/linux/Dockerfile) and the prepared GPUI checkout. The process uses its own display and accessibility session.

```sh
cargo build --manifest-path ports/linux/Cargo.toml --locked --example table
scripts/capture-table-drops-linux target/drop-study ports/linux/target/debug/examples/table
python3 scripts/verify-table-drops.py --captures target/drop-study
```

To cross-build for Windows use the prepared Windows ARM64 toolchain on the host.

```sh
scripts/build-windows-arm64 -o target/table.zip table
python3 scripts/verify-table-drops.py --steps target/steps.txt
```

Copy the extracted executable, steps file and [driver](../../../../ports/windows/table-drops.ps1) to a disposable desktop at 100% scale. Keep the window in front. The driver moves the pointer and sends keys. Use a new output directory.

```powershell
.\table-drops.ps1 -Executable "$PWD\table.exe" -Steps "$PWD\steps.txt" -OutputDirectory "$PWD\captures"
```

Copy the directory back to the grading host and use its path with `--captures`. Preserve the Linux host.json with the Linux captures.

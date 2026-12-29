# Variable tracks and scroll targets in Windows and Ubuntu

On December 29, 2026 the [desktop example](../../../../crates/glassloom/examples/stack_reader.rs) ran on two ARM64 guests in UTM. Windows 11 build 26300.10251 used a foreground window at 96 dpi, pointer input, SendKeys and UI Automation. Ubuntu 26.10 used a private 1× Xvfb display with xdotool, AT-SPI and Mesa lavapipe. Each ran separately. The [scene](../../../../crates/glassloom/examples/stack_reader/scene.rs) is shared with the [Mac comparison](../mac/README.md).

## Per guest

- Space advanced 72 poses across Light and Dark. The [grader](../../../../scripts/verify-reader-guests.py) matched all 14 stack panes to [SwiftUI](../swiftui) within one sRGB level per channel. All 32 grid comparisons matched [SwiftUI](../../lazy-grid/swiftui) exactly, including eight returns to four lanes. The reference pixels are constant inside each 2×2 block. No image interpolation was necessary.
- All 92 pointer contacts hit the expected cells. Both scroll axes returned the requested offsets for the six pinned positions in both directions and appearances, 48 checks in all. The pinned poses use the calculated viewport as their reference. They have no SwiftUI pixel score.
- The four editor sequences covered both axes of stacks and grids. Each used Tab, switched to touch presentation with F2, typed a character, tabbed to the other field, switched back to desktop, typed and pressed Shift-Tab. All 64 observations retained the expected names, values, focus, enabled state and field bounds. AT-SPI exposed the full field and UI Automation exposed the editable area inset by one pixel. The first grid edit reduced four lanes to two.
- Both axes reached the 260 pt target in each appearance. A separate jump received F3 after an 85 ms wait. The next observation after stopping preserved the interrupted offsets exactly. The actual stop positions depend on event delivery.

| Saved report | Largest difference during a full jump | Largest difference before a stop |
| --- | ---: | ---: |
| [Windows](windows/results.json) | 5.012 pt | 7.219 pt |
| [Ubuntu](ubuntu/results.json) | 5.098 pt | 5.274 pt |

The grader interpolates the SwiftUI offset at the time each visible item reported its position. It requires at least four samples per axis, forward movement within floating-point precision and a peak difference below 8 pt. The [Windows](windows/tiles.log) and [Ubuntu](ubuntu/tiles.log) logs include multiple observations from the same layout. They cannot establish display frame rate, end-to-end latency or physical scrolling performance. Speech, dynamic section headers and physical touch remain open.

## Repeat

Use Python, Pillow and NumPy from the repository root. To check the saved evidence run

```sh
for guest in windows ubuntu; do
  python3 scripts/verify-reader-guests.py --captures "evidence/verification/stack-reader/guests/$guest"
done
```

For Linux, use the [window dependencies](../../../../ports/linux/Dockerfile) and the prepared GPUI checkout. Use a new output directory and pass the actual binary path if Cargo has a custom target directory.

```sh
cargo build --manifest-path ports/linux/Cargo.toml --locked --example stack_reader
scripts/capture-grid-linux --reader target/reader-linux ports/linux/target/debug/examples/stack_reader
python3 scripts/verify-reader-guests.py --captures target/reader-linux
```

For Windows, cross-build with the Windows ARM64 tools on the host.

```sh
scripts/build-windows-arm64 -o target/reader.zip stack_reader
python3 scripts/verify-reader-guests.py --points target/points.json
```

Copy the extracted executable, points file and [driver](../../../../ports/windows/grid-panel.ps1) to a disposable Windows desktop at 100% scale. Keep the window in front while the driver sends pointer and keyboard events.

```powershell
.\grid-panel.ps1 -Reader -Executable "$PWD\stack_reader.exe" -Points "$PWD\points.json" -OutputDirectory "$PWD\captures"
```

Copy the result directory back to the grading host and pass it to `--captures`.

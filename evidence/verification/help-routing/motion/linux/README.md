# Calendar Help on Ubuntu ARM

Almanac ran on Ubuntu 26.10 aarch64, kernel 7.3.0-23, in UTM on December 30, 2026. The client was 688 × 484 at 1×. Each process used a private Xvfb display, AT-SPI bus and Mesa lavapipe. Xdotool sent mouse and keyboard input. Both sizes use the same GlassHelpLink. The touch layout here means a larger mouse target. The [reference](../README.md) is SwiftUI on macOS 27.3.1 at 2×. The Ubuntu build includes the X11 repeat fix in `4430a95c6` and the toolbar contrast change in `cedc418fd`.

## Press and release

Each strip shows the face at rest under the pointer, while held, and after release. Black margins in the Ubuntu strips mark points outside the client. The press measurement includes only the face. Each toolbar has its own backing.

| Layout | Face | Changed bounds | Mean ring change | Held contrast | First held response |
| --- | --- | --- | ---: | ---: | ---: |
| SwiftUI | ![SwiftUI states](../swiftui/faces.png) | 24 × 24 pt | −22.80 | 8.74:1 | 17 ms |
| Desktop | ![Ubuntu desktop states](desktop/faces.png) | 24 × 24 px | −33.75 | 15.26:1 | 42 ms |
| Touch layout | ![Ubuntu touch layout](touch/faces.png) | 44 × 44 px | −34.00 | 15.26:1 | 46 ms |
| SwiftUI dark | ![SwiftUI dark states](../dark/faces.png) | 24 × 24 pt | +19.14 | 6.10:1 | 17 ms |
| Desktop dark | ![Ubuntu dark app](dark/faces.png) | 24 × 24 px | −22.85 | 6.89:1 | 44 ms |
| Touch layout dark | ![Ubuntu dark touch layout](dark-touch/faces.png) | 44 × 44 px | −23.00 | 6.89:1 | 38 ms |

Mean ring change is the difference in RGB levels during the hold. The dark SwiftUI toolbar uses a light glyph and brightens on press. Almanac supplies a bright toolbar even in a dark window. Its gray face uses a black glyph and darkens on press. The [same contrast estimate as Windows](../windows/face/verify.py) compares the strongest central stroke with the interior beside it. In both Ubuntu dark layouts it reached 9.11:1 before and after the press. The runner checked dark appearance through the desktop portal and used a temporary settings file for that session.

The face returned to its earlier brightness on release. Its AT-SPI dimensions matched the changed bounds. No panel appeared until release. The input driver sampled the first 235 ms and then read the AT-SPI tree with the button still down. That extra read brought the total hold to about 590–602 ms in the four animated runs.

## Motion and focus

| Layout | Repeat pointer entry | Escape | Accessibility entry | Interrupted peak |
| --- | ---: | ---: | ---: | ---: |
| SwiftUI | 117 ms (first entry) | 75 ms | 108 ms | 100% |
| Desktop | 95 ms | 89 ms | 96 ms | 68% |
| Touch layout | 145 ms | 130 ms | 99 ms | 54% |
| SwiftUI dark | 125 ms (first entry) | 75 ms | 133 ms | 100% |
| Desktop dark | 98 ms | 90 ms | 101 ms | 59% |
| Touch layout dark | 99 ms | 53 ms | 94 ms | 65% |

Durations cover the 10–90% change toward settled panel pixels. Ubuntu recorded fewer intermediate frames than the Mac. The [grader](verify.py) compares warm entry, Escape and accessibility entry against the existing 65 ms reference band. It also checks the opening via Space, outside dismissal, focus on Done, restoration to Calendar help and a second activation during exit. Done dismissed immediately in Glassloom. SwiftUI took 75 ms. The [developer motion override](reduced/events.json) removed all measured intermediate states.

The [fresh-cache run](cold/events.json) reached 1% change after 168 ms and 90% at 218 ms. The second entry in that process reached 1% after 59 ms. Two new processes reusing the same XDG cache reached 1% in [59 ms](reused/events.json) and [74 ms](reused2/events.json). This suggests a cache-related first-use cost. This experiment cannot attribute the delay to a particular shader. Cold playback smoothness remains open.

## Repeating Escape

[Before the X11 change](baseline-nested/events.json), holding Escape dismissed Session help and Calendar help together. The [old key trace](baseline-keys/events.json) shows twelve repeated Escape presses delivered as fresh. The [X11 adapter](../../../../../patches/zed-linux-x11-repeat.patch) requests detectable repeat for its own connection and tracks each physical key until release or focus loss.

The [desktop](desktop-nested/events.json) and [touch-layout](touch-nested/events.json) runs each covered 19 AT-SPI checkpoints. Holding Escape for 1.15 seconds now closes Session help and returns focus to its opener. A fresh Escape closes Calendar help. Tab, Shift-Tab, Space, AT-SPI click, Back and Done were exercised. The [text fixture](keys/events.json) checked ordinary repeated b characters, physical release, another b, Ctrl+A, replacement with c, two rapid a presses and repeated then fresh Escape.

SwiftUI retained both panels on nested Escape in the [Mac comparison](../../README.md). The tests do not establish exact motion parity, physical touch behavior, spoken Orca output, Wayland behavior or GPU performance.

## Reproduction

Regrade the retained traces from the repository root with Python, NumPy and Pillow. Each sample row contains 88 × 80 pixels at 4 px intervals from the top-right 352 × 320 client region. Event files retain changed samples, endpoints, input clocks, accessibility states and application callbacks.

```sh
probe=evidence/verification/help-routing/motion/linux
python3 "$probe/verify.py"
```

For a live comparison use a prepared Ubuntu 26.10 ARM checkout with the dependencies for `scripts/capture-search-linux`, Openbox, Python GI, Pillow, xdotool, software Vulkan and the GTK desktop portal. The runner restricts all inputs to isolated displays. The saved pre-fix trace is checked only when verifying the archive.

```sh
scripts/prepare-linux
cargo build --locked --manifest-path ports/linux/Cargo.toml --example almanac --example fixture_x11_keys
out=$(mktemp -d)
bash "$probe/run.sh" "$PWD/ports/linux/target/debug/examples/almanac" "$out/raw"
python3 "$probe/verify.py" "$out/raw"
```

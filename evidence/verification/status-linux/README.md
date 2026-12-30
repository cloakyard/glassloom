# Lightbox status item on Ubuntu ARM

On December 30, 2026, [Lightbox](../../../crates/glassloom/examples/lightbox/scene.rs) ran in UTM on Ubuntu 26.10 aarch64, kernel 7.3.0-23. It used X11, Openbox, a private 1024 × 720 Xvfb display, Mesa lavapipe and a 680 × 456 client at 1×. The [SwiftUI comparison](../status-mac/motion/README.md) used a Mac running macOS 27.3.1, Xcode 27.3 and a 2× display.

The Linux test sent real D-Bus requests to the registered StatusNotifierItem. Xdotool sent mouse and keyboard events inside the app. AT-SPI supplied focus, enabled states, bounds and accessibility actions. Light and dark used separate private desktop sessions. The desktop portal confirmed each appearance.

## Commands and panel

| Host | Open | Down arrow | Panel |
| --- | --- | --- | --- |
| SwiftUI | ![SwiftUI Capture](../status-mac/motion/swiftui-menu/open.png) | ![SwiftUI selection](../status-mac/motion/swiftui-menu/skip.png) | ![SwiftUI panel](../status-mac/motion/swiftui-panel/open.png) |
| Ubuntu light | ![Light Capture](light/menu-open.png) | ![Light selection](light/skip.png) | ![Light panel](light/panel-open.png) |
| Ubuntu dark | ![Dark Capture](dark/menu-open.png) | ![Dark selection](dark/skip.png) | ![Dark panel](dark/panel-open.png) |

Down skipped disabled Take Photo. In Ubuntu the highlight covered the same 114 × 24 px as the enabled AT-SPI row. A mouse press [in light](light/held.png) and [in dark](dark/held.png) selected those same bounds. SwiftUI highlighted 119 × 24 pt. The median blue was `#007AFF` on Ubuntu and `#3478F6` on the Mac. The 288 × 162 panel held focus on Next device and Done through Tab, wrapping and Shift-Tab. Escape, an outside click and Done restored focus to Capture.

Each [light](light/events.json) and [dark](dark/events.json) trace records 52 states after registration. The earlier in-window check runs without a watcher and confirms the Capture button still opens the menu. With a watcher, the test verifies the service owner, label, metadata, Activate, SecondaryActivate and ContextMenu calls. A second activation closes the surface. Activate also restored the minimized owner. Closing the owner with the menu open removed its bus name.

## Two failures reproduced and fixed

- Restarting the [private watcher](../../../ports/linux/status_watcher.py) previously lost the item. The [Linux adapter](../../../crates/glassloom/src/extra/linux.rs) now subscribes to owner changes before registering. The replacement watcher received the same service name before the new interaction runs. The [earlier item](before/events.json) failed to re-register after the same restart.
- Holding Scan Document while AT-SPI selected Offline and then Scanner caused a [stale import](before/actions.tsv). The new [provider invalidation](../../../crates/glassloom/src/extra.rs) clears the held press. All three rows became disabled while offline. Scan Document returned enabled and unselected. Releasing did nothing. A fresh press in that same open menu imported one page. The [light](light/actions.tsv) and [dark](dark/actions.tsv) logs also cover AT-SPI invocation, Return, ordinary click and release on a disabled row. The scanner supplies local sample pages.

## Motion

| Host | Menu to 90% | Reopen to 90% | Menu Escape 10–90% | Panel to 90% | Panel Escape 10–90% |
| --- | ---: | ---: | ---: | ---: | ---: |
| SwiftUI | 62 ms | 67 ms | 125 ms | 59 ms | 117 ms |
| [Earlier Ubuntu](before/events.json) | 180 ms | 190 ms | 0 ms | — | — |
| Ubuntu light | 29 ms | 32 ms | 0 ms | 185 ms | 87 ms |
| Ubuntu dark | 35 ms | 26 ms | 0 ms | 190 ms | 94 ms |

These are warmed runs. Zero means no sampled intermediate state. The registered command menu appeared fully formed, as in SwiftUI. Opening from the local toolbar with Space retained the animated reveal, reaching 90% in 193 ms in light and 255 ms in dark. The Linux menu disappeared immediately on Escape. The in-window panel animated in both directions. Interrupting entry after about 86 ms limited its peak to 64% in light and 49% in dark. The first light panel took 241 ms with no intermediate sample. That cold transition and the difference from the Mac's detached panel remain visible limitations.

Each row in `samples.png` retains one 84 × 50 RGB grid from the top right of the client. The recorder samples every fourth pixel on each axis and saves changed frames and endpoints. The [grader](verify.py) projects the interior's RGB change onto the settled difference. Timings start immediately before input dispatch. The Mac comparison measures window alpha over an excluded desktop. These measurements cannot establish a speed advantage or physical input latency.

The private watcher exercises the D-Bus protocol. It does not reproduce a GNOME extension's icon placement or a drag directly from the system tray. This run covers software Vulkan, mouse, keyboard and AT-SPI. Physical touch, spoken Orca output, Wayland motion and hardware GPU performance remain unverified here.

## Replay

From the repository root, regrade the archive with Python, NumPy and Pillow.

```sh
probe=evidence/verification/status-linux
python3 "$probe/verify.py"
```

A fresh recording requires Ubuntu ARM, the Linux build dependencies, the GTK desktop portal, Openbox, Xvfb, xauth, dbus-run-session, xdotool, Mesa lavapipe, Python GI, AT-SPI and Pillow. The runner creates temporary display, home and desktop settings directories.

```sh
scripts/prepare-linux
cargo build --locked --manifest-path ports/linux/Cargo.toml --example lightbox
out=$(mktemp -d)
bash "$probe/run.sh" "$PWD/ports/linux/target/debug/examples/lightbox" "$out/current"
python3 "$probe/verify.py" "$out/current"
```

The earlier binary used the code at `2703b63ed` with the same dependencies. The current binary includes the [status activation](../../../crates/glassloom/src/extra.rs), Linux registration and [held command](../../../crates/glassloom/src/menu.rs) changes in `d3538a180`, `6bb8dad24` and `32faebf4a`. For the earlier menu-only sequence, supply the old executable and add `--baseline` after a new output directory. Only archive grading checks the saved earlier failure.

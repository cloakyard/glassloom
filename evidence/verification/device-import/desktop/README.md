# Desktop device imports

[Lightbox](../../../../crates/glassloom/examples/lightbox/scene.rs) accepts one capture at a time. The app now reads or generates the selected image on a worker through `GlassAsyncImage::refresh`. Previously, it decoded the photograph and generated both pages while opening the window. Deferring those three buffers avoids 8,259,488 bytes of initial RGBA output at their source dimensions. This calculation covers raw pixels only. Process memory and upload time were unmeasured.

While a request is pending, the three Capture commands are unavailable. Escape cancels when no popup is open. Changing devices discards the pending request even if the replacement has the same capabilities. The prior image, title and count survive a cancellation or failure. Clear removes all three. An error or cancellation appears in the footer until the next request, device change or clear.

## What ran

The [provider replay](../../../../crates/glassloom/examples/lightbox/verify.rs) exercises the same Lightbox view, command handlers and image loader as the desktop app. It creates no Lightbox window or tray item. The Windows runtime still initializes its graphics device. All runs used Rust 1.101.0 on ARM64 on December 30, 2026.

| Platform | Input | Result |
| --- | --- | --- |
| [macOS 27.3.1, build 26C91](mac.txt) | GPUI headless, direct handler calls | 16 checks passed |
| [Windows 11 build 26300 in UTM 5](windows.txt) | Direct handler calls in a desktop session | 16 checks passed |
| [Ubuntu 26.10 in UTM 5](linux.txt) | GPUI headless, direct handler calls | 16 checks passed |

The Ubuntu report matched the ARM64 Docker replay byte for byte. Each run used the real JPEG decoder and validated RGBA data with simulated devices. The worker was held first at the permission step, then separately during transfer. Channels signaled when to interrupt the provider. The app committed 12 images across the following 16 checks.

| Checks | Observation |
| --- | --- |
| 3 initial captures | Scanner supplied Field record. Clear reset the count. Tablet supplied Contour study. Offline rejected all three commands. Camera supplied Delta survey. The resulting images measured 320 × 192 pt for both generated pages and 1672 × 941 pt for the photograph. |
| 3 failures | Permission denial, provider cancellation and a truncated PNG retained the previous photograph and count. The footer state distinguished denial, cancellation and a decoding error. |
| 8 interruptions | At each stage the driver cancelled, disconnected and reconnected, replaced Camera with Tablet, or cleared the board. It tried a stale Take Photo handler even though the new device could take photos. Each pending provider released its receiver. Each fresh sketch committed once. |
| 1 late result | A worker held an already generated scan while the view changed source and requested a photograph. Releasing the scan left only the photograph committed. |
| 1 owner close | Releasing the Lightbox view released the waiting provider. |

The Mac checkout, a fresh Lightbox starter from the source installer and a detached example using the registry check's example dependencies against a local library produced identical reports. Two example tests cover worker decoding and truncated JPEGs. The 37 focused Rust library tests cover menus, commands and bitmaps.

The [earlier 39-step recordings](../../../interaction/lightbox/README.md) cover native window input, focus and pixels on six desktop configurations. The [SwiftUI status comparison](../../status-mac/motion/README.md) and [Windows notification area study](../../status-windows/README.md) cover the actual status entry points. Those recordings predate the asynchronous provider. The new provider replay makes no claim about physical pairing, system permission dialogs, live camera or scanner behavior, device-disconnect latency, screen-reader speech or frame delivery.

## What the command comparison covers

The [component inventory](../../../../docs/components.md) counts the three actions in a command group. As in the [browser comparison](../commands/README.md), the application supplies a provider. The platform comparisons exercise presentation and selection, the provider replay checks the asynchronous work after selection, and both are needed for the command check.

| Desktop | Native comparison and input | Focus and accessibility |
| --- | --- | --- |
| macOS | [SwiftUI and Lightbox](../../status-mac/motion/README.md) tracked opening, hover, drag, release and cancellation. Both menus measured 129 × 82 pt with Scan Document enabled. | [AppKit accessibility traces](../../status-mac/README.md#swiftui-comparison) record focus and availability in the menu and panel while another app remains in front. |
| Windows | [Tray and in-window menus](../../status-windows/motion/README.md) opened in 27 and 252 ms respectively. The selection measured 113 × 24 px against SwiftUI’s 119 × 24 pt. | UI Automation bounds matched the highlight through Down, hover and drag. [Activation and dismissal](../../status-windows/README.md) returned focus to Capture. |
| Ubuntu | [Light and dark status menus](../../status-linux/README.md) received D-Bus activation, pointer drags and keyboard input. Disconnecting and reconnecting during a hold invalidated the action. | AT-SPI reported bounds, enabled rows and focus. The 114 × 24 px highlight matched the selected row. |

A [new Mac window run](mac-window.json) on December 30, 2026 replayed [all 39 steps](../../../../ports/lightbox.steps) with the asynchronous provider. The app was active and key at 2× on macOS 27.3.1 (26C91), Aqua, with standard contrast, transparency and motion. The [actions](mac-actions.tsv) recorded one scan, one sketch and one photograph. The [pixel grader](../../../../scripts/verify-lightbox.py) confirmed the visible contents, command highlight changes, removal, disabled rows and dismissal. The report preserves the measured areas and hashes, without the 39 raw images. The separate accessibility traces above cover focus.

Real paired transfers, native permission dialogs and spoken feedback remain open. The menu checks cannot establish their behavior. Retest the window on Windows and Linux when checking a physical provider. The new ARM guest runs above cover the command handlers with the fixture provider.

## Repeat

Use the desktop workspace for macOS and Windows. On Linux use the Linux manifest and prepared GPUI sources. A source-installed Lightbox application also accepts `cargo run -- --verify-imports`. A printed success line and exit status zero identify a completed replay.

```sh
cargo run --locked -p glassloom --example lightbox -- --verify-imports
cargo run --locked --manifest-path ports/linux/Cargo.toml --example lightbox -- --verify-imports
cargo test --locked -p glassloom --example lightbox
cargo test --locked -p glassloom --lib -- commands:: menu:: extra:: bitmap::
python3 evidence/verification/device-import/desktop/verify.py
python3 scripts/verify-lightbox.py
```

The [report checker](verify.py) compares ordered observations and the reported platform. To check another run, save the program's output and pass `--report PATH --host mac`, `--host windows` or `--host linux`. Use `--arch x86_64` for an Intel or AMD build.

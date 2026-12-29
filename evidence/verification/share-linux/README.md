# Linux ShareLink through the desktop portal

On December 30, 2026, Postcard opened the installed GTK chooser on [Ubuntu 26.10 ARM64](host.json) in UTM. Before the fix GTK could not associate any of the four choosers with the requesting window. Passing the X11 window ID to OpenURI attached all four to Postcard. Two independent runs with the rebuilt example produced identical [chooser](normal.json) and [refusal](denied.json) records.

| Request | What the desktop did | What Postcard reported |
| --- | --- | --- |
| Text, Escape | Closed the chooser with no receiver | Cancelled |
| Text, retry with Space | Opened local draft A with the original bullet and ampersand | HandedOff |
| URL | Opened local draft B with the query and fragment intact | HandedOff |
| URL, Escape | Left both earlier drafts unchanged | Cancelled |
| Text and URL on a restricted session bus | Rejected both OpenURI calls before launching a handler | Unavailable twice |

The [before capture](before.json) differs only in the four parent checks. Each GTK chooser exposed two installed test destinations through AT-SPI. While it was open, Share was disabled and unfocused. After each cancellation, return from the destination or refusal, Postcard became active and Share regained keyboard focus. Each request completed once. The [desktop preview comparison](../postcard-preview/README.md) separately checks the review surface against SwiftUI, including preview selection, pointer and keyboard presentation and dismissal.

## Reproduce

Replay the saved records with Python 3.10 or newer.

```sh
python3 scripts/verify-share-linux.py
```

For a live run, build the Linux example with the [Linux port](../../../ports/linux/Cargo.toml) and use a new output directory. The Ubuntu test used Rust 1.101.0, software Vulkan (Mesa lavapipe), Xvfb at 1×, Openbox, xdotool, xprop, AT-SPI, Python GI with GTK 3, desktop-file-utils, D-Bus, xdg-desktop-portal and its GTK backend. The [driver](../../../ports/linux/share_portal.py) uses the system Python. Run as an ordinary user.

```sh
cargo build --locked --manifest-path ports/linux/Cargo.toml --example postcard --target-dir target/linux
scripts/check-share-linux target/linux/debug/examples/postcard target/portal-run
python3 scripts/verify-share-linux.py --captures target/portal-run
```

The harness creates a temporary home, two private session buses and two [local draft receivers](../../../ports/linux/share_receiver.py). It registers handlers only inside that home and passes a recipient-free mailto URL. It sends no mail and requires no account. The [two bus refusals](bus.json) identify the destination, interface and method. This distinguishes policy denial from a missing portal, which also reports Unavailable. Keep the raw session logs local because they include process identifiers and filesystem paths. Individual providers may impose further restrictions.

This verifies the X11 path. Native Wayland parent export, other portal backends, real mail accounts, spoken output and GPU frame timing remain outside this run. A completed handoff says nothing about eventual delivery.

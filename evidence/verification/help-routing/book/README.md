# Opening a macOS Help Book

On December 30, 2026 two fresh runs on macOS 27.3.1 (26C91, ARM64), Xcode 27.3 (27C47) gave [identical observations](results.json). Each run built three locally signed apps and indexed three books under new identifiers. The [SwiftUI reference](../../../../reference/interaction/HelpBookReference.swift) uses `HelpLink(anchor:book:)`. The [Glassloom example](../../../../crates/glassloom/examples/button/grid.rs) uses the same topics with the desktop and touch presentations.

| Profile | Button bounds | First visit | Next three visits | Held presses cancelled |
| --- | --- | --- | --- | --- |
| SwiftUI | 24 × 24 pt | AXPress | AXPress | Untested |
| Glassloom desktop | 24 × 24 pt | Quartz click | AXPress | 3 |
| Glassloom touch layout on macOS | 44 × 44 pt | Quartz click | AXPress | 3 |

The [replay](../../../../reference/interaction/HelpBookReplay.swift) checked three AXButton names per app, enabled states and absence of AXURL. The disabled button returned zero from AXPress in each app. That only confirms delivery. The replay also required the app to stay active and the viewer to remain closed after 400 ms. Each app then opened Arrival, Session, Arrival and Session. For every visit the replay read the expected web area title, heading and text in the system Help Viewer. A launch alone cannot pass.

With the pointer down on Arrival, the Glassloom fixture changed its topic and restored it, switched between the default and explicit book identifier and restored it, or disabled and re-enabled it. Each change used a separate press. The trace records both key events for each pair. The viewer stayed closed after each release. A fresh click at the same point opened Arrival.

## Use in an app

Package an indexed Help Book under `Contents/Resources`. Set `CFBundleHelpBookFolder` to the folder name and `CFBundleHelpBookName` to the book identifier in the app's Info.plist. Index named anchors with `hiutil -I corespotlight -C -a` before signing. See [the fixture builder](../../../../scripts/verify-help-book.py) for the complete layout and command.

```rust
#[cfg(target_os = "macos")]
let arrival = glassloom::GlassHelpLink::anchor("arrival", "Arrival help", "arrival", None)
    .expect("valid Help Book anchor");
```

Pass `Some("org.example.travel.help".into())` as the final argument to name a registered book explicitly. The [constructor](../../../../crates/glassloom/src/button/help.rs) rejects blank names and embedded NULs. The private [AppKit bridge](../../../../crates/glassloom/src/button_access.m) accepts UTF-8 byte slices with lengths. A null book selects the host's default. It copies the slices to NSString on the main thread before calling `openHelpAnchor:inBook:`. AppKit supplies no completion signal. Check the installed book separately for missing topics.

## Repeat

Regrade the report on any host with `python3 scripts/verify-help-book.py`. A fresh capture needs a prepared macOS checkout, Xcode, Accessibility and event posting access, an unlocked foreground session and the Help Viewer closed. Leave the pointer and keyboard idle. The script creates disposable signed bundles under `target` and lets the system open their embedded books. It refuses to overwrite an existing report.

```sh
cargo build --locked -p glassloom --example button_sizes
out=$(mktemp -d)
bin="${CARGO_TARGET_DIR:-target}/debug/examples/button_sizes"
python3 scripts/verify-help-book.py --capture "$bin" "$out/first.json"
python3 scripts/verify-help-book.py --capture "$bin" "$out/second.json"
cmp "$out/first.json" "$out/second.json"
```

These observations cover English pages in the bundled book, accessible bounds and synthetic input. Other registered books, missing topics, nested panel focus, spoken output, physical touch and visual fidelity remain unverified here.

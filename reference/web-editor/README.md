# Field Notes on iPhone and iPad simulators

The [fixture](EditorHost.swift) loads the packaged Web editor from a loopback server in WKWebView. The [UI test](EditorTests.swift) enters a title through the system keyboard, rotates with the field focused, switches Solid controls on and off, drags the title size and undoes once. It checks the title throughout. A second undo must be unavailable.

On December 27, 2026, Xcode 27.3 on macOS 27.3.1 ran the extracted [development ZIP](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/hardware/README.md) `003455be9ade`. Both XCUITest runs saw one keyboard, preserved the inserted digits in `777Above the tree line` and returned to WebGL 2 after the solid treatment.

| Simulator | Web view width in points | Title size in pixels |
| --- | --- | --- |
| iPhone 17, iOS 27.3 | 402 → 750 → 402 | 36 → 51 → 36 |
| iPad A16, iPadOS 27.3 | 820 → 1180 → 820 | 36 → 51 → 36 |

On iPad the keyboard can leave a portrait web view wider than it is tall. The test checks app orientation independently and waits for the web view to recover its starting width. Keyboard counts and the final dragged size are observations. The test allows different insertion points and drag distances.

## Repeat

Install Xcode with an iOS 27 simulator runtime and XcodeGen. Extract the [Web package](../../ports/web/README.md). From the checkout run the two tests in sequence.

```sh
python3 scripts/check-webkit-editor /path/to/glassloom-web iPhone
python3 scripts/check-webkit-editor /path/to/glassloom-web iPad
```

The [runner](../../scripts/check-webkit-editor) verifies the checksums, creates a temporary simulator, builds the test app, then shuts down and deletes that simulator. Each run requires one successful `Editor verified` record. A successful replay covers the embedded browser with synthetic input. Shipping Safari, hardware WebGPU, physical touch, screen readers, GPU loss and display timing still need separate tests.

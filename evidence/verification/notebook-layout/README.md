# Field Notes toolbar and inspector

[Results](results.json) · [Desktop scene](../../../crates/glassloom/examples/notebook/scene.rs) · [Web editor](../../../site/src/notebook.ts)

Move the inspector to the leading edge, switch to the system action, hide and show it, then remove Pin Note. On the next launch the system action should still be at the leading edge. The Pin Note shortcut still works while its toolbar button is absent. Reset restores the trailing Details button and Pin Note.

The three launches cover 53 checkpoints per desktop appearance. The [grader](../../../scripts/verify-notebook-layout.py) checks the saved choices, peer bounds, enabled state, actual focus target, slider value and pixels at both edges of the inspector. It also checks that the customization buttons fit inside the toolbar without overlapping. The 608 pt window gives the inspector the full content area. The 800 pt window keeps the note visible. Escape and Done return focus to the originating editor, including Location.

## Observations on December 30, 2026

| Host | Input and evidence |
| --- | --- |
| macOS 27.3.1, Xcode 27.3, Metal at 2× | GPUI keys and pointer actions in a hidden window. AppKit accessibility locates buttons. The field focus check uses the actual GPUI focus handle because the hidden window does not expose a focused text peer. [Light](mac/regular/light/states.json) and [dark](mac/regular/dark/states.json) |
| Windows 11 ARM, build 26300.10251, UTM at 96 DPI | SendKeys, pointer and UI Automation. The popup owns the accessible tree while open. [Narrow window](windows/compact/states.json) |
| Ubuntu 26.10 ARM, UTM, software Vulkan on X11 at 1× | Xvfb, xdotool and AT-SPI. [Restored layout](linux/restored/states.json) |
| Web on macOS | [Browser results](web.jsonl) cover Chromium, Firefox and WebKit in light and dark appearances at 390, 820 and 1152 CSS px. Playwright uses simulated touch at 390 and 820, a mouse at 1152 and keyboard input throughout. The 18 opaque cases check behavior. Six further Chromium cases exercise the live WebGPU canvas with SwiftShader. |

A pointer press in Chromium used to move focus out of the editor and replace the Pin label before mouse-up. That could cancel the click. Text updates now leave unchanged nodes in place. The [browser test](../../../site/scripts/test-notebook-layout.mjs) clicks Pin immediately after reloading, checks 44 px touch targets and tests malformed and denied storage. The [original command sequence](../../web/notebook.json) also compares the desktop menu order, keyboard actions and editing states.

## SwiftUI comparison

The [macOS 27.3.1 trace](swiftui.json) exercised Hide Toolbar and Show Toolbar through the actual View menu. It confirmed the keyboard equivalents and recorded the inspector binding in both states. Show Inspector remained disabled in this host, so its two binding changes are identified separately. SwiftUI left Customize Toolbar available with the toolbar hidden. Field Notes disables the in-window editor in that state. The [iPhone](../../interaction/apple-27/catalog/0.3/sequence/iPhone.json) and [iPad](../../interaction/apple-27/catalog/0.3/sequence/iPad.json) references used XCTest on 27.3 in both appearances. They cover the inspector shortcut and dismissal, toolbar commands and search placement.

The placements and reset sequence test Glassloom’s named slots. The [Lightbox comparison](../../interaction/lightbox/README.md) also moves, removes and replaces the sidebar action. The mobile reference places a system search item. Field Notes uses an inspector action and an app-owned preference. The commands do not reproduce the system drag palette or establish pixel or animation timing parity. Spoken feedback, physical touch, guest dark mode and live resizing remain unmeasured in this replay.

## Reproduce

Run from the repository root with Python, Pillow and the project test dependencies. Use a fresh output folder so the first launch has no preferences.

```sh
python3 scripts/verify-notebook-layout.py
python3 scripts/test_notebook_layout.py
python3 scripts/verify-notebook-layout.py --plan target/desk.json --mac target/desk-study
```

Use the same plan with the [Windows driver](../../../ports/windows/search-panel.ps1) and the [Linux capture script](../../../scripts/capture-search-linux) with `--desk`. The [SwiftUI reference](../../../reference/interaction/NotebookCommands.swift) accepts `--layout-study` with the standard [reference build](../../../.github/workflows/commands-reference.yml) and a fresh `STUDY_OUT` directory. It skips clipboard actions. For Web, serve the built site on port 4321 or set `SITE_URL`.

```sh
node site/scripts/test-notebook-layout.mjs
node site/scripts/test-notebook-layout.mjs --webgpu
```

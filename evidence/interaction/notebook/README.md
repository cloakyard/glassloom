# Field Notes commands

[Example](../../../crates/glassloom/examples/notebook/scene.rs) · [Inputs](../../../ports/notebook.steps) · [Study](../../../docs/research.md#commands-in-field-notes) · [Windows recording](https://github.com/cloakyard/glassloom/actions/runs/49301141541)

The Linux and Windows runtime comes from `5bd26478`. The Mac used the same runtime at `14974b62`. The same 46 states cover four menus, two independent fields, a configurable toolbar, an inspector and a sidebar. The app starts as a draft with an empty archive. Archive Copy has no handler until Pin Note is active. Mark Draft and Save Snapshot exercise insertion and replacement. Removing the toolbar button leaves Pin Note available from the menu and keyboard. The text fields share a private clipboard.

## What the recordings show

- [Linux](linux/results.json) has four light X11 runs at 1×, 1.25×, 1.5× and 2× and four Wayland runs in light and dark at 1× and 2×. Each uses software Vulkan. The AT-SPI trees include command order and availability, focus, field text and selections. A 1600-pixel X11 display clipped the initial 2× client. That case was repeated on a 1920-pixel display. The optional first-draw images are outside the 46 graded states.
- [Mac](mac/results.json) has light and dark runs on [macOS 26.7.3 arm64](https://github.com/cloakyard/glassloom/actions/runs/49301691346), 1× with Reduce Transparency and Reduce Motion. The shared steps use simulated pointer and key input from the probe. The extra [15 native steps](../../../ports/notebook-mac.steps) per appearance ask AppKit to validate the menu and invoke the item if enabled. Each JSON snapshot precedes invocation. Each corresponding PNG follows it. The verifier checks twelve key equivalents and modifier masks, group order, availability and visible effects. AppKit’s extra input services follow the application commands in Edit. The native probe does not click through the system menu bar.
- [Windows](windows/results.json) has light and dark runs at 96 DPI on Windows Server 2022. Each observation records one 800 × 460 client. These checks use the visible preview and window observations. Only Linux records the exact text selection and focused control.

The verifier samples fixed workspace colors and measures the colored preview's vertical extent. It compares independent regions for archive counts, toolbar changes, menu availability, snapshots and edited text. Changed area counts logical square points where a channel differs by more than 15 levels. Undo and Redo must restore the earlier preview. An unavailable shortcut must leave the archive unchanged.

SwiftUI parity, physical menu-bar input, system clipboard interoperability, multi-window routing, real GPU behavior and screen reader speech remain open. The toolbar example toggles one button within the session.

## Repeat the checks

Run `python3 scripts/verify-notebook.py` with NumPy and Pillow. For fresh runs, use `./scripts/compare-scroll-bars-linux --notebook` or the **Notebook command runtime** workflow. Pass an individual capture directory with `--linux PATH` or `--desktop PATH`. Keep both desktop themes together. Use `--write` only when replacing the archived results after inspecting new captures.

## Shared glass strength

[Separate Linux sweep](tuning/results.json) · [Pixel checks](../../../scripts/verify-notebook-tuning.py)

The same example opens the inspector, then moves its slider from Regular to Clear, Frosted and back to Clear. Each adjustment is followed by a mouse opening of Notebook and Escape. Nine states per configuration include the start, four inspector views and four open menus. The AT-SPI trace checks the value, enabled commands and return focus for each change.

With Notebook open, the verifier compares each pair of strengths in the panel and four individual buttons. Each must change by more than four levels in at least one channel over at least 500 square points. The preview and fields must stay identical at a fixed menu state. The menu's shadow reaches the top of the preview. Comparing it across open and closed states would include that shadow. The final Clear image must reproduce the entire initial Clear image exactly, with the menu open and closed. All eight runs passed. The sweep measures control response within Glassloom. It does not establish an optical match to Apple’s material.

Run `./scripts/compare-scroll-bars-linux --notebook-tuning` to capture new data, or `python3 scripts/verify-notebook-tuning.py` to recheck the 72 saved states.

## SwiftUI comparison

The [corrected reference run](https://github.com/cloakyard/glassloom/actions/runs/49325880736) on macOS 26.7.3 uses a distinct application menu and checks the effects of Pin Note and Archive Copy. The older run selected a different menu with the same title. Use the [17 reference states](swiftui/frames.json) and [comparison](swiftui/results.json) with `python3 scripts/verify-notebook-reference.py`.

The 12 shortcuts match after mapping the three Toggle labels to the initial SwiftUI verbs. The labels and availability still differ. SwiftUI changes Pin Note to Unpin Note. Its second inspector command was still Show Inspector and left the binding true. Customize Toolbar stayed enabled with the toolbar hidden. Glassloom uses stable labels, closes the inspector on the second invocation and disables customization while hidden. AppKit validation snapshots precede each Glassloom command. SwiftUI samples follow each action. These are programmatic menu checks on a single host.

# Quill on desktop

[Replay results](results.json) · [Public example](../../../../crates/glassloom/examples/quill/scene.rs) · [Checks](../../../../scripts/verify-quill-desktop.py) · [Mutation tests](../../../../scripts/test_quill_desktop.py)

Each replay drives the mounted 640 × 488 pt editor through 89 steps. The example uses a synthetic note and a private clipboard. Select text by holding and dragging, apply styles to mixed selections, copy a styled range, paste beyond an emoji, move through a soft wrap, undo a replacement and edit two fields without changing the document undo history. The [Mac](mac/host.txt) runs use the hidden Metal host on an Apple M2 Max with macOS 27.3.1 (26C91), Xcode 27.3, scripted keys and pointer events, light and dark appearances at 2×. The [Windows 11 ARM64 guest](windows/host.json) used build 26300.10251 at 96 DPI with SendKeys, mouse input and UI Automation. The [Ubuntu 26.10 ARM64 guest](ubuntu/host.json) used X11 on Xvfb at 1× with software Vulkan, xdotool and AT-SPI. All 356 states check field text, command availability, active commands and focus. AppKit additionally exposes individual UTF-16 selection ranges. The other two hosts expose checked state as a boolean, so the independent mixed-state comparison uses the editor and the rendered text.

## What the comparisons cover

- **TextEditor** matched the document contents and UTF-16 selections in all eight [SwiftUI Quill states](../../../interaction/quill/mac/swiftui/conditions.json) on each run. That reference used the text view backing SwiftUI on macOS 26.7.3 (25G342), a light key window at 1× with reduced motion and transparency and explicit range changes. The native title change covered 66 × 17 pt at (4, 0). [Glassloom on Mac](mac/light/title.png) measured 65 × 20 pt at (11, 8). Selecting the wave emoji encloses both UTF-16 units. Removing it and undoing restores the selection and the rendered line. A lateral key at a wrap moves the painted caret to the next line without consuming another character. Different installed fonts can change the wrap location.
- **TextEditingCommands** retained shorex after typing x at the end of shore in the replacement field, undoing, redoing and leaving the field. The document remains hill with its own undo history. The toolbar, private cut, copy and paste, field shortcuts and focus transfer use real controls. We separately rechecked the [Notebook menu traces](../../../interaction/notebook/README.md) for the Edit command group, including Cut, Undo, Redo and Select All. Those traces use earlier OS builds. Quill itself routes shortcuts directly to its fields.
- **TextFormattingCommands** reported mixed Bold and Plain for the [partly styled title](mac/light/mixed.png). Applying Bold again covers both lines. Undo restores the original runs. Underlining the entire word shore twice retains the selection so typing hill replaces the entire word. The rich paste test checks the destination byte offsets and the underline state of the last pasted character. Toolbar state alone cannot pass. The painted text must change for Bold, Italic and Underline, and move independently for Left, Center and Right.
- **TextInputBorderShape** changes the unfocused replacement field and the focused Find ring together. The two fields keep their accessibility bounds. The [SwiftUI outline](swiftui/iPhone-light-Capsule.png) at 240 × 100 pt and the [desktop field](mac/light/capsule.png) at 130 × 24 pt both include their center. At 16% of the height from the left and 5% from the top, the rounded outline includes the sample while the capsule excludes it. The check fits a circular arc independently to each corner. The field targets are 0, 6 and 12 pt. The 3 pt focus ring targets 3, 9 and 15 pt. Changing strength between Clear and Frosted must change the editor and both fields while retaining the capsule. The fit describes visible edges only. SwiftUI’s internal curve construction remains unknown.

The [iPhone 17](../../../interaction/apple-27/catalog/0.3/sequence/iPhone.json) and [iPad A16](../../../interaction/apple-27/catalog/0.3/sequence/iPad.json) simulator references used iOS and iPadOS 27.3 (24C64), both appearances and standard motion, contrast and transparency. [XCTest](../../../../reference/catalog/CatalogTests.swift) used simulated taps, typing and shortcuts. The checker verifies the four passing test records and the hashes of all eight retained outline screenshots. The simulator command tests use capitalized words and release field focus through Done. The desktop study uses lowercase fixture text and returns focus to Notes.

## Dark appearance

[Earlier Mac rendering](before-dark-start.png) · [Current Mac rendering](mac/dark/start.png)

The example originally kept a bright pastel backdrop under white text in dark appearance. It now follows the window appearance for the gradient, header and footer. Six text regions on glass went from 2.45–2.52 to 7.96–13.68 in the opening frame. The check compares the 1st and 99th percentiles of linear relative luminance in each region, using (high + 0.05) / (low + 0.05), and requires at least 4.5 in each. This is a rendering guard for the sample. It does not audit all text, disabled states or the optional dynamic luminance policy.

Both Mac appearances were recorded again. All 89 light PNG files and the state record were byte-identical. The Windows light run predates the appearance change. Ubuntu light was recorded again with the final binary. The light branch retains the same colors. Dark guest rendering remains unverified.

## Checking actual font variants

The first [Ubuntu run](ubuntu-before/host.json) selected [Bold](ubuntu-before/bold.png) with no visible difference from the [original selection](ubuntu-before/title.png). Extending a partly bold selection to full Bold also left the text unchanged, even though the toolbar and style records changed. An installed family name alone cannot guarantee distinct rendered variants. The shared Linux document editor now checks font IDs for regular, bold, italic and bold italic before wrapping text in the default system family. If two IDs coincide it looks for a complete installed family. It caches the result per view. Explicit application fonts retain their family.

On the same Ubuntu guest the title changed over 638 pt², extending Bold changed 483 pt² and adding Italic changed 1160 pt². The verifier compares the first two lines without the toolbar. An sRGB channel difference greater than 12 counts as a changed pixel. We divide the changed pixel count by the square of the scale.

In the [Debian 13 X11 preflight](debian-before/host.json), toggling Italic changed both the command and the recorded run. The title changed by **zero pixels** between [Bold](debian-before/uniform.png) and [Bold Italic](debian-before/italic.png). [Font discovery](debian-before/fonts.txt) reported the same Book face for both `fc-match sans-serif` and `fc-match "sans-serif:style=Bold Italic"`. Only Book and Bold were available for DejaVu Sans. The Linux build image now requests `fonts-dejavu-extra`. The test rejects the captured failure. Applications that supply their own fonts need to provide their italic and bold variants too.

## Formatting cost

A mixed command now stops scanning at the first conflict. Clear skips the initial enabled-state scan. [The benchmark](measure.py) extracts the Rust formatting methods from the parent of `988733ce2` and from that revision. It uses the same synthetic spans, minimal alignment and checkbox enums, rustc 1.101.0 with `-O`, two warmup pairs and twelve timed pairs per case, alternating order on the M2 Max. Adjacent runs alternate Bold and share Underline. The first conflict occurs on the second run.

| Runs and command | [Median before → after](timing.json) | [Repeat](repeat.json) |
| --- | ---: | ---: |
| 8 mixed Bold | 26.7 → 8.8 ns | 26.8 → 9.4 ns |
| 8 uniform Underline | 27.0 → 25.5 ns | 26.6 → 25.3 ns |
| 8 Clear | 75.5 → 50.8 ns | 75.4 → 51.0 ns |
| 4,096 mixed Bold | 10,133 → 28 ns | 8,628 → 25 ns |
| 4,096 uniform Underline | 8.58 → 8.03 µs | 8.63 → 8.07 µs |
| 4,096 Clear | 19.89 → 11.38 µs | 20.31 → 12.00 µs |

These are model operations. A conflict near the end still requires a longer scan. Input dispatch, shaping, layout, painting and comparison against SwiftUI frame latency are outside this benchmark.

## Recheck

Run from the repository root with NumPy and Pillow. The benchmark requires Git history for both revisions.

```sh
python3 scripts/verify-quill-desktop.py
python3 -m unittest scripts.test_quill_desktop
python3 scripts/verify-quill.py
python3 scripts/verify-notebook.py
python3 scripts/verify-notebook-reference.py
python3 evidence/verification/text-editor/desktop/measure.py
```

Use `python3 scripts/verify-quill-desktop.py --mac /tmp/quill-mac` for a fresh Mac run and `--plan /tmp/quill.json` to export the guest input plan. Study mode requires `--quill-study` and `GLASS_TRACE_FIXTURE=1`. It records the entire note, both fields and their selections. Use synthetic input only. The archive shares identical PNGs within each run using the `image` name in every state.

The hidden Mac replay has no wheel input. The [foreground study](../../../interaction/quill/README.md) covers wheel travel. These runs leave real input method candidate windows, system clipboard formats, screen reader speech, assistive selection geometry, increased contrast and thick borders, enlarged desktop text, physical touch selection and frame pacing unverified.

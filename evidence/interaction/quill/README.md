# Editing in Quill

[Example](../../../crates/glassloom/examples/quill/scene.rs) · [Inputs](../../../ports/quill.steps) · [Checks](../../../scripts/verify-quill.py) · [SwiftUI reference](../../../reference/interaction/QuillReference.swift)

The editor and two search fields share one in-memory clipboard and a glass strength. Each field owns a separate selection and history. The sample has 14 paragraphs, including an empty one, composed and decomposed accents, an emoji and a paragraph that wraps.

## What a recording establishes

Each step records a window image and the document state. The runner opts into the example’s `GLASS_QUILL_REPORT` file for this synthetic note. It contains the entire note, so leave that variable unset when working with private text. The columns in `edits.tsv` are the step, UTF-16 selection start and end, availability of undo and redo, alignment, non-plain runs and UTF-8 text in hex. Each run gives the start and exclusive end byte offsets followed by three flags for bold, italic and underline.

The checker reconstructs the expected text from the sample and the edits, then checks every range, run and history transition. It checks where each platform actually wraps. At the break, Right moves the visible caret to the following row at the same text offset. End then selects through the paragraph boundary with Shift held. The checker also requires actual image changes in the letters, the three fields and the focus outline. It compares the restored pixels after undo, redo, scrolling back and resetting.

[Linux](linux/results.json) covers X11 and Wayland with software Vulkan at 1× and 2×. AT-SPI provides independent text, selection, checked state and focus observations. The check converts UTF-16 offsets to Unicode scalar indices before comparing them. Wayland captures the pointer, so the drag release comparison skips a 19 × 28 pt region around the pointer to the right of the third line. [Windows](windows/results.json) covers Windows Server 2022 at 96 DPI.

The [original X11 recording](before/) shows an active toolbar with unchanged text. GPUI used its regular fallback font for both styles when the virtual family was unavailable. Resolving the family before requesting variants restored both changes. The table counts the area of pixels in the first two lines with a channel difference greater than 12 in sRGB. Areas are divided by the square of the display scale.

| Recording | Bold (pt²) | Italic (pt²) | Soft wrap in UTF-16 |
| --- | ---: | ---: | ---: |
| X11 before, 1× | 0 | 0 | — |
| X11 and Wayland, 1× | 638 | 1160 | 147 |
| X11 and Wayland, 2× | 539.75 | 977.75 | 147 |
| Windows, 96 DPI | 512 | 581 | 154 |
| Mac, 1× | 573 | 678 | 147 |

## SwiftUI comparison

The [Mac recording](mac/results.json) used macOS 26.7.3 and Xcode 26.6 at 1× with Reduce Motion and Reduce Transparency on. The AppKit view backing SwiftUI’s `TextEditor` received explicit selection and replacement ranges. The Glassloom probe dispatched keys and pointer events. The two paths produced identical text and UTF-16 selections for eight states from opening to deleting the first two lines. The reference never touches the pasteboard.

Both editing regions measure 592 × 216 pt. Subtracting the opening frame from the selected title measures the changed area, including the removed caret. Its bounding rectangle in SwiftUI was (4, 0) with size 66 × 17 pt. Glassloom’s was (11, 8) with size 65 × 20 pt. The inset and row height differences accumulate over the document. The compact scroll thumb and system editor padding need further comparison. This Mac recording does not establish material parity with transparency enabled.

## Repeat the comparison

Run `python3 scripts/verify-quill.py` to regrade the archived recordings. On a configured Linux checkout run `scripts/compare-studio-linux --quill` to build the example and replay both display servers at both scales. The [desktop workflow](../../../.github/workflows/studio-runtime.yml) builds the Mac probe and Windows example. Use `python3 scripts/verify-quill.py --desktop PATH` on an extracted Quill artifact.

The first [Windows recording](https://github.com/cloakyard/glassloom/actions/runs/49366118122) used `5d85ded0`. The private clipboard later gained styled fragments and the editor gained owned document snapshots. Linux repeated all 268 frames at `87948e75` with identical images, observations and edit traces. A [Windows repeat](https://github.com/cloakyard/glassloom/actions/runs/49369437903) at `9ddbc77d` gave the same 67 images and edit trace. Only the window identifier changed in the observations. This replay cuts plain text. Rust tests cover the styled clipboard, including identical text with different attributes, and cancellation of marked text.

Live input methods, long-document latency, mixed-direction shaping, VoiceOver, Windows multiline range geometry and system rich text interchange still need separate checks. Differences in a renderer’s pixels show that styles change, without establishing visual parity with the system editor.

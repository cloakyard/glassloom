# TextEditor on the Web

Typing over a selection split the first letter into a separate undo step. Replacing the wave in “Bay 🌊” with “fox” and pressing Undo left “Bay f”. One Undo now restores the whole emoji and places the caret just after it. The same caret rule applies after deleting a character to either side of the caret or committing a marked replacement. Cut and paste commands keep their own selection history.

For mixed writing directions, put `dir="auto"` on the textarea and pass `{alignment: "start"}` to [createTextDocument](../../../../ports/web/text-document.mjs). The Arabic line starts on the right, and the Latin lines start on the left. The default left alignment remains unchanged. Compare [previous WebKit](before/light-web.png), [current WebKit](light-web.png) and [SwiftUI](light-selected.png). The [dark WebKit](dark-web.png) and [dark SwiftUI](dark-selected.png) images show the same change.

## Native and browser comparisons

On December 29, 2026 we compared a 592 × 216 editor in headless Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 on an Apple M2 Max, macOS 27.3.1 (26C91). Each browser used scripted keyboard and pointer input, with an accessible textbox named Notes. The [test](../../../../site/scripts/test-text-editor.mjs) compares the text and both UTF-16 selection endpoints.

- The [Quill trace](../../../interaction/quill/mac/swiftui/conditions.json) used macOS 26.7.3, a visible key window, light appearance and 1× scale with reduced motion and transparency. Eight states per engine cover selecting a title, adding a line, typing and deleting a range. The browser deletes with Backspace to keep the system clipboard untouched.
- The [new SwiftUI study](Reference.swift) used Xcode 27.3 and a hidden, non-key window at 2×, light and dark appearances, standard motion, transparency and contrast. It drives the NSTextView backing TextEditor and checks the AX text area role and selected range at each step. A second capture reproduced the [16 states per appearance](swiftui.json) exactly. Chromium received composition commands through its input method API. Firefox and WebKit received synthetic composition events. Marked text appears in the field while the model keeps its last committed value.

| Check | [Earlier](before.jsonl) | [Current](after.jsonl) |
| --- | ---: | ---: |
| Eight Quill states in each engine | 24/24 | 24/24 |
| Deletion, replacement typing, marked text and undo or redo | 72/96 | 96/96 |
| All three paragraphs painted on their leading edges with automatic direction and requested start alignment | 0/6 | 6/6 |
| Insertion offsets from pointer hits on formatted Hebrew and Latin text | 72/72 | 72/72 |
| Wrapped movement, reverse selection and scroll return at 100% and 200% text size | 12/12 | 12/12 |

The native first line ended at offset 86. The browser’s fixed-width grid ended it at 60 and at 28 with enlarged text. Both moved through a visual break without changing the underlying paragraph. The decorative text layer followed the native field within 1 CSS pixel on scrolling to the end and back. The browser and SwiftUI use different typefaces, padding, insets and focus painting. The pixel comparison checks paragraph placement only. These runs do not verify real candidate windows, physical touch selection handles, assistive range geometry, screen reader speech, mobile keyboards or animation timing.

A separate [extracted package run](package.jsonl) matched the same text, selections, paragraph edges and pointer offsets. In dark Firefox at 200% the end-of-document scroll stopped at 2,316 CSS pixels instead of 2,328. The caret reached the final character, the two text layers scrolled together and both returned to zero.

## Checking the first and last visible characters

On December 29, 2026 we ran the same Web package (`glassloom-abcd77bdad9aa63f`) on [macOS 27.3.1](scroll-mac.jsonl) and [Debian 12 ARM64](scroll-linux.jsonl) in a container. Each run used Playwright keyboard input in Chromium, Firefox and WebKit, in both appearances at 100% and 200% text size. The field measured 592 × 216 CSS pixels. All 24 sequences reached both document ends, including the return from a reversed selection.

The [previous CI check](https://github.com/cloakyard/glassloom/actions/runs/52557883092/job/162617067454) required the return scroll offset to be zero. We reproduced the failure in Linux Chromium. Both Chromium and WebKit on Linux scroll 13 px at normal size and 14 px at enlarged size into the top padding and line spacing. The first character starts within 0.5 px of the field edge. Firefox on Linux and all three engines on macOS return to zero. The first visual line also ends at different offsets on the two systems because the available fonts differ.

The [test](../../../../site/scripts/test-text-editor.mjs) now records both scroll positions and the vertical distance from each edge character to its viewport edge. It compares the native and document selections, requires the formatted layer to follow within 1 CSS pixel and checks both character rectangles against the field with the same rounding tolerance. The largest excursion was 0.5 px below the field in Linux WebKit. In separate Chromium checks, clipping either end by 20 px, shifting the formatted layer by 12 px or leaving a stale document selection each caused a failure. This checks the text bounds and leaves the browser in charge of caret scrolling.

## App replay

On the rebuilt 0.3 site, the [Quill replay](../../../../site/scripts/test-quill.mjs) passed 67 steps per appearance in [Chromium](quill/chromium.json), [Firefox](quill/firefox.json) and [WebKit](quill/webkit.json). These 402 states use the opaque path with a 1,080 × 1,160 viewport. Chromium also selected Blue with an emulated double tap in a narrow viewport. Formatting, scrolling with the decorative layer attached and undo all passed. The [Chromium](package/chromium-validation.json) and [WebKit](package/webkit-validation.json) hardware tests exercised separate GPU surfaces in the same Web ZIP. They do not measure editor rendering latency.

## Plain note cost

The [paired command check](compare.mjs) matched 45,000 model states across 500 seeded mixed-language notes. Every step compared the returned value, text, selection, saved state, undo and redo availability, alignment and style runs.

Plain revisions no longer allocate a formatting byte for every UTF-16 code unit. The first style change creates the style map. The [model benchmark](measure.mjs) replaces the last character of a fixed-length mixed-language note and reads its formatted runs. It also checks undo and redo. Node 26.15.1 ran four warmup pairs and twelve measured pairs per case in alternating order. These medians include JavaScript model work only. They exclude DOM, input event delivery, layout and painting.

| UTF-16 code units | Replacements per batch | [First run](timing.json) | [Repeat](repeat.json) |
| --- | ---: | ---: | ---: |
| 128 plain | 16,000 | 707 → 262 ns | 689 → 265 ns |
| 65,536 plain | 200 | 72.4 → 15.0 µs | 71.8 → 14.3 µs |
| 65,536 with one bold run | 200 | 81.8 → 81.4 µs | 78.5 → 79.3 µs |

Counting the initial large plain draft and 80 replacements, storage allocated through the Uint8Array constructor fell from 5,308,416 bytes to zero. Text and revision objects still take memory. The formatted case showed no consistent speedup.

## Replay

From the repository root, use a new output directory and the installed Playwright browsers. Pass the extracted glassloom-web directory in place of the build directory to check a ZIP. Add `--frames existing-folder` to save the paired WebKit shots.

```sh
study=evidence/verification/text-editor/web
node ports/web/build.mjs target/editor-preview
node site/scripts/test-text-editor.mjs target/editor-preview
git show f4af62d8e:ports/web/text-document.mjs >target/previous-text-document.mjs
node "$study/compare.mjs" target/previous-text-document.mjs ports/web/text-document.mjs
node "$study/measure.mjs" target/previous-text-document.mjs ports/web/text-document.mjs
```

To repeat the app replay, start the site on port 4321. Run the following from the site directory. For a different port, set SITE_URL to the local preview origin.

```sh
node --input-type=module <<'JS'
import {chromium, firefox, webkit} from "playwright";
import {checkQuill} from "./scripts/test-quill.mjs";
for (const engine of [chromium, firefox, webkit]) {
  const browser = await engine.launch();
  try { await checkQuill(browser, false); }
  finally { await browser.close(); }
}
JS
```

To repeat the comparison with the previous build, run its Web build at commit `f4af62d8e` and pass its output to the current test with `--baseline`. On macOS with a 2× display the following commands record the native side without activating a window.

```sh
swiftc -parse-as-library "$study/Reference.swift" -o target/editor-study
target/editor-study target/editor-reference
diff -u "$study/swiftui.json" target/editor-reference/swiftui.json
```

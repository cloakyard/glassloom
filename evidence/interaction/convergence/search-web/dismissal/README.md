# Tapping while Search returns on iPad

On the iPad A16 simulator the Web example now matches SwiftUI in **10 of 10** paired outcomes, up from six. When the keyboard starts to leave, a second tap on the contracting Search controls could send the user back to the previous page or immediately summon the keyboard again. In SwiftUI both taps kept Search selected.

## Contact and keyboard results

On December 28, 2026 we ran the [SwiftUI reference](../../../../../reference/search-tabs/SearchTabs.swift) and the extracted Coastline example in WKWebView with WebGL 2. Each package used its own disposable iPad A16 running iPadOS 27.3 (24C64), portrait at 820 × 1180 pt, 2×, Light, default motion and transparency. Xcode 27.3 (27C47) ran on macOS 27.3.1 (26C91).

The [XCTest](../../../../../reference/search-tabs/SearchReturnTests.swift) begins each case with the keyboard up. A tap on empty artwork at (246, 540) dismisses the editor. The next tap lands at y 54. Both apps use the same screen points. Their labels and artwork differ. We compare routing, selection and keyboard visibility.

| Second contact | Trials | SwiftUI | [Earlier Web](before.json) | [Revised Web](after.json) |
| --- | ---: | --- | --- | --- |
| Returning Search slot, x 531.5 | 2 | Search selected | Returned to Guide | Search selected |
| First destination, x 303.75 | 2 | Listen | Guide | Guide |
| Former editor center, x 670 | 2 | Search selected | Search selected | Search selected |
| Contracting field, x 788 | 2 | Search selected | Keyboard reopened | Search selected |
| Settled first destination | 1 | Listen | Guide | Guide |
| Settled magnifier | 1 | Keyboard reopened | Keyboard reopened | Keyboard reopened |

The [window observer](../../../../../reference/search-tabs/ReturnProbe.swift) records the touch timestamp, time of receipt, location and phase. Both times in the reports are milliseconds from the first touch. XCTest serializes injection requests. Across both runs the observed gap from first lift to second contact was 214–250 ms without a requested pause, 284–312 ms with 65 ms added, and 826–837 ms with 600 ms added. We discarded an earlier multi-contact experiment because the second injection was missing. The [page observer](../../../../../reference/search-web/ObserveReturn.js) independently records pointer, click and focus delivery. The checker pairs positions and event intervals and requires exactly one final state.

## First frames and interrupted motion

The [controller](../../../../../ports/web/tab-search.mjs) uses the current editor spring. A touch can catch the field itself while the rail is still hidden. A tap outside the field cannot snap back into the editor. As the rail reappears, the other destinations accept taps while the returning Search controls finish landing. Mouse and keyboard activation remain independent.

In the [earlier browser trial](../routing/README.md), four of six emulated taps at 16 ms reopened the editor from the empty slot. In the [new run](updates-after.json) all six kept Search selected and all six direct field taps entered editing. Chromium, Firefox and WebKit ran at 2× in both reading directions. These use a controlled browser clock. The simulator did not deliver two separate taps at that interval.

## Work per reversal

On the same Mac, the [browser replay](../../../../../site/scripts/test-tab-search.mjs) exercises six changes of state on phone and tablet layouts at 60 and 120 Hz. It intercepts calls on the real dock. The controller skips redundant CSS values and hit-target flags and keeps sampling the compact trailing edge without writing it to the tablet. Switching to a narrow pane mid-flight recovers the current pull.

| Across 12 traces | [Earlier](updates-before.json) | [Revised](updates-after.json) |
| --- | ---: | ---: |
| Search CSS property writes | 2,268 | 1,566 |
| Travel and hit-target attribute calls | 2,436 | 72 |
| Repeated calls with unchanged values | 2,790 | 0 |

All 12 geometry digests agree across builds. Each covers 120 samples of the two spring coordinates and both horizontal field edges. The 65.2% reduction counts calls into browser APIs. Browsers can coalesce these calls. It does not establish a frame rate, CPU speedup or physical input latency.

## Package and reproduction

Two builds of `glassloom-ee5cfff2faca5443` produced the same ZIP with SHA-256 `14de752c6a654bc1930ec145452acd168aa3ae2eb3888f2abc2e4656fabdf2de`. All 84 manifest entries passed. On the Apple M2 Max [Chromium](package/chromium-validation.json) and [WebKit](package/webkit-validation.json) each passed 1,000 WebGPU and WebGL 2 recovery checks. This is desktop GPU evidence. Physical touch, iPad GPU timing, the exact interruption boundary and dark-mode dismissal still need comparison.

Run from the repository root with the [Apple reference tools](../../search-apple/README.md#reproduce), Playwright browsers and a new output directory. The first two commands use only the checked-in reports.

```sh
python3 scripts/check-search-return.py
node site/scripts/check-apple-gpu.mjs evidence/interaction/convergence/search-web/dismissal/package --validation-only
python3 scripts/package-web target/search-zip --preview
python3 -m zipfile -e target/search-zip/Glassloom-Web-*.zip target/search-zip
export GLASSLOOM_WEB_PACKAGE="$PWD/target/search-zip/glassloom-web"
node site/scripts/test-tab-search.mjs --trajectory target/search-reversal.json
scripts/capture-search-pair "$GLASSLOOM_WEB_PACKAGE" target/search-dismissal --returns
python3 scripts/check-search-return.py target/search-dismissal --output target/search-dismissal.json
```

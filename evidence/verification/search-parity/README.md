# Search, completion and keyboard recovery

On December 28, 2026 we regraded the original [search](../../interaction/search/) and [toolbar](../../interaction/adaptive-toolbar/search/README.md) windows. We also ran the Web release candidate against those sequences and the [SwiftUI tab search recordings](../../interaction/convergence/search-apple/README.md). The [verifier](../../../scripts/verify-search-parity.py) checks the individual states, callbacks, focus and measured geometry behind the [summary](results.json).

## Desktop

The [SwiftUI scene](../../../reference/interaction/SearchReference.swift) on macOS 27.2.1 (26B131), 2×, uses native toolbar search. Our [Rust example](../../../crates/glassloom/examples/search/scene.rs) uses a fixed window with an internal toolbar. Both received [the same 19 steps](../../../reference/interaction/search.steps) in light and dark, including arrow reversal, completion, dismissal, filtering to Water, an empty query result, deletion, Return and clearing.

| Input and accessibility | Search states | Adaptive toolbar states | Maximum vertical error of empty icon and text |
| --- | ---: | ---: | ---: |
| Mac local window events, GPUI keystrokes, AX and text input client | 38 | 98 | 1 pt |
| Linux X11 and Wayland virtual input and AT-SPI | 152 | 392 | 1.5 pt |
| Windows Server 2022, 96 DPI, scripted keys and UI Automation | 38 | 98 | 1 pt |

Result markers and highlighted suggestion centers matched the native y coordinates in every desktop search run. Two differences were consistent. SwiftUI delivered two callbacks for completing Lagoon and another for submitting plain text. Glassloom emitted one event per Return. The native scope binding switched to Water but All remained highlighted in seven frames. Glassloom highlighted Water.

The toolbar sequence includes selection across resizing, scope changes, scrolling to the last completion, menu traversal and four submissions. At 360 pt the SwiftUI placement removed its editor while keeping the bound text. Glassloom retained selection and allowed typing over it. The Mac and Windows toolbar captures used 1×. Linux covered X11 at 1×, 1.25×, 1.5× and 2×, plus Wayland in both appearances at 1× and 2×. The separate Linux search windows used software Vulkan at 1× and 2× in both appearances.

The [marked text replays](../../interaction/adaptive-toolbar/search/README.md#composition-during-window-resizing) include 30 Mac and 44 Wayland observations with emoji, Japanese conversion, resizing and undo. [Windows](../../interaction/search/windows/light/access/ranges.json) adds nine UI Automation checks per appearance for programmatic focus, selection of an emoji, deletion, undo, completion and refocus. [Orca](../../interaction/adaptive-toolbar/search/speech/) adds 36 focused Linux checkpoints. This pass checked the recorded speech requests and FLAC headers. It did not transcribe audio.

## Web

The [package test](../../../site/scripts/test-search-parity.mjs) on macOS 27.3.1 loaded the public module from `Glassloom-Web-dev-7d0922500749.zip` in Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. Each [19-state trace](submission.json) follows the native query, matches, scope, visible options and focus. Each Return included an extra keydown before release. Each action produced exactly one callback. Clicking a detached option, pressing Return during synthetic composition or while disabled, and pressing Return after teardown produced none. A fresh tap submitted Lake under Water. The [disabled exit test](disabled.jsonl) additionally checked keyboard and touch transitions with standard and reduced motion in each engine.

The [built Web example](browser.json) used opaque fallback in these runs. Per browser, 19 search states and 43 toolbar observations matched the recorded query and selection expectations. The six desktop toolbar menu and focus traversal steps are outside the page fixture. Checks include a 390 px emulated touch flow and 200% text at 320 px with mixed scripts. The [packaged tab replay](trajectory.json) tested left-to-right and right-to-left input, re-gripping during dismissal and repeated updates at simulated 60 and 120 Hz. We compared four horizontal edges at 38 samples in each of three native expansion traces. The largest difference was 36.252 CSS px at 50 ms on the second recording, at the contracting tab group's right edge. That edge's mean absolute error was 5.028 px. The replay uses a controlled clock and does not measure live frame delivery.

[Earlier WKWebView captures](../../interaction/convergence/search-mobile/README.md) used simulated portrait touch and the software keyboard on iOS and iPadOS 27.3. Both submitted Lake Cove. The phone trigger and selected field matched SwiftUI bounds. While editing, the field and Close sat 68 pt higher, equal to the measured accessory height. On iPad the focused field matched 530, 32, 280 × 44 pt. The selected Search button kept a 44 pt target around the native 36 pt center. All ten [rapid return outcomes](../../interaction/convergence/search-web/dismissal/after.json) matched the paired iPad SwiftUI test. These simulator results come from earlier packages.

Remaining checks include live resizing, search tokens, Windows composition, speech on other systems, physical touch and tablet trackpad handoff. Exact native placement, the keyboard offset and frame timing remain distinct from the tested behavior.

## Repeat

Use the Python measurement dependencies for the archive check.

```sh
python3 scripts/verify-search-parity.py --check-recorded
```

To record another candidate, install the site's dependencies and Playwright browsers, serve the built site and point the package variable at an extracted Web ZIP. The example assumes a local server on port 4321.

```sh
export GLASSLOOM_WEB_PACKAGE="$PWD/target/glassloom-web"
export SITE_URL=http://localhost:4321
node site/scripts/test-search-parity.mjs target/search-parity
node site/scripts/test-tab-search.mjs --trajectory target/search-parity/trajectory.json
node site/scripts/test-search-disabled-exit.mjs >target/search-parity/disabled.jsonl
python3 scripts/verify-search-parity.py --web target/search-parity
```

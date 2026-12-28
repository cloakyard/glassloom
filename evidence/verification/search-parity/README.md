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

## Scaled Search and keyboard clearance

When a host doubled the vertical scale of the tab bar, repeated notifications for a stationary keyboard sent Search from 322 CSS px behind the keyboard to 352 px above it. The dock added a local translation to a viewport measurement on each notification. The [revised dock](../../../ports/web/tab-search.mjs) undoes that translation at the current host scale before measuring the next displacement. [Search suggestions, the tool rail and editable panels](../../../ports/web/editing-viewport.mjs) now convert viewport motion into local scroll distances.

The [browser test](../../../site/scripts/test-search-scale.mjs) ran on macOS 27.3.1 (26C91), Apple M2 Max, in headless Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. Each browser used 2× capture density and four horizontal × vertical CSS scales (1 × 1, 0.8 × 0.75, 1.125 × 1.375 and 1.25 × 2). We tested both reading directions with normal and reduced motion. The [previous package](scale-before.jsonl) was `glassloom-bf13aa11951f6755` and the [revised package](scale-after.jsonl) was `glassloom-5aaa4c6afc864761`. Repeating the revised run gave identical readings.

| Measurement in CSS px | Previous | Revised |
| --- | ---: | ---: |
| Keyboard updates with 8 px clearance, within 0.1 px | 348 / 768 | 768 / 768 |
| Restored edits with the same clearance | 12 / 48 | 48 / 48 |
| Clearance below the field inside a scrolling panel | −8 to 390 | 6 to 7.125 |
| Largest distance a selected suggestion extended past its list | 82 | 0.009 or less |
| Largest distance a selected tool extended past its rail | 242 | 0 |

We repeated the four transform settings against `glassloom-066328ab721bf001`. All 48 results matched the revised readings above. Then we used CSS `zoom` at 1.25× and 2× with the same browsers, directions and motion settings. The [earlier package](zoom-before.jsonl) held the gap in 108 of 384 updates and no reentries. [The current package](zoom-after.jsonl) held it in 384 of 384 updates and 24 of 24 reentries. Both runs reproduced the same readings on repeat.

Zoomed panels left 5.5 to 6.5 CSS px below the editor. At 1.25×, scroll offsets and integer client measurements can disagree with fractional rectangles. Suggestions extended up to 1 CSS px and tools up to 0.75 CSS px past the measured edge. At 2× both errors were zero. The test bounds the fractional case separately and retains the tighter limit on transformed hosts and integer zoom.

Each trace moves between 402, 820 and 402 px layouts and resets the scale before restoring it. Four repeated geometry events follow each resize. The test selects part of “Lake Cove”, closes Search, reopens after 60 ms and sends Escape. All 48 revised sequences kept the draft and selected range through reentry, restored focus to Search and left the original tab selected. The result list used synthetic Arrow Down and Arrow Up events. The tool rail used programmatic selection.

The browser measured real DOM rectangles with a controlled spring clock and simulated keyboard geometry. This checks layout, focus and cancellation. Physical keyboard timing, device rotation, perspective transforms, rendered glass and the earlier iPhone accessory-height difference remain unverified here.

Run the check against source or unpacked Web modules. The baseline flag records the old placement errors.

```sh
before=$(mktemp -d)
git archive cc5bda764 ports/web | tar -x -C "$before"
node site/scripts/test-search-scale.mjs "$before/ports/web" --baseline
node site/scripts/test-search-scale.mjs
node site/scripts/test-search-scale.mjs target/unpacked/glassloom-web/glassloom-*
```

## Scaled Search with the software keyboard

On December 29, 2026 an Apple M2 Max on macOS 27.3.1 (26C91) ran Xcode 27.3 with separate iOS and iPadOS 27.3 (24C64) simulators. The [fixture](../../../reference/search-web/SearchScale.html) keeps a compact bar in a narrow column on both devices. Its Search trigger uses the decorative SVG from Coastline. The [XCTest](../../../reference/search-web/SearchScaleTests.swift) waited for WebGL 2, tapped the round Search face and then tapped the expanded input. It required the system software keyboard, typed `lake` and tapped Search on that keyboard. The page accepted trusted primary touch events and trusted typing and submission events.

The [grader](../../../scripts/check-webkit-search-scale) measures the distance from the lower field edge to the visible viewport bottom in client coordinates. WebKit can pan the page, so the bottom is `visualViewport.height + visualViewport.pageTop - scrollY`. The keyboard accessory occupies part of the gap above the system keyboard's accessibility frame. The viewport check includes that obstruction. Each cell below reports the four keystrokes and submission in one run.

| Simulator and compact host | Previous, `glassloom-bf13aa11951f6755` | Revised, `glassloom-066328ab721bf001` |
| --- | ---: | ---: |
| [iPhone 17](scale/iPhone-17.json), 304 px at 1.25× | 9.27 pt | 8 pt |
| [iPad A16](scale/iPad-A16.json), 360 px at 2× | −16 pt | 8 pt |

On iPad the previous bar overlapped the keyboard accessory by 16 pt. Moving the field up 24 pt restored the intended gap. All four trials opened, edited, submitted once and returned to the same Search button. XCTest measured the focused and typed input frames independently. Their edges agreed with the DOM measurements within 1 pt.

**Open accessibility issue.** The trigger's accessibility frame extended into neighboring tabs on both packages. Its width on iPhone was 247 pt for a 77.5 pt visible face. On iPad it was 290 pt for a 124 pt face. These are frames of a separate button, with the navigation group exposed alongside it. The excess is consistent with applying the host transform twice to nested content. The cause is still unverified. The test presses the center of the visible face using screen coordinates and checks the pointer target. Accessibility activation, VoiceOver, physical touch, device rotation and the regular wide iPad toolbar remain separate checks.

To repeat with XcodeGen and both simulator runtimes installed, use the following commands. The live check starts and deletes one disposable device at a time.

```sh
work=$(mktemp -d)
mkdir "$work/base"
git archive cc5bda764 LICENSE ports/web shaders/glass.wgsl crates/glassloom/src/calibration.rs | tar -x -C "$work/base"
node "$work/base/ports/web/build.mjs" "$work/previous"
node ports/web/build.mjs "$work/current"
python3 scripts/check-webkit-search-scale "$work/previous" "$work/current" "$work/traces"
```

For an offline replay, run `python3 scripts/check-webkit-search-scale --check-recorded` and `python3 -m unittest scripts.test_webkit_search_scale`.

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

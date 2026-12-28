# Single-line text and password fields

The representative comparison covers one plain field and one protected field, each 304 × 24 points, with the [SwiftUI reference](../../../reference/interaction/FieldsReference.swift). It checks visible focus, caret and selection movement, edits, protected export and accessibility. The native fields change immediately. We measure their states at input boundaries and make no inference about frame latency.

## Desktop evidence

The [grader](../../../scripts/verify-field-parity.py) reopens the [46-state sequence](../../interaction/fields/results.json) and the [37 editing states](../../interaction/fields/editing/results.json) in each appearance. The second sequence exercises plain text only. Its intermediate edits include replacing a selection, undo, redo, reversing a drag and branching after undo.

| Target | What passed | Limit |
| --- | --- | --- |
| macOS | SwiftUI and GPUI ran on macOS 27.2.1 (26B131) at 2×, Light and Dark, active key windows with standard display settings. Across 166 states the largest focus edge difference was 1.5 pt. Mask edges differed by at most 0.5 pt. A [separate external AX client](../../../reference/interaction/TextAX.swift) checked the secure role and blocked text queries. [Field geometry](../../interaction/edit/macos/text-ax.json) matched the keyboard stops in mixed-direction text. | The external client ran in Trail notes at 1×. System secure keyboard entry and autofill were outside the replay. |
| Linux | 664 observations on X11 and Wayland with software Vulkan, Light and Dark at 1× and 2×. [AT-SPI](../../interaction/fields/linux/light/x11-2/accessibility.json) checked labels, roles and focus at each step. Only the plain field exposed a text interface. Text bounds differed by up to 1.5 pt and selection edges by 1 pt. | Fallback font widths vary. Native Wayland key echo still needs a speech check. |
| Windows | The [96 DPI UI Automation replay](../../interaction/fields/ranges/windows/light/results.json) compares ten plain edits and three protected states directly with SwiftUI. It checks focus, UTF-16 selection, painted highlights and undo, including a two-unit selection. The password retained all three dots and the private clipboard class after Copy and Cut. No readable text or value provider appeared. | The range comparison covers Light at one scale. Dark and IME disclosure need separate runs. |

The desktop studies use scripted input and synthetic samples. See [field measurements](../../../docs/research.md#single-line-fields) for the individual comparisons.

## Translucent cards on Retina

On macOS 27.3.1 (26C91), an Apple M2 Max rendered the [two-card example](../../../crates/glassloom/examples/field_cards/scene.rs) on its built-in 3456 × 2234 Liquid Retina XDR display at 2×. Both runs used active key windows with Reduce Transparency, Increase Contrast and Reduce Motion off. The [keyboard replay](../../../src/field_cards.rs) moved focus in both directions, switched the built-in outline on and off, typed, selected text and undid the edit. Two runs of 11 states per appearance gave the same [contrast measurements](cards/contrast.json).

| Card | Light prompt | Light focus | Dark prompt | Dark focus |
| --- | ---: | ---: | ---: | ---: |
| Track title | 9.69∶1 | [5.53∶1](cards/light/title.png) | 12.82∶1 | [6.07∶1](cards/dark/title.png) |
| Artist name | 9.85∶1 | [5.85∶1](cards/light/artist.png) | 13.33∶1 | [6.27∶1](cards/dark/artist.png) |

In the 800 × 514 px captures, the top edges sit 49 and 50 px into their respective rows after the nominal 64 px title bar. Sampling both at 48 px mixed the second outline with two rows of backdrop and reported 2.33∶1. The [grader](../../../scripts/verify-field-cards.py) locates the 304 × 64 pt rectangle on each idle card before it looks at focus. Every pixel across the straight 2 pt band on all four sides must reach 3∶1 against both the card and the background. Rounded corners, moving backgrounds and screen reader speech are outside this measurement.

Run `python3 scripts/verify-field-cards.py evidence/verification/fields/cards --check-recorded` to regrade the second run. For a fresh capture, build with `cargo build --locked -p glassloom-probe --features presentation-trace` after `./scripts/prepare`, then run `python3 scripts/verify-field-cards.py "$(mktemp -d)" --capture target/debug/glassloom-probe`.

## Web preview

On December 28, 2026 the [browser replay](../../../site/scripts/test-field-parity.mjs) loaded the extracted Web module and layout sheet on macOS 27.3.1 (26C91). It uses native input elements with Glassloom labels and the public `mountSecureField` helper. The host handles form submission and select-on-return. Each engine ran 17 matched checkpoints in Light with standard motion and Dark with reduced motion at 2×. A second run produced identical [observations](web.json).

| Engine | Largest selection edge difference | Largest password dot edge difference |
| --- | ---: | ---: |
| Chromium 161 | 2.5 pt | 8.5 pt |
| Firefox 162 | 2.5 pt | 8.5 pt |
| WebKit 27.2 | 2 pt | 2 pt |

Tab and Shift-Tab transferred focus in both directions. The painted border changed only on the active field. Two different synthetic three-character strings produced identical masked frames in every run. The browser draws its own password dots. Chromium and Firefox used smaller, more closely spaced dots than SwiftUI. The test does not replace the browser’s protected editor to force a visual match.

The helper cancelled Copy, Cut, drag start and both removal events. All five test events were available again after teardown. These were cancelable events sent to the editor without reading or changing the system clipboard. The [Orca settings study](../../web/access.json) separately identified Profile as an entry and the [folder study](../../web/folder-access.json) identified Test code as password text on all three browser paths. Those speech tests used an opaque renderer on Linux. Autofill, IME, speech on mobile and platform credential managers remain separate.

## Reproduce

```sh
python3 scripts/verify-field-parity.py
python3 -m unittest scripts.test_field_parity
GLASSLOOM_WEB_PACKAGE=/path/to/glassloom-web node site/scripts/test-field-parity.mjs > target/fields.json
python3 scripts/verify-field-parity.py --web target/fields.json
```

Use a Mac for the fresh browser run. The field sizes and selection bounds in this comparison use the macOS system font. The file contains lengths, ranges and aggregate measurements. No field contents or screenshots are saved.

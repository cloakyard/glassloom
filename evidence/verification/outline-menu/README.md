# macOS outline commands and sidebar colors

The [December 29 CI run](https://github.com/cloakyard/glassloom/actions/runs/52459651909/job/162285188576) stopped when it tried to press Hide Genre. The table had opened its menu. The probe looked only at commands directly under the host, but the accessible menu now owns those commands. The [probe](../../../reference/OutlineProbe.m) follows the menu and its children for both lookup and recording. It skips the outline's row subtree and still fails if the requested command is absent, disabled or unavailable to AppKit.

## Input and focus

The [2× window replay](results.json) ran on December 29, 2026 on a Mac with an M2 Max, macOS 27.3.1 (26C91) and Xcode 27.3. Both appearances used standard motion, contrast and transparency. The replay invoked AppKit selectors inside the test application and checked the hierarchy against the painted result. It did not run VoiceOver.

| Study | States across light and dark | AppKit actions |
| --- | ---: | ---: |
| Table selection, sort, menus and edits | 122 | 34 |
| Sidebar selection, disclosure and edits | 40 | 16 |
| [Navigation and offscreen rows](navigation.json) | 68 | 52 |

The [menu observations](menu.json) cover 11 open states per appearance, five command invocations and two dismissals. The menu arrays give each command's label, enabled state and focus. Hide Genre removed the column, Show Genre brought it back, and both returned focus to Cascade. A missing command list now fails a regression test even if the model and rendered selection look right.

The table fixture reserves a scrollbar gutter. With the Mac's overlay scrollbar setting, SwiftUI gave the first column 247.5 pt while the example used 242 pt. Passing `-AppleShowScrollBars Always` to the SwiftUI reference process gave both tables the same gutter. This comparison covers that layout only. The overlay difference remains open. No system preference changed.

## Sidebar appearance

The earlier [repeat study](../../interaction/sidebar/appearance-repeat/results.json) found a difference in the standard sidebar material. These samples are from the new 2× captures. The background and inactive selection are sampled at (170, 316) and (170, 48) pt in the initial window. The active selection is at (170, 80) pt after selecting Saved. The verifier converts the frames to sRGB.

| Sample | Earlier Glassloom | SwiftUI | Revised Glassloom |
| --- | --- | --- | --- |
| Light background | [223, 223, 224](light/before/initial.png) | [230, 229, 228](light/swiftui/initial.png) | [230, 229, 228](light/gpui/initial.png) |
| Light inactive | 202, 202, 203 | 208, 207, 206 | 208, 207, 206 |
| Light active | [0, 112, 245](light/before/saved.png) | [0, 112, 245](light/swiftui/saved.png) | [0, 112, 245](light/gpui/saved.png) |
| Dark background | [69, 69, 70](dark/before/initial.png) | [75, 74, 74](dark/swiftui/initial.png) | [75, 74, 74](dark/gpui/initial.png) |
| Dark inactive | 95, 95, 96 | 101, 100, 100 | 101, 100, 100 |
| Dark active | [0, 122, 255](dark/before/saved.png) | [0, 122, 255](dark/swiftui/saved.png) | [0, 122, 255](dark/gpui/saved.png) |

All 40 states matched selection and disclosure. Header centers were within 0.25 pt and badge edges within 0.5 pt. The [Mac palette](../../../crates/glassloom/src/list.rs) changes the standard neutral fills only. Custom accents, Reduce Transparency and other platforms keep their existing paths. A different backdrop or OS appearance may produce different native colors. The comparison checks the same three SwiftUI samples throughout the sequence.

## Reproduce

Run `scripts/compare-sidebar` on a 2× Mac with standard motion and transparency. For the full comparison, follow the [desktop table workflow](../../../.github/workflows/table.yml) and append `-AppleShowScrollBars Always` after the table steps path in the SwiftUI invocation. Run the following from the repository root after collecting both appearances.

```sh
python3 scripts/verify-outlines.py target/outlines --reference target/table --retina
python3 scripts/verify-outline-navigation.py target/outlines/navigation --retina
python3 -m unittest scripts.test_outlines scripts.test_sidebar
```

The reports here include selected frames and menu observations. The full verifiers read the original capture directories. The archived 1× run with reduced motion and transparency remains independently checkable with `python3 scripts/verify-outlines.py --check-recorded`.

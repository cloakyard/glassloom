# Catalog entries without directed simulator input

The [interaction audit](../../../../scripts/audit_interactions.py) lists 12 of 134 API entries without a directed iPhone or iPad test. The [catalog plan](../../../../scripts/compare-catalog) excludes 11 because the APIs are unavailable in the iOS SDK. The remaining entry, `PasteButton`, appears on the Actions page. [Pasteboard isolation was unverified](../../../../reference/catalog/README.md), so the tests left the clipboard untouched.

Six entries have a SwiftUI Mac behavior replay. A seventh exposed disabled visibility commands. Five have earlier Glassloom desktop examples only. These checks describe the scope of the archived input and leave platform status unchanged.

## SwiftUI and GPUI on Mac

Both studies used 2× light and dark windows with standard motion, transparency and contrast. The inputs were simulated.

| API | Recorded comparison | Still open |
| --- | --- | --- |
| HSplitView | [Column widths](../../splits/results.json) matched in all 15 shared pointer states per appearance, including missed grips, reversal and both limits. | Physical drag timing and motion between snapshots. |
| VSplitView | [Row heights](../../splits/results.json) matched in the same states. The divider measured 1 pt on both axes. | Live resize under load and physical input. |
| Settings | [13 states](../settings/tracking.json) per appearance covered window reuse, edits and a drag through Escape. Profile received the next typed character. [Eight checkpoints](../settings/return.json) covered focus and both library searches. | Full Keyboard Access, speech and appearance differences around the controls. |
| SettingsLink | The [first window](../settings/tracking.json) opened Settings by pointer. The second used a successful accessibility press. Both received the edits. | Keyboard activation of the link itself from each requester and spoken focus on return. |

[SplitReference.swift](../../../../reference/interaction/SplitReference.swift) used [scripted mouse events](../../../../reference/interaction/splits.steps) on [macOS 27.2.1](../../splits/light/swiftui/conditions.json). [compare-splits](../../../../scripts/compare-splits) captures each state after release. The separate [split accessibility recording](../../splits/macos/accessibility/splits.json) used GPUI on macOS 26.7.3.

[LibraryReference.swift](../../../../reference/interaction/LibraryReference.swift) and [its replay](../../../../reference/interaction/LibrarySettingsReplay.swift) used keyboard, pointer and Accessibility input. [compare-library](../../../../scripts/compare-library) has separate `--settings` and `--settings-return` runs. The [27.3.1 study](../settings/README.md) retains compact reports and selected images. The complete [27.2.1 Settings](../../library-settings/results.json) and [return](../../library-settings-return/results.json) archives support offline regrading. [compare-settings-access](../../../../scripts/compare-settings-access) also recorded a [light SwiftUI accessibility sequence](../../library-settings-access/light/swiftui/observations.json) used by the Windows comparison.

## Window scenes on Mac

The [SwiftUI window replay](windows/README.md) recorded 13 states in each appearance on macOS 27.3.1 at 2×. The earlier Glassloom run used macOS 26.7.3 at 1×.

| API | Recorded behavior | Still open |
| --- | --- | --- |
| Window | [Writing Desk](../../studio/mac/windows.tsv) and SwiftUI kept one window across repeated activation. SwiftUI restored the minimized desk and returned keyboard focus after a title bar close and reopen. | Compare GPUI minimization, standard close and focus on the same OS. |
| UtilityWindow | [Desk Tools](../../studio/mac/results.json) and SwiftUI preserved maximum strength on reopen. The SwiftUI panel floated above the desk while the desk remained key. | Compare GPUI floating order, deactivation and focus. |
| WindowVisibilityToggle | [Glassloom](../../studio/mac/windows.tsv) hid and reopened its panel. The [SwiftUI controls](windows/light.json) stayed disabled across all states in both appearances. | Establish enabled commands and check labels and activation through minimize and close. |

## Earlier desktop examples

The [desktop workflow](../../../../.github/workflows/studio-runtime.yml) used GPUI pointer and keyboard dispatch on macOS 26.7.3 at 1× in Aqua with Reduce Motion and Reduce Transparency. No matching macOS SwiftUI fixture was found for these five APIs.

| API | Recorded behavior | Still open |
| --- | --- | --- |
| HelpLink | [Almanac](../../almanac/mac/results.json) opened Help by pointer and Space, then dismissed it by Escape and outside click. Its SwiftUI sample covers calendar dates only. | System help routing and focus. |
| PasteButton | [Folio](../../folio/mac/results.json) pasted session-local text and exported the expected bytes. The [27.3 Actions captures](repeatability.json) used page launch only. | System paste, permission denial, types and multiple items. |
| ImportFromDevicesCommands | [Lightbox](../../lightbox/mac/results.json) exercised simulated scanner, tablet, camera and offline choices. | Real devices, transfers, permissions and cancellation. |
| MenuBarExtra | [Lightbox](../../lightbox/mac/results.json) registered the status item and exercised its controller via the app and a shortcut. | Clicking the actual menu bar item and dismissing across apps. |
| AlertScene | [Writing Desk](../../studio/mac/windows.tsv) cancelled, confirmed and blocked destructive Return. | Explicit destructive activation, native modality and speech. |

## Recheck the archives

Run from the repository root with Python, Pillow and NumPy. These commands use saved data and leave receipts unchanged. The four example verifiers also check their Linux and Windows archives. The Settings unit tests include the saved 27.3.1 held-lens images. A full 27.3.1 replay requires the original recording folders.

```sh
set -e
python3 scripts/audit_interactions.py --json | python3 -c 'import json, sys; print(*[r["component"] for r in json.load(sys.stdin)["components"] if not r["scripted"]])'
python3 scripts/verify-splits.py evidence/interaction/splits --check-recorded
python3 scripts/compare-split-access --check-recorded
python3 scripts/verify-library-settings.py --check-recorded
python3 scripts/verify-library-settings-return.py --check-recorded
python3 scripts/verify-library-settings-access.py --check-recorded
python3 -m unittest scripts/test_library_settings.py
for example in almanac folio lightbox studio
do
    python3 scripts/verify-"$example".py
done
```

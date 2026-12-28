# Mac window lifetime and focus

On December 28, 2026, the [SwiftUI fixture](../../../../../reference/catalog/MacWindows.swift) ran under Xcode 27.3 on macOS 27.3.1 (26C91) at 2×. Both [light](light.json) and [dark](dark.json) runs recorded 13 states with standard motion, transparency and contrast. Inputs were SwiftUI scene actions, AppKit title bar button clicks and an Accessibility increment within the fixture process. Each sample follows a 550 ms wait. A second build repeated both sequences and produced byte-identical JSON for each appearance. These are settled observations.

| Action | SwiftUI result in both appearances |
| --- | --- |
| Open Writing Desk twice | The same window number remained key. |
| Click Minimize, then open Writing Desk | Catalog became key during minimization. The original desk returned and became key again. |
| Open Desk Tools twice | One floating panel at level 3 appeared above the level 0 desk. The desk retained keyboard focus. |
| Increment Strength, close the panel and open it | The slider changed from 50 to 100. The reopened panel read 100 from the shared binding. |
| Dismiss the panel and click Close on the desk | Catalog became key. Opening the desk again restored it as the key window. |

The [earlier GPUI recording](../../../studio/mac/windows.tsv) on macOS 26.7.3 at 1× used pointer and keyboard dispatch. Repeated activation kept the same desk ID. Hiding and showing the tools created a new GPUI ID and preserved the [maximum fill of 272 pt](../../../studio/mac/results.json). SwiftUI reused the panel's window number after title bar close. A window number alone cannot establish whether the underlying object was retained. The two runs share the desk reuse and strength outcomes. Compare native close, minimization, focus and floating order on the same OS before assessing parity.

## Visibility commands remain open

The two [WindowVisibilityToggle](https://developer.apple.com/documentation/swiftui/windowvisibilitytoggle) buttons and the corresponding Panels menu commands all reported **Show Window** and disabled throughout. The fixture explicitly calls `openWindow` and `dismissWindow` to test scene behavior independently.

On December 28, a light-mode repeat on the same Mac removed both `.commandsRemoved()` modifiers from a temporary copy and ran its executable inside an ad hoc signed app bundle. All 52 readings across 13 states remained disabled. The JSON matched [light.json](light.json) byte for byte. Packaging and restoring the default commands together did not enable the toggles under direct launch. This run did not isolate the two changes or exercise Launch Services.

A second temporary build followed [Apple’s example](https://developer.apple.com/documentation/swiftui/windowvisibilitytoggle) by keeping both modifiers, hosting the commands in a `WindowGroup` and placing the toggles in a `Section` inside `CommandGroup(before: .textFormatting)`. At each step the fixture opened the Format submenu with `NSMenu.popUp` on the **key** window. A timer in the event tracking run loop sampled the titles and enabled states after 120 ms, then cancelled tracking. Anchoring the menu on Catalog instead changed focus when the desk was key, so that trial failed the focus check and was discarded.

| Light-mode experiment on the same Mac | Menu readings during tracking | Settled report |
| --- | --- | --- |
| Direct launch of the signed bundle’s executable | 26 disabled, all Show Window | Identical to `light.json` |
| Launch Services via `open -n -W` on the same bundle | 26 disabled, all Show Window | Identical to `light.json` |
| Direct launch with both target scenes declared first and the host explicitly presented | 26 disabled, all Show Window | Identical to `light.json` |

These repeats add no new verified states. The checked-in replay uses `menu.update()` without opening a menu. Next, compare SwiftUI’s automatically supplied Window menu commands against the explicit toggles during menu bar navigation. Verify that each explicit command changes the target window’s visibility and label before counting activation.

The utility panel reported `hidesOnDeactivate`, but the replay did not switch to another application. VoiceOver, physical input, animation frames and cross-application behavior remain untested.

## Repeat

From the repository root on a logged-in Mac, leave the fixture in front for about 20 seconds. The only Accessibility client reads this process's own windows. Appearance changes apply to the fixture alone.

```sh
set -e
mkdir -p target
out=$(mktemp -d "$PWD/target/catalog-windows.XXXXXX")
xcrun swiftc -warnings-as-errors -parse-as-library reference/catalog/MacWindows.swift -o "$out/windows"
for theme in light dark; do
    STUDY_THEME="$theme" "$out/windows" > "$out/$theme.json"
done
python3 evidence/interaction/apple-27/catalog/windows/compare.py "$out"
```

Omit the output directory from the Python command to check the archived reports. In each step, `desk` and `tools` are window numbers renumbered in order of first appearance. A missing key means the window was neither visible nor minimized. The `controls` index selects the observed button and menu state. The comparison checks window behavior and reports disabled commands separately. It rejected five independently altered traces covering duplicate desk IDs, incorrect minimize state, stale panel visibility, misplaced focus and lost strength.

The verifier also checks that every step references both targets with nonempty labels and Boolean enabled states for both the button and menu command. Five further negative tests removed one target, blanked a label, substituted a string for a Boolean and supplied negative and Boolean indices. Each failed verification.

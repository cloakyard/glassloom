# Restoring a tab's destination

On December 28, 2026 the Mac probe repeated the SwiftUI and Glassloom pointer paths with four extra samples per tab action. Both ran on macOS 27.3.1 (26C91) at 2× in light and dark appearances with standard motion, transparency and contrast. Each run matched 12 changes across 17 settled states. The selected destination's card edge was within 0.5 pt and its title within 1 pt.

Each lossless sheet reads across from the nominal 20, 100, 200 and 350 ms samples after release to the settled page. Rows switch to Folders, reselect it after navigating to Favorites, switch to Library and return to Folders. The text files give actual start and end times in milliseconds. These are capture windows, so they cannot establish presentation latency.

| Appearance | SwiftUI | Original | Revised | Mean absolute RGB difference in the 150 × 24 pt strip |
| --- | --- | --- | --- | --- |
| Light | [Reference](light-swiftui.webp) | [Before](light-before.webp) | [After](light-after.webp) | 21.52 → 21.34 / 255 |
| Dark | [Reference](dark-swiftui.webp) | [Before](dark-before.webp) | [After](dark-after.webp) | 21.99 → 19.31 / 255 |

The compact pointer selection now keeps label size, neutral ink and rectangular corners in motion. The peak gap between channels fell from 139 to 1 in light and 114 to 1 in dark. The reference retains a brighter edge. Label baselines, the onset of travel and shadow are still visibly different. The change leaves the touch profile, custom lens and dock intact.

All 96 intermediate captures already contained the destination within two channel levels of its own settled frame below the top 50 pt. Separately, the [17-state desktop recordings](../../interaction/navigation/) yielded 48 pixel-identical content pairs in both appearances across Metal, Windows at 96 DPI and X11 and Wayland software Vulkan at 1× and 2×. Reopening the split, reselecting and switching back preserved the active folder and the nested photo. [Tab selection checks](../tabs/README.md) cover the actual selection travel, keyboard, accessible labels, focus and retained identities. The Windows and Linux motion evidence samples endpoints. This comparison leaves desktop intermediate frames outside macOS, custom layouts, page transitions, sidebar adaptation and speech open.

Run `python3 scripts/verify-tabview-parity.py` and `python3 scripts/verify-tab-parity.py`. Run `GLASS_TAB_SAMPLING=1 scripts/compare-navigation` on the active Mac desktop for fresh captures. To compare two capture roots, add `--pack BEFORE AFTER --folder OUTPUT` to the first grader.

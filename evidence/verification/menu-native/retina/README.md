# A translucent path through nested menus

When the keyboard moves from Style to Ink, Style now keeps a faint tint of the panel's foreground. The teal backdrop remains visible through the parent. Only the active child has the accent. Opaque panels retain their solid parent colors. The disclosure chevron moved six points inward in both writing directions.

| Dark appearance | Style with the Ink submenu open |
| --- | --- |
| SwiftUI | ![SwiftUI submenu](dark-swiftui-child.png) |
| Before | ![Solid gray parent](dark-before-child.png) |
| After | ![Translucent parent](dark-after-child.png) |

## Measurements

On December 30, 2026, the Mac replay used macOS 27.3.1 (26C91) at 2× with Keyboard Navigation, standard contrast, transparency and motion. Quartz drove the keyboard in [SwiftUI](../../../../reference/interaction/MenuReference.swift) and Glassloom. The recorder now keeps the host at its original scale when a native child window appears. The earlier Glassloom recording uses that same corrected SwiftUI reference. The reference frames for First and Child matched byte for byte across the two captures.

The table compares the median RGB change in a blank strip inside Style between First and Child. It isolates the effect of highlighting from differences in the underlying glass.

| Appearance | SwiftUI change | Glassloom before | Glassloom after |
| --- | --- | --- | --- |
| [Light](light-swiftui-child.png) | −15, −20, −22 | [77, 21, 4](light-before-child.png) | [−14, −20, −22](light-after-child.png) |
| Dark | 19, 14, 13 | 0, −56, −75 | 18, 13, 11 |

The chevron center moved from 232.75 to 226.75 pt, matching SwiftUI in both appearances. The active Ink selection measured 96 × 24 pt in both apps. The mean absolute RGB error over changed pixels at Child fell from 14.64 to 10.56 in light mode and from 35.55 to 15.07 in dark mode.

## Remaining differences

All 28 keyboard stops matched on actions, selection and focus. In this earlier run the [before](before.json) and [after](after.json) reports preserve every difference from the [strict tree comparison](../../../../scripts/verify-menu-native-tree.py). Only 7 of 14 light stops and 3 of 14 dark stops passed all criteria. Style still differed in width by half a point.

The [later comparison](../visibility/README.md) resolves the width difference and checks translucent ancestors and dark panels independently. The [color sweep](../palette/README.md) compares root menus across 15 backgrounds. [Windows](../windows/README.md) and [Ubuntu](../ubuntu/README.md) tested the earlier tint. The updated rim still needs guest and right-to-left capture checks.

## Recheck

Run `python3 evidence/verification/menu-native/retina/verify.py` for the saved frames. To repeat on a Mac with a 2× display, run `scripts/compare-menu --tree --keyboard-navigation`. This temporarily enables Keyboard Navigation if needed and restores its prior value on exit. The strict comparison reports the remaining differences. Pass the printed capture directory to `verify.py --capture` to check the tint, active child and chevron independently.

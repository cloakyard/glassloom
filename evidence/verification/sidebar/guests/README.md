# Sidebar selection, disclosures and badges on Windows and Ubuntu

[Windows results](windows/results.json) · [Ubuntu results](ubuntu/results.json) · [Mac study](../mac/README.md)

On December 29, 2026 the [sidebar example](../../../../crates/glassloom/examples/sidebar.rs) ran in a foreground window in each of two ARM64 UTM guests at 1× in light appearance. [Windows 11](windows/host.json) build 26300.10251 used pointer input, SendKeys and UI Automation at 96 dpi. [Ubuntu 26.10](ubuntu/host.json) used Xvfb, X11, Mesa software Vulkan, xdotool and AT-SPI.

## Comparison

Both guests used the same [input plan and verifier](../../../../scripts/verify-sidebar-guests.py). Each frame pairs the image with the [committed state](../../../../crates/glassloom/examples/sidebar/scene.rs) and an accessibility snapshot. The verifier predicts the row order, active selection, visibility and counts independently of the app.

- The first [20 steps](../../../../reference/interaction/sidebar.steps) compare a 520 × 352 window with [SwiftUI on macOS 27.3.1](../../../performance/sidebar-keys/appearance/sidebar/light/swiftui/conditions.json) at 2×. Each row carries a unique color marker. The verifier checks row identity, highlight position, nesting, disclosure direction, label presence, heading centers and trailing badge edges.
- Another 24 steps exercise dynamic counts, accessible actions, holding and releasing the disclosure and deleting the selected favorite. These are Glassloom behavior checks. The verifier requires identical pixels across the entire 248 pt sidebar for 15 equivalent pairs of states.
- The [12 steps at 215 pt](../../../../reference/interaction/sidebar-scroll.steps) compare keyboard scrolling with [SwiftUI on macOS 27.2.1](../../../interaction/sidebar/scroll-215/light/swiftui/conditions.json) at 2×. Scroll offsets and visible selection matched exactly, including 9 and 51 pt of travel and a return to 32 pt with Inbox visible. UI Automation reports clipped bounds. AT-SPI reports the full layout bounds for each intersecting row. The verifier checks both conventions against the visible image, including eight partially visible rows in each guest.

| Measurement including repeated observations | [Windows](windows/sidebar/states.json) | [Ubuntu](ubuntu/sidebar/states.json) |
| --- | ---: | ---: |
| Full and short window states | 44 + 12 | 44 + 12 |
| Accessible rows | 301 | 301 |
| Disclosure buttons | 127 | 127 |
| Nonempty badge descriptions | 85 | 85 |
| Maximum heading center error | 0.75 pt | 0.75 pt |
| Maximum badge edge error | 1 pt | 1 pt |
| Lowest selected badge core contrast | 4.530∶1 | 4.519∶1 |
| Lowest unselected badge core contrast | 4.717∶1 | 4.548∶1 |

## Behavior

**OutlineGroup.** Opening [Design](windows/sidebar/ax-open.png) through accessibility and selecting Icons gives the same pixels as pointer input. Collapsing Projects [hides the selected descendant](ubuntu/sidebar/ax-hide.png) without moving the highlight to a different row. Reopening [restores Icons](ubuntu/sidebar/ax-show.png) and preserves Design's expansion. Reversing Favorites keeps [Shared selected](windows/sidebar/reverse.png). Removing Shared returns selection to Inbox.

**DisclosureGroup.** The [Local press](windows/sidebar/reveal.png) opens its children before release. The [released state](windows/sidebar/release.png) matches the press and the keyboard expansion. Invoking Collapse Local returns the original view. Windows exposes separate buttons with state-dependent labels through UI Automation. The earlier [Windows replay](../../../interaction/sidebar/windows/light/observations.json) exposed only the rows. Focus stays on the Windows tree. AT-SPI delegates focus to the selected visible row. Neither adapter exposed a dedicated expansion property in these snapshots. The verifier checks the action name, bounds, chevron and resulting children separately.

**Badges.** Inbox changes from 12 to [zero](ubuntu/sidebar/zero.png), then [999](windows/sidebar/large.png) and back to [12](windows/sidebar/restore.png). Zero removes the count and its description. The verifier requires each edit to leave pixels outside the badge untouched. On Windows it checks the native [FullDescription property](../../../../ports/windows/sidebar-descriptions.cpp) and counts the separated glyph cores of 999 because adjacent antialias edges touch at 1×. Both guests check the descriptions and the contrast of the strongest painted badge pixels against their row. These checks do not establish identical glyph rasterization or spoken announcements.

## Ubuntu contrast

In the [first Ubuntu run](before/states.json) the badges exposed correct values but their painted counts had weak contrast. The strongest painted pixel of the [unselected Recent badge](before/expanded.png) reached only 2.963∶1 against the actual row. The configured text color alone had passed the contrast test. The [list](../../../../crates/glassloom/src/list.rs) now resolves a face on the first visible system badge and reuses it. The [Linux font resolver](../../../../crates/glassloom/src/typography.rs) prefers Nimbus Sans for these small digits when installed. Applications that specify a font keep their own family. Other Linux font configurations still need separate checks. The [verifier tests](../../../../scripts/test_sidebar_guests.py) remeasure the original failures at 1×.

| Badge | Initial measured contrast | Revised measured contrast |
| --- | ---: | ---: |
| [Inbox with inactive selection](before/initial.png) | 3.877∶1 | [6.034∶1](ubuntu/sidebar/initial.png) |
| [Inbox, unselected](before/saved.png) | 3.330∶1 | [4.717∶1](ubuntu/sidebar/saved.png) |
| [Recent, unselected](before/expanded.png) | 2.963∶1 | [4.717∶1](ubuntu/sidebar/expanded.png) |
| [Recent, selected](before/recent.png) | 3.788∶1 | [4.530∶1](ubuntu/sidebar/recent.png) |
| [Inbox after update to 999](before/large.png) | 3.407∶1 | [4.706∶1](ubuntu/sidebar/large.png) |

The comparison covers settled states of sidebar rows. It does not cover the standalone [Web disclosure animation](../../disclosure/README.md). Timing between press and reveal, physical touch, spoken focus, Wayland, dark guest appearance, fractional scaling, large text and translated labels remain unverified here.

## Reproduce

From the repository root use Python 3, NumPy and Pillow to regrade the saved captures and run the negative tests.

```sh
for guest in windows ubuntu; do
  folder="evidence/verification/sidebar/guests/$guest"
  python3 scripts/verify-sidebar-guests.py --captures "$folder" | diff -u "$folder/results.json" -
done
python3 -m unittest scripts.test_sidebar_guests
python3 scripts/verify-sidebar-guests.py --plan sidebar.json
```

For fresh captures, copy the plan and matching example executable to a prepared guest. Use a new output directory. On Ubuntu run `scripts/capture-search-linux --sidebar sidebar.json tree ./sidebar`. On Windows use a Developer PowerShell with the Windows SDK and a C++ compiler.

```powershell
cl /EHsc .\ports\windows\sidebar-descriptions.cpp ole32.lib oleaut32.lib
.\ports\windows\search-panel.ps1 -Executable .\sidebar.exe -Plan .\sidebar.json -SidebarDescriptions .\sidebar-descriptions.exe -OutputDirectory .\tree
```

Return the resulting directory to the repository host and run `python3 scripts/verify-sidebar-guests.py --captures tree`.

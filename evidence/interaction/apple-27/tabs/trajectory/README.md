# Where the rim goes after lift

The [clearance study](../clearance/README.md) brought the tab size closer to SwiftUI but left the optical center unchanged. In those recordings the Rust glass trailed a flick in both directions. The native rim continued toward the physical end of the bar even when the selection had stopped.

The revised [GPUI lens](../../../../../crates/glassloom/src/navigation/lens.rs) lets the raised rim shift within its extra width. The contact, slot, follower, label widths and selection logic stay fixed. The response fades over one radius near either end. It uses the [same 12 ms rise and 65 ms decay](../../../../../crates/glassloom/src/navigation/elasticity.rs) as the finger sweep. A hold on another tab gives a smaller impulse, a moving handoff adds to it, and a fully compressed flick spends the extra motion on widening. A second touch catches the existing pulse. Cancelling a press creates no new pulse. Explicit lens sizing, a mouse, zero edge travel and reduced motion skip the automatic shift.

## Fresh SwiftUI recordings

[Xcode 27.3](captures.json) recorded 29,597 movie frames in portrait on iPhone 17 and iPad (A16) simulators running iOS and iPadOS 27.3 (24C64). XCTest completed 148 gestures and 32 binding checks in light and dark appearances with standard contrast, motion and transparency. The four recordings have different movie and contact hashes. The model was selected on the previous recordings before reading these measurements. All 288 early markers in the separate direction-change test were visible, with 714 of 718 visible overall.

The [replay](gpui/replay.rs) applies each [delivered contact](gpui/contacts.txt) to the recorded starting selection and three slot rectangles. The probe accepts the hit at release. It reads nine clocks for each of 14 gestures in both appearances on both devices, giving 504 pre-paint samples per revision. Each [previous](gpui/a5384af3.txt) and [current](gpui/fe8249e6.txt) row contains a zero-based index, center x, width, height, left and top in screen points. A missing fit remains in both model traces and contributes no horizontal score.

## Mean absolute horizontal error in points

The table includes all horizontal fits, even those flagged for inspection. Both directions and appearances contribute.

| Release | iPhone fits | iPhone center before → after | iPad fits | iPad center before → after |
| --- | ---: | ---: | ---: | ---: |
| Sweep | 31 | 3.40 → 0.99 | 23 | 4.11 → 1.41 |
| Flick | 27 | 5.93 → 1.24 | 35 | 5.98 → 1.67 |
| Medium | 34 | 5.12 → 1.52 | 36 | 5.17 → 0.67 |
| Repeat | 29 | 5.45 → 1.05 | 32 | 6.46 → 1.61 |
| Fast | 23 | 2.31 → 1.72 | 32 | 3.73 → 1.74 |
| Hold | 61 | 0.82 → 0.47 | 55 | 6.53 → 5.56 |
| All | 205 | 3.42 → 1.04 | 213 | 5.52 → 2.48 |

Across 418 fits, center error fell from **4.49 to 1.78 pt**, left edge error from 4.81 to 2.69 pt and right edge error from 4.87 to 2.46 pt. The center moved closer in 337 frames and farther away in 34. The other 47 changed by at most 0.001 pt. The largest loss was [frame 5868](inspect/23-release-0.webp) at the start of a dark iPhone fast release. The fit puts the center at 277.17 pt. The old model reached 275.89 pt and the revised model had already moved to 283.39 pt.

Width, height and top position were identical between revisions at all 504 clocks. Width error averaged 3.42 pt. The [54 independent height estimates](height.json) gave 1.72 pt mean height error. Nine lack a horizontal fit. The movie lacked release packet 5 in both the light iPhone fast forward and dark iPhone fast backward sweeps. The [prior height method](../clearance/README.md) uses symmetry and carries roughly 1 to 1.5 pt of visual uncertainty where edges overlap.

### Two misplaced iPad fits

In [frame 5350](inspect/26-release-8.webp) the glass surrounds Map, while the fit centers at 451 pt. In [frame 5500](inspect/27-release-7.webp) it surrounds Pins, while the fit centers at 389.75 pt. Both positions are over 100 pt from the visible selection. The pre-existing continuity filter screens only the first. No frame was replaced.

| Center comparison | Fits | Previous | Current |
| --- | ---: | ---: | ---: |
| All fits | 418 | 4.49 | 1.78 |
| Continuity filter | 417 | 4.17 | 1.45 |
| Excluding both visually misplaced fits | 416 | 3.89 | 1.16 |

The last row is a sensitivity check after visual inspection. It uses the same two omissions for both revisions. The raw and filtered receipts are unchanged.

WebKit 27.2 on macOS 27.3.1 compared `glassloom-6f94b6b69df18fb7` and `glassloom-266e191d482a1f40`. The Web tab model stayed fixed across 1,338 paired observations in the [iPhone turns](iPhone-turns.json), [iPad turns](iPad-turns.json), [iPhone landings](iPhone-landings.json) and [iPad landings](iPad-landings.json). All three browsers reproduced 148 selections and 112 callbacks with both recorded and delayed delivery.

## Inspect and reproduce

From a prepared checkout, the first command builds and verifies both Rust traces and removes the temporary Cargo output. The other commands use the saved receipts.

```sh
study=evidence/interaction/apple-27/tabs/trajectory
bash "$study/gpui/replay.sh"
mkdir -p target
python3 scripts/review-tab-turns.py "$study"
python3 scripts/review-tab-turns.py "$study" --landings --heights "$study/height.json" \
  --gpui "$study/gpui/a5384af3.txt" "$study/gpui/fe8249e6.txt" --height-output target/trajectory-marks.html
node site/scripts/test-tab-heights.mjs target/trajectory-marks.html
```

The [full landing player](../../../../../docs/integration.md#compare-tab-motion-on-mac) needs the matching movie crops. Select **Rust** and **Center**, then use **Rim guides** to compare each revision to the recording. Change to **Left** or **Right** to see each edge at the same time. Switching from a Web press jumps to the closest available release. The viewer screens discontinuities by default. **Include flagged fits in averages** restores raw scores for both models. The saved height review is limited to the marked crops.

## Other controls

[Web contact tests](contact-excursions.json) examined returning to a press after an excursion inside one delivered event. The table, tree menu and sheet now check all available movements. Constructed pointer events and a controlled hold clock reproduced 21 mismatches across 81 trials. All 81 passed after the change. Additional Chromium touch emulation with injected loss of focus or suspension kept the sheet open and allowed a fresh dismissal. Natural OS suspension and physical input remain unverified.

Chromium 161, Firefox 162 and WebKit 27.2 each passed 98 tab and 37 other motion checks. The [108 edge trials](edges.json) stayed in range with one selection each, and the [opaque showcase](showcase.json) matched 46 checkpoints in 29 groups per browser. The [AppKit probes](../../../touch/macos/pending-selection/README.md#menus-and-table-dividers) went from 17 to 34 of 34 for menu and table interruptions. Toolbar overflow passed 3 of 3 in a separate comparison. Replacing a callback while preserving identical visible command metadata remains untested.

The simulator movies, browser layout and Rust optical bounds measure different stages. They cannot establish rendered Metal fidelity, physical touch latency, hardware accessibility behavior or parity on untested platforms.

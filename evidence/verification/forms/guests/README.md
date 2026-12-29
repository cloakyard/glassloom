# Editable groups and labeled rows on Windows and Ubuntu

Clicking a label in a focusable container could leave the editor unfocused. The next keystroke went to the container. [GlassLabeledContent::focus_value](../../../../crates/glassloom/src/form.rs) now gives the field focus and prevents default handling by the parent. A caption shares its label’s behavior and adds no tab stop.

The [form example](../../../../crates/glassloom/examples/forms/trip.rs) also measures the first heading in the current system face. Within a compact column it can use a little more than 45% of the available width while preserving at least 112 pt for the editor. At 200% label size it stacks each label above the field. Editor text and control height remain at the standard size.

## Comparisons

On December 29, 2026 both ARM64 guests ran the same [mounted form study](../../../../crates/glassloom/examples/forms/study.rs) as the [Mac replay](../mac/README.md). The reference windows used SwiftUI on macOS 27.3.1, Xcode 27.3, at 2×. Guest windows used light appearance at 1×.

| Host and input | Frames | Largest ink gap error | Largest horizontal editor difference | Largest vertical editor difference |
| --- | ---: | ---: | ---: | ---: |
| [Windows 11 build 26300.10251](windows/results.json) · VirtIO 3D, 96 dpi, mouse, SendKeys and UI Automation | 72 | 1.5 pt | 12 pt | 2 pt |
| [Ubuntu 26.10](ubuntu/results.json) · X11 on Xvfb, Mesa software Vulkan, xdotool and AT-SPI | 72 | 1.5 pt | 9 pt | 2 pt |

**GroupBox.** Twelve frames per guest cover wide, narrow, mirrored and restored panes. All four [SwiftUI markers](../../group-box/README.md) matched at 1× and all eight nested and untitled clicks reached the intended target. The largest mean difference on neutral pixels was 0.0027 out of 255, with a peak of 1.25. The comparison averages each 2 × 2 reference block and skips eight rows above the content to avoid the Windows corner mask. The nine field frames cover both named editors, typing, tabbing, back-tabbing and a [wrapped heading](windows/fields/heading.png). Both initial editor rectangles match the native bounds exactly after converting the UI Automation content rectangles to include the border.

**LabeledContent.** Seventeen frames each cover English, German and Arabic. The [SwiftUI comparison](../../labeled/web/README.md) measures three vertical ink gaps at three widths in sequence, 472 → 264 → 472 pt. System font widths vary. The verifier permits 2 pt of vertical error and 12 pt of horizontal variation, while requiring a clear gap between labels and fields. The remaining states compare names, values, focus rings and actual text pixels. Clicking the [second label after stacking](ubuntu/ar/focus-stacked.png), replacing Hill with Park, undoing and returning to the previous field must work without losing focus. The undo image must recover the same text pixels with the caret excluded.

## Reproduction of the two defects

The [preflight states](before/states.json) are from Debian 13 ARM64 with Xvfb, software Vulkan and xdotool. The [label press](before/focus.png) and [failed edit](before/edit.png) both left Lake unchanged. Compare the corrected [Windows](windows/de/edit.png) and [Ubuntu](ubuntu/de/edit.png) results. After fixing focus, a 104 pt heading still [wrapped](before/compact.png) on Debian. Giving it [106 pt](before/reflow.png) reduced the first label’s ink gap error from 16.5 to 0.5 pt at 264 pt. Debian preflight frames are separate from the Ubuntu results.

## Replay

Run from the repository root with Python, NumPy and Pillow.

```sh
for guest in windows ubuntu; do
  dir="evidence/verification/forms/guests/$guest"
  python3 scripts/verify-form-guests.py --captures "$dir" | diff -u "$dir/results.json" -
done
python3 -m unittest scripts.test_form_guests
python3 scripts/verify-form-guests.py --plan plan.json
```

Build the forms example for [Windows ARM64](../../../../ports/windows/arm64.md) or [Linux](../../../../ports/linux/Cargo.toml). Copy the plan, driver and binary to the guest. Use a fresh output directory and leave the Windows app in the foreground while the driver runs.

```powershell
.\ports\windows\search-panel.ps1 -Executable .\forms.exe -Plan .\plan.json -OutputDirectory .\form-study
```

```sh
scripts/capture-search-linux --forms plan.json form-study ./forms
```

Copy the resulting directory back and run `python3 scripts/verify-form-guests.py --captures form-study`. These runs do not cover dark guest appearance, other display scales, native Wayland, spoken screen reader output, physical input or hardware frame timing.

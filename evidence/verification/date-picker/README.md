# Graphical DatePicker

All 51 desktop marker comparisons now fall within 0.82 pt of the SwiftUI selection center on either axis. The [original measurements](offsets.json) showed a 3.29 pt leftward shift on Linux at 1×. The [Linux replay](linux-pitch/measurements.json) reduced the largest difference at that scale to 0.45 pt.

## Reference and interaction

The [SwiftUI reference](../../../reference/interaction/GraphicalDate.swift) ran on macOS 27.3.1 (26C91), Aqua, 2×. The system graphical picker occupied 138.5 × 148 pt inside a 308 × 328 pt slot. Dates use Gregorian UTC noon, US English, Sunday first. The host window was hidden, so the selected day has an inactive gray fill. The grader reads its center independently of Glassloom’s blue fill. See [SwiftUI](swiftui/leap.png), [Mac](mac/smallLeap.png), [Windows](../../interaction/almanac/windows/smallLeap.png), [Wayland](../../interaction/almanac/linux/wayland/2/smallLeap.png) and [Chromium](web/chromium/leap.png).

- The AppKit first responder received Right directly. The day changed on key down from February 28 to 29 and then March 1. Right at March 15 held the upper bound. Because the window was unordered, the probe explicitly sent the picker’s target action after key up. The binding, date cell and AXDateTimeArea value [agreed at all nine stops](swiftui/conditions.json).
- Glassloom separates browsing from committing. Page Down in the Web replay and Next Month in Almanac move from January 31 to February 29. Return selects it. Right reaches March 1 and Space commits. At the upper bound another Right leaves the painted grid unchanged. Almanac also skips excluded February 28. The narrowed range is February 5–24 with the host supplying February 5. The Web replay checks that this update emits no change callback.
- The large grid uses larger targets. Both layouts check which day is selected. Only the desktop layout is compared to SwiftUI by position. On Web the separate narrowed range uses Sunday first. Almanac switches to Monday first and RTL before narrowing.
- Motion coverage follows the cursor, page, commit, interruption and settled endpoints. The [Mac direct contacts](../../interaction/touch/macos/touch.json) and [Windows 11 ARM64 releases](../../windows/arm64/desktop/contacts/calendar/calendar.json) check that a reversed or cancelled swipe leaves February in place. A committed swipe changes the visible month without choosing a date. The main picker exposes individual named days, disabled state, selection and focus. The contact fixture later switches to a multiple-date picker. Its results do not establish native multi-selection parity.

## Conditions

| Glassloom host | Input and observations | Largest desktop axis difference |
| --- | --- | ---: |
| macOS 27.3.1, Aqua 2× | 60 foreground GPUI steps with pointer and keys, both reduction settings off. Clear to frosted changed 8,332 pt² in Arrival. Separate macOS 26.7.3 contact and AX regression replay | 0.72 pt |
| Windows Server 2022, 96 DPI | Foreground pointer and keys, supplemented by Windows 11 ARM64 touch and UIA | 0.41 pt |
| Linux software Vulkan | X11 and Wayland, pointer and keys, 240 AT-SPI observations | 0.45 pt at 1×, 0.80 pt at 2× |
| Chromium 161, WebKit 27.2, Firefox 162 on macOS 27.3.1 | Packaged Web calendar, mouse and keys, 2×, button role, name and pressed state | 0.82 CSS px |

The [full Mac results](mac/results.json) come from the same [60-step sequence](../../../ports/almanac.steps) as the [other desktop runs](../../interaction/almanac/README.md). The extractor checks both full grids before retaining 25 Arrival crops. The new Web captures measure marker placement and control behavior on opaque hosts. The separate [Chromium 160 WebGPU run](../../web/almanac.json) checks shared glass and focus over 60 steps. Firefox and WebKit glass appearance remains open.

These checks leave frame timing, swipe elasticity, active native focus styling, speech, wheels, compact fields, time entry, alternative calendars and mobile native comparisons open. The accent, headings and navigation buttons still differ.

## Linux column spacing

The [desktop layout](../../../crates/glassloom/src/calendar.rs) requests 18.5 pt per column. Linux GPUI rounds absolute widths to physical pixels before layout and rounds half-pixel ties toward zero. At 1× each column occupied 18 px, so Friday’s marker sat 3 px left of its intended position. The fix divides the available row at seven equal intervals and rounds the boundaries once. The resulting widths are 19, 18, 19, 18, 19, 18 and 19 px. Weekday labels, days and tap targets use the same edges. RTL uses the reversed widths. At 2× each column already occupies 37 px.

The paired crops put the [archived build](../../interaction/almanac/linux/results.json) on the left and the new build on the right. The rows show January 31, February 1, February 27, February 29, March 1 and March 15 in that order.

| Backend | 1× | 2× |
| --- | --- | --- |
| X11 | [Before and after](linux-pitch/x11-1.png) | [Before and after](linux-pitch/x11-2.png) |
| Wayland | [Before and after](linux-pitch/wayland-1.png) | [Before and after](linux-pitch/wayland-2.png) |

The [replay](linux-pitch/results.json) used Debian 13 ARM64 in Docker with Mesa 25.0.7 llvmpipe, light appearance, pointer and keyboard. Both builds used the same pinned Linux GPUI revision, Almanac scene and sequence. The builds differ in other code as well. The 240 AT-SPI control lists, focus routes and visible dates matched the archive. The grader verifies the full replay during extraction and stores control-list digests, results and compact crops.

The original comparison uses a blue-pixel centroid. An independent check measures the bounding box of the solid blue fill to distinguish shifts from antialiasing. At 1× Tuesday through Friday moved from 134, 152, 170 and 188 pt to 135, 154, 172 and 191 pt relative to the slot. All six 2× centers were unchanged. The Linux replay now requires less than 1 pt per axis, a closer horizontal center for each 1× marker and unchanged horizontal centers at 2×. Fractional scales and reversed widths have arithmetic tests. Mirrored desktop taps at fractional scales still need live input.

## Reproduce

Run from the repository root with NumPy and Pillow.

```sh
python3 scripts/verify-date-picker.py
python3 scripts/test_date_picker.py
```

For a new Linux replay use a [prepared Linux checkout](../../../scripts/prepare-linux) with the tools in the [window image](../../../ports/linux/Dockerfile). Run the capture as a non-root user. Pass the directory printed by the runner to the extractor. It updates only the Linux comparison under `linux-pitch`.

```sh
cargo test --locked --manifest-path ports/linux/Cargo.toml --lib calendar::
scripts/compare-studio-linux --almanac
python3 scripts/verify-date-picker.py --extract-linux target/almanac.XXXXXX
```

To collect fresh evidence on a 2× Mac, use a clean working tree. These commands replace tracked samples. The Almanac probe needs foreground access. The browser run needs the site dependencies and Playwright browsers.

```sh
out=evidence/verification/date-picker
mkdir -p target/calendar-study/mac
xcrun swiftc -parse-as-library reference/interaction/GraphicalDate.swift -o target/calendar-study/reference
target/calendar-study/reference "$out/swiftui"
version=$(node ports/web/build.mjs target/calendar-study/web)
node scripts/test-date-picker.mjs "target/calendar-study/web/$version" "$out/web"
cargo run --locked -p glassloom-probe -- --capture-almanac "$PWD/target/calendar-study/mac"
python3 scripts/verify-date-picker.py --extract-mac target/calendar-study/mac --write
python3 scripts/test_date_picker.py
```

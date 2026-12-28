# Graphical DatePicker

The desktop selection marker stayed within the existing Almanac limit of 4 pt per axis in [51 of 51 comparisons](offsets.json). The widest difference was on Linux at 1×. March 1 and March 15 appeared 3.29 pt left of SwiftUI on both X11 and Wayland. The same comparison at 2× stayed within 0.83 pt. Keep the 1× alignment on the follow-up list.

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
| Linux software Vulkan | X11 and Wayland, pointer and keys, 240 AT-SPI observations | 3.29 pt at 1×, 0.83 pt at 2× |
| Chromium 161, WebKit 27.2, Firefox 162 on macOS 27.3.1 | Packaged Web calendar, mouse and keys, 2×, button role, name and pressed state | 0.82 CSS px |

The [full Mac results](mac/results.json) come from the same [60-step sequence](../../../ports/almanac.steps) as the [other desktop runs](../../interaction/almanac/README.md). The extractor checks both full grids before retaining 25 Arrival crops. The new Web captures measure marker placement and control behavior on opaque hosts. The separate [Chromium 160 WebGPU run](../../web/almanac.json) checks shared glass and focus over 60 steps. Firefox and WebKit glass appearance remains open.

These checks leave frame timing, swipe elasticity, active native focus styling, speech, wheels, compact fields, time entry, alternative calendars and mobile native comparisons open. The accent, headings and navigation buttons still differ.

## Reproduce

Run from the repository root with NumPy and Pillow.

```sh
python3 scripts/verify-date-picker.py
python3 scripts/test_date_picker.py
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

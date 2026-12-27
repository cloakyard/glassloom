# When the button first grows

In **11 of the 14** bursts with visible growth during the second press,
the button was already wider before the movie showed the second contact.
Changing the response at re-grip alone cannot explain this early growth.

These are SwiftUI measurements from XCTest taps on iPhone 17 and iPad
(A16) simulators running iOS and iPadOS 27.3 (24C64), portrait, standard
motion, light and dark. All three recording sets informed the short-release
calibration, including the set named `validation` in the earlier study.
This audit contains no predicted widths.

## Movie observations

Growth means more than 1 pt above the group's starting width. The red
marker identifies a press, the cyan cell identifies the contact and magenta
cells identify timed readings. We measured every red frame, including
frames before the first reading and repeated frames with the same stamp.

- Second presses grew in 6 of 36 doubles and 8 of 36 triples. Eleven
  onsets preceded the second red marker by 20.0–36.7 ms, occurring
  48.3–53.3 ms after the first red marker. The other three followed the
  second red marker by 11.7–15.0 ms. All 14 preceded the first magenta
  reading of the second press.
- The movie showed 263 of 263 first, 135 of 148 second and 108 of 108
  third press stamps. Including every red frame changed zero second-press
  classifications. In 16 of 36 third presses, adjacent frames with the
  same stamp differed by more than 1 pt. A stamp can span visible motion.
- No blue release frame appeared between the first two presses. Raw touch
  timestamps gave first holds of 65.738–66.667 ms and gaps of 0–8 µs.
  In the separate isolated taps, only 1 of 36 exceeded 1 pt across the
  archived press and release readings.

## Timing limits

We checked the **delivered** first hold duration modulo the nominal 60 Hz
period. The remainder was under a quarter period in 13 of 14 visible cases
and 1 of 58 quiet cases. We chose this comparison after seeing the data.
It cannot identify the display phase, the cause of the variation or a
SwiftUI timing rule. The fitted response uses lift and speed. Real fingers,
physical devices and longer breaks remain unverified.

## Reproduce

Run `python3 scripts/audit-button-onset.py` to summarize the compact
[observations](measurements.json) with the archived stamps. Each row
identifies the first action in a double or triple. Hold and gap use the
touch clock. Second red, second stamp and onset use movie presentation
times relative to the first red frame, in microseconds. Onset covers
the first two presses. A missing onset or inapplicable third-press field
is null.

To repeat the pixel audit, supply the six original recording folders.
The script checks each decoded movie and contact log against its archived
[button readings](../../README.md) before writing observations. Raw movies
are local. For new runs, use `scripts/compare-touch --retaps` with `iPhone`
and `iPad` three times, save the matching readings with
`scripts/measure-button-press.py --retaps` under `initial/`, the archive
root and `validation/`, then pass that root with `--archive`.

```sh
python3 scripts/audit-button-onset.py \
  --initial "$first_phone" "$first_tablet" \
  --repeat "$repeat_phone" "$repeat_tablet" \
  --validation "$last_phone" "$last_tablet" \
  --output target/button-onset.json
cmp target/button-onset.json evidence/interaction/apple-27/buttons/retaps/onset/measurements.json
```

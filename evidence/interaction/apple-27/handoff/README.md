# Touch inside a SwiftUI ScrollView

A fixed glass button fired for every rapid tap. An identical button inside
the scroll view skipped the second contact in each double and triple tap.
The stepper in the same scroll view accepted both contacts of every double tap.
The difference persisted after pulling the page and tapping again.

[Phone data](iPhone.json) and [tablet data](iPad.json) come from iPhone 17
and iPad A16 simulators running iOS and iPadOS 27.3 (24C64) with Xcode
27.3 (27C47). The [fixture](../../../../reference/interaction/TouchApp.swift)
and [XCTest sequence](../../../../reference/interaction/TouchTests.swift)
are from `e6a5fdee`. Both devices reported a 60 Hz maximum. The tests used
portrait, light and dark appearances, standard motion, contrast and transparency,
and simulated single-finger input.

Each run recorded 60 contacts, 15 button actions and 38 stepper binding
writes. The four runs yielded 1,132 movie measurements for the first 16
contacts of each run. The 233 ms and 733 ms isolated holds showed both expansion
and return in every run. Their measured widths
grew from 122–122.3 pt to 136.7–138 pt and returned to 121–122.3 pt.

## Reading the captures

Open [iPhone light](iPhone-light.png), [iPhone dark](iPhone-dark.png),
[iPad light](iPad-light.png) or [iPad dark](iPad-dark.png). Each crop
preserves 160 × 72 pt at native scale. Each row starts at rest.

| Contact | Target | Center frame | Right frame |
| --- | --- | --- | --- |
| 6 | Fixed glass button | Held | Released |
| 12 | Scrolling glass button | Held | Released |
| 30 | Stepper | Held on + | Crossed to − before lift |
| 48 | Stepper | Held on − | Crossed to + before lift |

The JSON `frames` arrays contain zero-based movie frame numbers. Contact
numbers here start at one. The cyan marker identifies the contact even
when an entire phase falls between frames. Magenta indexes the recorded
readings. Each `optics` entry holds the preceding frame's width and the
observed [elapsed milliseconds, width in points] pairs for press and
release. A missing release sample remains absent.

## Vertical drags and reversals

The tests dragged 148 pt upward and held the endpoint for 700 ms. The
table shows all eight stepper trials per row across both directions,
devices and appearances. The 10 pt comparison point makes the two speeds
easy to compare. The measurements do not establish an exact threshold.

| Requested dwell | Speed | First move | First travel ≥10 pt | Viewport at lift | Steps |
| --- | --- | --- | --- | --- | --- |
| 80 ms | 300 pt/s | 100 ms | 133 ms | 138 pt phone, 131 pt tablet | 0 |
| 80 ms | 75 pt/s | 100 ms | 250 ms | 0 pt | 0 |
| 220 ms | 300 pt/s | 250 ms | 283 ms | 0 pt | 0 |
| 1,350 ms | 300 pt/s | 1,367–1,383 ms | 1,417 ms | 0 pt | 2 before travel |

The scrolling button allowed the viewport to move after both 80 and
720 ms of requested dwell. Neither upward drag fired the button. A
downward drag over blank content restored the viewport, and every first
tap on either control after a reset worked. The original contacts ended
with a finger lift. No system cancellation event was injected.

On stationary stepper holds the median first write occurred 654.4 ms
after contact, followed by another 501.9 ms later. Compare the
[free-standing stepper](../stepper/README.md). Crossing early produced
two changes on the opposite half. Crossing after two repeats produced
four more in the reverse direction. The final interval was 100.8–102.4 ms.

## Timing limits

Across 44 rapid repeat contacts, UIKit timestamps put the preceding
lift only 0–0.007 ms before the next touch. The gap between observations
after event dispatch was 0.865–1.96 ms. No release reading landed between
these contacts. A separate light-mode calibration with consecutive
independent XCTest presses left gaps of 975–1,019 ms. Re-gripping partway
through a visible return, ordinary finger timing and physical display
latency remain open.

Each contact reports the UIKit `tapCount`, start and travel in points,
timing in milliseconds, and the action and quantity values at down and
lift. Each `steps` pair records elapsed time and the new value. The five
`scroll` readings are the initial, minimum, maximum, lift and last sampled
vertical offsets in points. `tenPtMs` uses the first raw input sample
that reached 10 pt. `tenPtDeliveredMs` uses the first corresponding
delivered event, which can contain multiple input samples.

## Offline review

Run `python3 scripts/review-touch-handoff.py` and open `target/handoff.html`. Switch between devices and appearances to compare the native crops. Select a contact to see its step writes, button dispatch and displacement. Contacts 31 and 34 compare upward drags from the same stepper half at two speeds. See the [GPUI scrolling replay](../stepper/README.md#scrolling-host) for the corresponding Mac checks.

## Reproduction

Use XcodeGen, FFmpeg and Python with NumPy and Pillow. The runner creates
and removes a disposable simulator. Each output directory contains the
raw traces, movies, XCTest results, `handoff.json` and two PNG sheets.

```sh
scripts/compare-touch --handoff iPhone
scripts/compare-touch --handoff iPad
for family in iPhone iPad
do
  python3 scripts/verify-touch-handoff.py --check-recorded \
    "evidence/interaction/apple-27/handoff/$family.json"
done
python3 -m unittest scripts/test_touch_handoff.py
```

To measure the original movies again, run
`python3 scripts/verify-touch-handoff.py "$run"`. This regenerates the
sheets and writes the JSON to standard output. These checks describe
native SwiftUI on the simulators. Glassloom comparisons remain separate.

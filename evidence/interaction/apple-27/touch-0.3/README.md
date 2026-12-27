# Touch, hold and release with Reduce Motion

Xcode 27.3 (27C47) ran the [six native drags](../../../../reference/interaction/TouchTests.swift)
on December 27, 2026. The [iPhone 17](iPhone.json) and [iPad A16](iPad.json)
simulators used iOS and iPadOS 27.3 (24C64), portrait orientation and a
uniform background. Each ran once with standard motion and once with
Reduce Motion. Contrast and transparency stayed at their defaults. A
[separate iPhone repeat](iPhone-repeat.json) ran alone with the same setup.

All six XCTest executions passed. The 36 gestures supplied 1,135 touch
samples. XCTest requested a 650 ms press, a drag at 180 pt/s and a 500 ms
hold at the end. First movement arrived 650–667 ms after touch down.
The final stationary interval lasted 500–534 ms.

- Both devices fired the button after an 18 pt drag. A second release
  100 pt right and 45 pt up fired it again on iPhone. The iPad action
  count stayed at one. Every contact ended in a finger lift. The iPad
  result describes button cancellation without a system cancel event.
- Dragging the segmented picker 168 pt selected Far. The 126 pt slider
  stroke moved the displayed value from 25 into the asserted 70–79 range.
  The switch turned on and then off. These outcomes held in both modes.

## Width in the sampled hold frame

| Control | iPhone standard | iPhone reduced | iPad standard | iPad reduced |
| --- | ---: | ---: | ---: | ---: |
| Button | 134 pt | 118 pt | 134 pt | 118 pt |
| Picker selection | 102.67 pt | 75.33 pt | 102 pt | 76 pt |
| Slider | 57 pt | 35.67 pt | 57.5 pt | 35.5 pt |
| Switch | 59.33 pt | 37 pt | 58 pt | 36.5 pt |

The button rested at 118 pt. The standard switch measurement spans the
lifted rim. Reduce Motion leaves a white cap and the measurement spans
its opaque core. The iPhone repeat reproduced all four hold widths.
The movie can omit static frames. In 15 of 36 gestures the nearest
hold frame was the movement marker, including the standard iPad button
and every reduced button, picker and slider. Eight end-of-drag frames
coincided with lift. The samples describe appearance and binding checks.
They cannot establish first visible response time or device performance.

## First recording and repeat

The [first iPhone optical check](failure.json) failed. The movie clock
jumped from 15.850 s to 10.238 s at decoded frame 166. The original
time search picked SpringBoard frame 114 for the button hold, before
touch down at 220. Its 82 pt reading was invalid. The revised
[sampler](../../../../scripts/sample-touch.py) requires all six marker
triples and the clip margins on one continuous clock. This selects frame
241, between touch down and the movement marker at 243. Its button
measured 134 pt. No frames cross the reset.

Both original control and switch width checks passed on all six movies
with the revised reader. The tablet and solo phone repeat also passed
with the original reader. Their timings, measurements and comparison
sheets were identical under both readers. Receipts retain the initial
exit status, source and movie hashes, gesture coordinates and timing
summaries. Frame numbers are zero-based. The three marker indices per
gesture denote down, first move and lift.

## Repeat

With the [touch fixture](../../../../scripts/compare-touch) dependencies
installed, run each device on its own disposable simulator.

```sh
GLASS_IOS_DEVICE_TYPE=com.apple.CoreSimulator.SimDeviceType.iPhone-17 scripts/compare-touch
GLASS_IOS_DEVICE_TYPE=com.apple.CoreSimulator.SimDeviceType.iPad-A16 scripts/compare-touch
python3 -m unittest scripts.test_touch_motion scripts.test_touch_rims
```

# Separating setup from the first draw in WebKit

The [previous trace](../timeline/README.md) grouped two WebGL error checks. The [test host](../../../../../../reference/search-web/SearchWeb.swift) now records the start, return and error code of each existing call. It issues no new WebGL commands. Both calls returned `NO_ERROR` in all four launches.

Xcode 27.3 on macOS 27.3.1 ran portrait XCTest touch and software keyboard submission on the [iPhone 17 simulator](phone.json) and [iPad A16 simulator](pad.json), iOS and iPadOS 27.3. The tests used `glassloom-64f49e0370e16530`. The 82 runtime and example files were identical to the extracted ZIP with SHA-256 starting `f5b278f2da54`. All 83 ZIP checksums passed. Both devices submitted Lake Cove. The [25 phone](phone-frames.json) and [24 tablet](pad-frames.json) accessibility rectangles were unchanged.

## What took time

Times use the page clock in milliseconds. Each simulator launched once for expansion and again for submission. The link interval runs from the last link request to the first link status query. Interactive to live runs from the enabled bar to WebKit marking the glass controls live. The callback gap spans the first draw.

| Launch | Interactive to live | Link interval | Setup check | Post-draw check | First draw to live | Callback gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| iPhone expansion | 1,805 | 1,407 | 0 | 95 | 96 | 150 |
| iPhone submission | 189 | 43 | 0 | 3 | 4 | 45 |
| iPad expansion | 1,837 | 1,412 | 0 | 88 | 88 | 134 |
| iPad submission | 162 | 37 | 0 | 4 | 4 | 45 |

The setup checks returned within the same clock tick. The validation after drawing coincided with most of the interval from first draw to live. A WebGL check can wait on earlier driver work. Those times include any such wait. Dropping the check could hide unsupported operations or memory failures. Keep recovery enabled when investigating the first draw.

Each initial link interval contained 81 animation callbacks. The bar can accept input during setup. In these runs the first touch arrived after the controls went live. The [earlier phone trace](../timeline/README.md) also covers a touch during setup. The timestamps do not measure when the display presented the pixels.

Concurrent browser checks and fresh simulator boots increased host load. The one-minute load averages at the start of each device run were 107 and 162. Four launches cannot establish a performance change between builds. Repeat with idle hardware and independently capture presentation.

## Reproduce

Use the [simulator prerequisites](../../README.md#reproduce) and a new output directory for each run. Run one simulator at a time. The profiler is opt-in. The last command checks the saved receipts and rejects reordered calls, mismatched durations and WebGL errors offline.

```sh
scripts/check-webkit-search "$GLASSLOOM_WEB_PACKAGE" iPhone-17 target/phone-draw --profile-startup
scripts/check-webkit-search "$GLASSLOOM_WEB_PACKAGE" iPad-A16 target/pad-draw --profile-startup
python3 -m unittest scripts.test_webkit_search
```

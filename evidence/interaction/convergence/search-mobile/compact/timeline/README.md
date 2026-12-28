# Search startup on the page clock

On December 28, 2026, Xcode 27.3 on macOS 27.3.1 ran the portrait Search tests on iOS and iPadOS 27.3 simulators using XCTest touch and the software keyboard. Each device started with expansion, then launched the app again for submission. The host loaded `Glassloom-Web-dev-abd460e5f2b9.zip` from loopback with unchanged HTML, modules and shader. Both devices passed both tests and reached Lake Cove.

The [phone](phone.json) and [tablet](pad.json) traces identify two distinct waits. **Linking overlapped animation callbacks. The first glass draw coincided with a gap in callback delivery.** All 49 accessibility rectangles matched the [phone](../phone.json) and [tablet](../pad.json) runs without the probe.

| Device and test | Inert bar | Interactive tabs | WebGL request | First draw | Live dock | Touch down | Touch up | Selected |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| iPhone 17 expansion | 2,464 | 2,585 | 2,852 | 4,643 | 4,911 | 4,607 | 4,920 | 4,921 |
| iPhone 17 submission | 2,243 | 2,288 | 2,390 | 2,520 | 2,524 | 3,132 | 3,201 | 3,348 |
| iPad A16 expansion | 42 | 224 | 513 | 2,533 | 2,648 | 2,798 | 2,875 | 3,076 |
| iPad A16 submission | 13 | 54 | 134 | 235 | 239 | 1,256 | 1,332 | 1,463 |

Times above are milliseconds from navigation. On iPhone the first touch arrived 304 ms before live glass. The solid dock received that contact while the program links were pending. On the other three launches the first touch came after the dock was live.

| Device and test | Interactive to live (ms) | Last link to status (ms) | Callbacks during link | Draw to live (ms) | Both `getError` calls (ms) | Movie bar to glass (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| iPhone 17 expansion | 2,326 | 1,728 | 103 | 268 | 268 | 1,353.3 |
| iPhone 17 submission | 236 | 83 | 3 | 4 | 3 | 126.7 |
| iPad A16 expansion | 2,424 | 1,898 | 112 | 115 | 114 | 1,561.7 |
| iPad A16 submission | 185 | 54 | 2 | 4 | 4 | 126.7 |

During expansion, 106 parallel link polls on iPhone and 115 on iPad spent just 2 ms inside the polls on each device. The callback gaps around the first draw were 331 ms and 172 ms respectively, compared with 44 ms on each relaunch. The two existing `getError` checks span setup and first draw. Their combined time makes them worth measuring separately before changing error handling. The traces cannot identify which driver work a call may have waited for.

These are four observations under heavy host load. The one-minute load average reached 611 around the first phone launch and 285 around the first tablet launch. The first phone script began 2,461 ms into navigation. Comparing navigation times alone would attribute that delay to the page. Retest on idle hardware before drawing performance conclusions.

## How to read the measurements

The [test host](../../../../../../reference/search-web/SearchWeb.swift) installs a document-start script only with `--profile-startup`. Times use page `performance.now()` in milliseconds since navigation. The origin is milliseconds since the Unix epoch. The observer marks the inert bar when the document becomes interactive, then separately marks the first mounted tabs with the bar and Search button no longer inert. This is a DOM readiness signal. It does not establish the earliest possible touch or a displayed pixel.

The probe times existing calls on the example’s canvases. For each operation `first` and `last` span the first entry to the last return and `busy` sums time inside the calls. A link interval starts on return from the last `linkProgram` and ends on entry to the first `LINK_STATUS` check. It includes time between polls. No extra status queries, GPU waits or pixel reads are added. The probe restores wrapped methods at the first visible canvas with a renderer and live dock targets. The `callbacks` array records an added animation callback each turn until it observes that state. Two further callbacks produce `afterLive` and `afterLive2`. These observer callbacks and method wrappers can affect scheduling.

`pointerdown` and `pointerup` record handler entry for the first trusted primary touch on Search. `selected` marks the semantic state change. The [separate movie analysis](../README.md) measures visible opening and matching geometry. Its clock starts at the first recorded bar and contains gaps. Never subtract movie times from these page times. Neither measurement proves physical display latency, native parity or the cost of shader compilation alone.

## Reproduction

Use the [simulator prerequisites](../../README.md#reproduce), an extracted Web ZIP and new output folders. Each run uses a fresh disposable simulator. The optional profile checks for the WebGL 2 path on these simulators and saves two raw traces and `startup.json` alongside the usual screenshots and `frames.json`. The [offline tests](../../../../../../scripts/test_webkit_search.py) replay the archived traces against the reports and reject inconsistent timing evidence.

```sh
python3 scripts/check-webkit-search path/to/glassloom-web iPhone-17 target/profile-phone --profile-startup
python3 scripts/check-webkit-search path/to/glassloom-web iPad-A16 target/profile-pad --profile-startup
python3 -m unittest scripts/test_webkit_search.py
```

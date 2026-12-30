# How Search looks on first launch and return

On December 30, 2026, the [XCTest fixture](../../../../../../reference/search-web/SearchWebTests.swift) ran in portrait WKWebView on iPhone 17 and iPad A16 simulators with iOS and iPadOS 27.3. The host used Xcode 27.3 (27C47) on macOS 27.3.1. Each run used a new simulator, standard appearance and XCTest taps with the software keyboard. Neither UTM guest was running.

## Layout and glass

The final Web module was `glassloom-a76b965ed64a379d`. All 49 accessibility rectangles across 11 states matched the [earlier portrait run](../rotation/README.md). The [SwiftUI comparisons](../../../../../../scripts/check-webkit-search) check selected control edges or centers within a point, allowing for WebKit’s keyboard accessory. Both devices submitted **Lake Cove**. Search returned with identical RGB values to the opening capture over the whole Search button. The gallery strips contain unscaled rows from each state.

| Device | Layout | Captures | Opening and returned pixels |
| --- | --- | --- | --- |
| iPhone 17 | [25 rectangles](phone/frames.json) | [5 rows](phone/controls.webp) | [186 × 186 px](phone/rest.json) |
| iPad A16 | [24 rectangles](pad/frames.json) | [6 rows](pad/controls.webp) | [98 × 88 px](pad/rest.json) |

The earlier `glassloom-19e3a789fdfdde8e` build shows why geometry alone is insufficient. In an [unprofiled iPhone run](cold/controls.webp) the first button was opaque. Its [median](cold/rest.json) was RGB 247, 248, 250. The [profiled repeat](repeat/controls.webp) on the same build [matched on return](repeat/rest.json). All [original](cold/frames.json) and [repeat](repeat/frames.json) rectangles were identical. The later code change concerned cleanup on suspension without a GPU. These captures do not show that cold launch is fixed.

## Time to live glass

The profiler measured time from accepting input to the page reporting live WebGL 2. Linking is measured from the last link request to the first status check. The second navigation tested keyboard submission. No network delay was injected.

| Capture | First navigation | Link interval | Second navigation |
| --- | ---: | ---: | ---: |
| [Earlier phone repeat](repeat/startup.json) | 2,229 ms | 1,720 ms | 150 ms |
| [Final phone](phone/startup.json) | 1,643 ms | 1,250 ms | 122 ms |
| [Final tablet](pad/startup.json) | 1,858 ms | 1,543 ms | 109 ms |

The first tap came 526 ms after the live signal on the final phone run and 835 ms after it on the tablet. A matching still can miss the initial fallback period. Browser tests also ran on this Mac. One cold launch per configuration cannot measure a speedup, physical latency or frame pacing.

## Repeat

Run from the repository root. Use a fresh folder for each launch and finish one simulator before starting the next. The [offline tests](../../../../../../scripts/test_webkit_search.py) recompute the differences from lossless strips and check the recorded layout, inputs and clocks. The earlier failed still stays in the archive.

```sh
out=$(mktemp -d)
node ports/web/build.mjs "$out/app"
for model in iPhone-17 iPad-A16; do
  python3 scripts/check-webkit-search "$out/app" "$model" "$out/$model" --profile-startup --require-matched-rest
done
python3 -m unittest scripts.test_webkit_search.SearchRestingPixels
```

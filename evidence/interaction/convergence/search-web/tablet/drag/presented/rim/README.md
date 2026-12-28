# Where the raised tab meets the bar

Hold the first tab as it returns from Search. In the [previous recording](../glide/turns.png), a dark stripe runs just inside both long edges of the Web lens. In the [revised recording](turns.png), the bright line fades into the face. The [second pair of pauses](turnsDwell.png) shows the same change.

Open the comparison from the repository root. The HTML file embeds both sets of captures and works offline.

```sh
python3 scripts/view-search-pair.py target/search-rim.html --rim
```

Start at sample 10 with **Inspect rim** on. Compare the two Web frames, then select each speed and pause. **Top** and **Bottom** give the strongest change between adjacent rows inside the edge. Switch to **Zoom to tabs** to see the full grip. The earlier frames show the bar moving through the fixed sampling windows.

## What changed

The previous optical model bent light over the upper and lower edges even when the lens sat almost flush with the bar. A ray could cross the bar’s outer boundary and pull a strip of the darker artwork up against the bright reflection. The dock now passes the painted height to the tab lens. As the overhang on each side grows from 1 to 4 CSS px, the vertical ray and reflection ease from supported to exposed. A fully exposed edge keeps the original bend. The two rounded ends keep their horizontal refraction.

The [shader](../../../../../../../../shaders/glass.wgsl) uses the single tab’s spare spacing slot. The [Web renderer](../../../../../../../../ports/web/glass.mjs) computes the fraction once per material update. The change adds no new texture samples, draw passes or layout reads. A custom renderer can supply [the same plate height](../../../../../../../../ports/web/README.md). Other ports have not been validated with the new input.

## Held edge

We repeated the [previous measurement](../glide/README.md#visible-rim) on December 28, 2026. Xcode 27.3 sent synthetic touches on an iPad A16 simulator running iPadOS 27.3 in light appearance at 820 × 1180 pt and 2× scale. The Mac ran macOS 27.3.1 on an M2 Max. SwiftUI and WKWebView ran in both orders. The [new Web build](results.json) used WebGL 2. All 82 runtime and example files matched the extracted preview `a27c0b284cac`.

We used the frame closest to 235 ms from touch receipt, before the first movement. Within x 295–314 pt, average the 20 grayscale samples on each row. For each six-row window, take the largest absolute change between neighboring row means. Values are in levels out of 255. The two values in each cell are the upper window (y 34–39) and lower window (y 68–73).

| Turn | Prior SwiftUI | Prior Web | SwiftUI | Web |
| --- | ---: | ---: | ---: | ---: |
| Slow, 200 ms pause | 10.50 / 9.20 | 127 / 125 | 11.10 / 9.60 | 21 / 25 |
| Fast, 100 ms pause | 10.00 / 9.85 | 148 / 142 | 6.25 / 4.70 | 21 / 25 |
| Slow, 100 ms pause | 71.65 / 78.00 | 127 / 124 | 10.00 / 9.95 | 21.25 / 25 |
| Fast, 200 ms pause | 5.85 / 5.85 | 146 / 142 | 10.30 / 10.60 | 18 / 17 |

Across 48 row means, the mean absolute difference between Web and its paired SwiftUI reference fell from **52.50 to 17.53**. All eight windows improved. The Web edge still changes more abruptly than the new SwiftUI reference. The left cap also lacks the dark sweep visible in SwiftUI. The two apps have different labels and backdrops, and the crop stays fixed as they move. This metric only describes the two strips.

## Display timing

Across 490 Web and 786 SwiftUI frames, neither Search button crossed the gap. All four Web lifts selected Route and all four SwiftUI lifts selected Saved in the matching middle slot. Neither opened the keyboard. These are medians in milliseconds across the four turns for each app. First and broad changes start at press receipt. Dismissal and settling start at lift receipt.

| Recording | First change | Broad change | Button gone | Settled |
| --- | ---: | ---: | ---: | ---: |
| Earlier SwiftUI | 9.70 | 38.00 | 14.45 | 390.45 |
| Current SwiftUI | 16.50 | 45.00 | 20.85 | 408.50 |
| Earlier WKWebView | 30.50 | 46.65 | 51.90 | 432.75 |
| Current WKWebView | 38.85 | 53.85 | 50.90 | 415.90 |

Both apps started later in this run. In every Web turn, first feedback and button dismissal appeared on the same frames as their respective page markers. The first Web dismissal took 72.4 ms, with an 18 ms wait for event delivery and another 17 ms to the frame callback on the page clock. Other tests ran concurrently on this Mac. The measurements do not isolate shader cost or establish physical input latency.

## Reproduce

Follow the [paired capture instructions](../README.md#reproduce) and use `--press` when grading. Compare the new directory with `python3 scripts/view-search-pair.py target/new-rim.html --rim --after path/to/press-report`. The [archive test](../../../../../../../../scripts/test_search_pair.py) recomputes row errors and verifies timing, both window heights and all four contacts.

The [packaged browser replay](../../../../../../../../site/scripts/measure-coast.mjs) checks both edges at 144 and 564 ms in light and dark. It samples the center of Guide on a stationary press in Coastline with and without the overlay. The previous WebGPU build exceeded the new 32-level limit at 144 ms with a 109.35-level change. The live browser readback uses a different pose and background from the simulator’s return from Search. The two measurements are tracked independently.

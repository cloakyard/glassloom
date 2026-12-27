# Returning from Search on a tablet

The selection now moves from Search to the first tab while the finger is down. The [earlier build](before.json) kept the marker hidden at the destination through release in all six replays. The [candidate](candidate.json) starts at x 531.5 with width 49 and keeps the marker visible throughout. It still reaches the first tab later and stretches less than the [SwiftUI lens](../../search-apple/back/README.md#the-moving-selection-lens).

The [test](../../../../../site/scripts/test-search-tablet.mjs) uses the packaged Coastline page. Playwright taps Search and then Guide at (304.5, 54), the same slot as Listen on an iPad A16 simulator running iPadOS 27.3. Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 ran on macOS 27.3.1 arm64 with touch enabled at 820 × 1180 CSS px and 2×. Firefox uses its desktop viewport mode.

| First leg | Tap 1 | Tap 2 |
| --- | ---: | ---: |
| Inferred down to release | 66.7 ms | 63.3 ms |
| SwiftUI center passes x 418 | 53.54 ms | 34.41 ms |
| Web center passes x 418 | 48.82 ms | 48.75 ms |
| Mean absolute center difference | 12.02 pt | 18.17 pt |
| Mean absolute width difference | 7.66 pt | 10.77 pt |
| Maximum center difference | 27.13 pt | 51.37 pt |
| Maximum width difference | 24.61 pt | 25.63 pt |
| SwiftUI center / width 66.7 ms after release | 304 / 106 | 302.5 / 107 |
| Web center / width 66.7 ms after release | 315.8 / 81.4 | 317.1 / 81.4 |

The [two XCTest taps](../../search-apple/back/pad/lens.csv) show no touch timestamps. We align pointer down to the first changed Listen lettering and pointer up to the last frame with a separate trailing Search button. After Search opens, the test controls the browser animation clock, pressure callbacks and pointer timestamps. It seeks the marker’s Web Animation at each measured time from down. This makes the flight comparable across engines. Wall-clock event and presentation delays remain unknown.

The table uses one CSS px per point and the largest errors across engines. Halfway times use linear interpolation. The first changed frame obscures an edge, so the test checks launch against the preceding resting bounds and averages only the following 11 or 10 measurable samples through 66.7 ms after release. The JSON records time since down in ms, center x, width and marker opacity. A hidden marker has layout coordinates but no comparable trajectory, so its errors are null.

Glass rendering is disabled to isolate the transformed CSS face. SwiftUI measurements use visible optical borders. Shader overhang, the later squeeze and recovery, long presses, interrupted travel and real-device latency remain unverified by this replay.

## Reproduce

Install the site’s Playwright browsers. From the repository root, run the following commands. Omit the environment variable for a temporary build from source. The historical comparison requires the unpacked earlier package and skips the flight assertions.

```sh
python3 scripts/check-search-back.py
GLASSLOOM_WEB_PACKAGE=/path/to/glassloom-web node site/scripts/test-search-tablet.mjs --trajectory candidate.json
GLASSLOOM_WEB_PACKAGE=/path/to/earlier/glassloom-web node site/scripts/test-search-tablet.mjs --measure-only before.json
```

The earlier module was `glassloom-ce8d5e4c4f8d543e`. The candidate was `glassloom-fddb01f7b9b04c35`. The strict test rejects the earlier build at the visibility check.

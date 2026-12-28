# Keeping edits intact while scrolling Web collections

Scrolling a 10,000-item grid used to overwrite the focused editor with its saved value each time a new row entered view. The [shared reader](../../../ports/web/collections.mjs) now removes cells that leave the viewport and patches incoming cells. The picker updates option positions and counts along with each cell. Explicit data updates still patch all visible cells.

The [replay](../../../site/scripts/test-collection-scroll.mjs) used Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 on macOS 27.3.1 (26C91), Apple M2 Max, on December 28, 2026. Each engine gave the same [previous](before.json) and [revised](after.json) counts. The previous module came from `glassloom-44e96e80d175ef83`. The revised source and its generated Web module matched.

| Work per engine | Previous | Revised |
| --- | ---: | ---: |
| Editor patches during 16 scroll events | 1,600 | 160 |
| Right-to-left picker patches during 16 scroll events | 1,600 | 160 |
| Editor patches when shrinking from 100 visible cells to 80, then growing back | 80 + 100 | 0 + 20 |
| Picker patches after replacing the data for 100 visible options | 100 | 100 |
| Mounted cells with the first row below the viewport | 511 of 512 | 0 of 512 |

Both grids showed ten tracks of ten 48 px cells. The replay set the native scroll offset one track at a time, eight forward and eight back. After each browser scroll event it checked cell order, identity and picker accessibility attributes. Each grid created 160 cells during scrolling. The editor at index 85 kept focus in both builds. The previous build replaced “unfinished” with “85” and collapsed the selection to position 2. The revised build preserved the draft and selection from 3 to 6.

The separate inset check placed 144 px of leading space inside a 96 px viewport. The old visible range ended at −1, causing an array slice to mount all but the last cell. The revised reader clamps the range to zero. A one-pixel sliver of the first row mounts just that row. Scrolling back removes it.

These measurements count application callbacks and mounted elements. Frame times, physical touch and trackpad inertia, and SwiftUI visual parity remain unverified here.

## Replay

With the site dependencies and Playwright browsers installed, run from the repository root.

```sh
node site/scripts/test-collection-scroll.mjs
node site/scripts/test-collection-scroll.mjs /path/to/glassloom-44e96e80d175ef83 --baseline
```

The [installed package checks](../../../site/scripts/test-collection-consumer.mjs) also replay the regression through the public entry module.

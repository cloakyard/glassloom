# How far the rim travels on a tab press

The [Web dock](../../../../../ports/web/editor-dock.mjs) lets the rim trail farther when the grip moves faster across more of the bar. The same rule applies in both directions and layouts. The extra displacement falls to zero at each end of the trip. The grip, pressure and selection clocks stay unchanged.

## Independent repeat

XCTest supplied touch in both appearances on iPhone 17 at 3× and iPad A16 at 2× with iOS and iPadOS 27.3 (24C64), standard motion and a 60 Hz maximum. The dock change was frozen before inspecting this repeat. WebKit 27.2 on macOS 27.3.1 replayed both builds, `5be3ac82` and `5281ad90`, at the same fixture timestamps. Each value below is the mean absolute horizontal distance in points from the center of the SwiftUI rim. The first two columns of errors include only stamps before 100 ms.

| Replay | One slot, early | Two slots, early | All press stamps | Matched |
| --- | ---: | ---: | ---: | ---: |
| [iPhone](iPhone-press.json) | 4.032 → 3.503 | 12.464 → 6.090 | 4.113 → 3.234 | 174/180 |
| [iPad](iPad-press.json) | 8.196 → 7.030 | 13.375 → 10.953 | 3.130 → 2.759 | 178/180 |
| Pooled | 6.060 → 5.221 | 12.896 → 8.394 | 3.616 → 2.993 | 352/360 |

Both directions improved on early two-slot switches. Web still led by 4.952 pt on average across the 38 readable early two-slot stamps. The adjacent forward switch on iPhone got slightly worse across the full press, from 2.157 to 2.205 pt. Pooled width error stayed at 2.423 pt. Six stamps were unreadable and two rims were ambiguous or weak. Repeated displays can share a position across different stamps. The measure cannot resolve display latency, vertical deformation or refraction.

All four XCTest suites passed. Both capture wrappers stopped with a shell syntax error after the tests. We recovered the four movies and 116 contact logs for offline scoring. The [packaged replay](../../../../../site/scripts/replay-tab-input.mjs) matched all 116 selections and 92 change callbacks in each of WebKit 27.2, Chromium 161 and Firefox 162. Selection changes waited for lift. Physical touch and pointer input remain open.

## Interrupted presses and variation

A quick lift can catch the rim behind the grip. The existing release motion carries that visible offset forward. A [supplementary check](quick-release.json) used the same rim reader for the first 100 ms after lift on `tap`, `last`, `first` and `reset-map`. Mean center error fell from 5.704 to 4.308 pt across 71 of 75 stamps. This check covers only the start of release.

All three [earlier rounds](../../README.md#pressing-and-dragging-tabs) informed calibration. Across 1,092 matched press stamps, mean center error fell from 3.466 to 3.155 pt. Two recordings already trailed SwiftUI and lost ground. In the first 100 ms of two-slot switches, the first iPad run went from 9.021 to 12.592 pt and the second iPhone run from 7.279 to 12.052 pt. The supplementary release check also worsened slightly on the earlier rounds, from 4.489 to 4.625 pt across 224 stamps.

To repeat the [press comparison](../../../../../docs/integration.md#compare-tab-motion-on-mac), run `scripts/compare-tabs` at the baseline revision and save its review directory. Replay the same recording at the revised revision and pass both sets of bounds to [measure-tab-press.py](../../../../../scripts/measure-tab-press.py). Reserve `--held-out` for a recording unused in tuning.

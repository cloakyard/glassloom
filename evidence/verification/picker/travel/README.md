# Segmented picker travel

The raised Web lens now catches up with a drag faster, broadens as it travels and relaxes when the finger stops. Its center follows a critically damped 190 ms spring. Extra width follows squared speed in CSS pixels per second, divided by 18,000, times lift. The extra width stops at 8 px and rounds to the nearest eighth of a pixel. The optical layer and CSS share that width. The hit targets stay fixed. Release and keyboard travel retain their 245 ms spring. A custom `spring.duration` still applies to tracking unless `spring.followDuration` overrides it.

## SwiftUI contacts

On December 29, 2026, Xcode 27.3 (27C47) used separate, fresh iPhone 17 and iPad (A16) simulators running 27.3 (24C64). The [SwiftUI picker](../../../../reference/interaction/Controls.swift) was 252 pt wide over a uniform teal backdrop. Each device ran in portrait at its own scale with light and dark appearances, standard motion, contrast and transparency. XCTest held the selected face for 650 ms, dragged the full 168 pt between Near and Far, then held for 500 ms before lift. Each speed ran in both directions. The binding stayed unchanged through the drag and selected the destination after lift.

The first [phone light](iPhone-light.json), [phone dark](iPhone-dark.json), [tablet light](iPad-light.json) and [tablet dark](iPad-dark.json) runs informed the response. We fixed the constants before running [three new speeds](validation/) on separate simulators. Each set contains 24 drags. The video marker indexes the last delivered contact in a packet. Each `samples` row records milliseconds since down, horizontal position in the 320 pt crop and whether the sample ended a packet. Each `frames` row gives the sample index, measured center and width in points. We use the first decoded frame per visible move stamp. The movies exposed 1,347 of 1,515 movement samples in the first set and 989 of 1,132 in validation. Missing and coalesced samples have no independent frame measurement.

The [extractor](../../../../scripts/measure-picker-travel.py) locates opposite rim gradients on six rows above the text and takes the median center. Width uses the row 7 pt above center. The [replay](../../../../site/scripts/test-picker-travel.mjs) measures the requested glass capsule at each marked contact time, projects its width onto that row and checks the CSS face against the lens. It drives the real picker with synthetic pointer events in Chromium 161, Firefox 162 and WebKit 27.2 on macOS 27.3.1 (26C91), M2 Max. Intermediate callbacks run on a virtual 60 or 120 Hz grid, with an extra read at each measured stamp. The six replays agreed to four decimal places. These measurements cover geometry at matched input samples. They cannot establish display latency or frame delivery.

| Requested speed in pt/s | Stamps | Mean center error in pt, before → after | Mean width error in pt, before → after |
| ---: | ---: | ---: | ---: |
| 100 | 741 | 2.17 → 0.70 | 1.58 → 1.06 |
| 180 | 403 | 3.33 → 1.16 | 2.32 → 1.09 |
| 360 | 203 | 4.62 → 1.69 | 5.30 → 1.37 |
| **First set** | **1,347** | **2.88 → 0.99** | **2.36 → 1.12** |
| 140 | 533 | 2.90 → 1.06 | 1.85 → 0.95 |
| 270 | 266 | 4.05 → 1.30 | 3.73 → 0.96 |
| 420 | 190 | 5.26 → 2.19 | 5.70 → 2.16 |
| **Validation** | **989** | **3.66 → 1.34** | **3.10 → 1.19** |

The [original](before.jsonl) and [revised](after.jsonl) results use the same three statistics as the [validation baseline](validation/before.jsonl) and [revised validation](validation/after.jsonl). Arrays contain mean absolute error, nearest-rank p95 and maximum. On validation the center p95 fell from 7.27 to 3.75 pt and width p95 from 8.95 to 3.34 pt. A fast drag still reached 10.53 pt of center error and 6.38 pt of width error. Intermediate reversals and continuous motion across unequal segments need native comparisons.

## Rendered pixels

The [earlier SwiftUI replay](../../picker-parity/README.md) supplies a separate 60-frame WebGL 2 comparison with standard and reduced motion. Shortening the response alone left a 101.67 pt mid-drag width against SwiftUI's 105 pt on iPhone, outside the original 3 pt tolerance. The new speed response reaches 104.33 pt on iPhone and 104.5 pt on iPad. Across all 60 pairs the largest center error fell from 8.16 to 4.66 pt and width error from 3 to 1.34 pt. The highest mean RGB error stayed at 8.47 channel levels. The Web rim remains lighter, and the lettering and track still differ.

| SwiftUI iPhone | Previous Chromium | Revised Chromium |
| --- | --- | --- |
| ![Native](../../picker-parity/iPhone/standard/mid.png) | ![Previous](../../picker-parity/web/chromium/iPhone/standard/mid.png) | ![Revised](web/chromium/iPhone/standard/mid.png) |

The [48 drag, cancellation and binding sequences](writes.jsonl) made 4,896 position writes, 816 lift writes and 1,332 stretch writes. No unchanged value was rewritten. This totals 7,044, up from 5,730 in the [rigid version](../motion/README.md) and below 10,668 before duplicate suppression. Current wall time, layout cost and GPU time remain unmeasured.

## System-routed WebKit input

The [phone](webkit/iPhone-17.json) and [tablet](webkit/iPad-A16.json) ran the packaged control in WKWebView on fresh 27.3 simulators with default light appearance and WebGL 2. XCTest generated 493 trusted pointer moves across 12 drags at 140, 270 and 420 pt/s. There was one edit at each lift and focus landed on its destination. The 1,329 pre-release frame readings retained the old selection. Peak width increased from 105.36–105.48 px at the slowest speed to 111.98 px at the fastest. The face returned to 79.98 px and frame requests stopped.

The initial grader misidentified the group pointer-up listener as a pre-release observation. The [contact controller](../../../../ports/web/contact.mjs) finishes at document capture, before the group listener. We regraded the unchanged traces. The last animation frame must show the old selection, the group listener (`held`) must show one commit with the face still raised, and the settled state must preserve the commit. A second run with the same package on [iPhone](webkit/repeat/iPhone-17.json) and [iPad](webkit/repeat/iPad-A16.json) passed all 12 drags with 495 trusted moves and 1,322 frames before lift. Both runs used simulated touch. Physical devices, WebGPU on mobile, VoiceOver and end-to-end presentation remain open.

## Repeat

Use the repo Python environment with Pillow and NumPy, FFmpeg, XcodeGen, Xcode and the Playwright engines installed in `site`. Run the simulator commands sequentially with UTM guests stopped. For each appearance, run `python3 scripts/measure-picker-travel.py FOLDER/light` or the corresponding dark path under the printed run folder.

```sh
scripts/compare-touch --picker iPhone
scripts/compare-touch --picker iPad
scripts/compare-touch --picker-validation iPhone
scripts/compare-touch --picker-validation iPad
python3 scripts/check-webkit-picker-travel --check-recorded
python3 scripts/verify-picker-parity.py --web evidence/verification/picker/travel/web
```

Use a fresh output directory. To rerun the baseline, build commit `5d4abe190` separately and supply its module to the two travel commands with `--baseline`. The revised Web package is `glassloom-77803f1d6ba1a94d`.

```sh
out=$(mktemp -d)
python3 scripts/package-web "$out/archive" --preview
python3 -m zipfile -e "$out"/archive/Glassloom-Web-*.zip "$out/unpacked"
export GLASSLOOM_WEB_PACKAGE="$out/unpacked/glassloom-web"
node site/scripts/test-picker-travel.mjs "$GLASSLOOM_WEB_PACKAGE"/glassloom-*
node site/scripts/test-picker-travel.mjs "$GLASSLOOM_WEB_PACKAGE"/glassloom-* --validation
node site/scripts/test-picker-parity.mjs "$out/rendered"
python3 scripts/verify-picker-parity.py --web "$out/rendered"
scripts/check-webkit-picker-travel "$GLASSLOOM_WEB_PACKAGE" "$out/webkit"
```

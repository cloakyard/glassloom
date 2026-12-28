# The exposed end of a raised tab

The first tab extends beyond its bar during a hold. Previously a bright slice of the bar filled the protruding end. [The revised lens](after/turns.png) shows the background through the overhang. [The earlier lens](before/turns.png) and its two SwiftUI references use the same titles and flat blue artwork. Compare the dark appearance [before](before/turnsDwell.png) and [after](after/turnsDwell.png) separately.

```sh
python3 scripts/view-search-pair.py target/search-caps.html --caps
```

Open the file offline. At sample 10, **End** gives the mean absolute difference from the SwiftUI frame beside it, on a grayscale from 0 to 255. Select each appearance and speed. Step backward to see how the bar and lens reach the held position.

## Held frame

| Appearance and sweep | End before | End after | Entire rail before | Entire rail after |
| --- | ---: | ---: | ---: | ---: |
| Light, slow | 85.58 | 23.18 | 17.61 | 16.83 |
| Light, fast | 86.34 | 25.46 | 17.33 | 16.27 |
| Dark, slow | 16.54 | 11.38 | 31.56 | 26.06 |
| Dark, fast | 16.30 | 10.56 | 32.25 | 25.99 |

The [dock](../../../../../../../../ports/web/dock-lens.mjs) supplies the painted width and horizontal center of the plate as it flexes. The [shader](../../../../../../../../shaders/glass.wgsl) folds the ray outward on the exposed side of a shallow tab. The other side keeps sampling the bar. Both ends use existing uniform slots and the same backdrop pass. The [calibration test](../../../../../../../../site/scripts/measure-coast.mjs) exposes the left end, then the right, then neither. It checks the opposite end, top and center throughout.

The dark example also received a [new wash and lettering](../../../../dark-contrast/README.md). A lighter trial gave a closer match to the dark rail, but the selected label had only 1.94 contrast against white artwork. The development preview gives 4.61 on the same test. Its dark rail still looks dimmer than SwiftUI during a hold. The light example kept its existing colors.

On each 590 × 60 pt capture starting at display point (230, 24), take the frame nearest 235 ms from touch receipt. Average the absolute pixel differences over 12 columns per row for rows 14 through 45. The first column is `round(36 - sqrt(400 - (y - 29.5)^2))`. This fixed arc follows the reference outline and includes position error. Each rail comparison covers the first 350 × 60 pt. The [test](../../../../../../../../scripts/test_search_pair.py) recomputes both measures from the strips. The first two columns of the arc alone improved from 129.51 to 18.19 levels in light and from 41.59 to 22.05 in dark, averaged across both speeds.

## Timing

| Four turns per row, median ms | First change | Broad change | Search gone | Settled |
| --- | ---: | ---: | ---: | ---: |
| Earlier SwiftUI | 10.65 | 42.85 | 16.75 | 385.30 |
| Revised SwiftUI reference | 12.50 | 40.80 | 18.25 | 392.55 |
| Earlier WKWebView | 36.15 | 59.50 | 51.45 | 374.80 |
| Revised WKWebView | 40.20 | 56.50 | 36.00 | 366.85 |

First visible feedback still trails SwiftUI. The [revised recording](after/results.json) adds an [optional submission probe](../../../../../../../../reference/search-web/ObserveSubmission.js). All four downs and four lifts issued WebGL 2 draws on the same animation timestamp as the first page callback for the contact. After down, the first draw returned to JavaScript at 7 ms and the final command at 10–11 ms. At lift the last command returned at 14–29 ms. The first visible change and removal of Search each coincided with the matching page marker. These observations give no evidence of an extra animation tick before submission. The page and display clocks have separate origins. Subtracting their numbers would not measure GPU or presentation latency.

The [earlier recording](before/results.json) used the visible page marker without the new submission probe. Other tests ran on the host during these takes. The timings are diagnostic. A latency comparison needs repeated isolated runs with the same probes on real hardware. No Search icon crossed the gap in 1,277 revised frames. All four Web gestures and all four SwiftUI gestures ended on the middle tab with the keyboard closed.

## Capture and checks

On December 28, 2026, Xcode 27.3 on macOS 27.3.1 ran XCTest on an iPad A16 simulator with iPadOS 27.3 in portrait at 820 × 1180 pt and 2× scale. Both apps used Listen, Saved and Places over #1A5980. Web retains Coastline’s internal identifiers. The harness changes only the example's title spans and backdrop painter. It preserves every renderer byte. The two builds used `glassloom-61dd266cb5feb6af` and `glassloom-fcdf8b319e714007`. The revised inputs matched the files in `Glassloom-Web-dev-eefaa306098e.zip` before fixture substitution.

Each synthetic contact holds Listen for 300 ms, moves to Places, pauses and reverses to Saved. Light runs Web first and dark runs SwiftUI first, exchanging the 100 and 200 ms pauses. Timing and appearance vary together. Compare each gesture to its own reference. The [display clock](../README.md#measurement) and the 550 ms settling check are unchanged. The matched checker tracks the detached magnifier by glyph polarity and the return to blue. For a dark selection below 15 levels, it also checks the change from Search to Saved above the titles, with Listen unchanged. A uniform tint change or a disappearing selection fails.

Use the [capture prerequisites](../README.md#reproduce) and fresh output paths. To repeat the earlier protocol omit `--submission`. The saved strips support offline review. Full regrading requires the movies.

```sh
scripts/capture-search-pair --matched --submission "$GLASSLOOM_WEB_PACKAGE" target/caps-movies
python3 scripts/check-search-pair.py target/caps-movies target/caps-report --press
python3 scripts/view-search-pair.py target/my-caps.html --caps --after target/caps-report
node site/scripts/test-search-submission.mjs "$GLASSLOOM_WEB_PACKAGE"
node site/scripts/measure-coast.mjs "$GLASSLOOM_WEB_PACKAGE" --apple-gpu
```

The packaged browser replay matched all 200 full-frame and overlay images on Apple M2 Max and again with SwiftShader, across WebGPU and WebGL 2, dark and light, phone and tablet. The mirrored stripe test passed on both renderers. The matched simulator strips cover one flat background at one width. Moving edges, other artwork, RGB fidelity and physical touch remain open.

## Recheck command recording on a CPU

Run `node site/scripts/test-search-submission.mjs "$GLASSLOOM_WEB_PACKAGE" --software` with Playwright Chromium. This checks the same observer on SwiftShader at 1× using WebGPU in light and WebGL 2 in dark, then at 2× using WebGL 2 in dark. CI uses the extracted preview. The default run keeps the 2× hardware and WebKit checks.

A 2× software replay exposed a missed copy in the original observer. A release can restore the retained bar with `blitFramebuffer` before drawing the moving lens. Three of five follow-up trials restored the bar and two redrew it. The observer now counts copies preceding the first draw in `leadingBlits`. A WebGL release with one draw requires a preceding restore on the correct canvas. A copy alone, a later copy or activity on another canvas cannot qualify. A first press still needs the bar and lens. The [timing report](../pipeline/README.md) follows the commands to the first recorded change. Software timings cannot predict iPad display latency.

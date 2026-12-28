# From iPad touch to the first visible tab change

The revised WebGL renderer uploads changed artwork before drawing. On this iPad simulator, its first and last draw commands returned in the same millisecond on all eight contact edges. **The first visible response still trailed SwiftUI.** Median time from press to the first visible change was 34.65 ms in WKWebView and 14.00 ms in SwiftUI. In these recordings there is no evidence of a display speedup.

Open the [offline viewer](../../../../../../../../docs/agent-inspection.md#diagnose-a-delayed-search-lens) to compare each pair. Choose **From press** or **From lift** below the crops. The crops always follow the press. The last row of the timing table comes from the movie.

## What the movies show

Each number is a median of four turns in ms. Each Web measurement has its own SwiftUI comparison. Press starts the first two intervals. Lift starts the last two. First and broad require over 0.5% and 8% of the rail respectively to change by more than 15 grayscale levels. Search gone measures the detached button disappearing against the background.

| Session | First | Broad | Search gone | Settled |
| --- | ---: | ---: | ---: | ---: |
| [Earlier Web, no fence](unfenced.json) | 39.35 | 55.15 | 37.65 | 366.00 |
| SwiftUI with that run | 12.15 | 43.75 | 18.50 | 381.85 |
| [Earlier Web, fence](before/results.json) | 31.50 | 56.65 | 52.40 | 375.80 |
| SwiftUI with that run | 12.50 | 42.15 | 20.80 | 392.65 |
| [Revised Web, fence](after/results.json) | 34.65 | 56.50 | 51.70 | 375.60 |
| SwiftUI with that run | 14.00 | 40.65 | 17.90 | 390.40 |

All 3,737 graded frames kept the gap beside Search clear. The plain black and white page marker changed on the same movie frame as the rail on all 12 Web presses and as the detached button on all 12 lifts. The first commands shared the contact callback's animation timestamp every time. A faster spring alone would leave the initial delay unexplained.

## What WebKit reported

All columns use the same origin for a given edge, the time UIKit received that press or lift. Each cell is a separate median in ms. Completion seen is the first JavaScript observation of a signalled fence. It includes scheduling and process communication. The observation gives an upper bound on completion of earlier commands and cannot isolate GPU duration.

| Edge | Page input | First draw returned | Last command returned | Completion seen |
| --- | ---: | ---: | ---: | ---: |
| Press, earlier without fence | 0.83 | 5.19 | 9.32 | — |
| Press, earlier | 0.54 | 5.04 | 10.54 | 18.54 |
| Press, revised | 0.42 | 8.81 | 8.81 | 18.48 |
| Lift, earlier without fence | 0.34 | 5.52 | 7.25 | — |
| Lift, earlier | 1.02 | 6.77 | 8.77 | 12.27 |
| Lift, revised | 0.45 | 7.70 | 7.70 | 11.70 |

Moving the uploads shifted work ahead of the first draw. The median span from first draw to final command on press fell from 5.5 ms to below the page clock's 1 ms resolution. These short runs share a busy host. The large change between the two earlier runs shows why comparisons need repeated measurements under equal load, with and without instrumentation.

The [test host](../../../../../../../../reference/search-web/ObserveTurn.swift) samples the native clock between a page request and reply 12 times before contact and 12 times after the settling window. For each batch the [grader](../../../../../../../../scripts/check-search-pair.py) intersects the possible clock offsets, allowing 1 ms for quantization. Both batches must agree. The grader checks the independent UITouch timestamps and uses the outer bounds plus 1 ms for each page event. The largest estimated uncertainty here was ±1.69 ms. Small negative values fall inside that interval. The movie has a separate clock fit from the in-frame display stamps. The largest per-take p90 absolute residual was 5.0 ms for Web and 7.37 ms for SwiftUI. Individual native frames reached 25.67 ms. The p90 helps judge the fit. Individual errors can be larger.

## Renderer checks

The [frame digests and upload counts](uploads.json) cover two widths, light and dark, WebGPU and WebGL 2 in Chromium 161.0.8219.4. Each adapter ran 200 poses. Every overlay matched the full redraw and the earlier renderer on that adapter. The digest hashes the ordered frame hashes. It does not compare Metal pixels to SwiftShader pixels.

Each WebGL path uploaded 24 changed images per tablet appearance and 10 per phone appearance. All 68 moved ahead of the first draw on Apple M2 Max and again in software. Live streams retain their original order. The [regression test](../../../../../../../../site/scripts/check-backdrop-reuse.mjs) covers repeated artwork, a restored lower plate and a rejected copy followed by recovery.

The extracted preview ZIP with SHA-256 starting `abd460e5f2b9` passed 1,000 restore checks in [Chromium](validation/chromium-validation.json) and 1,000 in [WebKit](validation/webkit-validation.json). These are functional checks. They have no timing budget.

## Reproduce

Xcode 27.3 on macOS 27.3.1 drove an iPad A16 simulator on iPadOS 27.3. Synthetic touches held Listen, dragged to Places, paused and reversed to Saved. Two speeds and two pause lengths ran on [matched blue artwork and titles](../caps/README.md). Light ran Web first and dark ran SwiftUI first. The comparison uses WKWebView WebGL 2. The earlier renderer is `glassloom-fcdf8b319e714007` and the revised renderer is `glassloom-005e5933d579c602`.

Use the [capture prerequisites](../README.md#reproduce) with a fresh output directory. The test host alone installs the [completion observer](../../../../../../../../reference/search-web/ObserveCompletion.js). Replace `--completion` with `--bridge` for the control. WebGL checks a fence with a zero timeout and no explicit flush. WebGPU uses the queue completion promise in the browser test.

```sh
scripts/capture-search-pair --matched --completion "$GLASSLOOM_WEB_PACKAGE" target/timing-movies
python3 scripts/check-search-pair.py target/timing-movies target/timing-report --press
python3 scripts/view-search-pair.py target/my-timing.html --pipeline --after target/timing-report
node site/scripts/measure-coast.mjs "$GLASSLOOM_WEB_PACKAGE" --apple-gpu
node site/scripts/measure-coast.mjs "$GLASSLOOM_WEB_PACKAGE"
node site/scripts/check-apple-gpu.mjs evidence/interaction/convergence/search-web/tablet/drag/presented/pipeline/validation --validation-only
```

The saved strips support offline review. The reports contain movie hashes and the timing exchanges. Grading all frames again requires the original movies. Physical touch, changing backgrounds, WebGPU presentation on iPad and instrumented hardware traces remain open.

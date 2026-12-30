# Compact dark glass at 1× under changing light

**Deferred.** This scratch experiment improved the settled [SwiftUI comparison](../README.md) but increased small color fluctuations in three separate sweeps. It earns no release credit. The shipping shaders and Windows result are unchanged.

The [patch](trial.patch) spreads the reflected crest on low-contrast shoulders, limits that lift where the broad and detail samples disagree, and adds a short downward shadow inside the existing one-point padding. It reuses the two sampled colors. The patch applies only to copies in a new test directory.

## Settled frames

On December 30, 2026, Playwright stepped the artwork in Chromium 161.0.8219.4 on macOS 27.3.1 (26C91), using SwiftShader without pointer, touch or keyboard input. The comparison uses existing key-window SwiftUI frames at 2× on macOS 27.2.1 (26B131), with standard contrast, motion and transparency. The unmodified dark 1× gray tile matched the recorded Windows ARM tile exactly.

The gray inner rim fell from 5.04429 to 4.39083 mean absolute RGB levels, below the circular control at 4.42152. The exterior fell from 5.79148 to 5.78593. The combined error improved on all 33 comparisons across gray, plum and amber lenses. Each lens had one static frame, five shifted positions and five signed changes. WebGPU and WebGL 2 matched on dark 1×. Light appearance and dark 2× stayed byte-identical to baseline. The [results](results.json) list static, position and signed-change errors in that order.

## Continuity risk

WebGPU also rendered 41 positions on each of three backgrounds at dark 1×. Gradients moved 2 pt per step. Flat gray rose from 36 to 196 in steps of four. For every pixel touching either rim band, the test measures the change between consecutive RGB steps. The return to the start checks repeatability and is excluded from the statistics.

| Background | Peak RGB step in both versions | Mean absolute second difference before | After |
| --- | ---: | ---: | ---: |
| Gray gradient | 8 | 0.58164 | 0.59919 |
| Flat gray | 5 | 0.33688 | 0.37342 |
| Green through neutral to amber | 9 | 0.51120 | 0.51234 |

The largest steps stayed the same, but the average change in step size rose on all three backgrounds. Quantization can contribute to this signal. These sweeps informed tuning and have no matching SwiftUI frames. A new independent motion comparison and native renderer runs are still needed. Settled frames cannot establish display timing or visible flicker.

## Reproduce

From the repository root use Python with NumPy and Pillow, patch, Node, Naga and the site’s Playwright Chromium. Set `GLASSLOOM_WEB_PACKAGE` to the unpacked `glassloom-web` directory. This run used module `glassloom-a7eb818351f0b73d`. The scripts check the source and candidate shader digests.

```sh
study=evidence/verification/shapes/coarse-rim/shoulder
out=target/compact-shoulder
python3 "$study/capture.py" "$out"
python3 "$study/verify.py" "$out" > "$out/results.json"
diff -u "$study/results.json" "$out/results.json"
```

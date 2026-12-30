# Compact glass under a fixed light

**Deferred.** A fixed source for the extra reflection improved all 33 settled comparisons, including signed changes. The displayed gray ramps still showed larger fluctuations. This diagnostic leaves production shaders, thresholds and release status unchanged.

On December 30, 2026, Playwright stepped the artwork in Chromium 161.0.8219.4 on macOS 27.3.1 (26C91), with dark appearance, 1× WebGPU and SwiftShader. No pointer, keyboard or touch input was involved. The [patch](reflection.patch) keeps the [previous trial’s](../shoulder/README.md) downward shadow. It redistributes a fixed neutral reflection over the covered part of each pixel, using the existing samples. It removes the brightness-dependent adjustment to fractional coverage.

## Comparison with SwiftUI

The [same 2× SwiftUI reference](../README.md) on macOS 27.2.1 supplies six settled poses and five signed changes per lens. The combined rim error fell in each comparison for gray, plum and amber. In the gray lens, inner rim error fell from 5.04429 to 4.38384 RGB levels, below the circular control at 4.42152. Exterior error fell from 5.79148 to 5.78593. In [results.json](results.json), each lens array lists static, mean shifted position and mean signed-change error, in order.

## What the displayed pixels show

Each sweep contains 41 positions and a return to the start. Horizontal gradients moved 2 pt per step while a uniform gray field rose from 36 to 196. The additional set uses diagonal gradients and a darker gray ramp from 0 to 120. We excluded the return jump. The table gives the mean absolute difference between successive RGB steps across all pixels touching either rim band. Higher values indicate more variation in step size.

| Gray input | Displayed baseline | Displayed trial | Before rounding, baseline | Before rounding, trial |
| --- | ---: | ---: | ---: | ---: |
| Horizontal gradient | 0.581636 | 0.586374 | 0.433418 | 0.431372 |
| Uniform ramp | 0.336881 | 0.360799 | 0.028346 | 0.028348 |
| Diagonal gradient | 0.724334 | 0.724359 | 0.523576 | 0.520537 |
| Darker uniform ramp | 0.324921 | 0.339059 | 0.015945 | 0.015947 |

A second render packs the shader's red output into three 8-bit channels before the final rounding step. On gray inputs all three ordinary channels agree. The decoded probe must stay within 0.50002 RGB levels of the ordinary output. The tiny changes on both uniform ramps are within the probe's rounding uncertainty. The diagonal gray gradient's largest displayed step rose from 3 to 4 while both probe peaks were about 3.056.

On the first uniform ramp, 294 changed exterior pixels were compatible with straight lines rounded to 8-bit codes in both versions. They contributed +0.025337 to the total change of +0.023918. The remaining pixels contributed −0.001419. This supports rounding as a cause of the increase. The displayed differences still matter.

The colored horizontal gradient also worsened slightly, from 0.511199 to 0.513766. The diagonal color gradient improved from 0.516123 to 0.513935. These gradients lack matching SwiftUI captures. The red probe only evaluates gray inputs. The trial does not establish visible flicker, frame timing or native GPU behavior.

## Reproduce

Run from the repository root with Python, NumPy, Pillow, Node, patch and the site's Playwright Chromium. Set `GLASSLOOM_WEB_PACKAGE` to the unpacked `glassloom-web` directory. This run used module `glassloom-fc25c195e95b2a86`. The script patches copies in a new directory and captures 364 frames using one browser.

```sh
study=evidence/verification/shapes/coarse-rim/incident-light
out=target/incident-light
python3 "$study/capture.py" "$out"
python3 "$study/verify.py" "$out" > "$out/results.json"
diff -u "$study/results.json" "$out/results.json"
```

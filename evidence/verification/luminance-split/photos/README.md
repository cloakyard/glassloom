# Small labels over changing photographs

When a bright detail in a launch tower crossed **Search**, the Clear button's temporary white text reached only 2.552∶1. Every point on the 64 × 64 artwork grid beneath the label still indicated dark glass. The revised [preview](../../../../ports/web/luminance.mjs) treats a luminance range of at least one stop within the label as uncertain. It ignores variation no larger than the existing tone hysteresis band. This reuses the same grid and leaves the material choice alone.

**Previous preview** during a delayed foreground read, with Clear, Regular and Frosted from left to right.

![Search over the launch tower before the change](before.png)

**Revised preview** at the same position.

![Foreground protection on the small label](after.png)

**After the foreground read** in both builds.

![The GPU result keeps two local backings](settled.png)

## Measurement

On December 29, 2026, headless Chromium 161.0.8219.4 used software WebGPU and WebGL 2 on SwiftShader on an Apple M2 Max running macOS 27.3.1 (26C91). Both Light and Dark used 2× rendering. The [browser fixture](../../../../site/scripts/test-luminance-photos.mjs) mounted three Glassloom buttons at 160 × 48 CSS px with a 16 px magnifier and a 13 px semibold system label. The host enabled adaptive material globally and supplied each combined icon and text span to adaptive foreground. Scripted input advanced six horizontal crops of each of [coffee](../../../../reference/groups/coffee.png), [camera](../../../../reference/groups/camera.png), [rocket](../../../../reference/groups/rocket.png) and [Chelsea](../../../../reference/groups/chelsea.png). Each exposure held the asynchronous read until the browser captured the preview with and without ink, then let it complete for a second pair of captures.

| Material | Fully covered icon and text pixels per build | Pixels below 4.5∶1 before → after | Minimum preview contrast before → after | Minimum after read |
| --- | ---: | ---: | ---: | ---: |
| Clear | 61,632 | 80 → 0 | 2.552 → 5.167 | 5.042 |
| Regular | 61,632 | 0 → 0 | 5.589 → 6.499 | 6.054 |
| Frosted | 61,632 | 0 → 0 | 9.384 → 14.591 | 7.674 |

All 80 failures were in the word. The 49,248 icon pixels met the threshold in both builds. The [grader](../../../../scripts/verify-luminance-photos.py) intersects opposite text masks to exclude antialiased edges. It compares each fully covered pixel to the same exposure with only the ink hidden. The [results](results.json) separate icons, text and backings. All 192 settled screenshots, including the ones without ink, matched byte for byte. Label geometry and plate tones stayed unchanged.

**Tradeoff.** The preview added a local backing in 252 of 288 observations, up from 160. Of those 252, 176 lost the backing when the read completed, up from 92. The other 76 still needed protection on the final glass. A backing may therefore flash or remain visible while a photo keeps moving faster than the transfer. Each delayed read here was released before the next crop. This test covers discrete states, without measuring presentation cadence, continuous playback, touch, physical GPUs or SwiftUI agreement. A uniformly sampled grid may still miss a narrow highlight. The [unit tests](../../../../site/scripts/test-luminance-preview.mjs) cover every solid gray, near-black variation, both ink polarities and a detail outside the label.

A [follow-up with consecutive draws](motion/README.md) measured the changes between photo frames. Keeping the current protection until the next queued draw eliminated the observed remove-and-restore cycles in two runs. All sampled label crops matched the comparison above.

## Replay

The [capture index](captures.json) references deduplicated 152 × 48 device pixel crops in [pixels.png](pixels.png), one crop per row of the sheet. The archived packages were `glassloom-bf13aa11951f6755` and `glassloom-066328ab721bf001`. Run from the checkout root.

```sh
node --test site/scripts/test-luminance-preview.mjs
python3 scripts/verify-luminance-photos.py --check-recorded

work=$(mktemp -d)
for version in cc5bda764 a463e1787; do
    mkdir "$work/$version"
    git archive "$version" ports/web shaders/glass.wgsl LICENSE crates/glassloom/src/calibration.rs |
        tar -x -C "$work/$version"
    node "$work/$version/ports/web/build.mjs" "$work/$version/package"
    GLASSLOOM_WEB_PACKAGE="$work/$version/package" node site/scripts/test-luminance-photos.mjs "$work/$version/run"
done
python3 scripts/verify-luminance-photos.py --compare "$work/cc5bda764/run" "$work/a463e1787/run" --folder "$work/proof"
```

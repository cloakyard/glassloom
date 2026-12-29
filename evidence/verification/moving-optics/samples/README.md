# Moving glass on a second photo and text page

**The Clear lower arc over dark notes improved from 70.08 to 8.03 levels out of 255.** Our [separate comparison](../clear-groups/README.md) checks the changed refraction against a second text page and photo. Regular in Light still has 24.32 levels of face error over the river. The moving-content release check remains open.

## What changed during each run

On December 29, 2026, SwiftUI moved a [600 × 400 river crop and new notes page](../../../../reference/groups/MovingSamples.swift) up 64 pt and back in 1 pt steps, about 16 ms apart. Neither input had been used to fit the grouped toolbar. The [SwiftUI fixture](../../../../reference/groups/GroupReference.swift) places two 44 pt circles 8 pt apart in a 32 pt glass container. Clear and Regular use native glass. Frosted is Glassloom’s comparison composition of Regular over 70% thick material. Both foreground symbols remain white and are excluded from the face mask.

The key window ran at 2× on macOS 27.3.1 (26C91) with standard motion, contrast and transparency. ScreenCaptureKit collected sRGB frames. This is a scripted change to the backdrop. No pointer or touch was involved. We matched the uncovered pixels on both sides to their source positions. Of 1,536 commanded moves, 1,514 appeared in the 12 accepted streams. The first Light Regular notes stream missed steps 42, 64 and 65, including the reversal. We repeated that stream to recover position 64. The retained trial missed steps 55 and 102. We kept only the 1,492 adjacent changes in the timing-independent motion comparison. No frame was interpolated.

## Results

Each number is the mean absolute sRGB channel difference on a 0–255 scale. Counts omit the initial resting image. Spatial scores include it. Columns after the count use Metal unless marked WGSL. The rim spans 2 pt inside and 1 pt outside. Upper and lower refer only to the inner arcs away from the join. The shadow mask lies outside the lower rim. The [full scores](scores.json) include per-region peaks, their offsets and the change in error between successive visible positions.

| Scene | Material | Moves | Face | Rim | Upper | Lower | Shadow | WGSL lower |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Light river | Clear | 126 | 2.09 | 5.02 | 5.23 | 5.36 | 0.00 | 5.36 |
| Light river | Regular | 125 | 24.32 | 18.15 | 26.31 | 26.04 | 0.42 | 26.53 |
| Light river | Frosted | 128 | 4.64 | 8.07 | 7.59 | 7.76 | 0.42 | 7.81 |
| Light notes | Clear | 124 | 7.54 | 7.71 | 5.29 | 5.34 | 0.00 | 5.34 |
| Light notes | Regular | 126 | 7.68 | 9.71 | 5.93 | 6.74 | 1.39 | 6.76 |
| Light notes | Frosted | 128 | 3.17 | 11.52 | 8.86 | 9.60 | 1.39 | 9.53 |
| Dark river | Clear | 126 | 2.09 | 5.02 | 5.22 | 5.35 | 0.00 | 5.35 |
| Dark river | Regular | 127 | 4.89 | 5.32 | 8.39 | 7.59 | 0.42 | 7.59 |
| Dark river | Frosted | 128 | 4.16 | 7.05 | 7.06 | 6.70 | 0.42 | 6.75 |
| Dark notes | Clear | 123 | 8.89 | 6.67 | 8.01 | 8.03 | 0.00 | 8.03 |
| Dark notes | Regular | 125 | 4.57 | 6.38 | 8.10 | 9.32 | 0.27 | 9.29 |
| Dark notes | Frosted | 128 | 6.18 | 7.76 | 9.55 | 8.96 | 0.27 | 9.01 |

In all 24 renderer and scene comparisons the current face matched SwiftUI more closely than holding the previous face. That is a motion sanity check. It does not imply an acceptable visual match. The original [Regular toolbar comparison](../../../../scripts/toolbar_motion.py) requires face error below 12 on photos and below 6 on text and rim error below 14. Regular in Light misses the face limit on both scenes and the rim limit on River. Both Dark Regular runs pass those particular averages. The release criteria also include moving highlights, shadows and stripes.

[Metal](metal.json) replayed GPUI’s stitched shader and snapshot planner on Apple M2 Max. [WGSL](wgsl.json) used wgpu on the same GPU with CPU-generated box-filtered mip levels. We paired 65 offscreen readbacks per scene with both legs of the native sweep. The WGSL result cannot establish browser presentation, input latency or an independent GPU test. Comparing the face and rim between renderers, the largest mean difference was 1.96 on Light Regular River. Renderer agreement alone would have missed the much larger difference from SwiftUI.

## Recheck or capture

From the project root, with NumPy and Pillow installed, regrade the lossless WebP files offline. The frame index reconstructs SwiftUI’s raw sequence. The Metal strip stores ascending offsets. The WGSL strip stores the bitwise XOR with Metal. Always keep those two files together.

```sh
python3 scripts/moving_toolbar.py --check-recorded
```

To inspect the three images side by side, generate a self-contained HTML file at a new path. It opens locally and uses the first observed SwiftUI frame for each offset. Drag the slider or use the arrow keys. Launch and Timetable have only Clear recordings. The stripe chart also fixes the appearance to Light. The peak button jumps to the largest Metal lower-arc error in the selected scene. With the site’s Playwright browsers installed, the last command tests the 12 original combinations and the five new Clear recordings in Chromium, WebKit and Firefox.

```sh
mkdir -p target
python3 scripts/view-moving-toolbar.py target/Glassloom-Toolbar.html
node site/scripts/test-moving-toolbar.mjs target/Glassloom-Toolbar.html
```

For a fresh run, prepare the [Mac renderer](../../../../docs/integration.md) and install the wgpu Python dependency used by the shader tests. Use a fresh directory and the GPUI output directory from the [Metal replay](../../../../scripts/replay-metal) containing both `scene.h` and `stitched_shaders.metal`. Keep each reference window in front.

```bash
set -eu
study=$(mktemp -d "$PWD/target/moving-toolbar.XXXXXX")
xcrun swift reference/groups/MovingSamples.swift "$study"
xcrun swiftc reference/interaction/ControlRecording.swift reference/groups/Group{Motion,Reference}.swift \
    -target "$(uname -m)-apple-macos26.0" -o "$study/native"
for theme in light dark; do
  for page in river notes; do
    input=river
    if [ "$page" = notes ]; then input=notes-$theme; fi
    for material in clear regular frosted; do
      dest="$study/$theme-$page-$material"
      mkdir "$dest"
      "$study/native" "$dest" "$theme" --sample "$study/$input.png" "$material"
    done
  done
done
python3 scripts/moving_toolbar.py "$study/results" --pack "$study"
python3 scripts/moving_toolbar.py "$study/results" --metal "$GPUI_OUT_DIR"
python3 scripts/check_wgsl.py --moving-toolbar "$study/results"
python3 scripts/moving_toolbar.py "$study/results" --write
python3 scripts/moving_toolbar.py "$study/results" --check-recorded
```

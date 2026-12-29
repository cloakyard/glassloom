# Clear glass over moving text and photography

The lower arc over the dark timetable now differs from SwiftUI by **8.76 levels out of 255**, down from 78.18. The face still differs by 8.53 levels. The most visible remaining error on text is inside the glass. We kept the nine-sample filter. A four-sample experiment increased the error between consecutive frames on the stripe chart.

## Geometry

The [SwiftUI fixture](../../../../reference/groups/GroupReference.swift) shows two 44 pt circles in a 32 pt container, with 8 pt between them. Both foreground marks are white. We varied the backdrop in 1 pt steps up 64 pt and back. The [bands](strips.png) change shade every 2 pt. Matching changes in brightness against the uncovered bands revealed that the old Clear ray reached too far at the rim and stopped too early inside the face.

[Metal](../../../../patches/gpui-0.2.2-glass-clear-groups.patch) and [WGSL](../../../../shaders/glass.wgsl) now limit the default edge displacement to 1.30 radii or 45 pt, whichever is smaller. The bevel ends at 0.73 radii. Custom refraction still scales the displacement. Outside the joined section the nearer circle supplies its exact normal. The join retains the gradient of the blended surface. Clear transitions into the existing Regular profile, and the crest stays on the circular arc. No text, color scheme, position or image identifier selects a different ray.

## Independent check

The [earlier River and Notes comparison](../samples/README.md) and the bands informed the change. Once the parameters were fixed, we recorded a launch photo and a new monospaced timetable in both appearances. The launch photo had previously appeared in a separate layer-order study. These four Clear sequences were reserved for this test.

Measurements used the Apple M2 Max on macOS 27.3.1 (26C91), an active 2× SwiftUI window, standard contrast, motion and transparency, and sRGB ScreenCaptureKit frames. The input was scripted backdrop movement. We observed 499 of 512 requested moves on the four held-out sequences. Every position appeared at least once. Only 487 consecutive steps contributed to the motion comparison. The separate calibration run included 124 observed moves and 120 consecutive changes. No interpolation was used.

The table compares [previous Metal](before.json) with [current Metal and WGSL](scores.json). Each score is a mean absolute channel difference out of 255. Both shaders round to the same lower-arc values here. The rim includes the exposed outer semicircles from 1 pt outside to 2 pt inside. The lower arc is a subset inside the boundary. The face excludes the foreground symbols. The last column compares changes between adjacent frames on the lower arc.

| Scene | Face before → now | Rim before → now | Lower arc before → now | Lower arc change before → now |
| --- | ---: | ---: | ---: | ---: |
| Stripe calibration | 27.73 → 4.83 | 36.74 → 6.34 | 48.74 → 5.68 | 38.47 → 6.34 |
| Light Launch | 7.10 → 4.89 | 19.38 → 6.55 | 34.78 → 8.27 | 0.70 → 0.48 |
| Light Timetable | 21.58 → 7.21 | 27.96 → 8.20 | 36.16 → 6.81 | 29.45 → 8.85 |
| Dark Launch | 7.09 → 4.89 | 19.37 → 6.55 | 34.75 → 8.27 | 0.69 → 0.48 |
| Dark Timetable | 32.67 → 8.53 | 47.70 → 7.76 | 78.18 → 8.76 | 38.60 → 9.35 |

On Launch, very little changed inside the sampled mask between steps. The current face fit beat a one-frame hold by only 0.005 levels in Light. The timetable is more discriminating. Both renderers used the same GPU. This test does not establish display latency, physical input, D3D11 or Vulkan behavior. Different radii, vertical groups and general moving content still need native comparisons.

## Reproduce

From the root, regrade the stored images with NumPy and Pillow. The original synchronized strips remain in Git at `e97d80570`. The [Clear results before the change](../samples/before-clear.json) are also available offline.

```sh
python3 scripts/moving_toolbar.py evidence/verification/moving-optics/clear-groups --check-recorded
python3 scripts/moving_toolbar.py --check-recorded
```

To repeat on a Mac, use a new folder, the [same SwiftUI executable and renderer setup](../samples/README.md#recheck-or-capture) and the following inputs. Run the app in the foreground. Recheck any missed positions before grading.

```bash
set -eu
study=$(mktemp -d "$PWD/target/clear-groups.XXXXXX")
xcrun swift reference/groups/MovingTimetable.swift "$study"
python3 scripts/moving_toolbar.py "$study" --make-strips
xcrun swiftc reference/interaction/ControlRecording.swift reference/groups/Group{Motion,Reference}.swift \
    -target "$(uname -m)-apple-macos26.0" -o "$study/native"
for theme in light dark; do
  for scene in strips launch timetable; do
    if [ "$scene" = strips ] && [ "$theme" = dark ]; then continue; fi
    image=$scene
    if [ "$scene" = timetable ]; then image=timetable-$theme; fi
    dest="$study/$theme-$scene-clear"
    mkdir "$dest"
    "$study/native" "$dest" "$theme" --sample "$study/$image.png" clear
  done
done
python3 scripts/moving_toolbar.py "$study/results" --pack "$study"
python3 scripts/moving_toolbar.py "$study/results" --metal "$GPUI_OUT_DIR"
python3 scripts/check_wgsl.py --moving-toolbar "$study/results"
python3 scripts/moving_toolbar.py "$study/results" --write
python3 scripts/moving_toolbar.py "$study/results" --check-recorded
```

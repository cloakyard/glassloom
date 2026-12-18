# Switch reversals on X11

The Linux `switch --study` example from [b680a008](https://github.com/cloakyard/glassloom/commit/b680a008388e7fac7ebbdef035789bce6e6528de) ran in a 480 × 320 Xvfb display at 1× with [software Vulkan](vulkan.txt). The 360 × 200 window received two AT-SPI actions followed by the [pointer sequence](../../../../ports/linux/switch-drag.py). The [callback list](changes.txt) contains those two actions and eight committed changes. The [42 samples](drag.json) pair the reported state with the capture interval.

The lifted rim measured 51 pt at rest and reached 52 pt in both directions. The sampled centers overshot by 0.5 pt on the right and 1 pt on the left before settling at ±9 pt. The last two images matched pixel for pixel. Earlier recordings missed capture deadlines during the fast reversals. The X11 fixture now tries an in-process capture after matching the original crop at rest. This run used the original timing and image limits. It does not measure physical touch or display latency.

With Pillow and NumPy installed, run the existing grader from the checkout root.

```sh
python3 - <<'PY'
from pathlib import Path
from runpy import run_path
grade = run_path("scripts/verify-switch-drag.py")["grade"]
report = grade(Path("evidence/interaction/switch/turns-x11"), "x11", 1)
print(report["checkpoints"], report["pointer_changes"], report["travel"])
PY
```

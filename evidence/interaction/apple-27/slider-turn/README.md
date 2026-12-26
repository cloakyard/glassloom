# Slider direction changes on Mac

**We kept the existing tracking response.** Two-drawable recordings showed later turns than the same smoothing curve with three drawables. Shortening the visual easing left fewer intermediate positions and did not demonstrate earlier reversals.

## Where the delay appears

These are 2× screen recordings of scripted mouse commands on macOS 27.3.1 (26C91) in both appearances with standard motion, contrast and transparency. The [earlier full comparison](../slider-pacing/continuous/results.json) ran the same GPUI slider with two different Metal schedules. The three-drawable window requested AppKit layer updates. The two-drawable window used the display link.

| Mean over both orders and appearances | SwiftUI | GPUI, three drawables | GPUI, two drawables |
| --- | ---: | ---: | ---: |
| First movement from rest | 28.36 ms | 12.53 ms | 25.14 ms |
| Outermost position after direction change | 2.20 ms | 3.36 ms | 17.48 ms |
| First movement back | 15.02 ms | 12.23 ms | 28.77 ms |
| Reverse half-step delay | 12.67 ms | 12.54 ms | 22.53 ms |
| Reverse center error | — | 3.76 pt | 6.80 pt |

The revised two-drawable builds in the [pacing](../slider-pacing/paired/results.json), [return](../slider-return/paired/results.json) and [recoil](../slider-recoil/paired/results.json) studies had reverse half-step delays of 22.74, 24.22 and 25.19 ms. Corresponding SwiftUI means were 13.71, 12.16 and 13.75 ms. The delay depends on the presentation path and gesture. A single correction to every input would also advance the already fast departure from rest. Screen pixels cannot isolate input handling, encoding, queueing and capture time.

## Rejected experiment

The [trial](trial.patch) halved the remaining eased distance for smooth tracking on the two-drawable display-link path. This consumes one half-life of the existing 10 ms exponential response, about 6.9 ms. It makes no prediction beyond the host value. We built both probes from the slider in `c09d4ba9` and applied the trial only to the second probe. The [binary hashes](paired/builds.json) and [turn measurements](turn.json) identify this run.

| Continuous gestures | SwiftUI | Prior | Trial |
| --- | ---: | ---: | ---: |
| First movement back | 12.77 ms | 22.09 ms | 29.77 ms |
| Reverse half-step delay | 14.10 ms | 21.34 ms | 23.73 ms |
| Reverse center error, 20 samples | — | 6.05 pt | 6.98 pt |
| Reverse center error, matched command intervals | — | 5.98 pt | 7.53 pt |
| Intermediate presentations during travel | 151/179 | 148/174 | 97/178 |

Other simulator work was running. The first light prior capture had a 30.0 ms gap between presentations around the turn. The final dark trial capture had a 38.9 ms gap. All four groups remain in the table. These results cannot establish the cause of the timing changes.

**The 24-window comparison failed its stepped checks.** In the first light group, SwiftUI showed too few intermediate positions on drag 4 and the trial missed the width check on that drag. In the first dark group, the trial showed too few intermediate positions on drag 5. In the second dark group, SwiftUI's last sample before the hold check on drag 6 was 856 ms old. Drag numbers start at zero. All original measurement rows are preserved. No stepped score is reported.

## Reproduce the inspection

Run from the repository root with Python, NumPy and Pillow. Each frame contributes its 400 px RGB measurement row. The first movements from rest and back require over 1 pt of displacement. The outermost position is the first maximum from 40 ms before to 70 ms after the first reverse command. Half-steps use the first visible crossing after each command and the peak. Intermediate positions are over 0.75 pt from the command grid on the fast, outward and reverse legs. The second error calculation weights each inter-command interval equally and each presentation within it by duration.

```sh
base=evidence/interaction/apple-27
python3 scripts/verify-slider-turn.py --continuous "$base/slider-pacing/continuous"
for study in pacing return recoil turn; do
  python3 scripts/verify-slider-turn.py --paired "$base/slider-$study/paired"
done
```

To inspect all rejected stepped windows individually, run the original checks on the preserved rows.

```sh
PYTHONPATH=scripts python3 - <<'PY'
from pathlib import Path
import runpy
check = runpy.run_path('scripts/verify-stepped-swiftui.py')['recording']
root = Path('evidence/interaction/apple-27/slider-turn/paired/stepped')
for path in sorted(root.glob('*/*/*')):
    mode = 'swiftui' if path.name == 'swiftui' else 'smooth-double'
    try:
        check(path, path.parent.name, mode)
    except AssertionError as failure:
        print(path, failure)
PY
```

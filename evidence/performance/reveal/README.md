# Preparing the first glass reveal

For input during compilation see [fast strength changes and cancellation](early/README.md). The measurements below cover a first press after a one-second pause.

The [menu and switch checks](controls/README.md) cover shared workers, controls added later and the opaque fallback.

On December 28, 2026 the same Linux ARM64 images example ran with and
without the [surface preparation request](../../../docs/integration.md#prepare-glass-before-its-first-reveal).
All 16 fresh windows used software Vulkan on Mesa 25.0.7 llvmpipe in
Docker on an Apple M2 Max. No hardware GPU or physical input was involved.
The fixture sent C with xdotool or wtype after the initial one-second pause.

Each interval brackets the first settled Clear result after the application
handled that key. The lower bound is the start of the last stale capture,
or zero when none was observed. The upper bound is the end of the first
matching capture that stayed correct through the next input. Both bounds
include capture uncertainty. Across eight pairs the median interval went
from 449–479 ms to 7–38 ms. Each row represents one run per mode.

| Appearance | Backend and scale | Cold, ms | Prepared, ms |
| --- | --- | ---: | ---: |
| Light | X11 1× | 453.40–485.15 | 13.18–40.69 |
| Light | X11 2× | 458.25–495.46 | 0–34.32 |
| Light | Wayland 1× | 432.97–460.91 | 1.07–31.52 |
| Light | Wayland 2× | 468.95–499.46 | 14.21–43.45 |
| Dark | X11 1× | 444.46–466.14 | 0–22.91 |
| Dark | X11 2× | 437.10–469.69 | 16.64–49.78 |
| Dark | Wayland 1× | 439.45–473.60 | 6.36–37.71 |
| Dark | Wayland 2× | 460.02–488.62 | 8.54–38.30 |

All nine lenses in each prepared window shared one worker and one
16 × 16 draw. Elapsed time from worker launch through submission was
484–522 ms. This moves work ahead of the interaction. An earlier press
can still encounter compilation. These runs do not establish energy cost,
touch latency, hardware frame times or platform parity.

The [grader](../../../scripts/verify-clear-timing.py) checks 8,097 strip
samples across the runs, the event sequence, one ordinary pipeline build
per window and a successful handoff before the first live draw in prepared
windows. All seven transitions per window reached the [independent reference
pixels](../../interaction/clear-capsules/after) in all three sampled sizes,
including the return to bare artwork and the second reveal.

## Repeat the comparison

Run from the repository root. Each timed command launches X11 and Wayland
at 1× and 2×. Run prepared first in light and cold first in dark.

```sh
run=$(mktemp -d)
for theme in light dark; do
    export GLASS_APPEARANCE="$theme"
    if [ "$theme" = light ]; then
        scripts/compare-linux --images --clear-chart --first-draw --prepared "$run/$theme/prepared"
    fi
    scripts/compare-linux --images --clear-chart --first-draw "$run/$theme/cold"
    if [ "$theme" = dark ]; then
        scripts/compare-linux --images --clear-chart --first-draw --prepared "$run/$theme/prepared"
    fi
done
```

Regrade the archived strips without Docker.

```sh
for theme in light dark; do
    base="evidence/performance/reveal/$theme"
    python3 scripts/verify-clear-timing.py "$base/cold" --linux "$theme"
    python3 scripts/verify-clear-timing.py "$base/prepared" --linux "$theme" --prepared
done
```

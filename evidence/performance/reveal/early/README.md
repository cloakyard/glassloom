# Input during the first glass reveal

On December 29, 2026 we opened 24 fresh Linux ARM64 windows in Docker on an M2 Max. Mesa 25.0.7 llvmpipe rendered nine lenses over the same chart on X11 and Wayland, at 1× and 2×, in light and dark appearances. The fixture waited for visible artwork and a worker launch. It sent C twice, 82–98 ms apart, using xdotool or wtype. Another eight windows received Escape as the second key and reopened after preparation.

The [old renderer](before) at `dcf015a2a` took the pipeline while the worker was building it. Each window showed the superseded Clear frame. The [updated renderer](after) handled both keys before the worker finished. The first refracting frame showed the latest strength in all eight windows.

| Median across eight pairs, ms | Before | After |
| --- | ---: | ---: |
| Second key command launch to app handler | 377.63 | 25.88 |
| First key handled to visible feedback | 443–475 | 88–118 |
| First key handled to settled quarter strength | 469–499 | 475–501 |

The first interval measures the dispatch path, including the external keyboard tool. The two visual intervals bracket the change between screenshot start and finish times. Each condition has one run per build. The median time to complete refraction stayed close to half a second. These software runs cannot predict physical input latency, GPU frame rate or parity with SwiftUI.

## What the user sees

During preparation a zero-blur rounded fill uses the calibrated response to black and white, including material strength and content backing. This avoids asking the driver to compile a path for a temporary surface. For colors paired through the foreground API, the fill also constrains its endpoints for 4.5∶1 contrast. [Rust tests](../../../../crates/glassloom/src/calibration.rs) cover 21 strengths, both appearances, activation, contrast, three backing opacities and black and white ink.

The [replay](../../../../scripts/verify-clear-timing.py) examines 4,788 strips across all 24 windows. It checks the interim tint within one RGB level on the chart and checks the final lens pixels exactly at three sizes against [separate Linux captures](../../../interaction/clear-capsules/after). The temporary fill uses circular arcs and leaves refraction, blur and the continuous contour to the live draw. The strips do not test the corner handoff.

All eight [dismissals](dismiss) were handled within 33 ms of launching Escape. No cancelled lens appeared after completion. The first fresh bare chart arrived within 33 ms of the handler on X11. On Wayland the tint persisted for about 306–343 ms. Check queue contention during submission before claiming prompt visual cancellation.

## Repeat

Run from the repository root on the Linux software Vulkan fixture. Each command creates four windows.

```sh
run=$(mktemp -d)
for theme in light dark; do
    export GLASS_APPEARANCE="$theme"
    for mode in interrupt dismiss; do
        scripts/compare-linux --images --clear-chart --first-draw "--$mode" "$run/$mode/$theme"
    done
done
```

Recheck the saved measurements without Docker.

```sh
base=evidence/performance/reveal/early
for theme in light dark; do
    python3 scripts/verify-clear-timing.py "$base/before/$theme" --linux "$theme" --interrupt-baseline
    python3 scripts/verify-clear-timing.py "$base/after/$theme" --linux "$theme" --interrupt
    python3 scripts/verify-clear-timing.py "$base/dismiss/$theme" --linux "$theme" --dismiss
done
```

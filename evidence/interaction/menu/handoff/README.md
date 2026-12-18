# When a live draw catches the preparation worker

**Decision.** Keep the existing scheduling. Skipping the private draw eliminated concurrent submissions in this study, but the live call still spent roughly 300 ms in queue submission.

The [experiment](experiment.patch) tested a foreground draw claiming the shared ordinary pipeline before a private 16 × 16 probe. Both sides used the smaller WGSL source. In the control case the worker always submitted its probe. In the experimental case it skipped the probe only if a live draw needed the same pipeline before it became ready. The lifted switch draw was unchanged.

| First menu opening | Pairs | Faster | Control median | Experiment median | Median paired saving |
| --- | ---: | ---: | ---: | ---: | ---: |
| All windows | 16 | 9 | 411 ms | 382 ms | 24 ms |
| Windows where the worker actually yielded | 13 | 6 | 402 ms | 409 ms | −18 ms |

All three experimental runs that kept the probe were faster than their controls. Their improvement cannot be attributed to skipping that work. The 13 handoffs are a descriptive subset chosen by event timing, so they cannot establish a causal slowdown either. In one light Wayland 1× pair the panel took 148 ms longer to appear. The [raw report](results.json) retains every pair.

On all 16 pairs the median live submit call went from 296 to 303 ms. The number of overlapping live and private submit calls went from 13 to zero. The results give little reason to add a second synchronization path. Future measurements should separate the cost of the driver's first use of the shader from subsequent draws.

## Reproduction

The [immediate opening protocol](../timing/README.md) covers X11 and Wayland at 1× and 2× in both appearances on llvmpipe. Each configuration runs twice with reversed order. The verifier checks the pipeline, command order, input clocks, panel crop and settled images. It rejects a handoff before a live request or a handoff followed by an additional probe.

```sh
python3 scripts/verify-menu-handoff.py evidence/interaction/menu/handoff --check-recorded
```

For a new measurement, use a disposable checkout at this revision. The experimental patch redirects the two timing configurations to compare schedules. It is excluded from normal builds.

```sh
git apply evidence/interaction/menu/handoff/experiment.patch
run=$(mktemp -d)
for theme in light dark; do
    GLASS_APPEARANCE="$theme" ./scripts/compare-linux --glass-preparation --timing "$run/$theme"
done
python3 scripts/verify-menu-handoff.py "$run"
```

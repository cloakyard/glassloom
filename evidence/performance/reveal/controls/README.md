# Menu and switch preparation

On December 29, 2026 we replayed 72 new Linux ARM64 windows in Docker on an M2 Max with Mesa 25.0.7 llvmpipe. X11 and Wayland ran at 1× and 2× in both appearances. The [fixture](../../../../ports/linux/glass_preparation.py) used a virtual pointer for grips and menu selection and a virtual R key to show and hide a second control.

| Study | Light | Dark |
| --- | --- | --- |
| Both paint orders, one eligible control or neither | [20 windows](mixed/light/results.json) | [20 windows](mixed/dark/results.json) |
| Controls added during a later frame and immediate opening | [16 windows](late/light/results.json) | [16 windows](late/dark/results.json) |

The [grader](../../../../scripts/verify-glass-preparation.py) checks the order of worker launches, shader builds, draws and actions. It verifies each frame against the recorded pixel digest and tests the menu panel, repeated reveal and held and settled switch positions. Each PNG stacks the states for one window in capture order. These runs have no paired performance baseline.

Two earlier assertions no longer described this renderer.

- The renderer releases the full-size backdrop after the last lens disappears. When the next control lifts, the second allocation must occur between the two actions. The shader remains available. The grader rejects a duplicate shader build or an extra image allocation.
- The opaque menu label uses 216/255 opacity over the resting face. Light mode renders RGB (34, 34, 35) on (225, 225, 228). Dark mode renders (227, 227, 227) on (70, 70, 72). The earlier fully opaque text check rejected the new dark label. The updated check requires the correct face and ink. The original archives still require full-strength ink.

Run the following from the repository root to check the saved screenshots and traces.

```sh
base=evidence/performance/reveal/controls
for theme in light dark; do
    python3 scripts/verify-glass-preparation.py "$base/mixed/$theme" "$theme" --check-recorded
    python3 scripts/verify-glass-preparation.py "$base/late/$theme" "$theme" --late --check-recorded
done
```

For a new run, set `GLASS_APPEARANCE` to `light` or `dark` and run `scripts/compare-linux --glass-preparation`, then repeat with `--late`. These checks do not measure physical input or hardware presentation.

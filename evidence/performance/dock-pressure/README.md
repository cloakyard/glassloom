# Sharing pressure samples across the Web tab lens

The [shared dock](../../../ports/web/editor-dock.mjs) can use one spring sample for the width and height of a rising lens. A horizontal throw can change the two return curves independently. Each axis retains its own input history, so a release between paints still starts at the input time. When the user catches a moving lens, the axes stay separate if their positions or velocities differ.

## What changed

On December 30, 2026, the [paired replay](paired.jsonl) compared `6d9df5306` with the updated dock on macOS 27.3.1 (26C91), ARM64. It counted JavaScript calls to `Math.exp` between the first sample and the final settling check. This includes the other motions active in the control.

| Measurement | Before | After |
| --- | ---: | ---: |
| Exponential evaluations, 432 motion trials | 121,284 | 103,344 |
| Exponential evaluations, 48 Reduce Motion trials | 0 | 0 |
| Matching horizontal center, width and height | 38,352 frames | 38,352 frames |

All 432 motion trials used fewer evaluations, a **14.8% reduction** across the replay. The comparison required identical numeric samples, selected items and change events before saving each pair's common SHA-256 digest.

The [browser test](../../../site/scripts/test-dock-release.mjs) drove tabs and dock pickers on 390 and 820 CSS pixel windows at 2× in Chromium 161, Firefox 162 and WebKit 27.2. Synthetic touch pairs lifted one millisecond apart on a virtual 120 Hz clock. Light left-to-right runs sampled the hold. Dark right-to-left runs skipped intermediate hold frames. The matrix includes cancellation, custom spring durations and Reduce Motion. Each selected-item case adds a 17 px drag, a new press 40 ms after release and another after settling. The optical layer adjusted the real DOM face on every sampled frame.

The measurements cover motion calculations and geometry. They do not establish GPU performance, physical touch timing, presented frame rate, pixel fidelity or accessibility parity.

## Replay

Use the installed site dependencies and Playwright browsers. From the repository root, replace `ports/web` in the second browser command with an extracted versioned Web module directory to check the package.

```sh
base=$(mktemp -d)
git archive 6d9df5306 ports/web | tar -x -C "$base"
node site/scripts/test-dock-release.mjs "$base/ports/web" --work > "$base/before.jsonl"
node site/scripts/test-dock-release.mjs ports/web --work > "$base/after.jsonl"
python3 evidence/performance/dock-pressure/compare.py "$base/before.jsonl" "$base/after.jsonl"
```

Run [the comparison](compare.py) without arguments to check the saved counts and coverage. The two live files are required to compare every frame again.

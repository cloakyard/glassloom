# Native lens geometry and renderer costs

On December 28, 2026, the offline profiler read 442 saved scenarios from build `298ec6ef599d`. The original hidden Metal run used macOS 27.3.1 on Apple M2 Max, dark appearance, 2× scale and simulated input. Profiling the saved JSON reads no PNGs and starts no app.

## Inspect a drag

From the checkout root, substitute the path to a saved native suite with Studio's `drag-reverse` scenario.

```sh
python3 scripts/inspect-macos.py query native/studio --report target/native-all.json \
  --scenario drag-reverse --profile
python3 scripts/inspect-macos.py query native/studio --report target/native-all.json \
  --scenario drag-reverse --profile --timeline --at 500,450
python3 -m unittest scripts.test_inspect_macos.NativeQuery
```

The first query returned 2,900 bytes, 79% smaller than the 13,862-byte timeline alone. Add `--timeline` to retain raw observations, point samples and capture metadata alongside the profile.

Studio drew six glass rectangles. On the outward drag the moving rectangle went from index 1 to index 5. The other five kept their bounds. Comparing by index would have reported several spurious moves.

| Checkpoint | Center change in points | Size change in points |
| --- | ---: | ---: |
| Press | −139, −119.5 | 0, 0 |
| Hold | 0, 0 | +16, +16 |
| Outward | +325, +310 | 0, 0 |
| Reverse | −310, −25 | 0, 0 |
| Release | +10, −35 | 0, 0 |
| Final | 0, 0 | −16, −16 |

The six isolated changes totaled 979.85 pt of center travel, including placement on press. These are straight distances between samples. The profile cannot identify a persistent component, follow motion between samples or establish clickability.

## Read the profile

Start with `profile.steps`. Each `baseline` resets the window coordinate space. Take its full `boundsPt` list, then remove one occurrence for each `removedBoundsPt` rectangle and append each `addedBoundsPt` rectangle. Coordinates are left, top, right and bottom in window points. Compare unordered lists, preserving duplicates. A change of strength, flags or probe values alone leaves these bounds unchanged.

Only steps with one removed and one added rectangle report `centerDeltaPt` and `sizeDeltaPt`. The sum of those center distances is `isolatedCenterTravelPt`, which is null without an isolated change. Different steps can describe different controls.

The Studio GPU peak was 2.377 ms at release. Draw with synchronous readback peaked at 8.143 ms on the initial checkpoint. Each entry under `profile.costs` reports available samples, the maximum and its first stage. Missing costs and zero GPU timestamps give null readings. The draw and readback interval includes waiting for the GPU. Adding it to the GPU duration would count overlapping work twice. Scripted waits and checkpoint timestamps do not enter either peak. Neither measure establishes presentation latency or a frame rate.

## Verification

An independent check reconstructed every lens rectangle across all 3,377 checkpoints, using list removal to cross-check the profiler's counts. All per-stage durations and both peaks per case matched the raw report. There were 442 initial states, eight window changes, six viewport changes, 1,563 unchanged transitions, 793 isolated replacements and 565 other geometry changes. The last group includes appearance, disappearance and multiple simultaneous changes. The profiler leaves those unpaired.

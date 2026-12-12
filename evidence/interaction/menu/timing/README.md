# Opening a menu while its glass shader is being prepared

A switch was already on screen. After operating it, we revealed a menu in the same window and pressed its trigger as soon as the replay recognized the label. This repeats the [immediate reveal](../late/README.md) with two inputs to the same software Vulkan pipeline.

The full version passes the complete [glass shader](../../../../shaders/glass.wgsl) to wgpu. The smaller version omits marked blocks that an active, standalone surface cannot reach. Both use the same `ordinary_surface` override, lens parameters, preparation worker and live draw. The [generator](../../../../scripts/ordinary_shader.py) runs when preparing the Linux renderer. It leaves the shared functions for corners, edge reflections, refraction and color in place.

## Results

| Median across 16 windows per source | Full source | Smaller source |
| --- | ---: | ---: |
| Pipeline creation, including shader module | 213 ms | 82 ms |
| First live access to the pipeline | 168 ms | 36 ms |
| First live queue submission | 343 ms | 310 ms |
| Press to first observed panel change | 540 ms | 407 ms |

The smaller shader opened sooner in 15 of 16 pairs. The median within-pair saving was 140 ms. Light mode improved in seven pairs and dark mode in eight. On the second light X11 2× run, opening took **886 ms instead of 521 ms**. The live submit call returned 502 ms after the press. The next 384 ms include presentation and capture. These timestamps cannot isolate the cause of the delay.

All 16 full-source presses fell inside pipeline creation. With the smaller source, 15 fell inside creation and one inside the private draw’s submit call. In 14 full-source and 12 smaller-source windows the live and private submit calls overlapped. The worker and foreground share a pipeline, so the live wait also overlaps creation. Adding the rows would count some time twice. A submit interval measures time inside the host call. It does not report GPU execution time.

## How to check the result

Each appearance covers X11 and Wayland at 1× and 2×. Each desktop ran twice per source in opposite orders, with a fresh home, D-Bus session and Xvfb or Sway display. The captures used the same debug executable on x86-64 Debian 13 with Mesa llvmpipe. The [light](light/results.json) and [dark](dark/results.json) reports retain all 32 windows, including slower runs.

The [input replay](../../../../ports/linux/glass_preparation.py) brackets dispatch with the system clock used by the worker and renderer, and measures elapsed time with a monotonic clock. The 25 ms press, compositor and screenshot overhead contribute to the result. All 32 first changed panel crops matched the corresponding settled crop. All 160 whole-window samples matched the [earlier images](../late/README.md) across rest, reveal, open, held switch and final state.

The [offscreen sweep](regions/summary.json) compared full snapshots with the intermediate scene, final copy and direct rendering. All 372 comparisons matched exactly. They include 36 panel and lifted-thumb draws with custom rim width, highlight, halo and saturation. Buttons, groups and inactive surfaces still exercised the general pipeline.

Regrade the saved measurements from the repository root.

```sh
python3 scripts/verify-menu-timing.py evidence/interaction/menu/timing --check-recorded
python3 scripts/verify-regions.py evidence/interaction/menu/timing/regions --direct --ordinary --finish --check-recorded
```

Repeat with Docker and the Linux measurement dependencies.

```sh
run=$(mktemp -d)
for theme in light dark; do
    GLASS_APPEARANCE="$theme" ./scripts/compare-linux --glass-preparation --timing "$run/$theme"
done
python3 scripts/verify-menu-timing.py "$run" --check-recorded
./scripts/compare-linux --regions "$run/regions"
```

The experiment leaves the worker schedule unchanged. Physical input, hardware Vulkan and a comparison against native SwiftUI opening motion remain open.

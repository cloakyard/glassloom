# First menu opening on software Vulkan

The Layers example ran on x86-64 Debian 13, Mesa 25.0.7 llvmpipe, LLVM 19.1.7 and Vulkan. Each launch had a fresh home directory, D-Bus session and Xvfb or Sway desktop in an offline container. Each pair used the same debug binary. `GLASS_PROBE_COLD=1` disabled the preparation worker in the control. The order alternated by trial, backend, scale and appearance.

## Time from AT-SPI activation to the first observed panel

Each row pools three pairs at 1× and three at 2×. Times include the accessibility call, rendering, presentation, screenshot capture and decoding. They measure when the test first *saw* the panel. The last unchanged sample and first changed sample bracket the transition.

| Desktop | Appearance | Cold median | Prepared median | Ready before first draw | Prepared faster |
| --- | --- | ---: | ---: | ---: | ---: |
| X11 | Light | 832 ms | 393 ms | 5/6 | 6/6 |
| X11 | Dark | 763 ms | 418 ms | 5/6 | 6/6 |
| Wayland | Light | 726 ms | 306 ms | 6/6 | 6/6 |
| Wayland | Dark | 712 ms | 257 ms | 6/6 | 6/6 |

Across those 24 pairs, the median time to issue the action after launch increased from 2,468 to 2,633 ms. Measuring from launch through the first panel sample gave 3,320 versus 2,920 ms, with 22 of 24 pairs faster. This interval includes fixture setup and its fixed wait. Cold and prepared runs still showed black initial samples in 6 and 7 windows respectively. Preparation starts after presentation and cannot prevent these startup frames.

### A mismatched appearance

The original third dark X11 1× [cold trigger](early-trigger/cold/rest.png) exactly matched the light reference. The panel crop alone could not detect it. In this [pair](early-trigger), cold took 739 ms and prepared took 1,291 ms. The worker was late and built one pipeline. Both opened and selected windows matched the dark references. The fixture now waits for white trigger lettering in dark mode before timing input. We repeated both launches of this pair. Including the mismatched pair as a separate observation gives 24 of 25 faster openings. The comparison with matched appearances above uses the repeat.

### What the checks cover

* Each run activated Layers once, checked the four item roles, enabled and sensitive flags and available actions, then selected Soundings and checked dismissal and the callback count.
* The first changed 120 × 106 pt panel crop had to match the settled panel exactly. The trigger, focus ring and result counter are outside that crop.
* All 144 settled RGB frames matched the corresponding frames captured on this machine at [41b83888](https://github.com/cloakyard/glassloom/commit/41b83888492d84f220f2da5d6947ac9e0a3e5999). Compared with the [older Linux archive](../linux), rest and selection match and the panel differs by up to 3/255 per channel.
* Each report retains RGB SHA-256 hashes, timing intervals, early samples and renderer traces. Each distinct settled frame is stored once per scale and theme. The regrade checks observed pixels and pipeline count independently of timing. A prepared run may be slower.
* The first implementation created a separate pipeline if input beat the worker. Four of twelve prepared X11 runs built twice. The worker and first draw now share one initialization slot. Two matched X11 runs reached the draw before handoff. Both built exactly once.

These runs do not establish hardware GPU latency, pointer or keyboard timing, submenu behavior, spoken feedback or agreement with macOS opening motion.

## Switch regression checks

The switch uses the same worker with a different shader. All eight warmed and eight startup windows matched the independent held crops from this build. The older Linux braking reference differs by up to 1/255 in light and 2/255 in dark. The startup checks used fresh drag windows from the same desktop configuration with the original exact-pixel threshold.

* Light X11 at 2× needs at least two distinct intermediate brightness deciles on each press. The [first recording](switch/startup) reached one on the first press and two on repeat. The [second](switch/second) reached two and one respectively. With the archive replay paused, the [third](switch/third) reached three and four. The [held reference](switch/held.png) comes from the independent drag window.
* Dark Wayland at 2× requires the early release sample to finish within 175 ms. The [first capture](switch/early) finished at 192 ms and the [repeat](switch/repeat) at 144 ms. These misses remain relevant to timing under load.

## Reproduce

From the repository root, use Docker and a Python environment with NumPy and Pillow. Choose a fresh output directory.

```sh
run=$(mktemp -d)
for theme in light dark; do
    GLASS_APPEARANCE="$theme" ./scripts/compare-linux --menu --first-open "$run"
    python3 scripts/verify-menu-open.py evidence/interaction/menu/first-open "$theme" --check-recorded
done
python3 -m unittest scripts.test_menu_open
```

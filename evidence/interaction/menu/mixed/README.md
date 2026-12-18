# One switch and one menu on software Vulkan

A visible switch and a closed menu both draw their glass only after interaction. In [the previous renderer](https://github.com/cloakyard/glassloom/commit/eaab6b4bb23e6e2620be41ddf08e12965e531485) the switch won the preparation request in either paint order. First opening a menu still compiled its shader on the input path. The new worker publishes the lifted lens first, then prepares the ordinary surface. Both draws use the same private 16 × 16 target.

## First visible menu sample

Each row includes four matched pairs covering 1× and 2×, with the menu first and the switch first. Each pair used a fresh home, D-Bus session and desktop per launch. The order of the two builds alternated. The [fixture](../../../../ports/linux/examples/glass_preparation.rs) and pointer replay were the same in both builds. The comparison used x86-64 Debian 13, Mesa 25.0.7 llvmpipe, Xvfb and Sway in an isolated container.

| Desktop | Appearance | Previous median | Both prepared | Faster openings |
| --- | --- | ---: | ---: | ---: |
| X11 | Light | 591 ms | 287 ms | 4/4 |
| X11 | Dark | 606 ms | 265 ms | 4/4 |
| Wayland | Light | 550 ms | 227 ms | 4/4 |
| Wayland | Dark | 538 ms | 259 ms | 4/4 |

Across all 16 pairs the median fell from 577 to 259 ms. The 64 settled RGB frames matched the previous build byte for byte. Each new window started one worker. Both shader builds finished before the first live glass target, with no additional compilation on input.

The [replay](../../../../ports/linux/glass_preparation.py) waits 1.35 seconds after the first visible sample before exercising the controls. It measures from pointer press through a 25 ms hold, release and the first observed change inside the popup. The interval includes compositor and screenshot overhead. It excludes startup and does not establish hardware GPU speed, animation smoothness or native macOS timing.

## What the windows check

Each [light](light/results.json) and [dark](dark/results.json) report contains 20 windows. The eight mixed windows per theme include the preceding build's timings, renderer traces and SHA-256 hashes. Each PNG stacks the resting, opened, held and final frames in that order, except the excluded case which records rest only.

| Case | Paint and input order | Expected work |
| --- | --- | --- |
| `both` | Menu then switch | Lifted lens, then ordinary surface |
| `reverse` | Switch then menu | Same two builds, in the same priority order |
| `menu` | Menu then opaque switch | Ordinary surface only |
| `switch` | Opaque menu then switch | Lifted lens only, with no live glass target during the menu action |
| `excluded` | Opaque, disabled, empty, zero-opacity, fully clipped and locally motionless controls | No worker or target |

The first four cases run each callback once and finish with the switch on and the menu closed. The [offscreen probe](../../../../ports/linux/examples/backdrop_regions.rs) separately checks a live draw before either worker submission, between submissions and after both. It checks that a resized target retains the same compiled pipelines.

### Early observations

* Both mixed builds initially showed black in all eight X11 windows per build. None of the 16 mixed Wayland windows had a black initial sample. In one [earlier dark X11 window](initial/appearance.png) the first visible sample still matched the light theme. Its trigger was dark before input.
* The first [Sway capture](initial/pointer.png) included the cursor tip below the trigger. Moving the cursor off the panel changed the comparison even after the menu callback ran. We retained the capture, moved the top of the sample from 110 to 122 pt and repeated that launch. The earlier light X11 captures used the taller crop and did not include a cursor.

## Reproduce

Use a new output directory for each run. The live command needs Docker. Regrading the committed results needs Python, NumPy and Pillow.

```sh
run=$(mktemp -d)
for theme in light dark; do
    GLASS_APPEARANCE="$theme" ./scripts/compare-linux --glass-preparation "$run/$theme"
    python3 scripts/verify-glass-preparation.py "evidence/interaction/menu/mixed/$theme" "$theme" --check-recorded
done
python3 -m unittest scripts.test_glass_preparation
./scripts/compare-linux --regions
```

To repeat the paired measurement, run the same fixture and capture scripts with the preceding renderer as well. Pass its raw directory for that appearance to `scripts/verify-glass-preparation.py "$run/$theme" "$theme" --previous "$older/$theme"`. Timing is reported independently of correctness so slower observations remain visible.

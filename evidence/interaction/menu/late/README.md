# Glass controls added after the first frame

A switch only needs a specialized lens while it is lifted. The [previous renderer](https://github.com/cloakyard/glassloom/commit/93c668ac4cf6ff82afc3ffcfeeea9bd2719cb9ed) stopped accepting preparation requests after that lens was prepared. Adding a menu to the window left the ordinary surface shader to compile during the first click.

The renderer now checks which pipeline the new control can use. A menu can join the switch worker or request one ordinary surface draw after the worker finishes. Both paths share the live window’s pipeline slot. Hiding the menu and adding it again reuses the prepared shader. In the opposite order, the existing menu shader handles the switch.

## First menu opening

Each row covers light and dark X11 and Wayland windows at 1× and 2×. Times are medians from the start of the pointer press until the first observed change in the popup area.

| When the menu appears | Previous | Current | Faster | Matching frames |
| --- | ---: | ---: | ---: | ---: |
| Before any switch press, then hidden and restored | 606 ms | 259 ms | 8/8 | 56/56 |
| After a switch press, then hidden and restored | 555 ms | 264 ms | 8/8 | 56/56 |
| After a switch press, clicked immediately on reveal | 547 ms | 513 ms | 6/8 | 40/40 |

The first two schedules allow 1.1 s after reveal and 350 ms each after hiding and restoring. Pooled median time fell from 561 to 259 ms. The measurement excludes these waits.

In the immediate schedule, input followed the first visible trigger sample by 15–31 ms on the current build. Before every press, two workers had launched and only the initial switch draw had reported submission. Each window built the ordinary shader once. The light X11 1× window took 24 ms longer and the dark Wayland 1× window took 3 ms longer than their respective baselines. These observations show that a click can still wait for compilation.

The 25 ms press, pointer delivery, rendering, compositor and screenshot overhead all contribute to the results. Each configuration ran once per build. The study measures these software Vulkan windows. Hardware GPU behavior, native SwiftUI opening motion and physical input remain open.

## What was checked

The [example](../../../../ports/linux/examples/glass_preparation.rs) runs the actual menu and switch. The [pointer replay](../../../../ports/linux/glass_preparation.py) uses R to reveal a second control in the same window. Each desktop had a fresh home, D-Bus session and Xvfb or Sway display inside an isolated x86-64 Debian 13 container with Mesa 25.0.7 llvmpipe. Both builds used the same fixture and replay. The order of the two builds alternated across the paired cases.

The [light](light/results.json) and [dark](dark/results.json) reports cover 32 current and 24 preceding windows. The additional eight current windows reveal a switch after operating a menu. The ordinary pipeline handles both controls with one worker and one live target. The [grader](../../../../scripts/verify-glass-preparation.py) checks shader builds, callback order, visibility, menu dismissal, switch lift and final state. A slower result remains in the comparison.

| PNG suffix | Frames from top to bottom |
| --- | --- |
| `reveal`, `after-switch`, `after-menu` | Rest, added, removed, added again, menu open, switch held, end |
| `immediate` | Rest, added, menu open, switch held, end |

Each report stores the preceding build’s RGB SHA-256 hashes alongside the current frames. All 152 paired states matched. All X11 windows had a black initial sample. The first visible frame matched the settled resting image in every window. The [offscreen replay](../../../../ports/linux/examples/backdrop_regions.rs) also exercises requests during preparation, a resize before the second draw and incompatible texture formats. A separate Rust test starts three requests and one switch completion together. Exactly one thread claimed the surface draw in each of 200 runs.

## Reproduce

Run the live checks on Docker with NumPy and Pillow available on the host. The recorded checks only need Python, NumPy and Pillow.

```sh
run=$(mktemp -d)
for theme in light dark; do
    GLASS_APPEARANCE="$theme" ./scripts/compare-linux --glass-preparation --late "$run/$theme"
    python3 scripts/verify-glass-preparation.py "evidence/interaction/menu/late/$theme" "$theme" --late --check-recorded
done
python3 -m unittest scripts.test_glass_preparation
./scripts/compare-linux --regions
cargo test --locked --manifest-path ports/linux/Cargo.toml --example backdrop_regions
```

For a paired run, capture `reveal`, `after-switch` and `immediate` with the same example and replay against the preceding renderer. Supply its raw captures with `python3 scripts/verify-glass-preparation.py "$run/$theme" "$theme" --late --previous "$older/$theme"`.

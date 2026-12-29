# Resizing horizontal bars on Linux

Ubuntu 26.10 ARM64 in UTM ran the public [scroll bars app](../../../../crates/glassloom/examples/scroll_bars/scene.rs) from `35e9c7517`. Each appearance used a fresh 720 × 400 window in an isolated X11 session at 1× with Xvfb, Openbox and software Vulkan (Mesa 26.2.4, llvmpipe). The guest sent keyboard shortcuts and mouse clicks using xdotool. Both runs completed all [23 steps](../../../../ports/safe_area.steps).

| What changed | Left to right | Right to left |
| --- | ---: | ---: |
| Left edge of item 16 after the first jump | 300 px | 300 px |
| Grow leading by 32 px and trailing by 24 px | [332 px](light/expanded.png) | [324 px](dark/rtl-expanded.png) |
| Jump to the same item again, keeping both bars wide | 304 px | 296 px |
| Left edge of item 47 at the far end | 480 px | 120 px |
| Restore both bars to 96 px | 504 px | 96 px |

The [grader](../../../../scripts/verify-safe-area-bars.py) reads the physical shift on expansion from the [SwiftUI study](../README.md). This compares the change in position between two states of the smaller native window and our larger palette. It also checks each swatch against the palette at two heights and finds the centers of both controls from their top edges.

- Each appearance passed 22,224 swatch pixel checks with a tolerance of three levels per channel. All 88 button centers across Light and Dark were within 1 px. Clicking **Top** moved from item 47 back to the leading edge in both directions. The eager stack also kept its right anchor when resized.
- [Light](light/tree.json) and [Dark](dark/tree.json) report both **Details** and **Top** as buttons through AT-SPI throughout the run.
- The [first Light capture](light/start-first.png) was black before the first visible frame. The existing untimed capture helper saved it separately and retried before any input. Startup latency remains unmeasured.

The bare edge treatment deliberately exposes underlying labels through the controls. This checks geometry and input at rest. Material appearance, label contrast, fractional scaling, Wayland, speech, touch and motion timing need separate checks.

## Reproduce

Recheck these recordings with Python, Pillow and NumPy.

```sh
python3 scripts/verify-safe-area-bars.py linux
```

For a fresh run in the Linux test environment with the X11 fixture dependencies and software Vulkan installed, use a writable output directory.

```sh
./scripts/prepare-linux
cargo build --locked --manifest-path ports/linux/Cargo.toml --example scroll_bars
binary="${CARGO_TARGET_DIR:-$PWD/ports/linux/target}/debug/examples/scroll_bars"
out="$PWD/target/safe-area"
for theme in light dark; do
  mkdir -p "$out/$theme/home"
  HOME="$out/$theme/home" GLASS_SCALE=1 GLASS_APPEARANCE="$theme" GLASS_SCROLL_BARS=1 GLASS_SAFE_AREA=1 \
    scripts/ubuntu-software-vulkan dbus-run-session -- bash ports/linux/capture x11 \
    "$out/$theme" "$binary"
done
python3 scripts/verify-safe-area-bars.py linux "$out"
```

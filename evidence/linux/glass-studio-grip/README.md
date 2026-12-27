# Glass Studio · Resize and interrupted drags

The [X11](x11.json) and [Wayland](wayland.json) replays passed **20 positions each** in the desktop Glass Studio app. Both ran at 1× on Debian 13.8 ARM64 with Mesa 25.0.7 software Vulkan. X11 used Xvfb, Openbox and xdotool. Wayland used headless Sway with a virtual mouse and keyboard. The compositor changed the client size between 980 × 640 and 830 × 590 while keeping its top left fixed.

| Input | Observed on both displays |
| --- | --- |
| Grab 55 pt left and 10 pt above center, then shrink | The held capsule retained its exact bounds. The first 2 pt diagonal move shifted both coordinates by 2 px. |
| Drag to the lower right, then expand without moving the pointer | The capsule recovered its horizontal grip offset within 1 px. Its bottom stayed clamped to the newly expanded window. |
| Release, shrink and restore | The resting center moved by −75, −25 px. Restoring the window reproduced the full released frame exactly. |
| Escape during a drag | The capsule returned to its previous resting bounds. Further motion and release left it there. |
| Tab during a drag | The capsule settled at the last accepted position and the menu showed keyboard focus. Further motion and release left those bounds unchanged. |
| Regrip, drag and release | The held and final frames exactly matched the corresponding earlier frames, including the controls. |

The [grader](../../../ports/linux/glass_studio.py) measures visible bounds against an unobscured photograph at each client size. It allows 2 px center error and 4 px size error, then checks repeated bounds and the first small movement exactly. Sway includes the software cursor. Full-frame comparisons use matching cursor positions. The JSON records left, top, width and height in pixels with binary and PNG hashes. The images stay in the local capture directory.

A second run reproduced all 40 bounds and 39 PNG hashes. The Wayland Tab frame differed by one channel level at eight pixels. Both runs passed the exact within-run comparisons.

## Repeat

Use a regular Linux user with the [test packages](../../../ports/linux/Dockerfile). The replay launches its own displays and uses lavapipe.

```sh
./scripts/prepare-linux
CARGO_PROFILE_DEV_DEBUG=0 CARGO_INCREMENTAL=0 cargo build --locked \
  --manifest-path ports/linux/Cargo.toml --example glass_studio \
  --example fixture_pointer --example fixture_keyboard
out=$(mktemp -d)
python3 ports/linux/glass_studio.py "$out" --grip
python3 ports/linux/glass_studio.py "$out" --grip --verify
python3 -m unittest ports.linux.test_glass_studio
```

The original capsule route and [River delta](../glass-studio/) also passed on the same build. For each, use a fresh output directory and either omit `--grip` or replace it with `--river` on both commands.

The captures show settled states under synthetic desktop input. Physical input, fractional scale, hardware rendering, frame timing and optical agreement with SwiftUI remain unverified here.

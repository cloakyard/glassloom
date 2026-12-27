# Glass Studio · River delta

The [X11](x11.json) and [Wayland](wayland.json) replays both passed 13 positions and an off/on refraction check in a 980 × 640 client at 1×. Both used synthetic pointer input on Debian 13 ARM64 with Mesa 25.0.7 software Vulkan. X11 ran under Xvfb and Openbox, Wayland under headless Sway. The saved JSON includes the app binary hash, frame hashes and measured bounds in left, top, width, height order.

The [replay](../../../ports/linux/glass_studio.py) clicks **Next photo**, **Circle**, three size increments, then drags strength to **Clear**. Two nonoverlapping resting positions expose the background under each other. The unobstructed crop matched the centered River delta photo at 100% zoom within 1.556 mean absolute RGB levels out of 255 on both displays. The inspector stayed pixel-identical throughout both drags.

| Stage | Measured centers on both displays (px) | Diameter (px) |
| --- | --- | --- |
| Park, start | (486, 407) → (248, 213) | 200 |
| Press, first drag | (248, 213) → (479, 137) → (350, 321) → (133, 246) → (371, 235) | 216 |
| Release | (371, 235) | 200 |
| Regrip, second drag | (371, 235) → (486, 407) → (165, 313) → (248, 213) | 216 |
| Release | (248, 213) | 200 |

No sampled center differed from its requested location. The grader allows 2 px center error and 4 px diameter error. It checks the interior, eight rim sectors and the region beyond the circle. The final frame matched the starting frame exactly on each display. Refraction off changed **44.27%** of the sampled interior by more than five RGB levels in at least one channel. The sample covers radii 35–82 px, away from the pointer and rim. Turning refraction back on restored the sample exactly. The surrounding photograph stayed unchanged.

## Repeat

Use the [Linux test packages](../../../ports/linux/Dockerfile) as a regular user. The replay restricts the app to lavapipe. Omit `--river` on both commands and use a separate output directory for the original 16-position capsule path.

```sh
./scripts/prepare-linux
CARGO_PROFILE_DEV_DEBUG=0 CARGO_INCREMENTAL=0 cargo build --locked \
  --manifest-path ports/linux/Cargo.toml --example glass_studio \
  --example fixture_pointer --example fixture_keyboard
out=$(mktemp -d)
python3 ports/linux/glass_studio.py "$out" --river
python3 ports/linux/glass_studio.py "$out" --river --verify
python3 -m unittest ports.linux.test_glass_studio
```

Verification reads the PNGs in the capture directory. The compact reports here omit the images. This exercise measures settled mouse positions and visual changes. It leaves hardware rendering, physical input, frame timing and optical agreement with SwiftUI unverified.

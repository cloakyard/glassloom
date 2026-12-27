# Linux slider in the 0.3 starter

The [light](light/results.json) and [dark](dark/results.json) reports come from the source checkout. The relocated Linux app produced the same 56 resting images and the same stable interaction results. Each appearance ran in four windows on Linux ARM64 in Docker, using X11 and Wayland at 1× and 2× with Mesa llvmpipe. The test used AT-SPI, keyboard input and simulated mouse drags. This checks the software renderer and the installer. Hardware Vulkan and physical input remain open.

## Why the reference changed

The installed app initially failed comparison with the [earlier light](../light/results.json) and [dark](../dark/results.json) reports. At 1× the earlier resting centers for values 5, 75 and 95 were 67, 242 and 292 pt. The current app draws 67.5, 242.5 and 292.5 pt. Both the source example and installed app now follow the 250 pt track from x = 55 to x = 305 exactly at all six measured stops. The independent [test](../../../../../scripts/test_slider.py) checks all 48 centers from the captured images.

The 1× held width at the sampled cut changed from 25 to 26 pt. At 2× the cut still measures 25 pt. The motion test grades each recording’s stretch and recoil against its own hold. A fresh installation must match the reference’s stable width, value, visible center and focus after that test passes. It must also match the RGB pixels of all seven resting frames in each window. The [older recordings](../light/) remain in the preview checks.

## Reproduce

Run from a prepared 0.3 checkout with Docker. Keep the source and relocated runs separate.

```sh
for theme in light dark; do
  GLASS_APPEARANCE=$theme ./scripts/compare-linux --slider "target/slider-source/$theme"
  ref="evidence/interaction/slider/linux/0.3/$theme"
  python3 scripts/verify-slider-linux.py "target/slider-source/$theme" "$theme" \
    --check-recorded --compare-installed "$ref/results.json" --compare-pixels "$ref"
done
./scripts/check-consumer linux
```

The installer moves the starter outside the checkout before building. It also runs the 0.1, 0.2 and development API tests, including [navigation pressure](../../../../../crates/glassloom/tests/api_dev.rs). Check the final output for one local Glassloom and one local GPUI dependency.

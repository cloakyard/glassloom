# Shared calibration checks

On December 12, 2026 the Linux checkout ran on Debian 13 with Mesa 25.0.7 llvmpipe, LLVM 19.1.7 and software Vulkan. The examples were built on the host from the locked Linux manifest. The captures ran in a separate offline runtime container with Xvfb and Openbox or headless Sway.

## Built-in defaults

The [16 pairs](default-pairs.json) compare the same 2× X11 windows from `bc2fefd3` and the shared resolver in `985a60f6`. Each entry gives the size and SHA-256 shared by the two decoded RGB frames. Every channel matched. In both light and dark appearances the cases were the library, toolbar, button, slider and switch at rest, plus the button, slider and switch held down. The held frames differed from their corresponding resting frames.

## Live editing

[Workbench at 2×](workbench.png) shows the built-in Regular profile. Raising frost scale to 1.75 changed both the live specimen and the controls while leaving the reference crop identical. Compare and Reset restored the original specimen and control pixels. Reload restored the edited pixels. The reference uses the stored capture’s RGB bytes. Display color management and font rendering can differ between hosts.

## Saved profile

The [test profile](profile.calibration) uses a frost scale of 0.99 to exercise a non-default value in the probe. The built-in scale stays at 1. This run tested profile propagation and the existing thresholds. It does not establish that 0.99 is a better fit.

The Linux capture script recorded [96 light frames](light.json) and [104 dark frames](dark.json). Each window log contained the test profile. The verifier checked matching X11 and Wayland pixels at 1× and 2×, including activation changes, clipping, overlap and resize. It separately graded the capsule interior and outer 2 pt rim against the stored SwiftUI fixtures. The first cold X11 attempt recorded an empty black chart. The capture script now waits for visible chart detail outside the specimen. These reports come from a complete rerun with the same comparison limits.

To reproduce with the standard Docker build, run from the checkout root.

```sh
./scripts/compare-linux --calibration evidence/linux/calibration/profile.calibration
GLASS_APPEARANCE=dark ./scripts/compare-linux --calibration evidence/linux/calibration/profile.calibration
```

The reports cover Linux software rendering. Hardware, native Metal and D3D11, motion timing and accessibility require separate checks.

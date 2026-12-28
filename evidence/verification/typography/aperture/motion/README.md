# Aperture type over moving water

The lowest sampled text contrast was **4.94∶1** after the changes. A shared translucent tint protects Aperture and Play when the foam passes underneath. The local shade behind the scene title now extends to the counter. Both treatments leave the source pixels sampled by the moving lens unchanged.

| Lowest contrast with the standard appearance | Previous | Updated |
| --- | ---: | ---: |
| Aperture | 4.35∶1 | 4.94∶1 |
| Scene counter | 3.42∶1 | 5.09∶1 |
| Scene title | 3.92∶1 | 5.25∶1 |
| Play | 3.70∶1 | 5.44∶1 |

With Adaptive glass enabled, the lowest ratio across the scene labels was 5.09∶1. All six browser and viewport combinations showed both light and dark settings. The lowest settings ratios were 8.23∶1 with light text and 17.06∶1 with dark text. In the earlier WebKit phone view, the close button's focus outline reached the top pixel row of the value's text bounds. That pixel measured 1.60∶1 against white. The panel keeps the 5 px gap above the value on narrow screens now.

## Scope

The [per-view minima](contrast.json) cover Chrome 159.0.8154.113 and Playwright WebKit 27.2 on macOS 27.3.1 (26C91), Apple silicon, WebGL 2 at 1×. The test used pointer clicks with phone emulation at 390 × 844 and 844 × 390 CSS px and a desktop viewport at 1180 × 820. Play becomes an icon in landscape. Keys ending in `DarkInk` identify dark text over a light surface.

The existing 1280 × 720 H.264 ocean clip runs for 25.87 seconds at 30 fps. We sought to the midpoints of eleven equal intervals and the bright crest at 24.5% of the clip. Twelve positions, three states, three layouts and two engines yielded **216 checks per version**. A separate live playback test checked that the backdrop changed under a stationary lens, switched among Clear, Regular and Frosted and restored the still picture under Reduce Motion.

A paused seek could leave the previous picture on screen. Aperture now redraws when seeking finishes. Both measurements use this fix. A row at 40% of the canvas height must match a fresh decoder crop within two levels per channel. The earlier appearance uses the stylesheet from `0ae0341dd` with reporting enabled below the 4.5∶1 threshold. For each visible DOM text line the [test](../../../../../site/scripts/test-aperture-contrast.mjs) hides the glyphs and shadows and compares the computed foreground with every underlying pixel in its text range. It preserves the focus ring and the content behind the open dialog.

## Repeat

Use the existing ocean clip locally. The reference clip's SHA-256 digest is `d0e9e930b028bb2bf617806957a57979de972568bff6bd74b22ac5e63c545f58`. The contrast check expects a clip with enough variation to switch the settings between light and dark in each layout.

```sh
node site/scripts/build-aperture.mjs --surf target/ocean/web.mp4 --output target/WaveType.html
node site/scripts/test-aperture.mjs --surf target/WaveType.html
node site/scripts/test-aperture.mjs --surf target/WaveType.html --contrast
```

The larger 1920 × 1080 embedded source decoded in Chrome. WebKit reported `MEDIA_ERR_SRC_NOT_SUPPORTED` for that file. No movie or frame captures are included here. These discrete samples leave unsampled frames, shader-painted tab labels, WebGPU, physical devices, live frame cadence and comparison with SwiftUI open.

# WebKit fader contrast replay

Run the unmodified public `/?glass` demo in a disposable WKWebView host. Use Xcode with the selected simulator runtime, Python 3.10+ and Pillow. The package can be the extracted Web ZIP or the output of `node ports/web/build.mjs`. The [runner](../../scripts/check-luminance-web) verifies the ZIP manifest when present. Each run creates a fresh output directory with nine full-resolution screen captures, corresponding browser state and `measurements.json`.

```sh
scripts/check-luminance-web path/to/glassloom-web iPhone-17 target/contrast-phone
scripts/check-luminance-web path/to/glassloom-web iPad-A16 target/contrast-pad
scripts/check-luminance-web path/to/glassloom-web iPhone-17 target/compat-phone --runtime 26.2
scripts/check-luminance-web path/to/glassloom-web iPad-A16 target/compat-pad --runtime 26.2
```

The host performs DOM clicks and sends range input events. Each step holds the page still while `simctl` captures the screen. Checks cover the artwork canvas, reported backend, enabled state, five labels’ inline and computed colors and the rendered pixels. Each `box` lists x, y, width and height in CSS pixels. The runner counts rendered pixels within 12 sRGB levels of the expected ink in every channel and requires at least 20 per box (`cores`). It compares the expected black or white text with the median sRGB color of that box. Automatic contrast must reach an estimated 4.5∶1, or 20∶1 for text on a solid backing.

The estimate includes text and any backing in the measured rectangle. It cannot guarantee contrast behind every glyph. These are settled views under the light system appearance. The replay does not establish physical-device, touch, animation or Safari browser performance.

## Glassloom 0.3 design reference

The Web build `glassloom-3fd6eacff934d684` ran under Xcode 27.3 (27C47), macOS 27.3.1. The default runtime is 27.3. Both simulators selected WebGL 2 in WKWebView. Each run checks 35 adaptive label states and 10 disabled ones.

| Device and system | Viewport in CSS pixels | Label checks | Lowest enabled median estimate |
| --- | --- | --- | --- |
| [iPhone 17, iOS 27.3](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/luminance/mobile/iPhone-17-27.3.json) | 402 × 874 at 3× | 45/45 | 5.29∶1 |
| [iPad A16, iPadOS 27.3](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/luminance/mobile/iPad-A16-27.3.json) | 820 × 1180 at 2× | 45/45 | 5.29∶1 |

All five labels were black on light artwork. With clear glass on the reversed artwork, the title, value and Frosted label turned white. Clear stayed black. Regular crossed the boundary of two tones. Its backing was white with black text on iPhone and black with white text on iPad. Increasing strength to 50% and 100% removed the backing and made the five labels black. Returning to clear glass and reversing the artwork again reproduced the split. Turning automatic contrast off on the reversed artwork cleared all five inline colors and the backing. The rendered text returned to the original black.

## 26.2 compatibility

The same Web build, Xcode and scripted inputs ran in the earlier simulator runtime with WebGL 2. The two 27.3 runs above remain the design reference.

| Device and system | Viewport in CSS pixels | Label checks | Lowest enabled median estimate |
| --- | --- | --- | --- |
| [iPhone 17, iOS 26.2](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/luminance/mobile/iPhone-17-26.2.json) | 402 × 874 at 3× | 45/45 | 5.29∶1 |
| [iPad A16, iPadOS 26.2](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/luminance/mobile/iPad-A16-26.2.json) | 820 × 1180 at 2× | 45/45 | 5.29∶1 |

The first iPhone replay caught a difference at the Regular stop on the mixed background. Its text box began at y = 314 and was 18 CSS pixels high on 26.2, compared with y = 316.5 and 16 pixels on 27.3. Both 26.2 simulators used white text on black there. Both restored the original text and removed the backing on opt-out.

The replay checks the exact foreground and backing for each device and runtime. Both reversals must match the recorded pair and reach an estimated ratio of at least 20∶1 on the backed label. A second fresh iPhone 17 simulator on 26.2 reproduced all 45 color, backing and rounded contrast results. Only the opt-out title’s near-black pixel count varied, from 2,198 to 2,201. The table counts the first run once.

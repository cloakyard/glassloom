# When a preference change interrupts a Web material

A window switches to dark appearance and the host suspends its drawing from a media listener. Previously, that listener could cancel the very frame that would update the visible solid material. The face and text could stay in the light palette until another preference changed or drawing resumed.

The [surface](../../../../ports/web/surface.mjs) now checks the browser’s current settings as it gives the visible controls their solid colors. This also works when the canvas was already hidden. Glassloom remembers the last displayed application overrides, so stopping inside an application callback never has to call that callback again.

## What the browser returned

On December 30, 2026, Playwright ran headless on macOS 27.3.1 (26C91), Apple M2 Max. Each path used five standard materials with protected ink, a focused Regular panel and alternating black and white artwork. The [earlier package](before.txt) was `glassloom-84a05e662ce0ac94`. The [updated package](after.txt) was `glassloom-f45bd1de55732ca7`.

| Browser and renderer | Paths | Stale automatic palettes before | Stale automatic palettes after |
| --- | ---: | ---: | ---: |
| Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2, opaque | 3 | 36 of 36 | 0 of 36 |
| Chromium, WebGPU and WebGL 2 with SwiftShader requested | 2 | 24 of 24 | 0 of 24 |
| Chromium, WebGPU and WebGL 2 on Apple silicon | 2 | 24 of 24 | 0 of 24 |

The [test](../../../../site/scripts/check-material-preferences.mjs) interrupts drawing with suspension, source revocation or a dispatched backdrop context loss. In each case it changes one preference at a time through dark, dark with higher contrast, light with higher contrast and normal light. It repeats the cycle with app-defined dark appearance and higher contrast. Those 84 pinned transitions remained correct. All 140 changes made while drawing was already stopped also passed.

The test reads the face, primary and secondary CSS colors inside the listener and two animation frames later. In the old automatic case, both reads matched the preceding palette. For example, when switching to dark appearance, the protected Regular plate stayed at gray codes 234, 71 and 104. It now switches to 44, 233 and 168. In the old log, each slash-separated triple records those roles for one thickness, from Ultra Thin to Ultra Thick. A diagnostic copy of the test recorded each preceding palette instead of stopping at the first mismatch. The checked-in test requires current colors.

Both protected ink roles passed 4.5∶1 against all 20 solid face colors. The lowest calculated ratio was 4.5823∶1 in normal light appearance. No additional painting or appearance callbacks fired while stopped. The live adaptive tone cleared, focus stayed on Regular and resuming scheduled the next frame without an explicit invalidation.

## Motion and limits

The [moving artwork replay](../../material-motion/README.md) separately tested 128 frames each on WebGPU and WebGL 2 in Chromium on the M2 Max. It compares the rendered ink with a synchronized blank material. The [captured samples](apple/capture.json) and [contrast results](apple/results.json) cover 2,560 protected labels across both appearances. The lowest sampled contrast was 4.6299∶1 on live glass and 4.5823∶1 on a solid fallback.

Playwright emulated browser preferences. These runs do not verify macOS Settings delivery, actual GPU loss, Firefox or WebKit GPU rendering, physical input, frame pacing or the outstanding [SwiftUI transition widths](../../material-contrast/README.md).

## Repeat

Run from the repository root with the site dependencies, Playwright browsers, NumPy and Pillow installed. Use a fresh extraction of the Web preview. The first two Node commands can also build the local source if `GLASSLOOM_WEB_PACKAGE` is unset. The hardware commands require an Apple silicon Mac.

```sh
export GLASSLOOM_WEB_PACKAGE="$PWD/target/unpacked/glassloom-web"
node site/scripts/test-adaptive-material.mjs
node site/scripts/test-adaptive-material.mjs --apple-gpu
out=$(mktemp -d)
node site/scripts/test-material-motion.mjs --apple-gpu "$out/raw"
python3 scripts/verify-material-motion.py --apple-gpu --pack "$out/raw" --folder "$out/check"
```

Run `python3 evidence/verification/material-preferences/handoff/verify.py` to verify the archived interruption logs and regrade the captured label pixels.

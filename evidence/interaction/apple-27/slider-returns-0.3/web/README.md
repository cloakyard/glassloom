# A fast return from the end of a slider

With a 252 pt rail, the iPad contact first moved 8, 17.5 and 27.5 pt. The previous Web slider released its grip during this sequence. It moved about 15.5 pt too far by the time the thumb settled. When the app opts into [delivered pickup](../../../../../ports/web/README.md#let-a-slider-coast-after-lift), two short consecutive moves can now carry the grip past its old limits. A single large jump still enters free travel. The rule uses the same motion threshold on both tablet appearances. Automatic pickup is unchanged.

On December 27, 2026 we replayed the [original 28 contacts](../README.md) and a [further 28](../repeat/README.md) captured after fixing the Web module at `glassloom-7f79b28e5e2bc578`. The [original](initial.txt) and [independent results](repeat.txt) agreed across Chromium 161, Firefox 162 and WebKit 27.2. Values are absolute differences from the SwiftUI label after a 500 ms settle, multiplied by 252. The native label rounds to thousandths. Differences below 0.126 pt can therefore be rounding alone.

| Sample | iPhone light | iPhone dark | iPad light | iPad dark |
| --- | ---: | ---: | ---: | ---: |
| [Original, previous module](before-initial.txt) | 0.044 | 0.044 | 15.608 | 15.389 |
| Original, current module | 0.044 | 0.044 | 0.108 | 0.111 |
| [Independent, previous module](before-repeat.txt) | 0.044 | 0.044 | 15.506 | 15.506 |
| Independent, current module | 0.044 | 0.044 | 0.006 | 0.006 |

We also replayed both sets against the [earlier extracted ZIP](../../../../integration/0.3/web.json). Its module `glassloom-8bb383e51bd21017` failed the 0.5 pt tolerance for the iPad contacts in both sets. The linked older outputs show the measured values before the assertion.

Both sets preserved the stationary grip, ignored taps and holds on the bare rail, and moved the stepped slider from zero to four and back. The [replay](../../../../../site/scripts/replay-slider-returns.mjs) checks the order of input, the commit at lift, the settled value and the absence of unexpected cancellations. The [32 earlier strokes](../../sliders/README.md) still passed the 0.5 pt delivered landing and next-press checks at 15, 30 and 60 Hz.

XCTest supplied the original touch samples on iOS and iPadOS 27.3. Headless Playwright on macOS 27.3.1 used synthetic pointer events and the captured packet boundaries. The controller received the same initial state and ordered contacts within each appearance. These values cannot establish the exact pickup frame, deformation, hardware input delay or native browser gesture ownership. A reversal during the same contact and an immediate re-grip during recoil remain open.

## Reproduce

From a checkout with the site dependencies and Playwright browsers installed, run the commands below. Set `GLASSLOOM_WEB_PACKAGE` to the extracted `glassloom-web` folder to check the archive. Omit that variable to build the current package in a temporary directory. The third command exercises the older traces directly from source.

```sh
node site/scripts/replay-slider-returns.mjs
node site/scripts/replay-slider-returns.mjs --repeat
for engine in chromium firefox webkit; do
    node site/scripts/replay-control-input.mjs evidence/interaction/apple-27/sliders "$engine" --delivered-landings
done
```

The [three-engine consumer run](../../../../web/consumer.json) used the source package. Two independently generated preview ZIPs matched byte for byte. The archive had SHA-256 `46ddc3a77d3d3fa131665b12c3fed8e7f8336d229e95b33d57c56badc39b0c6e`. All 80 checksums matched and the extracted code matched the source package. Both slider sets ran against that extraction. The React starter installed from the local npm cache, built and passed the production checks in all three engines, including rendering with WebGPU and WebGL 2 in Chromium.

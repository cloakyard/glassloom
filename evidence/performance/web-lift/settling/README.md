# Web pressure near rest

The [shared controller](../../../../ports/web/spring.mjs) keeps animating
when a release is pending or either velocity or scaled displacement exceeds
the settling threshold. It evaluates the full norm near rest, where two
small components can still require a frame. A button also skips the decay
of an absent velocity or grip. The original pressure curve, lift on release
and threshold are unchanged.

On December 27, 2026, [paired replay](replay.mjs) against `fbc786f87`
matched **106,668 layer readings** exactly, including the sequence, tick,
lift and request for another tick. Across both rates, calls per 1,000
readings fell from 773.8 to 27.5 for `Math.hypot` and from 962.4 to
813.3 for `Math.exp`.

| Simulated rate | Scheduled ticks | Layer readings | Math.hypot before → after | Math.exp before → after |
| --- | ---: | ---: | ---: | ---: |
| 60 Hz | 28,033 | 37,955 | 27,787 → 1,333 | 34,977 → 29,566 |
| 120 Hz | 49,046 | 68,713 | 54,752 → 1,599 | 67,678 → 57,184 |
| Both | 77,079 | 106,668 | 82,539 → 2,932 (−96.4%) | 102,655 → 86,750 (−15.5%) |

The [recorded counts](counts.csv) include turns between ticks. All
15,905 avoided exponentials came from buttons, down 21.5% for that role.
The norm shortcut adds absolute values and a maximum. These counts measure
calls to the named functions only. They cannot predict elapsed time,
browser rendering, display latency or agreement with SwiftUI pixels.

## Inputs

The replay uses 688 archived XCTest contacts per rate in both appearances
on iPhone 17 and iPad (A16) simulators running iOS and iPadOS 27.3.

- The [earlier pressure replay](../README.md) supplies the same five tab
  studies (216 touches), 32 slider drags and eight switch presses. Each
  uses one pressure layer. The replay excludes lateral motion and bindings.
- The [button recordings](../../../interaction/apple-27/buttons/README.md)
  supply 432 presses in 288 sequences. A tick samples both the tint and
  the optical face while either moves. Repeated taps retain the preceding
  analytical state, including when no intervening tick occurred.

The first down sets the time origin. Input wins ties with display ticks.
Each event wakes the controller. The paired runs use the same event times
and schedule subsequent ticks independently from the returned motion flags.

## Reproduce

The Python command checks archived coverage and totals without Git history
or Node. The paired replay needs a checkout containing `fbc786f87` and uses
only Node built-ins. The recorded run used Node 26.15.1 on macOS 27.3.1
(26C91). Timing and floating-point details can vary across engines.

```sh
study=evidence/performance/web-lift/settling
python3 "$study/summary.py"
node --test ports/web/spring.test.mjs
node "$study/replay.mjs" | diff -u "$study/counts.csv" -
```

## Browser CPU time

The revised pressure calculations took less time in **48 of 48 paired rounds**. The table pools the [first](first.json) and [repeat](repeat.json) sessions. Each cell is the median elapsed time of 16 samples in that engine. Each sample replays 1,706,688 layer readings. Time saved is one minus the ratio of the two medians.

| Engine | Previous, ms | Revised, ms | Time saved |
| --- | ---: | ---: | ---: |
| Chromium 161.0.8219.4 | 140.3 | 120.5 | 14.1% |
| Firefox 162.0.1 | 160.0 | 143.0 | 10.6% |
| WebKit 27.2 | 131.0 | 106.0 | 19.1% |

The [timing script](../../../../site/scripts/test-lift-settling.mjs) loaded the spring modules from `fbc786f87` and `cdc8700ec`. It verified the full sequence of samples in each engine before timing. The timed loop constructed the pressure controllers and replayed the same contacts, accumulating lift values and signed tick counts to check scheduling. It used the engine’s unmodified math functions. Each engine warmed up for two pairs and then measured eight pairs, alternating the order each time. Each sample repeated the two rates together 16 times.

These headless trials ran on the same M2 Max using Playwright 1.66.1. They measure JavaScript work on recorded input. The loop excludes event dispatch, layout, painting, GPU work and physical display latency.

Recheck the recorded sessions using Node. For a fresh measurement install the site dependencies and Playwright browsers, then use a checkout containing both revisions.

```sh
study=evidence/performance/web-lift/settling
node site/scripts/test-lift-settling.mjs --check-recorded "$study/first.json"
node site/scripts/test-lift-settling.mjs --check-recorded "$study/repeat.json"
node site/scripts/test-lift-settling.mjs --time > target/lift-timing.json
```

## Packaged build

The [consumer check](../../../web/consumer.json) recorded `glassloom-87512a4c227d8a88` in Chromium, Firefox and WebKit. Only the module version changed in that report. Two independent builds of `Glassloom-Web-dev-5741f947bbee.zip` matched byte for byte. The archive’s SHA-256 was `5741f947bbee7300859b6cfce9fabb87ed80d321cb1f56942cf538e941658697`. All 80 checksums passed after extraction.

The extracted modules and assets matched the source build. Both [slider return recordings](../../../interaction/apple-27/slider-returns-0.3/web/README.md) and the 60 and 120 Hz re-grip replays passed in all three engines. The generated React 19 starter built with TypeScript 7.1.2 and Vite 8.4.6. Chromium exercised WebGPU, WebGL 2 and solid fallback. Firefox and WebKit exercised solid fallback in the React glass test. These are headless desktop checks. Physical touch and mobile GPU recovery still need testing.

After [building the preview](../../../../docs/integration.md#run-the-web-preview), set `GLASSLOOM_WEB_PACKAGE` to the absolute path of the extracted glassloom-web directory. From the checkout run the following.

```sh
node site/scripts/replay-slider-returns.mjs
node site/scripts/replay-slider-returns.mjs --repeat
node site/scripts/replay-slider-returns.mjs --retaps
node site/scripts/test-react-consumer.mjs
```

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

# Independent rapid button taps

These four recordings repeat the [earlier protocol](../) for SwiftUI
`.glass` buttons on fresh simulators. The model parameters were fixed
before these widths were used for scoring. Xcode 27.3 (27C47) ran XCTest simulated touch on
an iPhone 17 and an iPad A16 in portrait on iOS and iPadOS 27.3 (24C64).
Both appearances used standard motion, contrast and transparency.

XCTest tapped Go, Soundings and Save selected locations. Each button
received one single, one double and one triple tap, with an 850 ms pause
after each sequence. All 72 contacts activated once.

| Run | Press readings | Of those, second or third taps | Release readings |
| --- | ---: | ---: | ---: |
| [Phone light](phone-light.json) | 53 | 21 | 207 |
| [Phone dark](phone-dark.json) | 51 | 21 | 207 |
| [Tablet light](tablet-light.json) | 53 | 21 | 208 |
| [Tablet dark](tablet-dark.json) | 47 | 19 | 204 |

`down` and `up` measure delivery in milliseconds from each sequence's
first down. Contacts lasted 48.075–87.040 ms. The 36 gaps within sequences
lasted 1.092–2.096 ms. Each `press` or `release` pair gives elapsed
milliseconds from its phase start and visible width in points. The movies
yielded 1,030 stamped readings. No stamp fell inside an interrupted
release. Empty arrays preserve those gaps. Intermediate motion, longer
pauses between presses and physical touch remain unverified.

## Repeat

Use the fixture and measurement scripts from `1dbe513f`. The local
capture wrapper changed output folders, build parallelism and simulator
cleanup timing. It used the original app and XCTest sources.

```sh
scripts/compare-touch --retaps iPhone
scripts/compare-touch --retaps iPad
```

Set `phone` and `tablet` to the two printed run directories and measure
their movies alongside the raw contacts.

```sh
out=$(mktemp -d)
for mode in light dark; do
  python3 scripts/measure-button-press.py --retaps "$phone/$mode" > "$out/phone-$mode.json"
  python3 scripts/measure-button-press.py --retaps "$tablet/$mode" > "$out/tablet-$mode.json"
done
```

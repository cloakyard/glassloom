# Scrolling under a glass button

On December 27, 2026 a focused 2× window on an Apple M2 Max replayed local macOS wheel events. Both appearances used macOS 27.3.1 (26C91), Xcode 27.3 (27C47) and the same SwiftUI reference. The underlying picture moves one point per event. The button stays fixed. This tests backdrop delivery, including reversals and periods without input. It does not measure button press latency.

## Continuous movement

Four trials per appearance ran each schedule in [forward](button/results.json) and [reverse](button-reverse/results.json) order. A trial went 48 steps out and 48 steps back. All 48 returned correctly. Neither the [first audit](button/order.json) nor the [second](button-reverse/order.json) found a regression, ambiguous Metal ordering or missing presentation callback.

| Order | Schedule | Window steps | Window median, ms | Window p95, ms | Metal steps | Metal p95, ms | Submissions |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Forward | SwiftUI | 757/768 | 17.771 | 23.658 | — | — | — |
| Forward | Standard GPUI | 768/768 | 26.315 | 33.433 | 768/768 | 40.211 | 2,762 |
| Forward | Input hint | 768/768 | 15.297 | 20.716 | 768/768 | 28.471 | 768 |
| Reverse | SwiftUI | 754/768 | 17.607 | 23.704 | — | — | — |
| Reverse | Standard GPUI | 768/768 | 27.923 | 33.838 | 768/768 | 40.526 | 2,794 |
| Reverse | Input hint | 767/768 | 14.776 | 20.640 | 768/768 | 27.997 | 768 |

The input hint used 1,536 submissions to present all 1,536 steps. The [previous comparison](../ordered-input/README.md) took 3,487 submissions. The [matched 24-control study](../../../performance/metal/ordered-repeats/README.md) isolates the cost of repeating the final image.

The window stream measured a lower p95 for the input hint than for SwiftUI in both orders. Metal reported all the Glassloom positions, including the one absent from the window recording. The two clocks sample different stages. There is no comparable Metal trace for SwiftUI here, and neither clock measures physical panel response.

## Input after a pause

Each isolated process ran 384 wheel changes at a requested 60 or 120 Hz. Nine short sequences followed, each after at least two seconds without input. There was one single event and two pairs at each minimum spacing of 0, 25, 50 and 100 ms. The 0 ms condition still uses separate display callbacks. Each build has 36 sequences across both appearances and rates. Settling time starts at the **last** event of each sequence. A pair can lose an intermediate image and still settle correctly.

| Trial | Schedule | Settled | Window median, ms | Window p95, ms | Metal median, ms | Metal p95, ms | Short sequence submissions |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Standard guard](pulses/results.json) | SwiftUI | 36/36 | 27.849 | 33.141 | — | — | — |
| Standard guard | Input hint | 36/36 | 16.425 | 31.480 | 29.056 | 65.792 | 170 |
| [Earlier retry](fast-pulses/results.json) | SwiftUI | 36/36 | 25.340 | 33.386 | — | — | — |
| Earlier retry | Input hint | 36/36 | 19.791 | 32.829 | 32.475 | 57.472 | 225 |

With the standard guard, the window stream saw all 32 intermediate positions, seven after dispatch of the following event. Metal reported only 16, three of them late. The earlier retry increased that count to 23, nine late. All four single events reached the display in each trial. No recorded ordering reversed.

**Keep the standard guard.** In each set, the first submission of 12 final positions was skipped. Bypassing the guard on a zero callback reduced the median time to the next encode from 22.148 to 4.147 ms and median recovery from 64.072 to 55.699 ms. But six of those positions then needed three or four attempts. Total pulse work increased, median settling time across all 36 rose and the slowest Metal result grew from 65.807 to 70.580 ms. During the preceding sweeps Metal displayed 1,536/1,536 positions with the standard guard and 1,534/1,536 with the earlier retry. The first step was absent at 120 Hz in both appearances of that second run. One run per condition cannot attribute that difference to the change. Check the [individual attempts and sweep counts](comparison.json) before revisiting the policy.

## Reproduce

The optimized 0.3.0-dev.1 input probe used the same source and settings as the [paired wheel comparison](../../../performance/metal/ordered-repeats/README.md), including the production changes from `7edf099de`. Its SHA-256 was `54f60d7a538e59ca18998f671fdac8d40247a2ee66e87a734ad9d12e7f20e433`. In a separate checkout the [experimental patch](fast-retry.patch) was applied before preparation and rebuild. That binary had SHA-256 `a4d62cd2ec4c7633e441ea0fc78932a43b257e9c6fdbeb5029f9fd902ceb8b80`. The experiment has no effect on the normal build.

Use absolute paths for both probe variables. Leave the Mac idle while each foreground recording runs.

```sh
./scripts/compare-button --presentation "$PROBE"
./scripts/compare-button --presentation --reverse "$PROBE"
./scripts/compare-button --isolated --pulses --ordered "$PROBE"
./scripts/compare-button --isolated --pulses --ordered "$EXPERIMENT"
```

To regrade the [saved crops and timing records](comparison.json), run from the repository root with the measurement Python environment.

```sh
study=evidence/interaction/apple-27/confirmed-input
for app in button button-reverse; do
    python3 scripts/verify-button-presentation.py "$study/$app" --check-recorded
    python3 scripts/button_order.py "$study/$app" --queue-only --check-recorded
done
for app in pulses fast-pulses; do
    python3 scripts/verify-button-presentation.py "$study/$app" --pulses --ordered --check-recorded
done
python3 "$study/review.py" | diff -u "$study/comparison.json" -
```

# Touch tab motion on 27.3

The [moving rim study](return/README.md) checks whether the glass keeps moving after the selection stops. It measures early and late release frames separately and includes the native inputs for both Rust revisions.

The [paused sweep study](span/README.md) checks how the rim contracts after the finger stops. It compares independent edge readings with automatic fits on the same SwiftUI recordings and follows the Rust model through changes in label width.

The [trajectory study](trajectory/README.md) compares the center and both edges across 14 release gestures. The landing player can now switch between complete GPUI and Web traces on the same SwiftUI frames.

The [clearance study](clearance/README.md) tests a common touch rim across unequal tabs and separate horizontal and vertical returns on fresh simulator recordings. The review keeps the same movie frame selected when switching axes.

The [flick study](flick/README.md) compares Web and Rust release geometry on the same 56 SwiftUI frames. It includes a replay of the delivered contacts and the remaining height deficit on iPad.

The [height study](vertical/README.md) follows the top and bottom of the released lens across 56 marked frames. It includes flicks, fast sweeps and holds in both directions and appearances, including frames without a horizontal fit.

The [settling study](settling/README.md) compares both edges of the glass after a hold, a sweep and a change of direction. It includes fresh iOS and iPadOS 27.3 recordings and mixed touch and mouse checks.

The [unequal tab study](shoulders/README.md) follows the rim as the selection changes width at release. The [queued selection probe](../../touch/macos/pending-selection/README.md) covers repeated taps and drags across GPUI renders for switches and pickers.

The [moving release study](release/README.md) compares the Web and Rust responses to a fast lift, a pause and a change of direction. It also records a width constraint at the outside edge and two incorrect optical fits.

The [delivery study](timing/README.md) tracks the moving selection when a press or lift waits in the browser queue. The [independent release comparison](landing/README.md) covers earlier changes after lifting from holds, sweeps and reversals. See the [earlier turn study](turns/README.md) for uneven labels, changes of direction during the switch and the first frames after lift.

XCTest drove SwiftUI in both appearances on iPhone 17 at 3× and iPad (A16) at 2×, using iOS and iPadOS 27.3 simulators (24C64). These repeat recordings were reserved for validation. WebKit 27.2 replayed the contact packets on macOS 27.3.1. The table shows mean absolute horizontal errors in points.

| Recording | Matched samples | Center before → after | Width before → after |
| --- | ---: | ---: | ---: |
| [iPhone press](iPhone-press.json) | 181 / 183 | 5.08 → 3.68 | 1.45 → 1.45 |
| [iPad press](iPad-press.json) | 179 / 180 | 5.95 → 3.79 | 2.97 → 2.97 |
| [iPhone drag](iPhone-drag.json) | 643 / 726 | 4.41 → 2.58 | 4.81 → 1.93 |
| [iPad drag](iPad-drag.json) | 496 / 637 | 4.55 → 3.07 | 6.05 → 3.20 |

**Press.** The [rim fit](../../../../scripts/measure-tab-press.py) pairs the four held switches per appearance by clock stamp. The change from `54b16221` to `6dc40da1` lets the trailing shoulder shift the optical center as it contracts. On two-slot switches the first 100 ms still averaged 13.08 pt of center error on iPhone and 20.79 pt on iPad. Positive `centerBias` means Web led SwiftUI along the direction of travel. The mean iPhone bias grew from +2.29 to +3.08 pt despite lower absolute error.

**Drag.** The change from `6dc40da1` to `75652944` lets the lens widen in both directions and trail the finger farther during fast strokes. The [moving comparison](../../../../scripts/measure-tab-drag.py) uses ten full sweeps per appearance at 140, 240, 360 and 520 pt/s. It scores the first frame matching exactly one delivered coordinate within one device pixel. Totals count delivered moves. Repeated frames, unreadable rims and ambiguous positions cannot add samples. On the fastest forward stroke Web still led by 7.09 pt on iPhone and 8.80 pt on iPad.

The [packaged replay](../../../../site/scripts/replay-tab-input.mjs) on `75652944` matched all 116 selections and 92 change callbacks in each of Chromium 161, Firefox 162 and WebKit 27.2. All changes waited for lift. The iPad capture wrapper stopped after both test suites passed. Both complete movies and all 58 gesture logs were recovered for offline replay. Simulator scheduling and dropped frames affect these measurements. Physical touch, pointer input, vertical deformation and display latency remain unverified here.

Follow the [tab study](../../../../docs/integration.md#compare-tab-motion-on-mac) for press comparisons. For drag, use the same recording and replay script with each build. Save the two traces separately.

```sh
node site/scripts/replay-tab-input.mjs "$recording" webkit "$trace" --drag
python3 scripts/measure-tab-drag.py "$recording" "$before" "$after" --json "$result"
```

## Replaying releases on 0.3

Button plates and the three layers of a tab lens now calculate the time
they will reach rest once per release. A cancelled grip starts at the
visible height with no remaining velocity. An accepted button tap can
still compress below rest. Tab layers stop at the first crossing. A short
tap can start its return between display ticks.

[Five recorded contact studies](release-replay.json) exercise returns,
flicks, unequal spans, clearance and trajectory. All 1,944 readings from
216 gestures produced identical center, width, height, left and top in
the builds before and after the change. These are samples of the GPUI
optical bounds on the input clock. Display timing, rendered color and
how closely each position follows SwiftUI remain separate questions.

Run the same comparison from a prepared checkout on macOS with both
commits available. The script instruments temporary archives.

```sh
./scripts/prepare
python3 scripts/check-tab-releases e50f3d1ad 7489e0264
```

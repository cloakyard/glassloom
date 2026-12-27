# Tab motion on desktop

**A desktop application can opt into the touch response for mouse and trackpad presses.** In the Rust model, the same inputs on that setting and on direct touch produced identical optical bounds at 2,711 observations across 248 archived gestures. The [recorded results](bounds.json) cover presses, unequal widths, rapid turns, flicks, pauses and landings.

## Try it

From a [prepared 0.3 checkout](../../../../docs/integration.md#try-glassloom-03), run Atlas on macOS.

```sh
cargo run --locked -p glassloom --example atlas -- --touch-motion
```

Hold Notes, move over Weather, reverse over Route and lift. Watch the lens stretch and the plate move while the journal remains visible until release. Try the same movement with `--pointer-motion`. With no flag, each new press uses its input device’s response.

In an application, call `.tab_motion(GlassTabMotion::Touch)` on [`GlassTabView`](../../../../crates/glassloom/src/navigation.rs). Both the flat control and the sectioned dock support this setting. Use `Pointer` for direct tracking and compact feedback on every device or `Automatic` for the default behavior. The physical input still owns the press, cancellation and hit test. The profile is fixed when the gesture begins. Reduce Motion and an explicit zero duration take priority. A custom `tab_lens` overrides the automatic optical sizing.

## Native comparison

The [SwiftUI turn recording](../../apple-27/tabs/turns/README.md) used XCTest on iPhone 17 and iPad A16 simulators, iOS and iPadOS 27.3 (24C64), in both appearances. A Mac running macOS 27.3.1 replayed the delivered coordinates and input times as mouse events in the Rust model. Both columns below measure mean absolute error in points against the same matched native touch frames. The automatic mouse response targets a different input device.

| Phase | Matched frames | Center, automatic mouse | Center, touch motion | Width, automatic mouse | Width, touch motion |
| --- | ---: | ---: | ---: | ---: | ---: |
| Press | 138 | 19.046 | 8.017 | 7.192 | 2.999 |
| Drag | 443 | 36.580 | 5.443 | 25.135 | 6.441 |
| Release | 186 | 3.875 | 1.865 | 18.972 | 3.962 |

The 32 turn gestures supply 767 measured frames. The five [release studies](../../apple-27/tabs/release-replay.json) supply another 216 gestures and 1,944 comparisons between the two Rust input paths. Those five sets of bounds retained their prior hashes. They do not add native frame comparisons.

## Repeat

The [replay](replay.py) builds a temporary copy of the current sources and adapts the [archived recorder](../../apple-27/tabs/trajectory/gpui/replay.rs) in that copy. It requires matching in-slot hit positions and compares all five recorded geometry values. The [turn grader](../../../../scripts/check-tab-releases) checks the device, appearance, gesture, phase, packet and delivery time of each native observation.

```sh
cargo test --locked -p glassloom --lib --tests
python3 evidence/interaction/convergence/desktop/replay.py > target/tab-motion.json
diff -u evidence/interaction/convergence/desktop/bounds.json target/tab-motion.json
```

The [motion tests](../../../../crates/glassloom/src/navigation/lens.rs) exercise reversal, a second press before the first host paint, simulated clipping, cancellation, a mid-gesture setting change and zero-duration feedback. The [consumer test](../../../../crates/glassloom/tests/api_dev.rs) checks selection and layout. This run covers model geometry on macOS. Physical mouse, trackpad and touch input, frame presentation, pixels, system focus, screen readers and Windows and Linux runtime behavior remain open.

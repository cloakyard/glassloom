# Wake the display queue on input

The Mac probe displayed all 480 measured wheel changes in order. With a 120 Hz request the two runs delivered **118.02 and 119.00 distinct updates per second**. The [earlier queued layer experiment](../layer-reuse/queued/README.md) delivered 59.50 and 60.00. **Every update still took longer than one requested refresh period to display.** A steady stream of new images can still lag behind the input.

| Order | Hz requested | Updates/s | Displayed/s | Submissions | Enqueue to handler p95, ms | Update to display p95, ms | Enqueue to display p95, ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Forward](forward/results.json) | 60 | 59.99 | 60.00 | 238 | 0.191 | 28.879 | 29.045 |
| Forward | 120 | 119.10 | 119.00 | 238 | 9.761 | 40.548 | 48.878 |
| [Reverse](reverse/results.json) | 120 | 118.13 | 118.02 | 237 | 10.326 | 40.516 | 55.839 |
| Reverse | 60 | 60.04 | 60.00 | 238 | 0.204 | 28.196 | 28.231 |

Each focused window received 24 warm-up events and 120 measured local wheel events. All 144 requests were accepted. The active link stayed live with no new links, disposals or layer callbacks. The four windows submitted 951 drawables including repeats, down from 1,435 in the earlier experiment. None submitted a drawable during the final idle second.

A change wakes the existing display queue. When the draw succeeds the scheduler keeps room for subsequent input by limiting repeats. The probe advances on display ticks and skips expired deadlines. The comparison spans separate sessions. It tests the Mac scheduling path for 24 independent lenses, without measuring physical wheel latency, panel scanout or SwiftUI performance. See the [button and slider comparisons](../../../interaction/apple-27/ordered-input/README.md) for independent window captures.

## Reproduce

These measurements used the 0.3.0-dev.1 probe at `da3aa76d1` on December 27, 2026. The M2 Max ran macOS 27.3.1 (26C91) with Metal driver 363.5.5, a 3456 × 2234 display at 2×, a 1920 × 1080 drawable, Aqua, standard pacing and three drawables. The release probe SHA-256 was `dd26ece7d9297e742dfe63b2cf71fdd40bcf8bf27dd446a584c70b33882c3ce7`.

To check the archived traces without opening any windows, run the following from the repository root.

```sh
for order in forward reverse; do
    d=evidence/performance/metal/ordered-input/$order
    python3 scripts/check-layer-reuse.py "$d/ordered-60.json" "$d/ordered-120.json" --ordered --check-recorded "$d/results.json"
done
```

For a fresh comparison, [build the Mac probe](../../../../docs/integration.md#run-the-metal-study) and keep the window in front through both runs.

```sh
probe="${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
python3 scripts/check-layer-reuse.py target/w1/60.json target/w1/120.json --ordered --capture "$probe" --output target/w1/results.json
python3 scripts/check-layer-reuse.py target/w2/60.json target/w2/120.json --ordered --reverse --capture "$probe" --output target/w2/results.json
```

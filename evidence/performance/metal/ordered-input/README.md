# Wake the display queue on input

The Mac preview keeps button, slider and wheel changes on the existing Metal queue. It can wait for an input frame before advancing animation-only work. It still runs application callbacks on time. This matters when a callback schedules the next input.

Across [two passes](callbacks/forward/results.json) in both launch orders, **960/960 measured changes appeared in order**, with 119–120 distinct images per second at 120 Hz. All four windows in each pass were idle during their last second. The final pass also checked that a request made from inside the first warm-up callback was declined.

| Build | Order | Requested Hz | Updates/s | Displayed/s | Submissions | Update to display p95, ms | Enqueue to display p95, ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `34bf4dfa7` | [Forward](callbacks/forward/results.json) | 60 | 59.99 | 60.00 | 236 | 28.146 | 28.324 |
| `34bf4dfa7` | [Forward](callbacks/forward/results.json) | 120 | 120.02 | 120.00 | 236 | 40.478 | 48.807 |
| `34bf4dfa7` | [Reverse](callbacks/reverse/results.json) | 120 | 118.80 | 119.00 | 236 | 40.424 | 48.846 |
| `34bf4dfa7` | [Reverse](callbacks/reverse/results.json) | 60 | 59.96 | 60.00 | 236 | 29.018 | 29.105 |
| `9f54b08f9` | [Forward](reentry/forward/results.json) | 60 | 59.95 | 60.00 | 236 | 28.933 | 29.047 |
| `9f54b08f9` | [Forward](reentry/forward/results.json) | 120 | 119.99 | 120.00 | 236 | 40.425 | 48.753 |
| `9f54b08f9` | [Reverse](reentry/reverse/results.json) | 120 | 120.09 | 120.00 | 236 | 40.477 | 48.795 |
| `9f54b08f9` | [Reverse](reentry/reverse/results.json) | 60 | 59.99 | 60.00 | 236 | 27.481 | 27.558 |

These results measure delivery and delay separately. Even at 120 displayed changes per second, the p95 time from update to display remained above 40 ms. All 960 changes took longer than one requested refresh period. Each four-window pass used 944 submissions including repeats. No measured drawables were skipped or missing.

## Why a full sequence can still feel slow

An [intermediate build](held-callbacks/forward/results.json) at `375966f1f` held all callbacks for up to two ticks while waiting for confirmation. The wheel fixture schedules its next input in `on_next_frame`. Delaying this callback cut **three of four** runs to 40 displayed changes per second, even though each delivered 120/120 measured positions. Only the [reverse 120 Hz trial](held-callbacks/reverse/results.json) retained its cadence. The new check measures both the rate of updates and the rate of distinct displayed images. A 95% floor detects this regression in the archived comparison. It is a local regression threshold, separate from the release latency budget.

The fix keeps each batch of explicit callbacks in order. Pure animation notifications can wait until the drawable presents or the two-tick limit expires. A new input or dirty scene can run immediately. The separate two-repeat limit affects only speculative resubmission of the same scene. Neither guard blocks required presentation.

## First experiment with repeats alone

The first Mac probe displayed all 480 measured wheel changes in order. With a 120 Hz request the two runs delivered **118.02 and 119.00 distinct updates per second**. The [earlier queued layer experiment](../layer-reuse/queued/README.md) delivered 59.50 and 60.00. **Every update still took longer than one requested refresh period to display.** A steady stream of new images can still lag behind the input.

| Order | Hz requested | Updates/s | Displayed/s | Submissions | Enqueue to handler p95, ms | Update to display p95, ms | Enqueue to display p95, ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Forward](forward/results.json) | 60 | 59.99 | 60.00 | 238 | 0.191 | 28.879 | 29.045 |
| Forward | 120 | 119.10 | 119.00 | 238 | 9.761 | 40.548 | 48.878 |
| [Reverse](reverse/results.json) | 120 | 118.13 | 118.02 | 237 | 10.326 | 40.516 | 55.839 |
| Reverse | 60 | 60.04 | 60.00 | 238 | 0.204 | 28.196 | 28.231 |

Each focused window received 24 warm-up events and 120 measured local wheel events. All 144 requests were accepted. The active link stayed live with no new links, disposals or layer callbacks. The four windows submitted 951 drawables including repeats, down from 1,435 in the earlier experiment. None submitted a drawable during the final idle second.

A change wakes the existing display queue. When the draw succeeds the scheduler keeps room for subsequent input by limiting repeats. The probe advances on display ticks and skips expired deadlines. The comparison spans separate sessions. It tests the Mac scheduling path for 24 independent lenses, without measuring physical wheel latency, panel scanout or SwiftUI performance. See the [button and slider comparisons](../../../interaction/apple-27/ordered-input/README.md) for independent window captures.

## Reproduce

All measurements used the 0.3.0-dev.1 probe on December 27, 2026. The M2 Max ran macOS 27.3.1 (26C91) with Metal driver 363.5.5, a 3456 × 2234 display at 2×, a 1920 × 1080 drawable, Aqua, standard pacing and three drawables. SHA-256 digests identify the optimized probe binaries.

- `9f54b08f9` with reentry guard · `39e062b406a2d87cdce7b805e94cf4246f10a1cd3ab5d80a468cf89b61f872c9`
- `34bf4dfa7` with explicit callbacks · `2f6ebbc635c15f72fd5dc5954a36dad8467535bd7ac9eaab9871f2899b85d64e`
- `375966f1f` with delayed callbacks · `b81ff23ac96cf832c816712175a7cf63ac10e2a4044cdabd8fcd4b28c16a3a83`
- `da3aa76d1` with repeat suppression alone · `dd26ece7d9297e742dfe63b2cf71fdd40bcf8bf27dd446a584c70b33882c3ce7`.

To check the archived traces without opening any windows, run the following from the repository root.

```sh
for order in forward reverse; do
    for pass in . callbacks reentry held-callbacks; do
        d=evidence/performance/metal/ordered-input/$pass/$order
        set -- --min-rate-percent 95
        if [ "$pass" = held-callbacks ]; then set --; fi
        python3 scripts/check-layer-reuse.py "$d/ordered-60.json" "$d/ordered-120.json" --ordered "$@" --check-recorded "$d/results.json"
    done
done
```

For a fresh comparison, [build the Mac probe](../../../../docs/integration.md#run-the-metal-study) and keep the window in front through both runs.

```sh
probe="${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
python3 scripts/check-layer-reuse.py target/w1/60.json target/w1/120.json --ordered --min-rate-percent 95 --capture "$probe" --output target/w1/results.json
python3 scripts/check-layer-reuse.py target/w2/60.json target/w2/120.json --ordered --min-rate-percent 95 --reverse --capture "$probe" --output target/w2/results.json
```

## GPU execution of a single capsule

The [six GPU timing trials](gpu.txt) used the same optimized `9f54b08f9` binary. Each launch discarded 20 warm-up command buffers and timed the next 120. The three glass runs had median GPU times of 0.858–0.909 ms and p95 of 1.376–1.498 ms. The backdrop alone took 0.709–0.720 ms at the median. These timestamps exclude scheduling, display and input. They cannot establish a SwiftUI performance advantage or satisfy the end-to-end frame budget.

```sh
python3 scripts/measure.py "${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
```

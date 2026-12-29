# Late touch moves on a swipe row

The [earlier lift fix](../late-lift/README.md) kept a queued release from rewinding the spring. A queued move could still change the target retroactively. A full swipe could also shift the face when it armed or disarmed the command. The [Web controller](../../../../ports/web/swipe.mjs) now lets the prior target own the interval up to the last painted frame. The original finger timestamp still determines whether the user paused.

## Results

The [browser test](../../../../site/scripts/test-swipe-late-move.mjs) measured the difference between the position painted at 100 ms and the start of the release animation when a late move arrived between them. Each entry is the largest absolute displacement in CSS pixels.

| Gesture | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Continue the pull | 15.383 | 0 |
| Reverse the pull | 13.237 | 0 |
| Arm and commit the outside action | 59.033 | 0 |
| Arm and disarm within a coalesced packet | 46.757 | 0 |
| **Cases passing all checks** | **0/192** | **192/192** |

At 48 ms into an immediate release the largest difference between on-time and late input fell from 74.086 CSS px to zero. Waiting one more frame before release also gave identical launch positions, down from a peak difference of 70.697 CSS px. Both builds dispatched exactly 288 expected actions across 1,152 releases. All reversals left the command uncommitted. A second run of the revised build produced byte-identical records.

## Reproduce

Install the [browser dependencies](../../../../docs/agent-inspection.md#first-replay). From the repository root with `PACKAGE_DIR` pointing at an extracted preview, run

```sh
node site/scripts/test-swipe-late-move.mjs "$PACKAGE_DIR"/glassloom-*
```

Append `--baseline` to record earlier discrepancies. Missing animations, an unread packet, a wrong destination or an unexpected command still stop that run.

Each case uses a 360 CSS px row with one or two actions, on either edge and in both reading directions. The first four moves arrive at 10, 30, 50 and 60 ms. After painting at 100 ms, the test delivers the next move with its timestamp set to 100 ms or 70 ms. For the disarm case, one packet contains three positions at 100 ms or at 70, 80 and 90 ms. The test samples the button bounds before and after this event, then pauses the real row and tray animations at launch, 48 ms and the end.

- `timely` and `late` release immediately. The `change` field catches a shift during the event itself. The `jump` field measures the distance between the last paint and launch.
- `next` and `lateNext` release after one more frame. The `discrepancy` field reports the largest difference in the paired measurements across both release schedules. Continuity and agreement each require a difference under 0.1 CSS px.
- `flick` and `held` release at 195 ms. The last move is 95 ms old in the on-time case and 105 or 125 ms old in the late case. The launch must still agree, but the held return must differ by more than one CSS px at 48 ms.

On December 29, 2026, Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 ran on macOS 27.3.1 with `glassloom-4c19128f4a2a2198` and `glassloom-8a1ff7961cdf4788`. Synthetic touch and controlled frame times at 60 and 120 Hz isolate event ordering. Physical touch latency, display timing and native motion fidelity remain separate checks.

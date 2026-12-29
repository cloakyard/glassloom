# Swipe motion when a lift arrives late

A finger can lift before the browser delivers its pointer event. While the lift waits, another animation frame can move the row. In the previous [Web swipe control](../../../../ports/web/swipe.mjs), the return animation started at the spring position for the earlier timestamp and the face jumped backward. The fix uses the latest painted time as a lower bound for sampling the spring. The original contact timestamp still decides whether the finger paused.

## Results

The [replay](../../../../site/scripts/test-swipe-late-lift.mjs) compared extracted preview `glassloom-89e6c7f95707ad2f` with Web build `glassloom-fc02c3341c1ba04b`. Each value below is the largest absolute difference in CSS pixels between the last visible row position and the start of its release animation when the event timestamp trailed the frame by 30 ms.

| Gesture | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Pull to reveal the tray | 11.786 | 0 |
| Pull back before releasing | 18.667 | 0 |
| Commit the full swipe | 39.867 | 0 |
| Cross the full swipe threshold and pull back | 30.374 | 0 |
| **Cases passing all checks** | **0/192** | **192/192** |

At 48 ms into the release, the largest difference between the on-time and delayed gestures fell from 37.417 CSS pixels to zero. A second run of the updated build produced byte-identical records. Both versions dispatched exactly 288 intended commands over 1,152 releases. No reversal dispatched a command.

## What the replay checks

Each case uses a 360 CSS pixel row and one or two actions, on both leading and trailing edges in both reading directions. The test schedules nine synthetic touch moves 20 ms apart and advances the component's frame callbacks at 60 or 120 Hz. It reads the actual button bounds before lift and pauses the browser's row and clip animations at the start, 48 ms and the end. Results use positive displacement toward the selected edge and round to 0.001 CSS pixels. The continuity tolerance is 0.1 CSS pixels.

Each record includes six releases of the same gesture.

- **timely** and **delayed** deliver a lift after painting the 200 ms frame, with event timestamps of 200 ms and 170 ms. The launch positions and moving frames must agree.
- **newer** and **nextFrame** use a 230 ms lift following a paint at 200 ms or 230 ms. The newer input must advance the row even when no frame painted at the lift time.
- **queued** and **held** release after painting at 283⅓ ms. The lift timestamps fall 83⅓ and 113⅓ ms after the last move, on either side of the 100 ms hold threshold. Both begin where the row was visible. Their paths must differ by more than one CSS pixel at 48 ms.

Each release checks the command, open state, tray availability, final position and cancellation of pending frame callbacks. The test ran December 29, 2026 on macOS 27.3.1 with Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. These are controlled frame schedules with normal motion enabled. They do not establish physical device latency, compositor frame pacing or SwiftUI timing parity. See the [paired gesture study](../paired/README.md) for the simulator comparison.

## Reproduce

Install the [browser dependencies](../../../../docs/agent-inspection.md#first-replay) and set `PACKAGE_DIR` to an extracted Web preview containing one versioned module directory. From the repository root run

```sh
node site/scripts/test-swipe-late-lift.mjs "$PACKAGE_DIR"/glassloom-*
```

Append `--baseline` to record discrepancies on a previous build. Incorrect callbacks, missing animations and wrong destinations still fail that run.

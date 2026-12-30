# What moved first after a three-second pause?

The window stream showed the first movement in **13 of 13** restarts. The display stream showed it in **12 of 13**. Metal returned a zero presentation timestamp for that position in all 13. A missing Metal timestamp alone cannot tell an agent whether a user missed the movement.

In the [120 Hz Chelsea run](live/reverse-chelsea-120.json), the window moved two pixels at 7.183 ms, matching step 73. The first changed display sample moved four pixels at 20.352 ms, matching step 74. That buffer arrived at 15.178 ms. Metal first reported a positive timestamp at 44.852 ms for step 76. The display stream went 33.33 ms between its last unchanged sample and that changed one, so it could have missed an intermediate frame.

## Timing

The first three times in the table are medians from enqueue of step 73. The last column is the median of per-run p95 times from the update handler to a positive Metal presentation. It excludes missing positions. See the [individual measurements and missing steps](live/results.json).

| Input rate | Runs | First window change | First display change | First positive Metal time | Positions with timestamps | Update p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 60 Hz | 7 | 7.999 ms | 12.956 ms | 54.096 ms | 833/840 | 20.733 ms |
| 120 Hz | 6 | 7.971 ms | 18.729 ms | 54.109 ms | 702/720 | 42.734 ms |

Every p95 exceeded its budget. The [second brickwork run at 60 Hz](live/reverse-brick-60.json) also submitted one draw 357 ms before the trace ended. The other 12 runs submitted none during the last second. Check for redraws from window activity before attributing it to animation. Keep the production presentation policy unchanged.

## Conditions and limits

The release probe ran on December 30, 2026 on an Apple M2 Max with macOS 27.3.1 (26C91), the internal 3456 × 2234 display at 2× and a maximum refresh rate of 120 Hz. Light appearance, normal contrast and transparency were enabled. A 1920 × 1080 window showed 24 circular buttons in three shared groups on a moving photograph with three drawables. AppKit received 144 ordered synthetic wheel positions including 24 warmups. Input paused for three seconds after step 72.

The [capture order](live/captures.json) covers coffee, brick, astronaut and Chelsea at 120 and 60 Hz, then the reverse order until an interruption. The probe lost focus during the reverse brick run at 120 Hz. That run and both reverse coffee runs are absent. The recorded prefix cannot establish a balanced comparison between input rates. The streams add work, other tests shared the Mac and neither stream measures physical scanout.

Two independent [ScreenCaptureKit streams](../../../../reference/WindowStream.inc) sample only the probe. One observes the window. The other filters the display to that window and requests a 704 × 16 px strip. Each keeps one row of 704 green-channel samples from 225 ms before to 180 ms after enqueue. Color conversion and registration may differ. A correlation of at least 0.8 between held rows rejects unrelated strips. Each stream then uses its own [stationary baseline and displacement tests](../wake/README.md#how-the-position-is-identified). A display buffer may arrive before scheduled presentation. Both times must follow the matching input.

## Replay

Run these commands from the repository root. The first command checks the exact interrupted sequence. Omitting the interruption flag requires all 16 trials. The [agent guide](../../../../docs/agent-inspection.md#check-window-movement-independently) explains the JSON fields.

```sh
d=evidence/performance/metal/paired-photo
python3 "$d/check.py" "$d/live" --interrupted-at reverse-brick-120.json
python3 "$d/test_photos.py"
python3 scripts/presentation_trace.py "$d/live/reverse-chelsea-120.json" --step 73
```

For a fresh study, use a 2× Mac with a 120 Hz display, existing screen recording access and no other foreground work. Leave the test window active. The probe requests no new access. Use a new output path.

```sh
./scripts/prepare
cargo build --locked --release --features presentation-trace --bin glassloom-probe
python3 "$d/check.py" target/photo-study --capture "${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
```

If the reverse pass loses focus, keep the original binary. Append `--resume-from target/photo-study` to the capture command with a fresh output directory. The checker verifies the binary hash, every completed trial and the launch order before opening another window. It copies only accepted trials and leaves the interrupted capture intact.

# What the Mac window showed after three seconds of rest

**All eight observed windows moved by one step before Metal reported a presentation.** Step 73 was the first input after a three-second pause. The moving photograph shifted by 2 px in every observed window. Metal returned zero for every attempt at step 73 in all 16 runs, including the eight without a capture stream. This explains why an agent should inspect both clocks before attributing a visible hitch to an absent receipt.

The candidate used a [single Core Animation transaction](candidate.patch) for the first ordinary draw after more than a second without an encode. It did not recover a positive receipt for that position. Without capture, the candidate lost three more measured positions according to Metal. **Keep production presentation unchanged.**

| Window stream | First draw policy | Step 73 in sampled pixels | Step 73 in Metal timestamps | Measured positions with timestamps | Median time to first positive timestamp |
| --- | --- | ---: | ---: | ---: | ---: |
| Off | Standard | Unobserved | 0/4 | 473/480 | 49.933 ms |
| Off | Transaction | Unobserved | 0/4 | 470/480 | 53.506 ms |
| On | Standard | 4/4 | 0/4 | 471/480 | 55.933 ms |
| On | Transaction | 4/4 | 0/4 | 472/480 | 49.940 ms |

The clock starts when AppKit queues step 73. With sampling on, the first changed window timestamp fell 7.596–15.663 ms later for the standard build and 7.033–11.580 ms later for the candidate. The first positive Metal timestamp in those runs belonged to step 74, 76 or 77. Both arms used the same sampling code. A window stream observes the window compositor and can affect timing. It cannot establish physical display time or what happened when sampling was off.

Across the [16 runs](live/results.json), all 384 warmup positions had timestamps. For the next 1,920 positions, 1,886 had timestamps. No window submitted work in its final idle second. The p95 from update to a positive Metal timestamp ranged from 19.487 to 27.407 ms at 60 Hz and 28.327 to 43.792 ms at 120 Hz. All exceeded their budgets. The two orders gave mixed results. The smaller sample delays do not replace Metal p95 in the release check.

## How the position is identified

The [observer](../../../../reference/WindowStream.inc) requests only the probe window. The trace keeps 704 green values on a row of the moving photograph from 225 ms before enqueue through 180 ms after. No target marker or overlay is added. The [agent report](../../../../scripts/presentation_trace.py) requires a stable hold across at least 120 ms, at least five identical samples and a final sample within 40 ms of enqueue. The stream can fall to 30 Hz during a long hold.

In a pilot, seven identical samples arrived over the final 220 ms. The [short-pause grader](../window-restart/README.md) required eight. Its absolute-error test also could not separate the closest one-pixel shifts on this backdrop with its original threefold margin. That study and its grade are unchanged. For this longer pause the new report compares all 17 integer shifts from zero through 16 over 688 values. Absolute and squared errors must independently choose the same shift. The runner-up must have more than twice the absolute error and more than three times the squared error. Odd shifts fail. A changed row that still matches zero displacement counts as stationary. The [reverse 120 Hz control](live/reverse-1920-sampled-120-before.json) had one such row. These checks were developed using this scene and still need independent photo trials.

## Setup and replay

Measurements on December 30, 2026 used macOS 27.3.1 (26C91), Apple M2 Max, Metal driver 363.5.5, Xcode 27.3 and the 3456 × 2234 built-in display at 2× with maximum refresh rate 120 Hz. The focused Aqua window used standard contrast and transparency and three synchronized drawables. Scripted ordered AppKit wheel events moved 24 lenses on a 1920 × 1080 shared surface. Each run issued 72 steps, paused, then issued 72 more. The observed gaps were 3029.67–3150.02 ms. Two exceeded five percent timer slack by less than 0.03 ms and remain flagged in the report. Launch order reversed on the second pass. Headless tests and builds shared the machine. No simulator or VM ran during capture.

Regrade and inspect the recorded probes without opening windows.

```sh
d=evidence/performance/metal/wake
python3 "$d/check.py" "$d/live" --check-recorded
python3 "$d/test_wake.py"
python3 scripts/presentation_trace.py "$d/live/reverse-1920-sampled-120-before.json" --step 73
```

For an [individual live capture](../../../../docs/agent-inspection.md#trace-a-metal-presentation), use a 2× Mac with a 120 Hz maximum refresh rate. To repeat the comparison, use a fresh scratch checkout. The patch applies only to the prepared GPUI tree in that checkout. Keep the probe active and use a new output directory.

```sh
set -eu
./scripts/prepare
d=evidence/performance/metal/wake
work=$(mktemp -d)
for version in before after
do
  if [ "$version" = after ]; then patch -p1 < "$d/candidate.patch"; fi
  cargo build --locked --release --features presentation-trace --bin glassloom-probe
  cp "${CARGO_TARGET_DIR:-target}/release/glassloom-probe" "$work/$version"
done
python3 "$d/check.py" "$work/live" --capture "$work/before" "$work/after"
```

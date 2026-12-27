# Queue the layer draws with the display clock

The [transaction experiment](../README.md) lost entire sequences when it kept the display link running. In a follow-up, the probe kept that same link and also queued the layer hint's drawable on the ordinary command buffer. That recovered every distinct scene, but the 120 Hz requests produced **only 59.5–60 updates per second**. Do not enable this combination in a consumer app.

Each run received 144 local wheel events and 144 layer callbacks with zero new links or disposals. One link was live at both ends. Each measured interval had all 120 updates appear in order, with zero skipped or missing callbacks. The last second of each window had no submissions. All 480 measured updates exceeded one requested refresh period.

| Order | Requested Hz | Updates/s | Displayed/s | Measured submissions | Update to display p95, ms | Wheel enqueue to display p95, ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Forward](forward/results.json) | 60 | 60.01 | 60.00 | 359 | 40.440 | 57.050 |
| Forward | 120 | 59.50 | 59.50 | 359 | 40.420 | 57.101 |
| [Reverse](reverse/results.json) | 120 | 60.00 | 60.00 | 358 | 40.430 | 57.080 |
| Reverse | 60 | 59.98 | 60.00 | 359 | 40.473 | 57.089 |

The probe advances on display ticks. A late tick skips elapsed deadlines without generating a burst. Check both the achieved update rate and the number of displayed scenes. Submissions include repeats of the final image while GPUI still treats the window as active.

## Reproduce

On December 27, 2026, the [release probe](../../../../../src/frame_study.rs) at `6901527d2` used the same M2 Max, 24 independent controls, 1920 × 1080 drawable, standard pacing, triple buffering and Aqua settings as the earlier transaction experiment. The binary SHA-256 was `5adb710eb39d8e65f4e343256b18f929093fd0839659785247e1acb5e007d01b`. The results include individual trace hashes.

```sh
for order in forward reverse; do
    d=evidence/performance/metal/layer-reuse/queued/$order
    python3 scripts/check-layer-reuse.py "$d/queued-60.json" "$d/queued-120.json" --queued --check-recorded "$d/results.json"
done
```

For a new foreground run, use the [Mac build instructions](../../../../../docs/integration.md#run-the-metal-study) and fresh output paths. The second command starts at 120 Hz.

```sh
probe="${CARGO_TARGET_DIR:-target}/release/glassloom-probe"
python3 scripts/check-layer-reuse.py target/q1/60.json target/q1/120.json --queued --capture "$probe" --output target/q1/results.json
python3 scripts/check-layer-reuse.py target/q2/60.json target/q2/120.json --queued --reverse --capture "$probe" --output target/q2/results.json
```

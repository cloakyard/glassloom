# Can a busy Metal animation benefit from waiting one callback?

**Keep the standard scheduler.** Waiting reduced slow drawable acquisitions in both trials. The median p95 from the first eligible callback to presentation improved by 1.514 ms in the [first trial](first/results.json) and worsened by 1.468 ms in the [repeat](repeat/results.json). Six of twelve matched windows were faster by this measure. All 2,880 measured updates took longer than one 8.33 ms period to appear. The end-to-end latency target stays open.

## What changed

The [display-start analysis](../startup-grace/display/README.md) associated long drawable waits with updates starting just after the previous encode. Both arms of this experiment used the same release probe, standard pacing, three synchronized drawables and a first update aligned to the display callback. Both recorded eligibility at the [animation producer](../../../../src/frame_study.rs) after its deadline check.

- **Observe** updates at the first eligible callback.
- **Relieve** waits for the next eligible callback when the window is at least one second old, the preceding two drawable waits were each at least 6 ms, and less than 1 ms has elapsed since encoding. The [probe](../../../../reference/FrameTrace.m) requires at least 12 positions between deferrals. It preserves the pending position and its deadline.

This is an opt-in experiment. Five of the twelve relief windows never deferred a position. In the first trial, the reverse opaque window improved by 11.570 ms from eligibility to presentation despite zero deferrals. Window-to-window variation can outweigh the change being tested.

## Conditions and results

Apple M2 Max, macOS 27.3.1 (26C91), built-in 3456 × 2234 display at 2× with a 120 Hz maximum, light appearance, normal contrast and transparency. GPUI animated a photograph without pointer or wheel input. Each trial ran three workloads with 24 controls in both policy orders, reversing workload order on the second pass. Independent glass and opaque controls used 1920 × 1080. Shared glass used 3840 × 2160, wider than the display. Results describe this Mac and scripted animation. Touch latency, wheel response and other displays remain untested here.

Each row covers six windows with 24 warmups and 120 measured positions each. Times are milliseconds. The p95 columns give the median of six window p95 values. **Update** starts at scene update. **Eligible** includes any hold since the first eligible callback. **Timeline** measures presentation against a fixed 120 Hz sequence starting at the first warmup update, so a slipped deadline still counts. **Final** gives median timeline lag at position 144.

| Trial | Policy | Update p95 | Eligible p95 | Timeline p95 | Final | Deferrals | Held time |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First | Observe | 42.314 | 42.314 | 61.043 | 61.042 | 0 | 0 |
| First | Relieve | 40.800 | 40.800 | 52.474 | 52.472 | 10 | 45.493 |
| Repeat | Observe | 39.105 | 39.106 | 40.800 | 53.296 | 0 | 0 |
| Repeat | Relieve | 40.573 | 40.574 | 48.332 | 48.330 | 9 | 38.800 |

| Trial | Policy | Waits ≥6 ms | Positions/s | Gaps >12.5 ms | Extra draws | Total GPU ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| First | Observe | 275 | 116.413 | 22 | 1 | 649.395 |
| First | Relieve | 99 | 116.572 | 21 | 0 | 614.078 |
| Repeat | Observe | 175 | 116.098 | 24 | 0 | 621.916 |
| Repeat | Relieve | 71 | 116.572 | 21 | 0 | 606.061 |

Wait counts use the first visible draw for each of 720 measured positions. Rates and gaps use 714 intervals between distinct presentations within windows. Total GPU time sums all draws including warmup and repeats. All positions appeared, every drawable had a positive presentation timestamp and there were no idle submissions. Identical draw workloads and a lower measured GPU time alone do not establish a rendering speedup.

## Reproduce

Run from the repository root. The [grader](../../../../scripts/animation_pressure.py) verifies trace hashes, order, workload, display conditions, callback decisions and recorded results. The [first](first/captures.json) and [repeat](repeat/captures.json) manifests identify the same executable.

```sh
python3 -m unittest discover -s scripts -p test_animation_pressure.py
pressure=evidence/performance/metal/animation-pressure
python3 scripts/animation_pressure.py "$pressure/repeat" --check-recorded --against "$pressure/first"
```

For fresh captures use a 120 Hz Mac with VMs and simulators closed. Keep each window in front without input. Use new output directories and preserve the ordinary display-start baseline separately. The pressure runner records both arms from one binary and keeps the synchronized drawable limit at three.

```sh
unset GLASS_BUTTON_DEFER_REPEATS
./scripts/prepare
cargo build --locked --release --features presentation-trace --bin glassloom-probe
probe=target/release/glassloom-probe
python3 scripts/startup_frames.py target/display-baseline --display-start --capture "$probe"
for trial in first repeat; do
  python3 scripts/animation_pressure.py "target/pressure-$trial" --capture "$probe"
done
```

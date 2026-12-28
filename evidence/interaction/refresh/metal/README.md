# Metal presentation on the M2 Max

On December 28, 2026, the release probe from `07a16bd79` ran [all 32 cases](results.json) on macOS 27.3.1 (26C91), Apple M2 Max, AGX driver 363.5.5, Aqua appearance, 2× scale and a 120 Hz built-in panel. This measures the renderer before the Aperture control changes. Each window warmed up for 24 updates, measured 120 updates and then spent one second idle. Independent, shared and opaque scenes used the default presentation policy. The 3840 × 2160 drawable is 384 pixels wider than the 3456 × 2234 panel. The window was clipped. The central lenses were visible.

| Target | Presented updates | GPU submissions | Idle submissions | Estimated missed refresh slots | Median of 16 window p95 latencies | Over budget |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 60 Hz | 1,920 | 1,995 | 0 | 5 | 20.78 ms | 1,920 |
| 120 Hz | 1,920 | 1,920 | 0 | 5 | 19.90 ms | 1,920 |

Every measured update reached presentation. Every one exceeded the 16.7 or 8.3 ms end-to-end target. The time between presentations and the time from update to presentation measure different things. The 75 extra submissions appeared at 60 Hz near the start of the measured sequence.

| 24 controls at 120 Hz | Independent GPU / presentation p95 | Shared GPU / presentation p95 | Opaque GPU / presentation p95 |
| --- | ---: | ---: | ---: |
| 1920 × 1080 | 0.60 / 40.58 ms | 1.25 / 37.17 ms | 0.14 / 37.46 ms |
| 3840 × 2160 | 1.27 / 19.90 ms | 1.41 / 19.91 ms | 0.92 / 19.90 ms |

Opaque draws also missed both budgets. These are single trials per configuration, with varying presentation delays even on the same display. They cannot establish a speedup over SwiftUI. Isolate redundant work from display timing, then repeat with a full 4K panel and input timestamps.

## Regrade

The first command verifies the saved traces. The second exits with status 1 until the performance criteria pass.

```sh
study=evidence/interaction/refresh/metal
python3 scripts/frame_study.py "$study" --check-recorded
python3 scripts/frame_study.py "$study" --check-recorded --require-budget
```

The original probe had SHA-256 `22d65fc32ac8d25093bf3626ea78b73b455c4a32dd4b8531c4a4f11b540f9936`. To collect a new set, use a quiet Mac and a new output folder.

```sh
./scripts/prepare
CARGO_INCREMENTAL=0 cargo build --locked --release --features presentation-trace
python3 scripts/frame_study.py target/metal-replay --capture target/release/glassloom-probe
```

# Repeating the spring benchmark in both device orders

Glassloom took less time than SwiftUI’s single-call update in **72 of 72
paired rounds** on December 27, 2026. Pooling 24 rounds for each target,
the median ratio of SwiftUI to Glassloom time was 6.44× on the iPhone
simulator, 6.57× on the iPad simulator and 12.77× on macOS.

The three timing columns give median nanoseconds per scalar position
and velocity pair. The last column takes the median after dividing the
SwiftUI update time by the Glassloom time within each round.

| Target | Session | Glassloom | SwiftUI update | SwiftUI queries | Paired ratio |
| --- | --- | ---: | ---: | ---: | ---: |
| iPhone | [quiet](quiet/iPhone/results.json) | 11.32 | 72.38 | 101.96 | 6.40× |
| iPhone | [repeat](repeat/iPhone/results.json) | 11.20 | 71.77 | 100.56 | 6.45× |
| iPad | [quiet](quiet/iPad/results.json) | 11.37 | 76.20 | 106.92 | 6.69× |
| iPad | [repeat](repeat/iPad/results.json) | 11.14 | 71.79 | 101.05 | 6.40× |
| macOS | [quiet](quiet/macOS/results.json) | 11.41 | 145.23 | 193.49 | 12.78× |
| macOS | [repeat](repeat/macOS/results.json) | 11.40 | 145.33 | 193.03 | 12.76× |

The [original study](../README.md) describes the inputs and timing loop.
Each session timed 3,809,280 samples per method on each target. The 2,480
distinct inputs and numerical outputs matched the original files byte for
byte. Glassloom’s largest absolute errors relative to SwiftUI were
3.37 × 10⁻⁷ pt and 1.01 × 10⁻⁵ pt/s.

## Conditions and limits

- Apple M2 Max, macOS 27.3.1 (26C91), Xcode 27.3 (27C47), Swift 6.4.4
  and Rust 1.101.0. Headless iPhone 18 Pro and iPad Pro 13-inch (M5)
  simulators ran iOS and iPadOS 27.3 (24C64).
- The benchmark ran at `28e02c9a5` with the spring source from `1f56969b6`.
  A preliminary run overlapped a Rust build and is excluded. Once the
  build finished, the first session (`quiet`) ran iPhone, iPad and Mac in
  that order. The second (`repeat`) reversed it. Each process ran the six
  solver orders twice.
- The one-minute load average on the shared Mac was still high, falling
  from 204.60 before the first run to 162.61 before the last. Two sessions
  cannot isolate the effect of device order or load.
- This CPU workload uses synthetic spring inputs. It measures neither touch
  response nor rendering speed. Both simulators use the Mac’s processor,
  so the results do not establish performance on mobile hardware.

## Reproduce

From the repository root on Apple silicon, use Xcode with the 27.3
simulator runtime. Set `PHONE` and `PAD` to the booted simulators’ UDIDs.
Choose an unused output path.

```sh
rustup target add aarch64-apple-ios-sim
out=target/spring-launch-order
python3 scripts/spring_bench.py "$out/quiet/iPhone" --capture --simulator "$PHONE"
python3 scripts/spring_bench.py "$out/quiet/iPad" --capture --simulator "$PAD"
python3 scripts/spring_bench.py "$out/quiet/macOS" --capture
python3 scripts/spring_bench.py "$out/repeat/macOS" --capture
python3 scripts/spring_bench.py "$out/repeat/iPad" --capture --simulator "$PAD"
python3 scripts/spring_bench.py "$out/repeat/iPhone" --capture --simulator "$PHONE"
```

Verify the six archived reports and recompute the pooled medians using
Python 3.10 or later without Xcode.

```sh
python3 - <<'PY'
import json, statistics, subprocess, sys
from pathlib import Path

base = Path("evidence/performance/springs")
for device in ("iPhone", "iPad", "macOS"):
    pairs = []
    for session in ("quiet", "repeat"):
        run = base / "launch-order" / session / device
        subprocess.run([sys.executable, "scripts/spring_bench.py", str(run),
                        "--check-recorded"], check=True)
        assert (run / "samples.txt.gz").read_bytes() == (base / device / "samples.txt.gz").read_bytes()
        for row in json.loads((run / "capture.json").read_text())["rounds"]:
            times = row["wall_ns"]
            pairs.append(times["swift_update"] / times["glassloom"])
    assert len(pairs) == 24 and min(pairs) > 1
    print(device, f"{statistics.median(pairs):.2f}×")
PY
```

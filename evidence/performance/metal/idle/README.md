# Keeping a Metal window ready after scrolling stops

A focused GPUI window can repeat its last scene for one second after input. This keeps a variable refresh display ready for movement. Redrawing 24 unchanged controls for that full second costs GPU time.

The revised [shared Metal scheduler](../../../../patches/glass_pacing.rs) retains the usual boost during continuous input. After 50 ms without input, or at startup, it asks Metal to confirm a repeat of the current scene. Once one reaches the screen, the renderer skips continuous redraws and allows one more refresh 850 ms after the first idle attempt, while the original boost is still active. No timer extends that interval. A pointer move that changes nothing preserves the receipt. A dirty draw, explicit presentation, resize or replacement layer still takes precedence. A late callback for another image cannot retire this one.

This change applies to standard Metal windows. The opt-in confirmed policy still checks each draw. A successful ordered input draw keeps its separate confirmation guard. On a two-drawable window an app requesting an ordered redraw in the same handler as a smooth slider now shares one queued wake. The last request still selects the guard. The [unit tests](../../../../patches/glass_pacing.rs) cover both request orders. The original wheel studies below use neither input hint.

The [ordered input follow-up](ordered/README.md) tested the same five pauses with an explicit input hint. One refresh 900 ms after the ordered draw restored all 24 missing positions after 1.5 seconds. Total measured GPU time rose 2.5%.

## After the last change

The [16 product runs](results.json) showed all 960 measured positions and all 192 warm-up positions per build, with no missing callbacks, ordering reversals or submissions in the final idle second. Each row below combines two layouts in both launch orders. GPU times are sums across four windows. Latency is the median of the four per-window p95 values from input enqueue to Metal presentation.

| Input | Build | Extra draws after display | GPU time on those draws, ms | All measured GPU time, ms | p95 latency, ms |
| --- | --- | ---: | ---: | ---: | ---: |
| 120 Hz | Before | 464 | 724.58 | 1,463.03 | 41.26 |
| 120 Hz | Final | 29 | 44.88 | 793.81 | 37.42 |
| 60 Hz | Before | 463 | 707.43 | 2,204.05 | 41.63 |
| 60 Hz | Final | 30 | 45.22 | 1,518.02 | 41.60 |

Only draws encoded **after** Metal first displayed position 144 count as extra work in the first two result columns. Those submissions fell from 927 to 59, with **93.7% less GPU time** (1,432.01 to 90.09 ms). All measured GPU time, including active motion and redraws, fell **37.0%** (3,667.08 to 2,311.83 ms). The median last encode moved from 1,000.19 to 908.20 ms after the final handler. The long quiet interval before the last refresh accounts for most of the savings.

The large 120 Hz latency improvement came from the two independent 1080p trials. The shared 4K trials stayed close to 37.4 ms and were marginally slower. All 16 windows exceeded the latency budget. These timings do not show a general improvement in active frame rate or establish device energy savings.

## Resuming after a pause

The [first candidate](early/README.md) removed continuous idle work but also lost 17 positions after a 1.5 s pause. The first change took a median of 70.69 ms after that delay. Keeping one late refresh in the existing interval restored the first position in **40 of 40 returns** on this Mac. Both builds in the [new paired comparison](resumes/results.json) displayed all 960 measured positions each.

| Hold | First movement before, ms | First movement after, ms | Repeats before | Repeats after | Repeat GPU before, ms | Repeat GPU after, ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 125 ms | 29.02 | 29.02 | 113 | 72 | 166.98 | 103.74 |
| 250 ms | 32.75 | 30.89 | 240 | 72 | 335.55 | 112.83 |
| 500 ms | 34.19 | 30.88 | 492 | 73 | 748.02 | 103.92 |
| 750 ms | 37.37 | 33.15 | 744 | 73 | 1,182.43 | 111.12 |
| 1,500 ms | 33.17 | 29.05 | 951 | 79 | 1,513.34 | 113.54 |

Each row combines eight windows per build. First movement is the median time from the next enqueue to the first positive presentation of a new position. Repeats count additional encodes of the held step before the next enqueue, including work already in flight when the hold image first appeared. Across all 40 pauses per build, repeat GPU time fell 86.2% from 3,946.32 to 545.15 ms. Median time to the first visible change went from 32.76 to 29.06 ms. Neither build met the single-refresh p95 budget.

The [separate launch experiment](../cadence/README.md) used ordered hints, a different timer and the earlier renderer. It measures the first movement after opening the window. The interrupted runs above test resuming in the same window after 24 changes. A physical pointer, another animation, a different panel or longer pauses may produce different behavior.

## Conditions and reproduction

On December 27, 2026 we used an Apple M2 Max, macOS 27.3.1 (26C91), Xcode 27.3 and Rust 1.101.0. The built-in 3456 × 2234 display reported a maximum of 120 Hz. The key window used light appearance, 2× backing, standard pacing and three synchronized drawables. We used synthetic local AppKit wheel events. The 1920 × 1080 layout drew 24 independent lenses. The 3840 × 2160 layout shared three backdrops across 24 controls. The larger window extended beyond the built-in panel.

Each study launched the two builds at 120 and 60 Hz in both layouts, then reversed the workload and build order for 16 windows. Every window handled 144 wheel events. The first 24 warm-up positions were graded separately. After event 144 the window stayed open for another 2.5 seconds. The last second checks for idle submissions. The [pause driver](resumes.patch) inserts waits after events 24, 48, 72, 96 and 120 and restarts the scheduling deadline. The grader checks the actual delay and excludes the intentional gaps from throughput calculations.

Use separate disposable checkouts at `28e02c9a5` and `88a0a0d73` and a fresh Cargo target directory per checkout. Keep the product probe separate from any diagnostic builds. A shared target directory reused a diagnostic Objective-C trace object during an early attempt. The grader rejected it. These results use clean trace objects. In each tree run `./scripts/prepare` and `cargo build --release --locked --features presentation-trace`. Save the release glassloom-probe, then apply `git apply --unidiff-zero "$study/resumes.patch"` and build and save the second probe. Use the absolute path to this directory as `study`.

From the current checkout use fresh destinations and the four saved probe paths on an otherwise quiet Mac. Leave the windows focused.

```sh
python3 scripts/idle_frames.py target/idle --capture "$before" "$after"
python3 scripts/idle_frames.py target/returns --resumes --capture "$pause_before" "$pause_after"
```

Regrade with Python 3.10 or later on any host. Open the resulting `target/metal-pauses.html` locally to compare individual trials.

```sh
d=evidence/performance/metal/idle
python3 scripts/idle_frames.py "$d" --check-recorded
python3 scripts/idle_frames.py "$d/resumes" --resumes --check-recorded
python3 evidence/performance/metal/cadence/review.py
```

## Button comparison with SwiftUI

Each schedule moved the same photo under a fixed glass button, four times in each appearance. A trial went 48 steps forward and 48 back. The [first pass](buttons/forward/results.json) ran SwiftUI, standard GPUI and GPUI with the ordered hint. The [second](buttons/reverse/results.json) exchanged the two GPUI schedules. SwiftUI ran first in both. The same Mac and release probe were used throughout.

| Schedule | Window steps, first / second | Window p95, ms | Metal steps, first / second | Metal p95, ms | Submissions |
| --- | ---: | ---: | ---: | ---: | ---: |
| SwiftUI | 757 / 752 | 23.76 / 23.69 | — | — | — |
| Standard GPUI | 768 / 768 | 33.22 / 33.03 | 768 / 768 | 40.17 / 40.18 | 1,889 / 1,868 |
| With input hint | 767 / 768 | 20.91 / 20.79 | 768 / 768 | 28.14 / 28.32 | 768 / 768 |

All 48 trials returned to their starting position. The [first](buttons/forward/order.json) and [second](buttons/reverse/order.json) audits found no ordering reversal, mixed Metal timestamps or missing callbacks. With the hint, the window recording measured p95 times 12.0% and 12.2% below SwiftUI. Standard GPUI was slower. Metal confirmed the one hinted position absent from the recording. SwiftUI has no comparable Metal clock in this test. It measures scrolling underneath a button, separate from press, hold or release latency.

Use `./scripts/compare-button --presentation "$after"` and repeat with `--reverse` before the executable path. Recheck these results offline with the Python dependencies in the [integration guide](../../../../docs/integration.md#compare-a-change-against-swiftui).

```sh
for order in forward reverse; do
    buttons=evidence/performance/metal/idle/buttons/$order
    python3 scripts/verify-button-presentation.py "$buttons" --check-recorded
    python3 scripts/button_order.py "$buttons" --queue-only --check-recorded
done
```

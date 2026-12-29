# Reusing a deep Metal snapshot for a shallow blur

When a control moves back toward Clear, the renderer can reuse the texture allocated for a stronger blur. A request for two levels used to regenerate all five levels of that texture. The [renderer patch](../../../../patches/gpui-0.2.2-metal-mip-views.patch) creates a Metal texture view spanning just the requested two or three levels. The blit and fragment shader use the same view. It shares storage with the original texture. Every pass still copies fresh backdrop pixels in paint order.

Each of the eight pool entries can retain up to two view handles. If Metal declines a view the pass uses the complete texture. Clear at level zero already skips generation. Four- and five-level requests keep the previous path. The optimization requires a deeper allocation with matching dimensions and pixel format.

## GPU results

The [benchmark](measure.py) used an Apple M2 Max with macOS 27.3.1 (26C91) and Rust 1.101.0 on December 29, 2026. Each row reports the median paired reduction in Metal command buffer duration across 24 frames after five warmups. Positive values mean less GPU time. The reference and revised implementation alternated who ran first. The two control cases used the same rendering path in both arms.

| Drawable | Mip levels in paint order | [First](first.json) | [Repeat](repeat.json) | [Third](third.json) |
| --- | --- | ---: | ---: | ---: |
| 1919 × 1079 | Alternate 5 and 2 | 9.6% | 7.8% | 8.5% |
| 1919 × 1079 | Return from 5 to 2 | 17.2% | 16.7% | 17.3% |
| 1919 × 1079 | Return from 5 to 3 | 12.8% | 9.1% | 10.4% |
| 1920 × 1080 | Alternate 4 and 2 | 5.0% | 5.7% | 5.4% |
| 1920 × 1080 | Return from 4 to 2 | 0.0% | 14.5% | 15.0% |
| 1920 × 1080 | Return from 4 to 3 | 7.7% | 5.1% | 5.2% |
| 1920 × 1080 | Regular throughout | 1.5% | −0.5% | 0.9% |
| 1920 × 1080 | Clear after warmup | 0.2% | −0.1% | −0.5% |

In the repeat capture, returning to two levels took 1.1547 → 1.0104 ms on the odd drawable. Alternating four and two levels took 1.0667 → 0.9955 ms at 1080p. Ratios of the medians can differ from the median paired change. Other validation ran concurrently. The direct return from four to two levels had an inconclusive first run.

Each synthetic frame paints eight overlapping 96-pixel circles at 2×, moving by ¼ pixel per frame over alternating striped backgrounds. The odd drawable needs a full-size texture to preserve mip coordinates. The aligned mixed case uses 384 × 384 textures. Initial strengths of 1 and 0.2 request five and four levels respectively. Strengths of 0.01 and 0.05 request two and three. These deliberately exercise reuse. The captures measure GPU time for copies, mip generation and drawing. They exclude CPU encoding, readback, display latency, physical input and comparisons with SwiftUI. Gains on other GPUs and on scenes with fewer overlapping controls are unverified.

## Correctness

The [replay adapter](replay.patch) replaces the offscreen fixture's private blit code with a call into [Rust](probe.rs). The driver extracts the actual snapshot method and pool entry from a prepared checkout, then reverses only the new patch to build the reference. Each arm owns a separate pool. Both use the same GPUI shader, planner, production quad upload and draw commands. The probe digest covers both generated Rust implementations.

All 1,160 frame pairs across five runs matched every RGB pixel, including warmups. Each draw sequence had eight passes and the same copied area. Two runs used Metal API Validation, one with the [timing run's shader](validation.json) and one with [updated GPUI bindings and shader](final.json). All measured image hashes matched. Timings from those validation runs are excluded from the table.

The [pool checks](../backdrop-pool/) also passed 89 comparisons covering 433 mip levels and 77,372,608 bytes with Metal API Validation enabled. That older test now explicitly requests full blits for aligned snapshots, preserving its original byte coverage after the planner began trimming aligned transfers.

## Repeat

The first command checks the archived runs on any platform. Recording requires macOS, Metal, Xcode and a prepared GPUI tree. Use a clean target with one build of each binding.

```sh
study=evidence/performance/metal/mip-views
python3 "$study/measure.py" "$study"
./scripts/prepare
bindings=$(cargo build --locked -p glassloom-probe --features presentation-trace --message-format=json | python3 -c '
import json, pathlib, sys
dirs = {pathlib.Path(m["out_dir"]) for m in map(json.loads, sys.stdin) if m.get("out_dir")}
[build] = [d for d in dirs if (d / "stitched_shaders.metal").exists()]
print(build)
')
profile="${CARGO_TARGET_DIR:-target}/debug"
tmp=$(mktemp -d)
python3 "$study/measure.py" "$tmp/timing.json" --profile "$profile" --bindings "$bindings"
MTL_DEBUG_LAYER=1 python3 "$study/measure.py" "$tmp/check.json" --profile "$profile" --bindings "$bindings"
MTL_DEBUG_LAYER=1 python3 "$study/../backdrop-pool/measure.py" --profile "$profile" --verify
```

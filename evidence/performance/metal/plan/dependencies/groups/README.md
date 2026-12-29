# Alternating glass batches

A frame can alternate between glass groups of different sizes. The [planner](../../../../../../patches/glass_region.rs) previously discarded every group when the next size arrived. It now keeps two sets of input geometry and transfer plans. Size selects a candidate. Reuse still requires validating the viewport and inputs. On a size switch, a changed first input takes the full rebuild path to avoid individually comparing an entire moving layout. Empty and single-lens batches leave both slots intact. No background textures are retained by this cache.

On this arm64 build, the planner object grew from 120 to 128 bytes. The second group allocates only when the renderer sees a second multi-lens size. Each group can retain vector capacity for inputs, resolved bounds and passes for up to 32 lenses. A third distinct size evicts the least recently used size. Different layouts of the same size share one slot.

## Evidence

Apple M2 Max, macOS 27.3.1 (26C91), Rust 1.101.0, December 29, 2026. The [optimized benchmark](batches.rs) compares the checkout with `60fbec27ea6c865c7043775b4ce3124fd0ace480` in one process. The geometry and input are synthetic. Each capture checks **6,240 batch visits** forward and backward over 48 frames of six batch sequences and five motion patterns. Each cache must match fresh planning and both versions must match on draw order, masks, mip counts, texture and blit rectangles. The 26 standalone tests also passed in debug and optimized builds, including explicit slot reuse, eviction and viewport changes.

Each round starts cold and includes the renderer’s cache handoff. The table shows median paired savings over 12 alternating-order rounds of 3,072 planner calls after two warmup rounds. Negative values indicate extra time. The middle and first lens move ¼ px per frame, whole groups move 1 px and resizing alternates between 1920 × 1080 and 1918 × 1078.

| Batches | Motion | [First](first.csv) | [Repeat](repeat.csv) | [Quiet](third.csv) | [Quiet repeat](fourth.csv) |
| --- | --- | ---: | ---: | ---: | ---: |
| 3 + 8 | Still | 84.6% | 84.6% | 84.0% (12/12) | 84.7% (12/12) |
| 8 + 24 | Still | 89.4% | 94.3% | 89.3% (12/12) | 89.5% (12/12) |
| 8 + 32 | Still | 93.5% | 90.1% | 90.5% (12/12) | 90.6% (12/12) |
| 24 + 32 | Still | 90.5% | 90.4% | 90.4% (12/12) | 90.5% (12/12) |
| 3 + 8 | Middle lens | 65.2% | 70.1% | 65.2% (12/12) | 66.1% (12/12) |
| 8 + 24 | Middle lens | 77.4% | 76.4% | 79.7% (12/12) | 79.5% (12/12) |
| 8 + 32 | Middle lens | 78.3% | 76.6% | 80.4% (12/12) | 80.8% (12/12) |
| 24 + 32 | Middle lens | 82.5% | 84.1% | 82.5% (12/12) | 82.7% (12/12) |
| 3 + 8 | First lens | −6.5% | −7.2% | −6.3% ( 0/12) | −6.1% ( 1/12) |
| 3 + 8 | All moving | −6.7% | −5.7% | −5.0% ( 0/12) | −5.8% ( 0/12) |
| 8 + 24 | All moving | −0.1% | −48.4% | −0.5% ( 4/12) | −1.6% ( 3/12) |
| 8 + 32 | Resizing | −54.4% | −35.8% | −0.5% ( 4/12) | −4.9% ( 3/12) |
| 8 + 8 | Still | 19.8% | −5.4% | −2.2% ( 3/12) | −3.9% ( 2/12) |
| 3 + 8 + 24 | Still | 1.9% | −3.0% | −2.1% ( 4/12) | −3.4% ( 2/12) |

**Two recurring sizes benefit most when their geometry is stable or only the middle lens moves.** The first two captures overlapped simulator activity. In the next two, the simulators, VMs and browser tests were stopped. Median planning time in those repeats fell by 84.0–90.6% for stationary groups and 65.2–82.7% with the middle lens moving. All 24 paired rounds per case favored the new planner in these eight scenarios.

When the whole 3 + 8 layout moved, the planner used 5.0–5.8% more time. Changing the first lens added 6.1–6.3% and resizing added 5.6–6.2% for that pair. The 8 + 32 resize penalty was 0.5–4.9% with the other tests stopped. Equal sizes and three rotating sizes can still cost extra. These timings measure planner CPU on one Mac. GPU time, end-to-end frame latency and Windows performance need separate measurements.

## Rendering

On [the revised renderer](environment.json), 1,584 ordered offscreen Metal draws matched the staged return across three symbols and two appearances. The parsed results matched the earlier [margin](../offscreen/margins.json), [circle](../offscreen/circles.json), [region](../offscreen/regions.json), [travel](../offscreen/travel.json) and [upload](../offscreen/uploads.json) reports. All 30 [batch results](../offscreen/batches.json) matched after excluding GPU timings. The shader digest was unchanged.

## Reproduce

From the repository root, use the saved data or capture a fresh run with the baseline commit available locally. Use a new filename for every capture.

```sh
study=evidence/performance/metal/plan/dependencies/groups
python3 "$study/measure.py" "$study/first.csv"
python3 "$study/measure.py" "$study/repeat.csv"
python3 "$study/measure.py" "$study/third.csv"
python3 "$study/measure.py" "$study/fourth.csv"
tmp=$(mktemp -d)
python3 "$study/measure.py" --capture "$tmp/new.csv"
./scripts/replay-metal "$tmp/offscreen"
```

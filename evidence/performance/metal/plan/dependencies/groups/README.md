# Alternating glass batches

A frame can alternate between glass groups of different sizes. The [planner](../../../../../../patches/glass_region.rs) previously discarded every group when the next size arrived. It now keeps two sets of input geometry and transfer plans. Size selects a candidate. Reuse still requires validating the viewport and inputs. On a size switch, a changed first input takes the full rebuild path to avoid individually comparing an entire moving layout. Empty and single-lens batches leave both slots intact. No background textures are retained by this cache.

On this arm64 build, the planner object grew from 120 to 128 bytes. The second group allocates only when the renderer sees a second multi-lens size. Each group can retain vector capacity for inputs, resolved bounds and passes for up to 32 lenses. A third distinct size evicts the least recently used size. Different layouts of the same size share one slot.

## Evidence

Apple M2 Max, macOS 27.3.1 (26C91), Rust 1.101.0, December 29, 2026. The [optimized benchmark](batches.rs) compares the checkout with `60fbec27ea6c865c7043775b4ce3124fd0ace480` in one process. The geometry and input are synthetic. Each capture checks **6,240 batch visits** forward and backward over 48 frames of six batch sequences and five motion patterns. Each cache must match fresh planning and both versions must match on draw order, masks, mip counts, texture and blit rectangles. The 26 standalone tests also passed in debug and optimized builds, including explicit slot reuse, eviction and viewport changes.

Each round starts cold and includes the renderer’s cache handoff. The table shows median paired savings over 12 alternating-order rounds of 3,072 planner calls after two warmup rounds. Negative values indicate extra time. The middle and first lens move ¼ px per frame, whole groups move 1 px and resizing alternates between 1920 × 1080 and 1918 × 1078.

| Batches | Motion | [First](first.csv) | [Repeat](repeat.csv) |
| --- | --- | ---: | ---: |
| 3 + 8 | Still | 84.6% | 84.6% |
| 8 + 24 | Still | 89.4% | 94.3% |
| 8 + 32 | Still | 93.5% | 90.1% |
| 24 + 32 | Still | 90.5% | 90.4% |
| 3 + 8 | Middle lens | 65.2% | 70.1% |
| 8 + 24 | Middle lens | 77.4% | 76.4% |
| 8 + 32 | Middle lens | 78.3% | 76.6% |
| 24 + 32 | Middle lens | 82.5% | 84.1% |
| 3 + 8 | First lens | −6.5% | −7.2% |
| 3 + 8 | All moving | −6.7% | −5.7% |
| 8 + 24 | All moving | −0.1% | −48.4% |
| 8 + 32 | Resizing | −54.4% | −35.8% |
| 8 + 8 | Still | 19.8% | −5.4% |
| 3 + 8 + 24 | Still | 1.9% | −3.0% |

**The consistent gains apply to two recurring, distinct sizes with stable or partially moving inputs.** All 24 pairs in each of those eight cases favored the revised planner. A change to the first lens, continuous resizing or eviction can cost more. Both runs overlapped other simulator activity on the Mac. Large variation in the full-motion and resize controls warrants a quiet repeat before estimating these costs. These CPU timings exclude the GPU and presentation, and do not establish a Windows speedup.

## Reproduce

From the repository root, use the saved data or capture a fresh run with the baseline commit available locally. Use a new filename for every capture.

```sh
study=evidence/performance/metal/plan/dependencies/groups
python3 "$study/measure.py" "$study/first.csv"
python3 "$study/measure.py" "$study/repeat.csv"
python3 "$study/measure.py" --capture "$(mktemp -d)/new.csv"
```

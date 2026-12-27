# Rejected Mac display-link reuse trial

**Keep the existing stop and restart around AppKit layer transactions.** Across the four reuse runs, none of the 480 measured transaction drawables reported a positive presentation time. The other presentation path reported only the final scene in the two 120 Hz runs. At 60 Hz neither reuse run reported the final scene. The [production safeguard](../../../../patches/gpui-0.2.2-layer-link.patch) was restored in `6901527d2`, leaving reuse available only to the probe.

The control also had failures. Both 60 Hz recreation traces lost 22 measured scenes and had ambiguous ordering. The two 120 Hz recreation traces passed the presentation checks, but all 120 measured updates in each exceeded the requested frame budget. **No run cleared all checks.**

## Recording

On December 27, 2026, one release probe at `e94c081d3` recorded both policies on an Apple M2 Max running macOS 27.3.1 (26C91). The [summary](summary.json) includes the binary SHA-256, trace hashes, launch order and display conditions. The display was 3456 × 2234 at 2× with a reported maximum of 120 Hz. The window used Aqua, standard contrast and transparency. Frequencies below are requested input rates. The experiment does not establish physical scanout cadence.

The [frame study](../../../../src/frame_study.rs) injected wheel events into a focused window with 24 independent lenses at 1920 × 1080. Each event requested an AppKit layer update. The renderer used standard pacing and three synchronized drawables. Every submission completed GPU work with eight copies covering 884,736 pixels. Each run had 144 wheel updates, 144 accepted requests, 144 layer callbacks and one transaction drawable per update. The final second had no new submissions.

The [probe](../../../../reference/FrameTrace.m) counted one live display link at both endpoints of every run. Recreation created and dropped 144 links per run. Reuse created and dropped zero. These counters describe lifetimes only. They cannot establish visual delivery or a speed improvement.

## What the callbacks recorded

The table follows capture order. **IDs** counts distinct measured scenes with a positive presentation timestamp out of 120. **Skips** counts explicit zero timestamps over all measured submissions, including retries. **Transactions** counts positive transaction callbacks out of 120. **Ties** counts timestamps assigned to different scenes across all 144 updates. The last column lists the final scene ID with any positive timestamp, including warm-up.

| Trace | IDs | Skips / submissions | Transactions | Ties | Last ID |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Forward, recreate 60](forward/recreate-60.json) | 98 | 113 / 377 | 51 | 14 | 144 |
| [Forward, reuse 60](forward/reuse-60.json) | 0 | 478 / 478 | 0 | 0 | 3 |
| [Forward, reuse 120](forward/reuse-120.json) | 1 | 240 / 359 | 0 | 0 | 144 |
| [Forward, recreate 120](forward/recreate-120.json) | 120 | 0 / 238 | 120 | 0 | 144 |
| [Reverse, reuse 60](reverse/reuse-60.json) | 0 | 478 / 478 | 0 | 0 | None |
| [Reverse, recreate 60](reverse/recreate-60.json) | 98 | 119 / 392 | 40 | 5 | 144 |
| [Reverse, recreate 120](reverse/recreate-120.json) | 120 | 0 / 238 | 120 | 0 | 144 |
| [Reverse, reuse 120](reverse/reuse-120.json) | 1 | 240 / 359 | 0 | 0 | 144 |

The first 24 updates warm the pipeline. A zero timestamp is an explicit skip of that drawable. No presentation callback was missing. Both graders stopped at the same first failure in each order.

- **Reuse at 60 Hz** failed the final-scene check. All 121 submissions of scene 144 in each run were skipped. Warm-up scene 3 in the forward run had two positive callbacks. The reverse run had none, including warm-up.
- **Reuse at 120 Hz** failed the minimum of two distinct measured presentations. Each trace had 119 positive callbacks, all for scene 144 on the non-transaction path. The other 119 measured scenes had no positive timestamp.
- **Recreation at 60 Hz** failed the ordering check because different scene IDs shared a timestamp. Its 98 measured IDs per run include IDs involved in ties.

The order check includes repeats and all warm-up scenes. It groups equal timestamps before looking for any scene older than one recorded at a strictly earlier timestamp. No such regression was observed. Tied scenes have no known order. The 14 ties in forward recreation include warm-up scenes 18 and 19 and the boundary pair 24 and 25. These records cannot determine what the user saw at a tied timestamp, why presentation failed or whether other displays behave the same way.

## Offline reproduction

Run from the repository root with Python assertions enabled. The [diagnostic](review.py) calls the original [frame grader](../../../../scripts/frame_study.py) and [layer checks](../../../../scripts/check-layer-reuse.py) separately on each unmodified trace. Both reject six traces. The diagnostic reports the first failure and counts the underlying callbacks independently. The separate frame budget is evaluated only when grading completes. Matching the summary reproduces the rejection.

```sh
study=evidence/performance/metal/layer-reuse
python3 "$study/review.py" | diff -u "$study/summary.json" -
```

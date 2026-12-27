# Slider release timing on 27.3

**All 32 slow strokes moved after lift.** The [earlier iPhone Dark miss](../momentum/README.md#independent-validation) remains unexplained. In trial 4 the same slow forward gesture again grouped two positions in its final dispatch and advanced the binding 2.333 pt between the final move reading and lift. This time the binding traveled another 2.033 pt at 104.647 ms, then returned to the lift value. The earlier reading at 101.202 ms equaled lift. The two observations do not support suppressing motion on grouped input.

## Measurements

Xcode 27.3 (27C47) ran two disposable simulators concurrently, iPhone 17 on iOS and iPad (A16) on iPadOS, both 27.3 (24C64), portrait, reporting 60 Hz. Reduce Motion, Reduce Transparency and Increase Contrast were off. Each of four trials ran Light and Dark in alternating order. Each launch started at 25% and carried each landing into the next stroke. [XCTest](TouchTests.swift) aimed at the thumb using its accessibility percentage, held 500 ms, then dragged 66 pt forward and back at 120 pt/s and again at 320 pt/s, lifting immediately. Speeds are requested. Eight strokes per direction, speed and device include both appearances.

Median times in ms from [64 strokes](observations.json) use post-dispatch host time. The first two rows start at the indicated move. Subsequent rows start at lift. A write here means a changed model value.

| Observation | 120 pt/s | 320 pt/s |
| --- | ---: | ---: |
| First delivered move to first change | 116.88 | 54.41 |
| Final delivered move to next change | 1.34 | 6.20 |
| First change after lift | 30.11 | 2.56 |
| First display callback showing a change | 46.19 | 12.15 |
| Furthest binding in drag direction | 80.71 | 413.08 |
| Last value change | 363.57 | 413.08 |
| Editing ended | 380.66 | 430.16 |

No move or up dispatch changed the binding synchronously. In 31 slow strokes it changed between the final move and lift. The other slow stroke and every quick stroke had a delayed final update, so the first post-lift change can include finger tracking. The median slow peak was 1.778 pt past lift. Polling at 102.25–117.30 ms instead of exactly 100 ms changed the observed slow value by at most 0.162 pt.

## Rust replay

[Ordered scrubbing](../../../../scripts/compare-slider-scrubbing.py) at `aa4151737` scored the first poll at or after 100 ms at its actual elapsed time. The slow mean absolute error was 0.118 pt and the maximum was 0.212 pt. Every landing at or after 600 ms was within 0.000008 pt. The first trial **failed** both early limits. All rows include every stroke.

| Trial | Early mean absolute error (pt) | Maximum (pt) |
| --- | ---: | ---: |
| 1 | 1.060 | 13.925 |
| 2 | 0.148 | 0.237 |
| 3 | 0.195 | 0.533 |
| 4 | 0.168 | 0.329 |
| Limit | 0.800 | 2.100 |

On the first iPad Light quick return, display callbacks jumped from +45.04 to +287.50 ms. The poll at 293.09 ms still saw the +45.79 ms write. The next write arrived at +313.49 ms. The iPhone Light quick return also had a long gap, after its early poll. Both ran on a shared host. This identifies a sampling limitation without isolating a cause. These model and callback readings cannot establish presentation latency, device performance or a speed advantage over SwiftUI.

## Reproduce

The [driver](../../../../scripts/compare-slider-cadence.py) stages a copy of the [controls fixture](../../../../reference/interaction/TouchApp.swift) with value and editing observers and extends display-link recording through 550 ms. Instrumentation adds work. The [compressed JSON](traces.json.gz) holds four [handoff](../handoff/README.md) documents. Each adds `writes` and `settlingFrames` using `frameColumns`, plus `releaseStartMs`, the polling origin relative to down. The handoff window ends at the first callback at least 100 ms after up. Only independently delivered contacts enter Rust.

From the repository root with Python 3.10+ and Rust supporting edition 2024, expect a nonzero check for trial 1.

```sh
study=evidence/macos/inspection/cadence
python3 scripts/compare-slider-cadence.py "$study/traces.json.gz" --export target/cadence-replay | cmp - "$study/observations.json"
for i in 1 2 3 4; do
  python3 scripts/compare-slider-scrubbing.py --traces "target/cadence-replay/trial-$i.json" --check > "target/cadence-replay/result-$i.json"
done
```

Fresh capture requires Xcode, XcodeGen and the matching runtimes. Use a new output directory.

```sh
python3 scripts/compare-slider-cadence.py target/cadence-new --capture --archive target/cadence-new/traces.json.gz
```

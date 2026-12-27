# Segmented picker and switch through lift

December 27, 2026 · Xcode 27.3 (27C47) · iPhone 17 on iOS 27.3 and iPad A16 on iPadOS 27.3 (24C64). The four portrait Light and Dark runs used standard motion, transparency and contrast.

In the [same recordings as the slider study](README.md), all 20 picker and 16 switch contacts retained their starting binding through the reading after UIKit handled lift. Every first follow-up reading showed the intended selection or toggle. No intermediate binding appeared in 1,903 delivered picker moves or 237 delivered switch moves.

| XCTest input | Contacts | Last move to lift or stationary duration | First follow-up after lift | Starting value → follow-up |
| --- | ---: | ---: | ---: | --- |
| Picker drag ±168 pt, twice each way per run | 16 | 499.9–500.9 ms | 104.2–118.0 ms | Near → Far or Far → Near |
| Hold Mid | 4 | 549.5–550.0 ms | 104.7–111.0 ms | Near → Mid |
| Switch drag ±34 pt | 8 | 483.6–500.1 ms | 103.8–108.8 ms | Off → On or On → Off |
| Switch drag 10 pt right | 4 | 499.1–500.0 ms | 105.4–109.9 ms | Off → On |
| Switch tap | 4 | 66.3–66.7 ms | 102.5–107.9 ms | On → Off |

The [XCTest sequence](../../../../reference/interaction/TouchTests.swift) requested 80 pt/s with a 500 ms hold before and after each drag. The picker spans 252 pt. Its drags crossed Mid without publishing Mid in any observed binding. The separate stationary hold selected Mid. The switch drags started at 30% or 70% of its accessibility frame.

## Matching the short switch drag

On all four short drags the contact moved from 12 pt left of the centered switch to **2 pt left of center**. No logged position crossed center. The switch still turned on. A single distance and direction cannot establish a threshold or distinguish a tap from a recognized drag inside SwiftUI.

The [desktop recognizer](../../../../patches/desktop_touch.rs) offers horizontal drags beyond 8 logical points. In the [matched Metal replays](switch/README.md) it recognized the 10 pt motion as a drag. Previously the switch stayed off because the finger stopped short of center. The [switch](../../../../crates/glassloom/src/switch.rs) now keeps the original offset between contact and painted thumb. A finger 3 pt left of the thumb center moves that center from −9 to +1 pt relative to the track midpoint. The switch previews On, then commits once on lift. This first study only measured the forward short drag. The [follow-up](boundary/README.md) also measured the mirrored drag. Reversing before lift remains a Glassloom regression case.

## Limits and reproduction

The [fixture](../../../../reference/interaction/TouchApp.swift) reads the binding after each delivered packet. Only its last position has an independent reading. These controls have one follow-up and lack the slider’s pre-dispatch and display-link samples. This bounds when a changed value was first observed. It cannot identify the exact commit instant, the number of callbacks, visible preview timing or the need for a deferred callback in Glassloom. Button action counts were absent in this study. No contact cancelled, reversed mid-drag or lifted immediately after moving. Both simulators shared one Mac.

Follow the [study steps](README.md#repeat) or reuse the same two capture directories. The [recorded results](controls.json) include per-contact coordinates, counts and times. The [checker](../../../../scripts/summary-handoff-controls.py) validates the post-dispatch sequence and reports the measured times for each gesture and group.

```sh
python3 scripts/summary-handoff-controls.py "$phone" "$tablet" > target/controls.json
```

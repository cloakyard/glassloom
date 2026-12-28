# Space during a picker press

With Near selected, pressing Space on a focused picker should leave Near selected and cancel the pointer preview. Both replays used a hidden 360 × 200 pt Metal window at 2× on an Apple M2 Max with macOS 27.3.1 (26C91), light appearance and simulated input on December 28, 2026.

| Replay | Input | Before | After |
| --- | --- | --- | --- |
| `mouse-space-burst` | Press Far, then send Space and mouse-up before repaint | Far selected on release | Near retained, no callback |
| `touch-drag-space` | Hold Near for 200 ms, drag to Far, press Space, then lift | Far stayed pressed and selected on lift | Preview cleared at Space, no callback |

In both cases the next Right Arrow and Space now select Mid once. Before the fix that sequence wrapped from Far to Near and produced a second callback. The [recorded results](replays.json) include the callback counts, changed segment interiors and input hashes. Both cases passed all 156 checks after the fix. The complete picker run passed 1,991 checks across 27 scenarios.

| Immediately after Space, before lift | Same input after the fix |
| --- | --- |
| ![Far still shows the old drag preview](before.png) | ![Near retains focus with no preview on Far](after.png) |

Run from the repository root in a logged-in macOS session with Metal.

```sh
python3 scripts/inspect-macos.py run native/range --scenario mouse-space-burst --capture frames
python3 scripts/inspect-macos.py run native/range --scenario touch-drag-space --capture frames
python3 scripts/inspect-macos.py suite native/range --capture frames
```

The [SwiftUI comparison](../README.md) covers arrow navigation and Space separately from a drag. This regression test checks Glassloom's input handling. Simultaneous hardware input, SwiftUI behavior for this combination, assistive input and other platforms remain unverified here.

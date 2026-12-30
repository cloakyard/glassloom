# Catching a moving sheet

The [Dispatch inbox](../../../../crates/glassloom/examples/dispatch/scene.rs) opens a sheet with three heights. It used to appear at its first stop immediately. A press can now catch the moving handle before that stop or during a change of height. The grip stays under the pointer even if the backdrop is still dimming.

On [Windows 11 ARM](windows/README.md), two drags kept their original pointer offset. A stationary release resumed expansion to the upper stop. The [Ubuntu ARM replay](linux/README.md) caught the handle both during opening and on the way to the upper stop under software Vulkan.

## What the Mac replay measured

The replay used [macOS 27.3.1](host.txt), Apple M2 Max Metal and a 704 × 512 pt window at 2×. The numbers below are the center of the grip in points from the top of the window. Each [light](light/grips.png) and [dark](dark/grips.png) strip preserves 13 successive crops of the middle 104 pt. The [light trace](light/states.json) and [dark trace](dark/states.json) include the selected height, the actual press position and the accessibility frame for Read full.

| Input | Light | Dark |
| --- | ---: | ---: |
| Press during entry | 441 | 439 |
| Hold for 320 ms | 441 | 439 |
| Drag to 250 | 250 | 250 |
| Release at 250 | 176 | 176 |
| End | 70 | 70 |
| Home, then catch the moving grip | 283 | 283 |
| Hold for 300 ms | 283 | 283 |
| Drag to 200 | 200 | 200 |
| Escape during the drag | 350 | 350 |
| Late release at 75 | 350 | 350 |
| Escape again during normal operation, sampled mid-exit | 453 | 455 |
| Wait for dismissal | Absent | Absent |

Read full stayed 21 pt below the grip. Escape during a drag returned to the last committed height. The next Escape dismissed the sheet. The replay dispatches the press immediately after reading the frame and before encoding it. Its coordinates come from a named accessibility peer. The grader measures the painted grip independently, checks both positions to 0.5 pt and requires the grip and peer to disappear together.

## Replay

From a checkout with the desktop dependencies, Pillow and NumPy, run the first two commands to grade the saved captures and exercise the failure cases. The third command creates a new hidden Mac replay in a fresh directory.

```sh
python3 scripts/verify-dispatch-motion.py
python3 -m unittest scripts.test_dispatch_layout
python3 scripts/verify-dispatch-motion.py --capture /tmp/dispatch-motion
```

These are discrete geometry and input checks. They do not measure display latency, physical touch or frame pacing. The [Rust tests](../../../../crates/glassloom/src/presentation.rs) also cover direct contact events, a stationary pickup on the way to a taller stop, collapsed heights after resize and the reduced-motion path.

# Inspector resizing and focus on desktop

[Replay results](results.json) · [Web resize study](../README.md) · [SwiftUI layout reference](../../../interaction/scroll-bars/README.md#standard-transparency-on-macos-27) · [Divider motion](../../splits/README.md)

A 325 pt host has exactly enough space for a 160 pt content pane, a 1 pt divider and a 164 pt inspector. At that width, the divider has no travel. Previously the [Mac](mac-before.json) lost focus and [Linux](debian-before.json) left an enabled separator focused. The Linux failure was captured in a Debian container. We verified the fix in Ubuntu.

The shared split view now disables a divider without travel, stops accepting new drags, and passes focus to the next control. In this example focus moves to Glass strength. At 324 pt the inspector becomes the only pane and Done receives focus. Expanding the host restores the preferred width.

## Observations on December 29, 2026

Each run used the [public example](../../../../crates/glassloom/examples/scroll_bars/scene.rs) in a 720 × 400 pt client area. The study keys constrain the content inside the window. The [SwiftUI panel](../../../interaction/scroll-bars/standard/matched/light/frames.json) begins at x = 520 and measures 200 × 400 pt in both appearances. The grader uses that opening reference and independently checks the subsequent Glassloom interaction rules.

| Host | Inputs | States | Largest swatch edge error |
| --- | --- | ---: | ---: |
| [macOS 27.3.1](mac/host.txt), M2 Max, Metal 2× | Hidden windows in [light](mac/light/states.json) and [dark](mac/dark/states.json), injected pointer, keys and AppKit actions | 82 | 0 pt |
| [Windows 11 ARM](windows/host.json), UTM at 96 DPI | [Pointer, SendKeys and UI Automation](windows/states.json) | 41 | 0.5 pt |
| [Ubuntu 26.10 ARM](ubuntu/host.json), UTM, software Vulkan on Xvfb at 1× | [xdotool and AT-SPI](ubuntu/states.json) | 41 | 0.5 pt |

The grader measures the color swatch inside the inspector in every open frame, with a 1 pt edge allowance. It checks the mounted controls, pane bounds, divider value and availability, focus, selected sample, preferred width and save count at each input. The replay includes a reversed drag, Escape and a late lift, a host reset during a mirrored drag, collapse during capture, Home and End, and reopening after dismissal. Each run made seven saves including the host reset. The six user commits also exposed the expected Linux status text.

The comparison covers the desktop inspector contract. Gesture timing, speech, Wayland input, fractional scaling and dark appearance on the guests still need separate checks.

## Reproduce

Run from the repository root with Python, NumPy and Pillow.

```sh
python3 scripts/verify-inspector-layout.py | diff -u evidence/verification/inspector-replay/desktop/results.json -
python3 -m unittest scripts.test_inspector_layout
python3 scripts/verify-inspector-layout.py --plan target/inspector-plan.json
```

Use a fresh directory for each capture. On the Mac run `python3 scripts/verify-inspector-layout.py --mac target/inspector-study/mac`. For Linux run `bash scripts/capture-search-linux --inspector target/inspector-plan.json target/inspector-guest /path/to/scroll_bars`. In Windows PowerShell run `ports/windows/search-panel.ps1 -Plan target/inspector-plan.json -OutputDirectory target/inspector-guest -Executable path/to/scroll_bars.exe`.

Copy each guest's inner `inspector` directory to `target/inspector-study/windows` or `target/inspector-study/ubuntu`. Run `python3 scripts/verify-inspector-layout.py --captures target/inspector-study`. The archive reuses identical PNGs within a run via the optional `image` field. Fresh frames use the step name.

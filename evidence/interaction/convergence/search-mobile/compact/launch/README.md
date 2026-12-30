# Search startup and keyboard taps

Coastline starts painting its small backdrop as soon as the controls have mounted. WebGL requests the shaders early and waits until a task after the first animation callback to link them. This gives WebKit a chance to present the artwork while the glass is loading. [The surface option](../../../../../../ports/web/README.md#reduce-shader-startup-work) is opt-in. A more expensive painter can use the default frame scheduling.

The glass and artwork programs now share a vertex shader. Each recorded visit compiled three shaders, down from four. The renderer still checks each linked program separately. With the optional backdrop copy program the same sharing reduces six shader compilations to four.

## What changed on the simulators

The iPhone 17 and iPad (A16) ran WebKit on the 27.3 simulators, one device at a time. Each capture used a new simulator with local files and then revisited the page to submit “Lake Cove”. The table reports one pair of visits per build and device. All times are in milliseconds.

| Device and build | Interactive to artwork context | Last link to first status | Callbacks in that interval | Longest callback gap | Interactive to live glass | Revisit to live from interactive |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [iPhone before](before/iPhone-17/startup.json) | 309 | 1,648 | 94 | 443 | 2,148 | 94 |
| [iPhone early link](trial/iPhone-17/startup.json) | 2 | 1,109 | 64 | 469 | 1,315 | 103 |
| [iPhone early link again](trial-repeat/iPhone-17/startup.json) | 2 | 1,589 | 0 | 1,732 | 1,816 | 127 |
| [iPhone after](after/iPhone-17/startup.json) | 2 | 1,679 | 96 | 437 | 2,082 | 176 |
| [iPad before](before/iPad-A16/startup.json) | 158 | 1,210 | 70 | 423 | 1,611 | 116 |
| [iPad early link](trial/iPad-A16/startup.json) | 2 | 1,306 | 5 | 1,474 | 1,467 | 118 |
| [iPad early link again](trial-repeat/iPad-A16/startup.json) | 1 | 2,922 | 1 | 3,024 | 3,065 | 100 |
| [iPad after](after/iPad-A16/startup.json) | 2 | 1,430 | 21 | 1,075 | 1,856 | 142 |

We rejected linking in the initial microtask. Although the first trial reached glass earlier on both devices, a repeat produced almost no callbacks during linking. The two trials have different package IDs because of a React declaration change. They use the same scheduling. The revised sequence restores opportunities to animate during linking on both devices. The iPad still took 245 ms longer than the baseline to reach live glass and its callback gap grew. Both revisits took longer. These samples cannot establish a consistent speedup or measure physical frame presentation.

The [portrait comparison](comparison.json) found all 49 control rectangles unchanged. Seven of eleven crops matched exactly. In editing and typed states the changed pixels fit within the caret area, 6 × 63 pixels on iPhone and 4 × 42 on iPad. The [phone](after/iPhone-17/rest.json) and [tablet](after/iPad-A16/rest.json) opened and returned with matching live Search pixels, as did the baseline in this run. [Earlier cold launches](../handoff/README.md#first-display-after-the-viewport-change) sometimes showed the solid fallback. The resting check samples a screenshot and cannot guarantee live glass on every first frame.

## Selecting a suggestion with the keyboard open

When focus left the field on press, the keyboard could dismiss and move the result before release. Pass the suggestion container as `results` to `mountTabSearch`. A primary press on an enabled result button now keeps the input focused through release. Activation stays on the native click, so cancelling or scrolling can leave the query in place.

The [event log](tap.json) records touch and mouse input in WebKit and Chromium at 874 × 402 with reduced motion. The test simulated the visual viewport growing from 110 to 402 pixels on blur, immediately or on the next frame, plus an unchanged case. In the immediate case the result could move from y=30 to y=164 during the gesture. Six of 12 selections failed before the change. All 12 succeeded afterward. Keyboard activation still worked. Secondary clicks and disabled targets produced no unintended selection. WebKit can still lose input focus while the bar remains in editing mode after a secondary click or Shift+Tab. These controlled cases isolate a layout race. The cause of the earlier missed tap on the simulator remains uncertain.

## Inspect the launches offline

From the repository root with Python and Pillow installed, run the following commands.

```sh
mkdir -p target
captures=evidence/interaction/convergence/search-mobile/compact/launch
python3 scripts/view-webkit-startup.py target/Glassloom-Launch.html \
  --before "$captures/before" --after "$captures/after" \
  --report target/Glassloom-Launch.json
python3 -m unittest scripts.test_webkit_search scripts.test_webkit_search_startup
```

Open the HTML file and switch device, visit and crop. For the rejected experiment use `trial-repeat` in place of `before`. The first successful poll bounds when JavaScript observed readiness. The artwork program can pass its first poll because it waited behind the glass program. A zero interval from first poll to ready can therefore coexist with a long wait from link to first poll.

## Rotation and motion

On the final build the [phone](after/iPhone-17/rotation.json) and [tablet](after/iPad-A16/rotation.json) selected Lake Cove in landscape and returned to portrait. All 38 phone and 28 tablet rectangles matched the [previous viewport checks](../handoff/README.md#keeping-glass-under-the-field-when-the-keyboard-moves). In Chromium on the M2 Max, eight WebGL Search crops matched the previous package pixel for pixel across both appearances and widths, before and after live glass.

[Control cadence](cadence.json) covers 16 combinations of WebGPU or WebGL 2, light or dark, 402 or 820 CSS pixels, and simulated 60 or 120 Hz callbacks. The [test](../../../../../../site/scripts/test-control-cadence.mjs) drew on the Mac GPU. Buttons, navigation, sliders, switches and pickers submitted no stale frames or idle draws. The tab landing test also found no jumps across 96 touch, mouse and pen handoffs in Chromium, Firefox and WebKit. In the hardware Search drag replay both renderers had 0.75 CSS px mean and 2.81 px maximum absolute width error at 16 matched positions against the reference. This check compares geometry at equal positions. Timing and finger response still need separate measurements.

## Warm launch on the Mac

The [paired measurements](hardware.jsonl) used Chromium 161 on an M2 Max with both versions served from memory. The [measurement script](../../../../../../site/scripts/measure-coast-latency.mjs) warms each version once and alternates order for eight more pairs per row. The medians below are measured in milliseconds from when the bar became interactive to the first visible canvas state in the DOM.

| Renderer | Width in CSS pixels | Before | After |
| --- | ---: | ---: | ---: |
| WebGL 2 | 402 | 75.55 | 78.25 |
| WebGL 2 | 820 | 80.10 | 78.35 |
| WebGPU | 402 | 48.00 | 53.35 |
| WebGPU | 820 | 46.80 | 50.60 |

Artwork setup began earlier in all four medians. Only the wider WebGL case reached live glass sooner. Keep the eager option off by default. Recheck WebGPU startup under isolated load and measure physical presentation before recommending it more widely. To repeat, pass two extracted `glassloom-web` directories to `node site/scripts/measure-coast-latency.mjs`, baseline first.

# Changing a surface during Linux startup

On December 29, 2026, we compared 16 pairs of new ARM64 Linux windows. Each window drew nine lenses on Mesa 25.0.7 llvmpipe in Docker on an M2 Max. X11 and Wayland ran at 1× and 2× in light and dark modes. We sent C followed by C or Escape 81–100 ms later, using xdotool or wtype. The [grader](../../../../scripts/verify-reveal-priority.py) checked 6,496 screenshots of a four-point strip through three lens sizes, along with the key handlers and Vulkan queue calls.

| Median elapsed time, ms | [Before](before) | [After](after) |
| --- | ---: | ---: |
| Second key handled to updated tint or bare chart, Wayland | 319–347 | 0–29 |
| Second key handled to updated tint or bare chart, X11 | 0–26 | 0–25 |
| First key handled to refracting at the new strength, both backends | 475–507 | 397–423 |
| Worker launch through private draw | 514 | 430 |
| Time inside the private queue submission | 327 | 263 |

The visual intervals bracket the change between screenshot calls. A zero lower bound means the first complete screenshot after input already matched. On dismissal the chart had to stay bare until the next press. On a strength change the new tint had to give way to the correct refracting pixels. The first two rows each cover four dismissals and four strength changes. Only the eight strength changes contribute to the third row.

## Why a second input could stall

The [earlier captures](../early/README.md) showed a tint lingering after Escape. The driver can spend hundreds of milliseconds inside the first private draw. During this call the live window can wait for a surface texture or for its own submission. Six of the eight Wayland follow-up frames overlapped the private submission before the changes. There were no overlaps afterward. Neither X11 set had overlaps.

- The [Linux generator](../../../../scripts/ordinary_shader.py) omits Web control bevels and positive reading zoom in the active standalone shader. Native flags supply only orientation and button state, and a positive zoom requires the general shader. This reduced the module from 43,048 to 31,566 bytes. The [Web hardware replay](../../../web/hardware/motion/README.md) retained all 20 RGB hashes.
- The [worker](../../../../ports/linux/renderer/liquid_glass.rs) gives an immediate follow-up frame priority once a window presents a temporary tint. Only the worker waits. The deadline is two 60 Hz intervals after that first tint. A later live frame wakes the worker early. In these runs all eight Wayland waits ended in 5–15 ms. X11 presented the next frame before the worker needed to wait. A single press without a follow-up can spend the remaining interval waiting. Hidden preparation and ordinary warm draws have no such delay.

The paired recordings used the initial worker notification. We then routed presentation through the shared surface slot so the signal survives a switch lift, adoption by the live window and a resize. The [offscreen probe](../../../../ports/linux/examples/backdrop_regions.rs) checked the worker and live target before and after adoption. All 192 regional and 207 standalone and mixed pixel comparisons matched. Eight new dark windows passed both gestures on X11 and Wayland. This repeat checks the handoff separately from the paired timing comparison.

## Where the stall remains

In a separate [Wayland trial](in-flight/window.log), the first key reached the app 14.6 ms **after** the private submission started. The renderer waited 242 ms to acquire a surface. The [second key](in-flight/timing.json) took 269 ms to reach the handler. A submission in progress cannot yield to later input. This trial used the older 100 ms polling interval to find the mapped window. The early-input grader rejects this timing, and the [regression test](../../../../scripts/test_clear_timing.py) preserves that distinction.

Both sides of the paired comparison used the same 10 ms window discovery interval and required the worker to be running and the chart to be visible before input. The updated runs came first, followed by the baseline in reverse order of gestures and appearances. One sample per condition cannot establish a tail latency, physical display timing or SwiftUI parity.

## Reproduce

Run the saved comparison from the checkout root.

```sh
python3 scripts/verify-reveal-priority.py evidence/performance/reveal/priority
```

For a fresh run use the pinned Linux Docker fixture. Each command opens four isolated windows.

```sh
out=$(mktemp -d)
for theme in light dark; do
    for action in dismiss interrupt; do
        GLASS_APPEARANCE="$theme" scripts/compare-linux --images --clear-chart \
            --first-draw "--$action" "$out/after/$action/$theme"
    done
done
```

For the baseline, use the same capture and diagnostic code, the shared shader and Linux generator from `76a9d463e`, and omit the call to `slot.yield_to_input()` in the private probe. Repeat under `$out/before`. Keep late trials separate and report them. Recorded measurements are specific to this scheduler and driver.

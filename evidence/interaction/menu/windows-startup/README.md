# First visible Windows menu

The [Windows run](https://github.com/cloakyard/glassloom/actions/runs/49001423811) opened the first Layers menu faster in all eight pairs when the application loaded glass bytecode compiled during the build. The median fell from 619.4 to 95.1 ms. The first visible panel, settled panel, repeated opening and resized panel matched their counterparts pixel for pixel inside the root bounds.

| Measurement | Runtime median | Embedded median | Median paired saving | Faster pairs |
| --- | ---: | ---: | ---: | ---: |
| First visible root after input | 619.40 ms | 95.13 ms | 524.09 ms | 8/8 |
| Reopening the same menu | 65.17 ms | 57.35 ms | −0.19 ms | 4/8 |
| Preparing bytecode on the first draw | 509.18 ms | 0.003 ms | 509.18 ms | 8/8 |
| Creating the first device resources | 2.62 ms | 2.50 ms | 0.13 ms | 6/8 |
| Looking up bytecode during resize | 0.004 ms | 0.003 ms | 0.0005 ms | 4/8 |

The [capture driver](../../../../ports/windows/menu_startup.py) used the same debug executable with the same generated HLSL, compiler flags, glass calibration and menu commands throughout. Every window ran in a fresh process. Within each appearance, runtime compilation went first in pairs 1 and 3. Embedded bytecode went first in pairs 2 and 4. Both paths reused the same bytes within the process. The runtime path isolates the cost of compiling on the first draw. It already benefits from caching during resize.

| Appearance | First runtime opening | First embedded opening |
| --- | --- | --- |
| Light, four pairs | 580–675 ms | 80–95 ms |
| Dark, four pairs | 580–688 ms | 86–137 ms |

Each strip below shows rest, first visible root, settled root, Escape, first visible repeat, settled repeat and resize. The last step grows the client from 640 × 340 to 672 × 364 at 96 DPI. Every strip retains the same 122 × 165 pixel region starting at (91, 105).

| Pair | Runtime | Embedded |
| --- | --- | --- |
| Light 1 | [Strip](light/1-1-runtime.png) | [Strip](light/1-2-embedded.png) |
| Dark 2 | [Strip](dark/2-2-runtime.png) | [Strip](dark/2-1-embedded.png) |

## First image after UI Automation Invoke

In a separate replay, the [earlier Windows build](../tree/README.md#windows-ui-automation) initially showed only the closed trigger. With embedded bytecode the first image matched the settled root in both appearances. The driver, capture delays, command sequence and screen coordinates stayed the same. This replay used the default binary without the timing override.

| Appearance | Earlier first image | New first image | New settled image |
| --- | --- | --- | --- |
| Light | [Closed](../tree/windows/light/layers-first.png) | [Open](ui-automation/light/layers-first.png) | [Open](ui-automation/light/layers.png) |
| Dark | [Closed](../tree/windows/dark/layers-first.png) | [Open](ui-automation/dark/layers-first.png) | [Open](ui-automation/dark/layers.png) |

The [grader](../../../../scripts/verify-menu-tree.py) checks all seven UI Automation steps per appearance in both builds. At the early checkpoint, 45,896 light pixels and 45,833 dark pixels changed. At every other checkpoint the full windows matched exactly, including the disabled row, the two selected ancestors and the cleared backdrop after Return.

## What the clock measures

The [report](results.json) keeps the renderer trace, window identity, input duration, and each readback's start time, end time and changed pixel count. Times are in microseconds from the start of pointer injection. A null count marks missing scanlines. The first visible sample is the end of the first valid PrintWindow call with over 250 pixels changed by at least 12 grayscale levels inside the panel. The [grader](../../../../scripts/verify-windows-menu-startup.py) checks that the visible crop matches the settled image and that the closed crop is identical to rest.

PrintWindow can block while the application is drawing. Some windows completed the entire first draw inside a single readback. This experiment measures time to observable application pixels on the Windows Server 2022 software runner. It cannot establish display presentation latency, hardware performance or native SwiftUI timing. Warm results show no consistent speedup.

## Repeat the comparison

Regrade the archive from the repository root with Python, Pillow and NumPy.

```sh
python3 scripts/verify-windows-menu-startup.py evidence/interaction/menu/windows-startup --check-recorded
for theme in light dark; do
    python3 scripts/verify-menu-tree.py "evidence/interaction/menu/windows-startup/ui-automation/$theme" "$theme" \
        --windows --before-windows "evidence/interaction/menu/tree/windows/$theme" --check-recorded
done
```

For new recordings, download the `windows-menu-startup` artifact from the [Windows workflow](../../../../.github/workflows/windows-glass.yml). Extract it under `target/windows-startup-run` and run the following command. It reads the environment record and the sixteen folders under `startup/`.

```sh
python3 scripts/verify-windows-menu-startup.py target/windows-startup-report --capture target/windows-startup-run
```

# Toolbar commands and navigation

These comparisons cover `toolbar` placement and resizing, `ToolbarItem` activation and availability, and `ToolbarItemGroup` navigation, shared feedback and overflow. The [SwiftUI library](../../../reference/interaction/LibraryReference.swift) supplies the selection and two-window workflow. The [adaptive toolbar](../../../reference/interaction/AdaptiveToolbar.swift) supplies the icon groups, disabled command, search field and More menu. Measurements apply to these workflows. Custom toolbar placements, user customization and arbitrary overflow content remain open.

## Navigation on Web

Press Next, move 8 px within the action, then move 60 px down and release. Lake must remain selected. Repeat the outward drag, return to Next and release. The selection must advance exactly once to Lagoon. Tab from Previous and hold Space on Next. The focused face must lift before the selection advances to Larch on release.

The [library showcase](../../../site/src/pages/showcase/library.astro) now uses the same [Glassloom button](../../../ports/web/button.mjs) on all three actions. They share one glass capsule. The action targets stay 44 × 44 CSS px while the face changes size.

| Chromium at 2× | Rest | Holding Next |
| --- | --- | --- |
| Light | ![Light navigation at rest](light-idle.png) | ![Light navigation with Next lifted](light-held.png) |
| Dark | ![Dark navigation at rest](dark-idle.png) | ![Dark navigation with Next lifted](dark-held.png) |

On December 28, 2026, Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 ran both appearances on macOS 27.3.1 (26C91) at 2×. WebKit used WebGPU. Chromium and Firefox used WebGL 2. Playwright drove mouse, keyboard and emulated taps. The [baseline](before.json) used the build before the library change. The [current report](web.json) includes two pointer sweeps at different viewport widths against the [SwiftUI hit map](../../interaction/library-toolbar-capsule/hit/results.json).

| Check | Before | Current |
| --- | ---: | ---: |
| 1200 × 960, click from the center pixel | 78/102 | 102/102 |
| 1180 × 960, click from the measured midpoint | 74/102 | 102/102 |
| Held mouse or Space, face width | 44 px | 47 px |
| Chromium touch hold at 820 × 1180 | 44 px | 60 px |
| Chromium touch hold with reduced motion at 390 × 844 | 44 px | 44 px with pressure tint |

Each sweep clicks offsets −8 through +8 from the midpoint of Previous and Next, starting from Lagoon. SwiftUI leaves offsets −2 through +2 inactive. At 1200 px the replay uses the center pixel. At 1180 px it uses the measured midpoint without rounding. A five-pixel CSS gap alone still let Chromium and WebKit activate Next at +2 in both appearances. A noninteractive spacer now receives those clicks. Aligning the midpoint to a whole CSS pixel keeps the inactive area centered as the page changes width.

The additional replay clicked both sides of each boundary at offsets −3, −2, +2 and +3. It covered Previous, Next and Place actions at 12 viewport widths from 320 through 1440 px, including 704 and 705 px on either side of the layout change. All 576 clicks produced the expected selection or menu state. The Next to Place actions boundary uses the same rule as the SwiftUI navigation pair. That second boundary is a Glassloom consistency check. Fractional browser zoom and mixed display scales still need testing.

All six drag cancellations, re-entries and keyboard activations passed. All twelve compact and tablet taps selected Lagoon. The Chromium hold and cancel used the browser touch protocol. Physical touch and frame presentation remain open.

The [earlier Web navigation replay](../../web/library.json) also matches all 13 selections and button availability states against SwiftUI in each browser. The [adaptive replay](../../web/toolbar.json) checks 4,872 focus samples across the three browsers and two directions. The [Orca toolbar transcript](../../web/toolbar-access.json) includes Pin, More and skipping disabled Copy to reach Share. [Library speech](../../web/access.json) includes Find places, Places and Pine. These speech records used opaque controls on Linux. The Web library places New tab outside the group and Place actions inside. The native standalone command is New Window.

## Desktop comparisons

The 13 navigation steps include selection, a 680 to 500 pt resize, Find, Tab, opening and closing a second window, and returning to the original width. [SwiftUI and Metal](../../interaction/library/results.json) ran on macOS 27.2.1 (26B131) at 2× with standard motion, transparency and contrast. The comparison rechecks captured labels, their image hashes and independent window identities. The capsule replay separately measures both edges of the shared plate and follows nine pointer phases through reversal, release and return. The largest mean absolute settled face error across the 12 desktop configurations was 2.89 on a 0–255 scale.

| Target | Representative evidence | Limits |
| --- | --- | --- |
| macOS | [26 navigation states](../../interaction/library/results.json) and [16 contour frames](../../interaction/library-toolbar-capsule/results.json). [The pressed rim](../../interaction/library-toolbar-capsule/motion/mac/results.json) moved out 1.5 pt in both SwiftUI and Glassloom. | The Mac rim returned after 104 and 113 ms in light and dark versus 98 and 95 ms for SwiftUI. The first library AX trace reported window focus during Find and Tab. The separate adaptive probe exercises control focus. |
| Linux | [104 states](../../interaction/library/linux/light/results.json) on X11 and Wayland at 1× and 2× in both appearances with llvmpipe. The [named AT-SPI follow-up](../../interaction/library-speech/named/navigation.json) reached Find places, Places and Pine. Both [capsule edges](../../interaction/library-toolbar-capsule/linux-contour.json) stayed within 1 pt. | Initial library observations predate the named list and contained incorrect disabled flags. The adaptive replay checks availability separately. The original readbacks do not record presentation time or the Linux host build. |
| Windows | [13 light navigation states](../../interaction/library/windows/light/results.json) with [UI Automation](../../interaction/library-accessibility/windows/light/results.json). The [motion comparison](../../interaction/library-toolbar-capsule/motion/windows/results.json) used [Windows Server 2022 build 20348](../../interaction/library-toolbar-capsule/motion/windows/environment.json) at 96 DPI in both appearances. | Window readbacks only. High DPI, Narrator speech and dark library navigation remain open. |

The [adaptive replay](../../interaction/adaptive-toolbar/README.md) checks inline positions and the associated overflow command order against SwiftUI. Maximum horizontal center differences were 2 pt on Mac and Windows and 2.33 pt on Linux. The [focus replay](../../interaction/adaptive-toolbar/focus/README.md) checks 408 settled keyboard steps across 12 desktop configurations using accessibility trees and painted rings. A captured early Linux highlight lagged focus. The Mac adaptive study used macOS 26.7.3 at 1× with reduced motion and transparency. The [custom search comparison](../../interaction/adaptive-toolbar/search/README.md) records a known design difference at 360 pt where SwiftUI removes the editor and Glassloom retains it. The 588 desktop editing observations test retained selection and re-entry. The separate Place Library replay checks Find and Tab in the content field.

## Repeat

From the repository root, use the [measurement environment](../../../docs/integration.md) and [browser setup](../../../docs/agent-inspection.md#first-replay). Serve the built site locally and set `SITE_URL` to its origin.

```sh
python3 scripts/verify-toolbar-parity.py
python3 -m unittest discover -s scripts -p test_toolbar_parity.py
TOOLBAR_FRAMES=target/toolbar-frames node site/scripts/test-toolbar-parity.mjs > target/toolbar.json
python3 scripts/verify-toolbar-parity.py --supplemental --web target/toolbar.json
```

The [browser replay](../../../site/scripts/test-toolbar-parity.mjs) supports `--baseline` for recording the earlier behavior. The [grader](../../../scripts/verify-toolbar-parity.py) runs the original desktop image and input checks by default. The preview suite uses `--supplemental` after those checks.

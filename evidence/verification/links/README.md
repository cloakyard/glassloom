# Link and Label

The representative comparison passed for macOS, Linux, Windows and Web on December 28, 2026. It covers a text link and the title, icon and combined presentations of a static label. The control has no independent glass layer. The 360 × 340 pt fixture pairs the same 13 pt title and 14 pt dot with the SwiftUI controls on light and dark neutral backgrounds.

## Observations

| Platform | Comparison with SwiftUI | Largest label edge / focus edge difference |
| --- | --- | --- |
| macOS Metal at 2× | [New 27.3.1 comparison](mac/results.json) with Keyboard Navigation off and [27.2.1 with navigation on](../../interaction/links/navigation/results.json). All 20 states agreed in each appearance, including disabled AXPress. | 0.5 / 0.5 pt |
| Linux software Vulkan | [Light](../../interaction/links/linux/light/results.json) and [dark](../../interaction/links/linux/dark/results.json) X11 and Wayland, 1× and 2×. Each window passed 18 states. AT-SPI exposed the new URL and removed the disabled click action. | 3.5 / 3 pt |
| Windows at 96 DPI | [Light](../../interaction/links/windows/light/results.json) and [dark](../../interaction/links/windows/dark/results.json). The UI Automation client retained its link through the destination change, rejected disabled Invoke and opened the replacement. | 2.5 / 2 pt |
| Web at 2× | [Chromium](web/chromium/light/events.json), [WebKit](web/webkit/light/events.json) and [Firefox](web/firefox/light/events.json) on macOS 27.3.1, both appearances. The strongest ink differed by at most two levels out of 255. | 0.5 / 0.5 pt |

The [grader](../../../scripts/verify-link-parity.py) reads pixels from the original captures. It applies the existing link study limits of five sRGB levels per channel and one point for matched Mac typography, with five points for Windows and Linux system fonts. The browser comparison on the Mac uses the one-point limit. All three label layouts held their original glyph and icon positions through the eight sampled press, hover, departure, return, release, focus, disabled and resting states. They neither opened the link nor added a keyboard stop. Each retained its accessible title. The SwiftUI icon-only dot reports AXUnknown while Glassloom reports named static text.

Mouse departure canceled the highlight and release outside opened nothing. Re-entry restored the highlight. A new destination kept its query and fragment. The desktop fixtures intercept URL opens. The Web test intercepts clicks and checks their URLs. The [field guide](../../../site/scripts/test-layout.mjs) separately exercises actual fragment navigation and Back. Space activates a keyboard-focused SwiftUI link. Browser links retain Enter. The [browser replay](../../../site/scripts/test-link-parity.mjs) uses Shift-Tab or Option-Shift-Tab according to the browser's keyboard preference. Its standalone link disables URL dragging to allow re-entry.

Before the fix, disabling a focused link could leave it focused through same-task replacement on all three engines. The replay checks a missing tab index, 0, −1 and 3, double disable and a host redirect from blur. It also checks the disabled link role and static names using Playwright accessibility snapshots. Input was scripted. The new Mac run used the active window, build 26C91 and default motion, transparency and contrast. See [the desktop study](../../../docs/research.md#links-and-labels) for earlier input and capture conditions.

## Repeat

From the repository root, use the Python measurement environment with Pillow and NumPy. The first command checks all archived frames and receipts. The other commands provide a fresh Web and Mac comparison. Use an empty destination for the browser captures and the printed capture directory for the Mac.

```sh
python3 scripts/verify-link-parity.py
node site/scripts/test-link-parity.mjs target/link-replay
python3 scripts/verify-link-parity.py --web target/link-replay
./scripts/compare-button --links
```

Spoken announcements, alternate accents, bidirectional titles, continuous presentation latency, additional display scales and physical touch remain unmeasured by this comparison. The Windows and Linux records come from the prior desktop runs. No claim of speech or optical parity across the framework follows from these two controls.

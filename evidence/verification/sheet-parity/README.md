# Sheet comparison

On December 28, 2026 we regraded the [desktop windows](../../interaction/sheet/) and compared the Web controller with eight original SwiftUI catalog captures. The [grader](../../../scripts/verify-sheet-parity.py) checks the native images against their catalog digests, remeasures pixels and checks the input records before comparing [results](results.json).

## Web

The [catalog](../../../reference/catalog/GesturePage.swift) used a 280 pt detent and a large detent on an iPhone 17 and iPad A16 with iOS and iPadOS 27.3 (24C64). [XCTest](../../../reference/catalog/CatalogTests.swift) pulled down 42 pt and released, then dragged up by 55% of window height. The [phone](../../interaction/apple-27/catalog/0.3/sequence/iPhone.json) and [tablet](../../interaction/apple-27/catalog/0.3/sequence/iPad.json) both returned to the original height and expanded. Web detents include safe area and specify visible height. We supplied 302 and 812 CSS px on the phone and 280 and 1128 on the tablet to compare placement and the drag indicator independently of sizing policy.

| Reference | SwiftUI top and bottom, pt | Web top and bottom, CSS px |
| --- | --- | --- |
| [Phone small](native/iPhone-light-small.png) | 564.3–564.7 and 866 | [564 and 866](web/after/webkit/iPhone/light/small.png) |
| [Phone large](native/iPhone-light-large.png) | 62 and 874 | [62 and 874](web/after/webkit/iPhone/light/large.png) |
| [Tablet small](native/iPad-dark-small.png) | 880 and 1160 | [880 and 1160](web/after/webkit/iPad/dark/small.png) |
| [Tablet large](native/iPad-dark-large.png) | 32 and 1160 | [32 and 1160](web/after/webkit/iPad/dark/large.png) |

The [earlier tablet layout](web/before/webkit/iPad/dark/small.png) centered a 640 px area or the tallest stop, whichever was larger. The bottom gap was 270 px with short stops and 26 px with this 1128 px stop. The revised style uses 20 px at both stops unless the available height or a custom extent requires another inset.

The [earlier phone sheet](web/before/webkit/iPhone/light/large.png) stopped 8 px short of the sides and bottom at full expansion. With [`expandToEdges: true`](../../../ports/web/README.md#swipe-a-row-and-resize-a-sheet), the last interval now takes the sheet from 386 to 402 px wide. The top edge travels 502 px as the bottom moves 8 px, so the grip stays under the contact. Lower stops keep their 8 px margin. The default remains a floating sheet. The grader scans the rendered surface along both axes, checks that it reaches its DOM bounds and compares all four edges to the SwiftUI images. The maximum disagreement across these 24 captures is 0.667 px at the top of the small phone sheet.

At the same display scales, the native indicator measured about 57.3 × 3.7 pt on the small phone sheet and 60 × 4 elsewhere. In 24 captures per build, the earlier 36 × 5 CSS px indicator was up to 24 px too short. It now measures 58 × 4 or 60 × 4. The drag target remains at least 44 px high. This measures the visible mark against its local background. Host text, safe-area policy, material, corner curves and absolute pixel colors are outside this comparison.

The [replay](../../../site/scripts/test-sheet-parity.mjs) ran on macOS 27.3.1 in Chromium, Firefox and WebKit, 402 × 874 at 3× and 820 × 1180 at 2×, each in light and dark. Chromium used emulated touch for dragging, Firefox and WebKit used the mouse. All three used taps and keys. Both [earlier](web/before/trace.json) and [revised](web/after/trace.json) runs returned on release, expanded with one change, rejected background focus, cycled Tab in both directions and restored the opener after Space, Escape and a tap. Reopening reset the height once. The labelled grip reported its orientation, limits and current value. The [24 interruption cases](interruptions.json) repeated the [motion and viewport replay](../sheet-web/README.md) with the new CSS. These are browser measurements. Actual device timing, keyboard movement, spoken output, stylus input and tablet trackpad handoff remain open.

The [compact replay](../../../site/scripts/test-sheet-edges.mjs) checks three stops in each engine with and without Reduce Motion. [Each sample](edges.json) gives x, y, width, height, bottom padding, lower corner radius and accessible height, in CSS pixels. With a 34 px safe area, padding grew from 26 to 34 px. A synthetic touch moved 172 px up from the middle stop, reached the top after another 172 px, reversed and cancelled. Catching the spring 40 ms after release preserved the top position, then a 12 px move tracked within 0.013 px. Reduced motion skipped the spring.

A mock visual viewport tested keyboard clipping and release before a resize notification. Actual browser viewport changes during a mouse drag tested height and width separately. WebKit 27.2 kept the 8 px inset on returning from 820 to 402 px width because both resize events arrived before the compact media query changed. The controller now listens for the query change too. All six runs restored the expanded stop at full width. The grip kept focus and resizing added no change events.

In a separate tap check, all six configurations at `3195d9647` delivered a compatibility click to the stationary grip after touch release. The revised grip claimed the release in all six runs, produced zero clicks, kept focus and left the height unchanged. Escape still restored the opener. This headless tap isolates click delivery. It does not measure focus on a moving sheet in a device WebView.

The built [Dispatch demo](../../../site/scripts/test-dispatch.mjs) also passed the [63-step light and dark keyboard and mouse flows](dispatch.json) in all three engines with the opaque fallback. At 390 × 780 in Chromium, emulated touch moved from 176 to 350 to 456 px, filling the width at the last stop. Arrow Down restored the 350 px floating sheet. Opening and closing the nested reader restored focus, then dismissing the sheet returned focus to the message.

Replaying the generated `glassloom-892cd4966abbb091` module directory produced the same 24 PNG files, browser trace, interruption records and compact cases as the revised source, byte for byte. All module files in `Glassloom-Web-dev-5ae1e7905a83.zip` matched this directory. Running the six compact cases directly from the extracted ZIP also reproduced [edges.json](edges.json). The archive SHA-256 is `5ae1e7905a8364011af0d832dcaadd0826347ae599a7c0b248a8b2a35af2c2d8`.

## Desktop

* The [Mac fixture](../../../reference/interaction/SheetReference.swift) ran on macOS 27.2.1 (26B131) at 2× with Keyboard Navigation on. In each appearance, 18 key and mouse states cover focus, wrapping, blocked background clicks, three cancellations and three confirmations. The largest 288 × 156 pt panel error was 4.936 mean RGB levels out of 255. Over six [motion events](../../interaction/sheet/motion/results.json) per appearance, mean travel error was 1.136 pt in light and 1.468 pt in dark, and zero with Reduce Motion. The [early Escape and rapid reopen](../../interaction/sheet/interruptions/results.json) traces add eight checks per appearance. A further 17 nested states and 12 focus recovery states per appearance check a second dialog and loss of the opener and successor. [Mac AX](../row-actions/README.md) on 27.3.1 additionally verifies 12 focused sheets and restoration to the list in the public library app.
* [Linux](../../interaction/sheet/linux/) covers X11 and Wayland at 1× and 2× on software Vulkan. Each of eight windows contributes six primary states, 15 nested states and 12 recovery states. The verifier checks AT-SPI receipts, focus rings, identical X11 and Wayland pixels, and matching centerline bounds. The Linux example requests Regular glass from the first presentation. Across 32 panels we compared each open frame with the Regular SwiftUI state with the same focus. Maximum mean RGB error was 10.311 in light and 7.801 in dark.
* [Windows Server 2022](../../interaction/sheet/windows/) at 96 DPI matched all 18 keyboard and pointer states per appearance with four further UI Automation actions per appearance. Focus returned to Map options. The tree contained only the named pane and its two invokable buttons when open. Maximum mean RGB error was 11.549 in light and 8.908 in dark.
* The [Dispatch](../../interaction/dispatch/README.md) windows add 63 inputs each for Windows and four Linux configurations, including a scrolling list, three heights, wheel handoff, release and Escape during a drag, plus a nested reader. The 376 pt preview settled at 350 pt. Escape restored 456 pt and a stale release left it in place.

Desktop verification covers these representative sheets. Arbitrary content, native window attachment, Linux and Windows intermediate frames, spoken announcements, other display settings and physical touch remain open.

## Repeat

From the root, run the first command with the Python measurement dependencies. The other commands need site dependencies and installed Playwright browsers. The last argument to the browser replay supplies the earlier files.

```sh
python3 scripts/verify-sheet-parity.py --check-recorded
previous=$(mktemp -d)
git archive 33fa63889 ports/web | tar -x -C "$previous"
node site/scripts/test-sheet-parity.mjs target/sheet-parity ports/web "$previous/ports/web"
node site/scripts/test-sheet-edges.mjs > target/sheet-parity/edges.json
python3 scripts/verify-sheet-parity.py --web target/sheet-parity/after --edges target/sheet-parity/edges.json
node site/scripts/test-sheet-interruptions.mjs
```

To repeat the Dispatch fallback separately, serve the built site on localhost and set `SITE_URL` to its origin. Use the same destination for the browser and grader commands.

```sh
node site/scripts/test-dispatch.mjs target/sheet-parity/dispatch.json
python3 scripts/verify-sheet-parity.py --dispatch target/sheet-parity/dispatch.json
```

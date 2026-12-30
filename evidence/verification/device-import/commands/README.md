# Import commands during device changes

A provider change could run Scan Document on the previous scanner or redirect it to a replacement. The [shared Web command menu](../../../../ports/web/commands.mjs) now cancels an interrupted command before handing it to the app. It also abandons partially built menus and keeps one valid target for a fresh action.

Call `commands.close()` on every device change, including reconnection while the menu is closed. Call `commands.close(false)` to leave focus elsewhere. A host using the [Capture item](../../status-web/motion/README.md) calls `extra.invalidateCommands()`. Once `run()` starts, the application owns the transfer. It must discard late results and close resources.

## Interruptions and recovery

The [same browser driver](../../../../site/scripts/test-device-commands.mjs) exercised the [previous package](before.json), [first cancellation fix](results.json) and [current package](selection.json) with Chromium, Firefox and WebKit. Each replacement offered Scan Document with the same command ID. The test revoked it synchronously while reading the active menu, context or availability. It also changed the provider during label generation and inside the browser's `beforetoggle` event.

| Observation | Before | Current |
| --- | ---: | ---: |
| Interrupted shortcut or invocation ran on the previous provider | 12/18 | 0/18 |
| Interrupted shortcut or invocation ran on the replacement | 6/18 | 0/18 |
| Interrupted availability query returned true | 9/9 | 0/9 |
| Interrupted opening left stale rows, incorrect expansion or an exception | 30/30 | 0/30 |
| Native popover exceptions during host destruction or replacement | 9 | 0 |

Of the 57 interruptions, six destroyed the menu. On the other 51 retries, 42 fresh actions ran exactly once and nine fresh availability queries returned true. A veto leaves the original provider intact. A switch to Edit exposes only Copy. The earlier [focus-return replay](../reconnect/README.md) also covers revocation during dismissal.

The [callback comparison](dispatch.jsonl) repeated 1,000 direct invocations and 1,000 closed-menu shortcuts per engine and build. Every successful action still used one context read, one availability check and one callback. The [driver](../../../../site/scripts/measure-command-dispatch.mjs) counts calls rather than measuring latency.

## What the user sees

The [SwiftUI fixture](../../../../reference/interaction/StatusReference.swift) presents the same three commands on macOS. The [accessibility trace](../../status-mac/menu.json) starts with nothing selected. Only Scan Document is enabled. Down selects that row, skipping Take Photo. All nine Web runs matched the command names, order, enabled states and selection. Each [browser accessibility snapshot](selection.json) contains a named Capture menu. Escape and successful activation restore focus to Capture. In the offline case all three commands are disabled, Enter leaves the menu open and Escape dismisses it.

| Input profile | Open | Down arrow |
| --- | --- | --- |
| SwiftUI status item | ![Mac open](../../status-mac/motion/swiftui-menu/open.png) | ![Mac selection](../../status-mac/motion/swiftui-menu/skip.png) |
| Chromium, dark desktop | ![Desktop open](selection/desktop-open.png) | ![Desktop selection](selection/desktop-skip.png) |
| Chromium, light phone | ![Phone open](selection/phone-open.png) | ![Phone selection](selection/phone-skip.png) |
| Chromium, light tablet | ![Tablet open](selection/tablet-open.png) | ![Tablet selection](selection/tablet-skip.png) |

The Mac system menu was 129 × 82 pt with a 119 × 24 pt selected row. The Web in-page menu was 302 × 134 CSS px on desktop, 250 × 146 on phone and 224 × 144 on tablet. Rows were 40 px on desktop and 44 px for touch. Web uses larger corners, keeps the keyboard focus outline and adapts the background to the page. The Mac capture excludes the desktop behind the menu. These differences remain visible.

The [Mac recording](../../status-mac/motion/README.md) reaches 90% coverage in 62 ms from pointer down. The menu is visible during the hold. The in-page desktop menu opens at full opacity on release. A phone tap begins the shared 400 ms reveal. Scan Document crossed 10–90% opacity in 56–59 ms on the three phone runs, using linear interpolation between samples. The tablet with Reduce Motion opens immediately. The [separate touch comparison](../../status-web/motion/README.md) measures the shared lift against SwiftUI on iOS and iPadOS 27.3 simulators. Browser opacity samples measure computed styles. Hardware frame delivery and identical system-menu timing remain open.

### Selection contrast

Selected labels and shortcuts now both reach **4.58:1** against the standard blue in light and dark appearances. The [stylesheet](../../../../ports/web/commands.css) uses 93% of the [Rust menu](../../../../crates/glassloom/src/menu.rs) accent's sRGB channel values, rounded to whole bytes. The SwiftUI crop's most frequent selected blue is RGB (52, 120, 246). The crop lacks an embedded profile. Interpreting those values with the [Mac display profile](../../status-mac/menu-dark-skip.png) yields sRGB (0, 122, 255). This is a color-space assumption. The Web fill is deliberately darker for small white text.

| Chromium selected row | Original browser fill with white | First shared accent | Current standard | Increased contrast |
| --- | --- | --- | --- | --- |
| [Light phone](before/phone-skip.png) and [tablet](before/tablet-skip.png) | `#add5fe` at 1.53:1 | `#007aff` at 4.02:1 | `#0071ed` at 4.58:1 | `#0064e1` at 5.37:1 |
| [Dark desktop](before/desktop-skip.png) | `#365373` at 7.95:1 | `#007aff` at 4.02:1 | `#0071ed` at 4.58:1 | `#0052d2` at 6.69:1 |

The original dark browser fill had higher contrast. With the first shared accent, the 12 px keyboard equivalent was drawn at 80% opacity, blending white to `#cce4ff` and reducing contrast to 3.08:1. The following desktop test adds a shortcut to Scan Document to measure that case separately from the SwiftUI command set.

| Chromium | [Previous shortcut at 80% opacity](hints-old.json) | [Current shortcut at full opacity](selection.json) |
| --- | --- | --- |
| Light | ![Previous light selection](hints-old/hint-light.png) | ![Current light selection](selection/hint-light.png) |
| Dark | ![Previous dark selection](hints-old/hint-dark.png) | ![Current dark selection](selection/hint-dark.png) |

The grader checks the selected fill, solid label pixels and solid shortcut pixels in separate regions of the Chromium crops. Chromium, Firefox and WebKit also check computed colors after mouse hover and keyboard focus in both appearances. Chromium checks increased contrast, a custom pair and the system Highlight and HighlightText pair in forced colors. The [developer guide](../../../../ports/web/README.md) shows how to set `--selected` and `--gl-command-ink` together. Ratios describe the default enabled selection after the reveal settles. Custom colors, disabled text, edge antialiasing and transient touch previews fall outside that measurement.

### Keyboard navigation

All three engines traversed a 64-command menu forward and backward, crossing a separator and wrapping in both directions. The driver dispatched 128 keyboard events in the page, checking the focused row after every step. Counts below cover that traversal per engine.

| Operation | Previous | Current |
| --- | ---: | ---: |
| Menu-wide selector queries | 128 | 0 |
| Direct checks of row disabled state | 8,192 | 256 |
| Menu bar direction reads | 128 | 0 |

The shared walker checks the current row and then stops at the next eligible one. Skipping disabled commands and searching by prefix can still require a full pass. A separate Playwright keyboard replay reordered rows, disabled three adjacent commands with `disabled`, `inert` and `aria-disabled`, then re-enabled Save Snapshot. It verified arrow navigation, Home, End, repeated-letter search, activation exactly once and focus restoration. The counts measure DOM calls. No wall-clock speedup is inferred.

## Transfers and cleanup

The app generated 48 × 32 PNG files for each provider. The browser decoded the files, drew the committed image and read back two pixels. Every run imported Field record from Scanner, Contour study from Tablet and Delta survey from Camera. A corrupt file preserved the last image. The app then accepted a fresh sketch before a delayed scan reached it. All nine late scans were discarded. All 45 decoded bitmaps were closed, including those discarded.

The [full Chromium camera replay](camera.json) repeated the [17 camera states](../reconnect/README.md), including permission loss, reconnection and navigation during a request. The driver used generated video and an isolated permission setting. No physical camera or microphone was requested. Tests cover the command group and application-owned transfers. Device discovery, paired hardware transfers, OS prompts, physical touch and screen-reader speech remain unverified.

## Repeat

The archived replay ran on December 30, 2026 on macOS 27.3.1 (26C91), headless Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. Playwright drove keyboard, mouse and emulated taps. Profiles were 740 × 520 at 2×, 402 × 874 at 3× and 820 × 1180 at 2× respectively. The [SwiftUI reference](../../status-mac/README.md) used Xcode 27.3, Quartz mouse and keyboard input and macOS accessibility with Keyboard Navigation off.

Use Python with Pillow and the site's Playwright browsers. The camera command additionally requires full Chromium. From the repository root, set `WEB` to an extracted `glassloom-web` package. The current selection run used `glassloom-84a05e662ce0ac94` in preview `cf50bac1c9e7`. The first cancellation fix used `glassloom-f7242e2eebd368ca` in preview `08b0432520e1`. The original module was `glassloom-f756fcd0b6ca4471`.

```sh
check=evidence/verification/device-import/commands/verify.py
python3 "$check"
out=$(mktemp -d)
node site/scripts/test-device-commands.mjs "$WEB" --shots "$out/shots" > "$out/run.json"
python3 "$check" --web "$out/run.json" --shots "$out/shots"
GLASSLOOM_WEB_PACKAGE="$WEB" node site/scripts/test-device-import.mjs > "$out/camera.json"
python3 "$check" --web "$out/run.json" --camera "$out/camera.json"
```

For a local source build, run `node ports/web/build.mjs "$out/app"`, set `WEB="$out/app"` and repeat with a fresh output directory. Omit both `--shots` options to check live interactions and computed colors alongside only the archived pixels. The grader always checks both earlier archives and the current selection archive. To regenerate the earlier hint comparison alone, use `node site/scripts/test-device-commands.mjs "$PREVIOUS_WEB" --navigation-only --shots "$out/old" > "$out/hints-old.json"` with the first cancellation fix.

For the CI interpolation check, add `--step-openings` to the command driver. The [shared test clock](../../status-web/motion/README.md) records all 17 positions on the phone reveal. The archived traces use live frames. Only the live runs measure elapsed time.

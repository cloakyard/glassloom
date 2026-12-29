# Documents, paste and editing in Web apps

[Folio launcher setup](../../../ports/web/README.md#launch-a-document-library) · [Earlier launcher](before.jsonl) · [Extracted Web package](after.jsonl) · [Quill site results](../../web/quill.json)

The Web launcher now gives each draft its own identity, even when the user chooses the same template twice. An app can reject preparation, cancel a pending request and receive the accepted file in a focused editor. The launcher preserves focus on Paste and on the chosen recent item. Reusing an old path cannot open or forget a replacement file through a stale control.

## Comparison conditions

On December 29, 2026, Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 ran on macOS 27.3.1 (26C91), ARM64. Each browser used light and dark appearances at 402 × 874 CSS px with scale 3 and 820 × 1180 with scale 2. The [launcher replay](../../../site/scripts/test-document-launch.mjs) used the public modules and stylesheet from `Glassloom-Web-dev-1c42e69cf7fb.zip`. The source build and extracted module `glassloom-41fd6f1ae5b7a19c` produced identical records. The [editing replay](../../../site/scripts/test-document-commands.mjs) uses the package's command groups, text editors and private clipboard.

The SwiftUI references come from XCTest on [iPhone 17](../../interaction/apple-27/catalog/0.3/sequence/iPhone.json) and [iPad A16](../../interaction/apple-27/catalog/0.3/sequence/iPad.json) simulators running iOS and iPadOS 27.3 (24C64). Both used standard motion, transparency and contrast. The replays check the reference conditions and results before testing the [same outcomes](../../../reference/catalog/CatalogTests.swift). Playwright sent taps and keyboard events. Chromium used simulated touch for holds and drags. Firefox and WebKit used a mouse for these longer contacts.

## Behavior in all twelve browser configurations

| SwiftUI role | Result |
| --- | --- |
| DocumentLaunchView | New trip reached preparation exactly once. Cancelling left the previous preview intact and the same action available and focused. |
| NewDocumentButton | A request blocked competing actions. Escape and Cancel stopped pending work. An error left the template available. Accepting opened a focused editor. |
| DocumentGroupLaunchScene | Create route opened Lagoon. Reopening an existing recent file after unmounting and remounting the launcher returned to its keyed working copy. The original file was still readable. |
| DocumentGroup | Changing Lagoon to Pine updated the active document. A second creation started at Lagoon with no undo history. Reopening the saved first key recovered Pine after a discarded edit. A dirty key refused an ordinary close. |
| PasteButton | Delivery counts were 0, 1, 1, 2 and 3 after unavailable contacts, tap, drag outside, hold inside and repeat. Every accepted clipping contained exactly “Lagoon · 03”. Held Return added one more clipping. |
| TextEditingCommands | With the name field focused, typing X produced ShoreX, Command-Z restored Shore and Shift-Command-Z restored ShoreX. The host's Done button released focus and disabled both commands. A private cut and paste between fields kept separate undo histories. |
| TextFormattingCommands | Select All and Command-U underlined Shore, then removed the underline without losing the selection. Typing Hill replaced the selection. Applying underline to a mixed selection and undoing restored only the first two underlined letters. |

The [unavailable SwiftUI reference](../../interaction/apple-27/catalog/0.3/paste/README.md) used unsupported clipboard data. The Web test used an empty local clipboard. Both delivered zero values and allowed the adjacent action. SwiftUI reported an enabled accessibility element in that state, while Web used a disabled button. The [accepted SwiftUI reference](../../interaction/apple-27/catalog/0.3/paste/accepted/README.md) held for 600 ms and moved 182 points outside before release. Web used 600 ms and 182 CSS px. The comparison checks delivery counts and content, without equating velocity or elapsed rendering time.

With reduced motion, all twelve runs rejected a second mount, a vetoed click and an activation inside a disabled host. A blocked host, late result from a cancelled attempt and completion after teardown could not take over the new session. [File transfer checks](transfers.jsonl) separately cover interruption during import, conflict recovery and exact downloads. See [the transfer protocol](../file-transfers/README.md).

## Layout and rendering work

For a 64-file library, four selections opened a recent item, pasted its text and created twice from one template. A mutation observer counted nodes added under the two file lists. The previous launcher added **1,024 nodes per run**. The current launcher added **zero** in all twelve runs. It kept the original row connected and focused after selection. This measures avoided DOM work. It does not measure frame rate or establish a speed advantage over SwiftUI.

The earlier [tablet view](tablet-before.png) broke Rename across two lines. The [revised tablet view](tablet-after.png) and [phone view](phone.png) show the result after selecting Plan, Copy and Paste. Chromium used WebGPU with SwiftShader launch flags. The images show the launcher at CSS resolution. The site replay also checked all 40 [Folio steps](../../web/folio.json) in both appearances in three browsers.

The six action labels were measured at 17 container widths from 288 to 740 CSS px and five text sizes from 100% to 200% in each browser. Rename split in 28 of 255 layouts before the padding adjustment and in zero afterward. At standard size in left-to-right layout and 200% in right-to-left layout, every visible launcher button measured at least 44 × 44 CSS px. The Recent divider followed the inline end of its column and disappeared in compact layout.

## Wider system fonts and translated actions

Linux CI subsequently caught a split in Rename at 600 and 710 CSS px with 100% text. The narrowest tablet column had room for only 56 px of text after borders and padding. Reducing the horizontal padding from 6 to 4 px on each side leaves at least 60 px at that size. The controls keep the same bounds, and longer translations can still wrap.

On December 30, 2026 the same three macOS browsers ran a [width sweep](label-widths.jsonl) at every integer container width from 288 through 740 CSS px and at 100%, 125%, 150%, 175% and 200% text. These were browser tests with emulated touch at 820 × 1180 and 2×. The first pass kept the actual system font. A second pass added letter spacing only if necessary to bring Rename to 4.2 em at standard size. This reproduced the two failing widths in all three browsers. It simulates a wide label and does not identify the Linux font.

| Module | System font splits | Wide label splits | German and Arabic layouts with clipping or undersized targets |
| --- | ---: | ---: | ---: |
| `glassloom-8f12226db05e5809` | 0 / 6,795 | 129 / 6,795 | 0 / 13,590 |
| `glassloom-e8241688b221d687` | 0 / 6,795 | 0 / 6,795 | 0 / 13,590 |

At 740 px with standard text all six actions still share one row. German and right-to-left Arabic are test strings. The check permits multi-line translations and requires every line to stay within a button measuring at least 44 × 44 CSS px. The Linux runner and physical devices were outside this local sweep.

Run `node site/scripts/test-document-launch.mjs "$PACKAGE_DIR" --all-widths` for the full sweep. Add `--baseline` for the earlier module. The archived rows keep each engine’s iPad light profile, where the width checks run. The default CI replay keeps the original 85 layouts and adds 165 per engine for wider text, German and Arabic near the compact and tablet transitions.

## TextInputBorderShape

The [Quill comparison](../../../site/scripts/test-input-border.mjs) follows SwiftUI's [input outline fixture](../../../reference/catalog/AdaptivePage.swift). It uses Quill's real Find field with the renderer disabled and changes only the measurement size and colors. At 240 × 100, the point (16, 5) must be black for the capsule and white for the rounded rectangle. The center must stay white and the frame must remain fixed. The test then enters Hill and checks that switching to square corners retains the text.

All twelve [earlier measurements](border-before.jsonl) returned white at the capsule corner. All twelve current measurements in the [Quill results](../../web/quill.json) returned black for the capsule and white for the rounded shape. At standard size the field kept a 22 px radius. With 200% text the field grew to about 54.6 px tall. Its radius now grows to about 27.3 px instead of stopping at 24 px. The CSS and [glass surface](../../../ports/web/surface.mjs) both clamp the selected radius to half the short edge.

## What remains unverified

These checks cover in-session Web behavior. They leave operating system clipboard permissions and formats, multiple paste items, persistent file identity across moves or relaunches, crash recovery, provider conflicts, native rich text interchange and physical device input open. The keyboard checks used simulated shortcuts. They do not cover hardware keyboards, real candidate windows or spoken feedback. The glass screenshots and two outline samples cannot establish optical or motion parity.

Run the package checks after installing the site's Playwright dependencies. Replace the folder with the directory containing the extracted Web README. The site replay requires a running site preview.

```sh
node site/scripts/test-document-launch.mjs /path/to/glassloom-web
node site/scripts/test-file-transfers.mjs /path/to/glassloom-web
SITE_URL=http://127.0.0.1:4321 npm --prefix site run test:web
```

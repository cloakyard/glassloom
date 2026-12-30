# Which controls should Glassloom keep?

Start with surfaces, buttons, switches, sliders and pickers. They recur across the shipped examples and share gesture handling, glass layers and motion. Navigation, search, text input and lists belong in the same interaction checks. Use a focused example for each specialized workflow, such as editing a large table.

## What changed in 0.3

The [developer catalog](../../../docs/controls.md) lists 104 entries. The [verification record](../../../docs/components.md) also follows 15 variants, five actions and ten deferred roles across four platforms. The [scope file](../../../docs/control-catalog.json) assigns every role once. Use `python3 scripts/progress.py --control PasteButton` to find its parent and outstanding comparisons.

- Removed standalone Paste and New Document factories. Folio and Studio use standard buttons. Folio reads the clipboard at activation and avoids copying text to decide whether the button is enabled. Studio dispatches the same New Draft action as the keyboard shortcut.
- Removed the inspector and toolbar group factories. The View menu retains the existing shortcuts. The shared command definitions are reused across triggers.
- Removed fixed device actions from both libraries. Lightbox supplies its own commands. The provider is checked again before activation.
- Removed three obsolete reference listings from the catalog. Navigation uses stacks and split views. Menus use Menu and the contextMenu modifier. The three old names never had separate implementations or counted toward the 134 verification targets.
- Moved the sound and notification form to the [Preferences example](../../../site/src/preferences.mjs). Its keyboard shortcuts and field names belong to that form. Applications can compose a picker, switch and slider with their own form model.
- Removed both Library controllers from the default Web import. The standalone package still supplies them as opt-in [list](../../../ports/web/library.mjs) and [settings](../../../ports/web/library-settings.mjs) modules.
- Replaced custom toggle and choice handling in [Glass in motion](../../../site/src/pages/showcase/interaction.astro), [Shapes](../../../site/src/pages/showcase/shapes.astro) and [Postcard](../../../site/src/pages/showcase/postcard.astro) with the shared switch and picker. Postcard draws the picker on the same live surface.

## What the inventory measures

The [desktop inventory](desktop.md) maps 134 catalog roles to 106 Rust types in 47 modules. Fourteen starters and eleven app examples reference 94 roles. Other examples cover the remaining 40. The audit now follows shared source files, including the material chart on Linux and Windows, and distinguishes a relative corner from a layout modifier.

The [Web inventory](web.json) counts direct named imports in application files. Of 90 exports, 24 occur in multiple files, 57 in one and nine have no direct match. The most frequent are mountSurface (29), mountTouchSlider (20) and shapeLayer (20). Static imports can be unused. A single import can serve many pages. React wrappers, dynamic calls, local re-exports and use inside Glassloom can hide dependencies. Neither inventory measures external app usage.

| Web exports absent from direct app imports | Reason to keep |
| --- | --- |
| arrangementFrames, editorDefaults | Pane layout and editor, slider and refresh policies use these internally. |
| concentricLayer | Nested glass surfaces can [inherit corners from a window or frame](../../verification/concentric-web/README.md) as the layout changes. |
| createGlassRenderer, lensParameters | Low-level rendering and material packing underlie the surface and GPU checks. |
| mountLazyCollection | Tables and virtual pickers use the same scrolling engine. |
| loadIntrinsicGrid, mountDisclosure, mountStepper | Content-sized forms, expandable sections and numeric input have independent interaction checks and integration instructions. |

The [independent app review](independent-apps.md) found direct matches for 94 of 134 roles across four public SwiftUI projects. In particular, 32 of the 40 roles absent from the starter and app sample appeared in independent code.

## Cost of the Web entry

On December 29 and 30, 2026 we traced the files loaded during a clean ES module import on Node 26.15.1. The first two builds differ only in packaging of the three app controllers. Later builds moved fixed capture commands into the app, validated command targets and protected marked text during editing. The slider changes align slow pickup with the Rust input window, preserve the origin on reversal and share projection between live and delayed releases. The last row uses [direct imports](../../../ports/web/README.md#load-only-the-controls-a-page-uses) from the latest build.

| Import | Eager modules | Raw JavaScript bytes |
| --- | ---: | ---: |
| Full entry before removal, glassloom-b37bfd0c5483216a | 60 | 912,836 |
| Full entry after removal, glassloom-071387ad40bd2ea2 | 57 | 889,216 |
| After device preset removal, glassloom-827f5224ebe13c85 | 57 | 888,773 |
| After command validation, glassloom-be5c6eb2d8b7393d | 57 | 889,145 |
| After editing fixes, glassloom-34da3d01636d58ea | 57 | 889,865 |
| After slider pickup alignment, glassloom-8106b9ff0ad6389b | 57 | 890,054 |
| After slider reversal and lift fixes, glassloom-e712b4a7a0c33a69 | 57 | 890,427 |
| After sharing live and delayed slider projection, glassloom-253304f501b38f03 | 57 | 890,372 |
| After badge and toolbar changes, glassloom-f25a67f8ae3caa35 | 58 | 896,146 |
| After custom overflow commands, glassloom-19d60fe4c7d3a7c1 | 58 | 897,186 |
| After Clear groups and table fixes, glassloom-637edd3e098190bf | 58 | 899,053 |
| After touch edges and nested commands, glassloom-0247bec956d5e72f | 58 | 901,756 |
| After inspector sizing and touch grip fixes, glassloom-e1819de68c1c0fd7 | 58 | 902,717 |
| After sheet boundary swipes and full-screen cover routing, glassloom-6f0ab540f1976755 | 58 | 907,556 |
| After popover attachment and anchor tracking, glassloom-68be0c32cde1475e | 58 | 910,705 |
| After sharing slider and button feedback in the color picker, glassloom-faa2aa551b19b516 | 58 | 911,882 |
| After Web editor undo, plain draft and mixed direction changes, glassloom-abcd77bdad9aa63f | 58 | 912,952 |
| After file transfer recovery and shared launcher presentation, glassloom-18dc2c8a3b86caab | 58 | 916,103 |
| After document launcher fixes, glassloom-41fd6f1ae5b7a19c | 58 | 919,269 |
| After adaptive layout and focus changes, glassloom-0c462cb79ad71ac8 | 58 | 921,584 |
| After window and launcher changes, glassloom-e8241688b221d687 | 58 | 925,679 |
| After shape masks and share previews, glassloom-46f9f90a4b18f93a | 58 | 931,493 |
| After automatic concentric corners, glassloom-72e228b518c2b1e8 | 58 | 937,418 |
| After wrapper motion and observer reuse, glassloom-e46deeb8134aaced | 58 | 938,569 |
| After retaining control observers and corner ownership, glassloom-47a24928d647e41d | 58 | 939,660 |
| After tab grip and standard ink changes, glassloom-0760028d00538ae0 | 58 | 939,956 |
| After drag and text protection changes, glassloom-46e54e5d8846beee | 58 | 941,642 |
| After pen cancellation and color balance, glassloom-0739c9e97c467abf | 58 | 941,894 |
| After share input validation, glassloom-67ec106dc39ec3c7 | 58 | 942,374 |
| After guide links and status panel focus, glassloom-a629ee335e17194d | 58 | 946,517 |
| After open Help controls and paused material updates, glassloom-23db107b5bb4811d | 58 | 948,877 |
| After embedded status panel fixes, glassloom-9d303716b3d15f56 | 58 | 950,356 |
| After Help and link contact cancellation, glassloom-b470fae4aa66bc37 | 58 | 953,796 |
| After foreground reads and covered selection handling, glassloom-46b566800928947a | 58 | 955,713 |
| After editor focus, command cancellation and drag updates, glassloom-c6b4c8e9c84a6de4 | 58 | 958,199 |
| After tablet Search focus recovery, glassloom-e849f15bdf059960 | 58 | 958,357 |
| After Help sizing in tall rows, glassloom-9ef6369ef6f7635e | 58 | 958,357 |
| After interrupted gestures and tablet fallback motion, glassloom-a76b965ed64a379d | 58 | 963,764 |
| After tab and slider input changes and Search sizing, glassloom-b29906564600f0ba | 58 | 966,921 |
| After visual viewport tracking, glassloom-9053855589437a01 | 58 | 967,388 |
| After shared WebGL shaders and Search focus, glassloom-8ea99e761229fb7a | 58 | 969,424 |
| After eager WebGPU submission and wide Search exits, glassloom-a7eb818351f0b73d | 58 | 970,450 |
| After brief panel focus exits, glassloom-fc25c195e95b2a86 | 58 | 971,379 |
| After the Coastline dock shader, glassloom-b0d7979184ed1a70 | 58 | 971,829 |
| After eager WebGL submission and the reduced-motion Search fix, glassloom-212af6cf27b3c877 | 58 | 972,303 |
| After the mouse drag fix, glassloom-bb3c45027b4ebce3 | 58 | 972,625 |
| After interruptible Help transitions, glassloom-7bcbf0443f2b496a | 58 | 975,626 |
| After guarding transformed dialog exits, glassloom-787111effd5d1257 | 58 | 976,252 |
| After status input and command invalidation fixes, glassloom-f756fcd0b6ca4471 | 58 | 976,812 |
| After interrupted Web command handling, glassloom-f7242e2eebd368ca | 58 | 978,655 |
| After live Web menu navigation and shortcut contrast, glassloom-84a05e662ce0ac94 | 58 | 979,054 |
| After interrupted material updates, glassloom-f45bd1de55732ca7 | 58 | 979,277 |
| After menu diffusion, glassloom-f2e7a9edc014537e | 58 | 979,550 |
| After Web appearance handoff, glassloom-fa4914b36b85a3f3 | 58 | 979,729 |
| After restoring the held tab lens, glassloom-55c7651390cb05ed | 58 | 979,985 |
| After Search recovers on wider layouts, glassloom-bbad8a9e43f6646a | 58 | 980,588 |
| After reusing tab and picker ink during mouse drags, glassloom-54392c512faf6791 | 58 | 981,012 |
| After sharing tab and picker pressure samples, glassloom-2fb19230da30eeba | 58 | 981,678 |
| After [skipping gaps on live backgrounds](../live-bands/README.md), glassloom-278be39c825341a8 | 58 | 982,077 |
| Surface, shader loader, button, slider, switch and picker | 20 | 414,638 |

The default entry now loads 68,842 more bytes of JavaScript than before removal. Direct imports save 567,439 bytes for the illustrated form. These measurements exclude compression, CSS, shaders, lazy loading, bundler optimizations and runtime timing.

## Checks after removing the presets

On December 29, 2026 the development package passed the following checks on an Apple silicon Mac with macOS 27.3.1 (26C91), Xcode 27.3, Rust 1.101.0 and Node 26.15.1.

### Rust and desktop

- After the shared editor changes, 596 Rust library and integration tests and five documentation examples passed. The earlier package check ran 593 tests and five documentation examples. A fresh install of that package verified all 13 archive checksums, built 14 starters, passed 51 consumer tests and exercised slider increment and decrement through accessibility.
- The compiler rejected each of the five removed factories and three capture actions by name. Among 158 Rust source files in the archive, only the Lightbox starter defined the capture actions. [Installed API checks](../../../scripts/check-registry) require the shared replacements. Regression tests inject each retired API into mock documentation and require rejection.
- The [Mac replay](mac-actions.json) at `863ee575a` reproduced the two earlier reports for 238 frames each, including the one at `a639ad3f2`. The M2 Max probe used a 2× display, scripted pointer and keyboard input, and native menu commands. Studio covered 37 states, Lightbox 39, Folio 40 and Notebook 61 in each appearance. The grader converts embedded color profiles to sRGB and checks the actual backing scale and foreground window before measuring controls.
- The shared graders also reproduced all 1,352 archived desktop frames across macOS, Windows and Linux. Windows ARM64 passed `cargo check` for the library, tests and examples with and without `windows-glass`. The fresh guest runs below use separate captures.

### Rust input normalization

The [microbenchmark](../../../scripts/bench-edit-input.rs) checks the previous and current outputs for equality, then measures just the input conversion. It alternates the order of two optimized Rust functions, drops one warm-up round and reports the median of 15 batches on the M2 Max with both VMs stopped. The [raw results](edit-input.csv) include the batch sizes and whether the new function borrowed the input.

| Input | Previous | Current |
| --- | ---: | ---: |
| Single-line keystroke | 26.68 ns | 2.56 ns |
| Document keystroke | 55.34 ns | 2.48 ns |
| Japanese text and emoji, 14 bytes | 35.13 ns | 6.74 ns |
| Plain field, 68 KiB | 63.60 µs | 21.01 µs |
| LF document, 68 KiB | 27.15 µs | 2.75 µs |
| CRLF document, 72 KiB | 45.17 µs | 45.61 µs |
| Mixed field, 52 KiB | 97.40 µs | 41.10 µs |

The first five inputs require no temporary string. Mixed field input uses one buffer and retains the number of UTF-16 units. CRLF document conversion was about 1% slower here. These timings exclude keystroke delivery, composition, layout and presentation. They cannot establish a speed advantage over SwiftUI.

```sh
rustc --edition=2024 -O scripts/bench-edit-input.rs -o target/bench-edit-input
target/bench-edit-input
```

### Desktop replay in UTM

[Windows 11 ARM64](windows-actions.json) ran Studio, Folio, Lightbox and both Notebook appearances on build 26300 at 96 DPI. Each pass checked 208 frames with scripted pointer and keyboard input, split into 37, 40, 39 and twice 46 states. The graded reports matched before and after the shared editor change (`4518e0049` and `147ad2f48`). A matching report means the measured states agreed. It does not require identical pixels.

[Ubuntu 26.10 ARM64](linux-actions.json) passed the same 208 states at 1× on X11. The guest ran Linux 7.3.0-23-generic with Mesa 26.2.4 lavapipe and a private Xvfb display. The initial Studio and Folio captures exposed the previous client’s pixels in a newly focused child. The recorder now retains that first sample, waits 750 ms for the new client to paint and rechecks the foreground window. Eight Studio windows and one Folio window provided separate mapping samples in the successful rerun. This delay applies only to the recorder. This replay checks settled states. Animation speed, physical GPU timing and a fresh Wayland run remain separate checks.

The [Linux capture summary](linux-captures.json) records the build and digests of the frame and trace sets. The three additional editor runs account for 54 of its 262 frames.

The [Windows Daybreak run](https://github.com/cloakyard/glassloom/actions/runs/52489807409/job/162384823176) failed a separate comparison of the midway and rising frames. The readback lost pixels 64 through 703 on row 15 of the midway frame. The recorder now retries a long black gap at the edge of an isolated scanline. The regression check flagged the three known damaged captures among 3,997 images and retained ten legitimate resize strips. The [fresh Windows Server 2022 replay](https://github.com/cloakyard/glassloom/actions/runs/52495816954/job/162405076480) at `44751701d` passed all 36 states with the original pixel limits. The sky region in the two frames, rows 10 through 303 across the 704 px client, matched byte for byte. We also verified the downloaded archive digest and ran [the desktop grader](../../../scripts/verify-daybreak.py) again locally.

At the same revision, the [Preferences replay](https://github.com/cloakyard/glassloom/actions/runs/52495816865) passed on macOS 26.7.3 with Keyboard Navigation enabled and Windows Server 2022 at 96 DPI. The [28 keyboard and accessibility states](../../interaction/preferences-focus/README.md) and [42 availability states](../../interaction/preferences-availability/README.md) included 46 focus moves per host. Both focus sequences matched the archived Linux X11 and Wayland results at 1× and 2×. The Linux comparison reused earlier captures. Neither hosted job measured spoken feedback.

### Editing on both guests

The [shared replay](../../../docs/agent-inspection.md#compare-editing-on-windows-and-ubuntu) passed all 51 keyboard and focus states in each VM. The [comparison report](editor-parity.json) uses 54 frames per guest, including three initial captures. Windows UI Automation and Linux AT-SPI agreed on the focused control, exposed text and selected text at every applicable step. The Linux fixture offered raw UTF-8 to prevent GTK from rewriting CRLF before Paste. The single-line field received two spaces for CRLF and the document received one newline. Undo restored the previous selection in both.

| App | States | Visible selections | Largest difference in x, y, width, height (px) |
| --- | ---: | ---: | --- |
| Library | 13 | 5 | 0, 1, 0, 0 |
| Search | 13 | 5 | 0, 1, 0, 0 |
| Trail Notes | 25 | 13 | 0, 1, 2, 0 |

Copy and Cut each had to publish the selected character. Before Cut, the recorder wrote a different clipboard value so the earlier Copy could not mask a missing write. The two protected operations preserved the clipboard and the painted selection. Neither accessibility provider exposed a text interface for the protected field. The comparison rejected four altered recordings with incorrect focus or clipboard results. Spoken output and interactive input method candidate panels remain unverified by these tests.

The [editor grader](../../../scripts/edit_replay.py) also checked the saved guest captures for the following failures.

- All 14 nonempty, focused Windows insertion ranges had one caret rectangle inside the field. We checked the line and endpoint against the painted selection or the final changed glyph of a mixed paste. Empty controls and password fields have no corresponding caret measurement.
- Ubuntu reported 48 editable entries and three password states. The replay rejects a changed role and any unrecognized fields in the protected record without printing its contents.
- Both Trail Notes runs logged the same 27 UTF-16 selection changes from the app. These describe selection at render time. The accessibility clients observe focus in a separate step. The grader allows a click or Select All to share a paint with the following action, while requiring every committed selection change.

Regrading edited copies rejected all 70 invalid cases. We moved each of the 14 reported carets to the wrong column, replaced each of the 51 roles, changed a title or document insertion offset on each host and added an unexpected password value. The [regression tests](../../../scripts/test_edit_replay.py) also exercise missing and duplicate rectangles, coalesced clicks and protected metadata.

On macOS the [inspector suite](../../../scripts/test_inspect_macos.py) passed 57 tests, including the 447 scripted scenarios across 16 scenes with frame capture. The Web inspector passed 45 tests. These exercises use simulated contacts and clocks for motion studies. They do not measure physical touch latency.

### Web

Three builds of `glassloom-2fb19230da30eeba` produced the same 517,517-byte preview ZIP with SHA-256 `f125b3929e3f280225cb814b362725d0148b1f906d56139ec0d635ee8dee10a3`. [Sharing tab and picker pressure samples](../dock-pressure/README.md) added 666 bytes to the default and form imports and 199 bytes to the ZIP. All 86 checksums and 85 runtime and example files matched. The [standalone consumer](../../web/consumer.json) passed in Chromium, Firefox and WebKit on rerun. The extracted package passed the React checks, 18 window profiles, 720 slider handoffs, 24 pointer cases and all 480 pressure replays.

The first Chromium run reported a WebGL 2 invalid operation at 64 × 64 CSS pixels. Both the warmup and the last resize use that size. The original log cannot establish which failed. Both isolated replays passed against the ZIP. To record the precise copy or upload if this recurs, point `GLASSLOOM_WEB_PACKAGE` at the extracted `glassloom-web` folder and run the following from the repository root.

```sh
GLASSLOOM_TRACE_WEBGL=1 node site/scripts/test-web-consumer.mjs --surface-budget
```

Three builds of `glassloom-54392c512faf6791` produced the same 517,318-byte preview ZIP with SHA-256 `f7fec65fd506d0c4af1a0de1198f9427aa335dcca99416583ebd8cf390118ee8`. All 86 checksums and 85 runtime and example files matched. [Reusing tab and picker artwork](../dock-pointer/README.md) added 424 bytes to each import path and 159 bytes to the ZIP. The [standalone consumer](../../web/consumer.json) and extracted React editor passed in Chromium, Firefox and WebKit. The extracted modules passed 720 slider handoffs and [18 window profiles](../../verification/window-scenes/README.md).

Three builds of `glassloom-bbad8a9e43f6646a` produced the same 517,159-byte preview ZIP with SHA-256 `21be64747089e1b6fe97eceddb105bd543f99ea21e0c356d9753d2100f21a45b`. All 86 checksums and 85 runtime and example files matched. [Restoring tabs when Search widens](../../verification/search-focus-loss/split/README.md) added 603 bytes to the full entry and 139 bytes to the ZIP. Direct imports were unchanged. The [standalone consumer](../../web/consumer.json) and extracted React editor passed in Chromium, Firefox and WebKit. The extracted modules passed 720 slider handoffs and [18 window profiles](../../verification/window-scenes/README.md).

Three builds of `glassloom-55c7651390cb05ed` produced the same 517,020-byte preview ZIP with SHA-256 `27867411628397362412204a08c70f37392783b344d3c637e74f1c8d2efa887c`. All 86 checksums and 85 runtime and example files matched. [Keeping the tab lens under a held finger](../../verification/dock-occlusion/motion/README.md) added 256 bytes to each JavaScript import path and 101 bytes to the ZIP. The [standalone consumer](../../web/consumer.json) and extracted React editor passed in Chromium, Firefox and WebKit. The extracted modules also passed 720 slider handoffs and [18 window profiles](../../verification/window-scenes/README.md).

Three builds of `glassloom-fa4914b36b85a3f3` produced the same 516,919-byte preview ZIP with SHA-256 `9547ae76b7e88d8e8543c830657260a6c591f775a8351c56e766e8aab8767951`. All 86 checksums passed and all 85 runtime and example files matched. Keeping [both rows current during a material replacement](../../verification/material-preferences/replacement/README.md) added 179 bytes to each JavaScript import path and 58 bytes to the ZIP. The extracted [standalone consumer](../../web/consumer.json) and React editor passed in Chromium, Firefox and WebKit. The same package passed 720 slider handoffs with and without reduced motion and [18 window profiles](../../verification/window-scenes/README.md).

Three builds of `glassloom-f2e7a9edc014537e` produced the same 516,861-byte preview ZIP with SHA-256 `b16ab1c578dd3c480485d36e9c99d7e4ce0687267779f998fee63b67a35b496e`. All 86 checksums passed. The 85 runtime and example files matched the tested build. [Menu diffusion](../../verification/menu-native/diffusion/README.md) added 273 bytes to both import paths and 993 bytes to the ZIP. The [standalone consumer](../../web/consumer.json) and the extracted React editor passed Chromium, Firefox and WebKit. The extracted package also passed all 720 slider handoffs and 18 window profiles.

Three builds of `glassloom-f45bd1de55732ca7` produced the same 515,868-byte preview ZIP with SHA-256 `cebfcfbdad72f8cd056895a42ff1f8afeed1cc83ee4b7c9534df9babf2db5d50`. All 86 checksums and all 85 runtime and example files matched. The [material preference fix](../../verification/material-preferences/handoff/README.md) added 223 bytes to both imports and 39 bytes to the ZIP. The extracted preview passed 308 preference changes, 720 slider handoffs, 18 window profiles and the React consumer.

Three builds of `glassloom-84a05e662ce0ac94` produced the same 515,829-byte preview ZIP with SHA-256 `cf50bac1c9e78d2c67adc4f50980c2fd76b6aa160e51cd62a8152c4508074c31`. All 86 checksums passed and all 85 runtime and example files matched the build. [Live menu navigation and shortcut contrast](../../verification/device-import/commands/README.md) added 399 bytes to the entry and 181 bytes to the ZIP. The direct imports stayed the same size. The extracted package passed 720 slider handoffs, 18 window profiles and the React consumer.

The [device command fixes](../../verification/device-import/commands/README.md) added 1,843 bytes to the entry and 634 bytes to the ZIP. Three builds of `glassloom-f7242e2eebd368ca` produced identical 515,648-byte ZIPs with SHA-256 `08b0432520e1df5767458c138a20e703f774bc3213fdf142eacf2744e608b191`. All 86 checksums passed. All 85 runtime and example files matched the copies in the extracted package.

The [status menu replay](../../verification/status-web/motion/README.md) covers held touch, mode changes and disconnected command providers. The fixes added 560 bytes to the default entry and 195 bytes to the compressed package. Three builds of `glassloom-f756fcd0b6ca4471` produced identical 515,014-byte ZIPs with SHA-256 `6bef35eb91d4146bbe6d64d13e7a929480b4479e25a3d2e24f013b0f50b303e8`. All 86 manifest checks passed. The 85 runtime and example files matched the extracted copies byte for byte.

The [Help exit checks](../../verification/help-web/motion/README.md) added 626 bytes to the default entry and no new imports. Three builds of `glassloom-787111effd5d1257` produced identical 514,819-byte ZIPs with SHA-256 `7a865b3f43fa2cce497e0131aecd1f185f4a3669dcac6955798b2982b41c676f`. The standalone [consumer](../../web/consumer.json), 86 checksums, 85 file comparisons, extracted React editor, 720 slider handoffs and 18 window profiles passed. The matching runtime passed 396 modal handoffs, 24 sheet interruptions and 12 nested frame cases.

The [interruptible Help popover](../../verification/help-web/motion/README.md) added 3,001 bytes to the full entry. Direct form imports stayed at 412,218 bytes. Three builds of `glassloom-7bcbf0443f2b496a` yielded identical 514,586-byte ZIPs with SHA-256 `a0f70f191c43b7991f5dd542b4fe2b4c2e75bf59513b2a8e32391d16c02188c3`. All 86 checksums and 85 runtime and example file comparisons passed. The [consumer](../../web/consumer.json), React editor, 720 slider handoffs, 18 window profiles, 12 Help motion profiles, 18 local Help cycles and 15 guide openings passed.

The [mouse drag fix](../../interaction/convergence/search-mobile/compact/immediate/README.md#mouse-and-touch-on-the-packaged-controls) added 322 bytes to both import paths. Three builds of `glassloom-bb3c45027b4ebce3` produced identical 513,644-byte ZIPs with SHA-256 `edeb1603a8e0a008ea4ca5aa1dda41fbab174520fdd922802daea133294852e9`. The [consumer](../../web/consumer.json), all 86 checksum checks, 85 runtime and example file comparisons, the React editor, 720 slider handoffs and 18 window profiles passed.

[Earlier WebGL submission and the tablet Search preview](../../interaction/convergence/search-mobile/compact/immediate/README.md) added 474 raw bytes to both import paths. Three builds of `glassloom-212af6cf27b3c877` produced identical 513,539-byte ZIPs with SHA-256 `982285349c211b0f9ba02814d25b16239238bdad9b6391a44e2bd228cfb24eea`. All 86 checksums passed and all 85 runtime and example files matched the tested build. The [standalone consumer](../../web/consumer.json), React editor, 720 slider handoffs and 18 window profiles passed across Chromium, Firefox and WebKit.

[Coastline’s dock](../../interaction/convergence/search-mobile/compact/dock/README.md) adds 450 raw JavaScript bytes to both import paths. The WebGL 2 driver receives 13,329 fewer bytes for the first glass program. Three builds of `glassloom-b0d7979184ed1a70` produced identical 513,357-byte ZIPs with SHA-256 `69c311827189ade5979caac71ca9f462de0943f97f236a797682c99c840db956`. All 86 checksums passed and all 85 runtime files matched the tested build. The [consumer](../../web/consumer.json), React editor and 720 slider handoffs passed in Chromium, Firefox and WebKit. The extracted app also passed 18 window profiles.

The [embedded panel changes](../../verification/status-web/README.md#when-focus-leaves-and-returns-immediately) added 929 bytes to the full JavaScript entry without changing the six direct imports. Three builds of `glassloom-fc25c195e95b2a86` produced identical 513,156-byte ZIPs with SHA-256 `19a0fd7490c2701ac808afa5a7948cc31d1807146e45e60c0ef5a659a5d1fcaa`. The extracted package passed all 86 checksum checks. All 85 runtime files matched the standalone build. The [consumer](../../web/consumer.json) passed in Chromium, Firefox and WebKit.

Three 512,909-byte preview ZIPs of `glassloom-a7eb818351f0b73d` matched with SHA-256 `131336b43cab2cb34c2dcc4e7d6ac11d700a7e331b0be51933aed56e2b544fcf`. The [first live frame and keyboard changes](../../interaction/convergence/search-mobile/compact/ready/README.md) added 294 bytes to the ZIP and 1,026 raw JavaScript bytes to the entry. The inventory still contains 90 exports and 58 eager modules. All 86 checksums passed and the 85 runtime files matched both simulator builds. The [standalone consumer](../../web/consumer.json) passed in Chromium, Firefox and WebKit. The extracted ZIP passed React checks, 720 slider handoffs and 18 window profiles.

Three 512,615-byte preview ZIPs of `glassloom-8ea99e761229fb7a` matched with SHA-256 `c4a515d172b49abe64da00d52527933d49362429f10d057d3b9832bf8df16dec`. The [Search and WebGL changes](../../interaction/convergence/search-mobile/compact/launch/README.md) added 774 bytes to the ZIP and 2,036 raw JavaScript bytes to the entry. The inventory still contains 90 exports and 58 eager modules. All 86 checksums passed and the 85 runtime files matched the simulator builds. The [standalone consumer](../../web/consumer.json) passed in Chromium, Firefox and WebKit.

Three 511,841-byte preview ZIPs of `glassloom-9053855589437a01` matched with SHA-256 `d73c818af6200ac2f8410c0b7329aca21f74be0cd9e491143a188e2055481d69`. Tracking the [visual viewport](../../interaction/convergence/search-mobile/compact/handoff/README.md#keeping-glass-under-the-field-when-the-keyboard-moves) changed the ZIP size by +119 bytes and added 467 raw JavaScript bytes. All 86 checksums passed. All 85 runtime files used on the simulators matched the extracted package. The [consumer](../../web/consumer.json) ran in Chromium, Firefox and WebKit. The module and export counts stayed fixed.

Three 511,722-byte preview ZIPs of `glassloom-b29906564600f0ba` matched with SHA-256 `63f9b31955e7acf8bf7ed2d7a03c816b38d6ce0d074c7fbddee34802027bf95f`. The [tab](../../interaction/convergence/desktop/ordinary/README.md#changing-input-while-the-tab-returns), [slider](../../interaction/convergence/controls/slider.md) and [first paint](../../interaction/convergence/search-mobile/compact/handoff/README.md) refinements added 1,519 compressed bytes to the ZIP and 3,157 raw JavaScript bytes to the entry. All 86 checksums passed. The 85 files used by the simulator fixture matched the extracted files byte for byte. The entry still exposes 90 exports across 58 eager modules.

Three 510,203-byte preview ZIPs of `glassloom-a76b965ed64a379d` matched with SHA-256 `1d214519ad25800338f70af8de72f156edc61ff359e467ae1715e636b64330e5`. The changes to [button motion](../../interaction/convergence/controls/README.md#changing-input-on-a-moving-button), [tablet tabs](../../interaction/convergence/search-web/tablet/hold/README.md#tablet-touch-when-gpu-apis-are-unavailable), Search and menus added 1,471 compressed bytes since the Help sizing update. The entry grew by 5,407 raw bytes. All 86 checksums passed and the inventory stayed at 90 exports. The Web files used for the [simulator checks](../../interaction/convergence/search-mobile/compact/interruptions/README.md) matched the extracted package byte for byte.

The [circular Help targets](../../verification/help-web/README.md#circular-targets-in-tall-form-rows) added 28 compressed bytes and left JavaScript sizes unchanged. Three 508,732-byte preview ZIPs matched with SHA-256 `1d170a269f322f158341e4ae546e13a4eb04ccd1597d0e511f26708e7647a6c8`. All 86 checksums and 90 exports passed. The packaged replay matched the local build on all 15 navigations and both face sizes.

Three preview builds with [tablet Search focus recovery](../../verification/search-focus-loss/README.md#interrupting-a-held-close-button) produced identical 508,704-byte ZIPs. SHA-256 was `79fc9adc60c45c0421cc3f42ebe18c46531085e9b64755910b6a6fdbf2dad4a0`. All 86 checksums and the 90-export inventory passed. The ZIP grew by 51 bytes and the default entry by 158 bytes. Direct imports for the illustrated form stayed at 402,454 bytes.

The [standalone consumer](../../web/consumer.json) and React example passed in Chromium, Firefox and WebKit on macOS 27.3.1. The extracted package passed 18 window profiles and 78 Search focus checks. All 30 new Close interruptions reproduced the saved results, including the field width before and after refocusing. These browser checks used emulated viewports and scripted input.

Three preview builds with [editor focus](../../verification/status-web/README.md), [command cancellation](../../verification/device-import/reconnect/README.md) and [drag updates](../selection-rest/README.md) produced identical 508,653-byte ZIPs. SHA-256 was `2968a4aa879278e88ce8e0acc19b25c0c3b61b964e34370d8226148997ea23b7`. All 86 checksums passed. The ZIP grew by 617 bytes over the previous 508,036-byte build.

Three builds with [guide links](../../verification/help-web/README.md) and [status panel focus](../../verification/status-web/README.md) produced identical 505,091-byte ZIPs with SHA-256 `45243e268b163e5d71aec04b434e8c0cdcbcdaa78b2010c0b2166fc4550f7915`. All 86 checksums and the 90-export inventory passed. The [standalone consumer](../../web/consumer.json) passed on macOS 27.3.1 across Chromium, Firefox and WebKit. Every distributed runtime file matched the tested build byte for byte. The ZIP passed 15 guide navigations, 18 local help sequences, six status profiles, six caption handoffs, 18 window profiles, 144 window handoffs and six visibility checks. The React example, device import replay, share comparisons and Aperture checks also passed. The module matched the one tested with Files on iPhone and iPad.

Three builds of the [tab drag](../tab-lens/web-exit/README.md) and [small text](../../verification/material-text/README.md) preview produced the same 503,431-byte ZIP. SHA-256 was `91d5206fe472c0b866a9b3c79fddbddc946df6ba48b67087ebc4e84948141203`. All 86 checksums and the 90-export inventory passed. The extracted module ran the React consumer, 18 window profiles, the material chart at both scales and the drag and fallback tests on macOS 27.3.1.

The [tab grip](../tab-lens/web-grip/README.md) and [material finish](../../verification/material-finish/README.md) build produced three identical 502,808-byte archives with SHA-256 `594955e7d9a36721b3dbdf04d25e3c602cf46456bb3d622de0ca8ecc5f8bcd38`. The ZIP passed 86 checksums, the React editor and the material chart on December 30, 2026.

#### Previous capsule build

On December 30, 2026 three builds with [control observer and capsule reuse](../surface-lifetime/README.md) produced identical 502,647-byte ZIPs with SHA-256 `4b61b3d0e37e7e4c96d9e51fd86300acf4881e948335f5486e52b4eee23fbe4f`. All 86 manifest checks passed. The extracted module graph and all 90 exports matched the [Web inventory](web.json). The ZIP grew by 375 bytes. Each entry added 1,091 raw JavaScript bytes. Reordering 24 controls 24 times preserved focus and avoided 1,152 repeated observer registrations in each browser. The [wrapper motion replay](../../verification/concentric-web/README.md) separately covers changes to the enclosing frame.

The [packaged consumer](../../web/consumer.json) passed 24 test groups in Chromium 161 and 13 each in Firefox 162 and WebKit 27.2 on macOS 27.3.1. The [React app](../../../site/scripts/test-react-consumer.mjs) passed solid rendering in all three browsers. Chromium also passed strict development mode, backdrop revocation and retry, and four panel swaps on both WebGPU and WebGL 2.

The [window replay](../../verification/window-scenes/README.md) covered 18 browser profiles, 144 handoffs and 24 Settings open and return cycles. All [90 visibility states](../../verification/window-visibility/README.md) matched the previous build. These checks used keyboard and pointer input, emulated taps and scripted actions. The [typography probe](../../../site/scripts/test-typography.mjs) matched the recorded sizes across all 36 browser profiles with a mounted Share button and passed six held picker checks. These browser runs do not measure physical touch latency.

#### Previous automatic corner build

On December 30, 2026 three builds with [automatic concentric corners](../../verification/concentric-web/README.md) produced identical 501,871-byte ZIPs with SHA-256 `b511f3bddb8f492b87325ee16a594ad41e5fe3993037e1e6c7d2132b63d111f0`. All 86 manifest checks passed. The extracted module graph and all 90 exports matched the Web inventory for that build. The ZIP grew by 1,908 bytes. The full entry added 5,925 raw JavaScript bytes and the illustrated form added 348. Both module counts stayed the same.

#### Previous shape and share build

On December 30, 2026 three builds with [shape masks](../../verification/glass-shape-masks/README.md) and [share previews](../../verification/share-preview/README.md) produced identical 499,963-byte ZIPs with SHA-256 `e1334ed522ad50a5a94a20f78ef2426be0f3dbd1cdb18dd7d0204f221edf1317`. All 86 manifest checks passed. The extracted module graph and all 89 exports matched the inventory for that build. Compared with the previous preview, the compressed ZIP grew by 4,807 bytes. The full entry added 5,814 raw JavaScript bytes and the example form added 2,362.

On macOS 27.3.1, the standalone consumer passed the same test groups from source and the extracted archive with scripted browser input. Chromium 161 passed 24 groups, Firefox 162 and WebKit 27.2 each passed 13. The [React consumer](../../../site/scripts/test-react-consumer.mjs) created an app from the extracted ZIP. Chromium passed strict development mode, backdrop revocation and retry. Both software WebGPU and WebGL 2 handled four panel swaps, a budget change and a protected resume. All three browsers passed solid rendering in production. This replay measures neither hardware performance nor physical touch.

#### Previous window and launcher build

Three builds produced identical 495,156-byte preview ZIPs with SHA-256 `12a2d66269160106cea56c2fe5299c3adc303cc0cfc130923bfdcf0ea777602e`. All 86 manifest checks passed. The default entry contains 58 modules and 925,679 raw JavaScript bytes, up 4,095 bytes. The compressed package grew by 1,447 bytes. The [window checks](../../verification/window-scenes/README.md) cover inline and detached scenes. The [launcher](../../verification/document-launch/README.md) checks wider labels and translations. The [visibility comparison](../../verification/window-visibility/README.md) tracks late-bound SwiftUI controls.

#### Previous launcher build

Three builds with the [launcher fixes](../../verification/document-launch/README.md) produced the same 493,008-byte preview ZIP. SHA-256 was `1c42e69cf7fb6581178e052d2587c9c8a3db1cbd80758e23bcb643b0547b5cf1`. All 86 manifest checks passed. The default entry added 3,166 raw JavaScript bytes and the ZIP grew by 899 bytes. The standalone consumer, React examples, 12 document launch and editing profiles and 96 file downloads passed against the extracted archive.

#### Previous transfer build

Three builds with the [file transfer fixes](../../verification/file-transfers/README.md) produced identical 492,109-byte preview ZIPs. SHA-256 was `2fcbbf9a219e46241e9707f1be76d39741bd98978a794c243a2e483bd26a9b2c`. All 86 manifest checks passed. The default entry grew by 3,151 raw JavaScript bytes and the ZIP by 1,106 bytes. The number of eager modules and the illustrated form's imports stayed the same.

The [standalone consumer](../../web/consumer.json) produced identical reports from source and from the extracted ZIP in Chromium, Firefox and WebKit. The [React consumer](../../../site/scripts/test-react-consumer.mjs) passed with software WebGPU and WebGL 2 in Chromium and solid rendering in all three browsers.

The [file transfer replay](../../verification/file-transfers/after.jsonl) from the extracted ZIP matched the direct build byte for byte. Across 12 configurations it passed 204 recovery checks, 48 invalid batch checks and 96 download comparisons. The [editor replay](../../verification/text-editor/web/README.md#checking-the-first-and-last-visible-characters) matched all 120 reference text and selection states and 72 pointer offsets. Firefox scrolled 12 CSS px farther at the end than in the earlier Mac run. All 12 scroll sequences kept the first and last characters visible when they reached each end.

All 3,848 swipe, picker, search, tree and window cases passed. After accounting for the module ID, 3,844 traces matched the previous ZIP. Twelve edge coordinates across four [Chromium swipes](../../verification/swipe-motion/interrupt/routed.mjs) differed by at most 0.08 CSS px. Five more runs of each build agreed on input events, labels, actions and final states across 40 cases. Median edge positions differed by at most 0.05 CSS px.

The ZIP also reproduced 18 [popover](../../verification/popover-attachment/after.jsonl), 18 [color picker](../../verification/color-picker/web/after.jsonl) and 24 [sheet and cover](../../verification/sheet-web/handoff/after.jsonl) records after accounting for the module ID. All eleven archived reports for disclosure, edge profiles, grid layout, materials, refresh, safe areas, search and slider projection matched byte for byte.

#### Web editor

Four builds with the [Web editor changes](../../verification/text-editor/web/README.md) produced identical 491,003-byte ZIPs. SHA-256 was `109dd99c74c67448285bd8e794e712de23702aa7e6677727671021f4dc9184e0`. All 86 checksums passed in each archive. The default entry gained 1,070 raw JavaScript bytes and the ZIP grew by 346 bytes. The illustrated form stayed at 387,266 bytes.

The [standalone consumer](../../web/consumer.json) passed Chromium, Firefox and WebKit with both source and extracted modules. The [packaged editor replay](../../verification/text-editor/web/package.jsonl) matched 120 SwiftUI text and selection states. All 72 pointer placements reached the expected insertion offsets. The [model benchmark](../../verification/text-editor/web/README.md#plain-note-cost) found that the cost of editing a plain 65,536-unit note and querying style runs fell from about 72 µs to 15 µs. A note with one bold run showed no consistent gain.

The package reproduced 18 color picker, 18 popover and 24 sheet and cover records after accounting for the module ID. All 3,848 earlier interaction cases passed. Of those, 3,844 matched the preceding ZIP exactly after the same adjustment. Nine edge coordinates across four routed swipes moved at most 0.05 CSS px. Actions and final states matched. All eleven archive reports matched. Separate replays for menu selection, badges, spacing, command scopes, edge visibility, inspectors, tables and overflow agreed with the preceding ZIP after normalizing the module ID.

On the M2 Max, [Chromium](../../verification/text-editor/web/package/chromium-validation.json) and [WebKit](../../verification/text-editor/web/package/webkit-validation.json) each passed 1,000 GPU restores using hardware WebGPU and WebGL 2. The recovery check excludes frame timing.

#### Shared color picker controls

Four builds with the [shared color picker controls](../../verification/color-picker/web/README.md) produced identical 490,657-byte ZIPs. SHA-256 was `122f69e34ff427dfaece0030638212c7ffacd6417bebf699e08a8e4cb20ca09b`. All 86 checksums passed. The default entry gained 1,177 raw JavaScript bytes and the ZIP grew by 441 bytes. The illustrated form stayed at 387,266 bytes.

The [standalone consumer](../../web/consumer.json) passed in Chromium, Firefox and WebKit with both source and extracted modules. All 18 [color picker profiles](../../verification/color-picker/web/after.jsonl) passed on the extracted package. The six desktop profiles matched all 28,800 sampled pixels from the SwiftUI swatches. In the twelve touch profiles the open panel had zero observed DOM mutations over twelve idle frames. Both the prior and current picker passed that idle check.

The archive reproduced all 18 [popover records](../../verification/popover-attachment/after.jsonl) and 24 [sheet and cover cases](../../verification/sheet-web/handoff/after.jsonl) after accounting for the build ID. Of 3,848 earlier cases, 3,844 matched the previous ZIP exactly after the same adjustment. Nine edge coordinates across four routed swipes moved at most 0.07 CSS px. Actions and final states matched. All eleven archive reports agreed with the previous build. The separate menu selection, badge, spacing, command scope, edge visibility, inspector, table and overflow replays also matched after normalizing the build ID.

On the M2 Max, [Chromium](../../verification/color-picker/web/package/chromium-validation.json) and [WebKit](../../verification/color-picker/web/package/webkit-validation.json) each passed 1,000 GPU restores with the extracted modules. Both browsers used hardware WebGPU and WebGL 2. The recovery check excludes frame timing.

#### Popover attachment and anchor tracking

Four builds with [popover attachment and anchor tracking](../../verification/popover-attachment/README.md) produced identical 490,216-byte ZIPs. SHA-256 was `39c4be032143b4f69d2a089fc643e4ba07b6800b2c6598b2f5d238fe7d478fb5`. All 86 checksums passed. The default entry gained 3,149 raw JavaScript bytes and the ZIP grew by 1,402 bytes. The illustrated form stayed at 387,266 bytes. An idle popover no longer reads geometry every frame.

The [standalone consumer](../../web/consumer.json) passed Chromium, Firefox and WebKit on both source and extracted modules. The archive reproduced all 18 [popover records](../../verification/popover-attachment/after.jsonl) and 24 [sheet and cover cases](../../verification/sheet-web/handoff/after.jsonl). Of 3,848 earlier cases, 3,844 matched the previous ZIP after accounting for the module name. Eight edge samples in four routed swipes differed by at most 0.05 CSS px. Actions and final states matched. All eleven archive reports agreed with the previous build. Menu selection, badge, spacing, command scope, edge visibility, inspector, table and overflow replays also matched after normalizing the build ID.

On the M2 Max, [Chromium](../../verification/popover-attachment/package/chromium-validation.json) and [WebKit](../../verification/popover-attachment/package/webkit-validation.json) each passed 1,000 GPU restores on the extracted ZIP. These are recovery checks. They do not measure frame time.

#### Sheet and full-screen cover gestures

Four builds with the [sheet and cover changes](../../verification/sheet-web/handoff/README.md) produced byte-identical 488,814-byte ZIPs. SHA-256 was `e96c7c88143b62f89db07a6dce18483f257ccd92725fa9c10e7cfc8efcd7b75c`. All 86 checksums passed. The default entry added 4,839 raw JavaScript bytes and the archive grew by 1,278 bytes. The illustrated form stayed at 387,266 bytes.

The [standalone consumer](../../web/consumer.json) passed on Chromium, Firefox and WebKit with both source and extracted modules. The extracted build matched all 24 new [sheet and cover traces](../../verification/sheet-web/handoff/after.jsonl). Of 3,848 earlier interaction cases, 3,844 matched the previous ZIP after accounting for the build ID. Twelve edge coordinates across four routed swipes moved at most 0.16 CSS px. Actions and final states matched. All eleven archive reports matched, as did the separate inspector, commands, edge visibility, badge, spacer, table and toolbar reports. The 24 selection traces differed only in the module ID.

On the M2 Max, [Chromium](../../verification/sheet-web/handoff/package/chromium-validation.json) and [WebKit](../../verification/sheet-web/handoff/package/webkit-validation.json) each passed 1,000 GPU restores on the extracted package. These runs test recovery and exclude frame timing.

#### Inspector sizing and touch grip

Three builds with the [inspector sizing and touch grip fixes](../../verification/inspector-replay/README.md) produced byte-identical 487,536-byte ZIPs. SHA-256 was `e56719f308a7e38e5d3da1980ba946af64abd668a0500b06d1ef634bcdf5920c`. All 86 checksums passed. The archive grew by 218 bytes and the default entry added 961 raw JavaScript bytes. The illustrated form stayed at 387,266 bytes.

The [standalone consumer](../../web/consumer.json) passed in Chromium, Firefox and WebKit with both source and extracted modules. All 3,848 interaction cases passed. After normalizing the module name, 3,844 traces matched the previous build exactly. Eight edge coordinates in four routed swipes differed by at most 0.21 CSS px. Actions and final states matched. All eleven archived reports reproduced exactly. The packaged inspector, command routing, edge visibility, table reflow, overflow, spacer and badge reports matched the source runs.

On an M2 Max, [Chromium](../../verification/inspector-replay/package/chromium-validation.json) and [WebKit](../../verification/inspector-replay/package/webkit-validation.json) each passed 1,000 GPU restores with the extracted modules. The recovery checks exclude frame timing.

#### Touch edges and nested commands

Three independent builds with [touch scroll edges](../../verification/safe-area/visibility/README.md) and [nested command routing](../../verification/command-scopes/README.md) produced the same 487,318-byte ZIP. SHA-256 was `4352f8d0cf14a630ea03e4dca177f5cb79a072400567a9d41fea67cb9223689f`. All 86 checksums passed. The archive grew by 868 bytes. The default entry grew by 2,703 raw bytes and the form by 871.

Chromium, Firefox and WebKit passed the [standalone consumer](../../web/consumer.json) with the source and the extracted package. Of 3,848 interaction cases, 3,844 matched the preceding build after normalizing the module name. Six edge coordinates in four routed swipes differed by at most 0.06 CSS px. All actions and final states matched. The eleven archived reports reproduced exactly. Command routing, edge visibility, table reflow, overflow, spacer and badge results matched source. [Chromium](../../verification/command-scopes/package/chromium-validation.json) and [WebKit](../../verification/command-scopes/package/webkit-validation.json) each restored the GPU 1,000 times using the extracted modules on an M2 Max. The recovery check excludes frame timing.

#### Clear groups and table reflow

Three independent builds with the [Clear group optics](../../verification/moving-optics/clear-groups/README.md) and [table reflow fixes](../../verification/table-reflow/README.md) produced the same 486,450-byte ZIP. SHA-256 was `8e785170599e98556d27cab0f20c5cf16cbc2f88567afae17cefa8a545a7af0d`. All 86 manifest checksums passed. The ZIP grew by 1,674 bytes from the custom overflow build. The default entry grew by 1,867 raw bytes and the example form kept its previous size.

The [standalone consumer](../../web/consumer.json) passed in Chromium 161, Firefox 162 and WebKit 27.2 with the source and extracted modules. The extracted ZIP passed 3,848 interaction cases. After normalizing the module name, 3,844 traces matched the custom overflow build. Nine edge coordinates in four routed swipes differed by at most 0.04 CSS px. Actions and final states matched. All eleven archived reports reproduced exactly. Badge, spacing, overflow and table reflow results matched the source runs, including 42 focus replacement cases.

On macOS 27.3.1 with an Apple M2 Max, [Chromium](../../verification/table-reflow/package/chromium-validation.json) and [WebKit](../../verification/table-reflow/package/webkit-validation.json) each passed 1,000 GPU restores with the extracted modules. These checks cover recovery. Mobile frame timing remains open.

#### Custom overflow commands

Three independent builds with [custom commands in More](../../verification/toolbar-overflow/README.md) produced the same 484,776-byte ZIP. SHA-256 was `7f27084738d1ebc5dd0d359c5bc9a99ec0c136605343c31facc0c88d4bc37f22`. All 86 manifest checksums passed. The ZIP grew by 284 bytes from the badge and spacing build. The full entry added 1,040 raw bytes. The example form kept its previous size.

The [standalone consumer](../../web/consumer.json) passed in Chromium 161, Firefox 162 and WebKit 27.2 with the source and extracted modules. The extracted ZIP passed all 3,848 interaction cases. After normalizing the module name, 3,844 traces matched the preceding build. Eleven edge coordinates in four routed swipes moved by at most 0.06 CSS px. Actions and final states matched. All eleven saved reports reproduced exactly. The packaged badge, spacing and overflow results matched the source runs. Chromium and WebKit each passed 1,000 GPU restores on M2 Max. This run did not measure frame timing.

#### Badge and toolbar spacing build

Three independent builds with [tab and tree badges](../../verification/badge/README.md) and [toolbar spacing](../../verification/toolbar-spacer/README.md) produced the same 484,492-byte ZIP. SHA-256 was `008c7c37e30159892972f2632fe967d85d0a604da745b67bdcaa36feba05b0ae`. All 86 manifest checksums passed. The [standalone consumer](../../web/consumer.json) passed in Chromium 161, Firefox 162 and WebKit 27.2 with the source and extracted modules. Compared with the delayed slider build, the ZIP grew by 2,697 bytes. The full entry added 5,774 raw bytes and the illustrated form added 2,759. The shared tab lens imports the badge module.

The extracted ZIP passed all 3,848 interaction cases. After normalizing the module name, 3,844 traces matched the delayed slider build. Eight edge coordinates in four routed swipe traces moved by at most 0.05 CSS px. Actions and final states matched. All eleven saved reports covering material, layout, motion, search and disclosure reproduced exactly. Packaged badge and toolbar runs matched the source results. The [WebKit slider replay](../../verification/slider-response/webkit/packaged-replay.json) also matched.

An independent React starter generated from this ZIP installed, passed TypeScript and built with Vite. The starter, site and WebGPU scripts reported no npm advisories. Both repository JavaScript lockfiles reproduced unchanged. Vite warned that bundling could discard `"use client"` on the two React modules. The [browser suite](../../../site/scripts/test-react-consumer.mjs) exercised the client build in Chromium, Firefox and WebKit. All three engines passed the solid editor. Chromium also passed WebGPU, WebGL 2, strict development, artwork revocation and retry. Server component integration remains untested.

#### Delayed slider build

Three builds following the [delayed slider fix](../../verification/slider-response/README.md#delayed-delivery-after-a-fast-drag) produced the same 481,795-byte preview ZIP. Its SHA-256 is `37086dd796c0fd62dfb78feb5b0aecad84c2b0d1fcf5a70743717a4c5e5ff6af`. All 85 manifest entries passed and covered every payload file. Module counts and sizes matched the source inventory above.

The [standalone consumer](../../web/consumer.json) passed from source and the extracted ZIP in Chromium 161, Firefox 162 and WebKit 27.2. The ZIP reproduced both slider reports byte for byte. Each browser passed [40 release paths, 18 fresh grips and 208 delayed deliveries](../../verification/slider-response/projection.json) and replayed [64 recorded strokes in each delivery mode](../../verification/slider-response/cadence-web.json). Both sets of seven-contact returns and the repeated grips at 60 and 120 Hz passed on the extracted package. The tests use synthetic touch events and a virtual clock.

The extracted package passed 3,848 swipe, picker, search, tree and window cases. After normalizing the module name, 3,844 traces matched the previous ZIP. Nine edge coordinates in four [routed swipes](../../verification/swipe-motion/interrupt/routed.mjs) changed by at most 0.05 CSS px. Every event and action matched. On [iPhone and iPad simulators](../../verification/slider-response/webkit/README.md), the same ZIP matched Rust through 348 drag changes and 16 landings.

#### Slider reversal and lift build

Three builds following the [slider reversal and lift fixes](../../verification/slider-response/README.md#fast-reversal-and-a-second-grip) produced the same 481,823-byte preview ZIP. Its SHA-256 is `551940cc3d6a2075bdd0b260bf025ca3a0b08e153fe1d526c4166b42ef879165`. All 85 manifest entries passed and covered every payload file.

The standalone consumer passed from source and from the extracted ZIP in Chromium 161, Firefox 162 and WebKit 27.2. The package reproduced both slider reports byte for byte. Each browser passed 34 release paths and 18 interruptions by a fresh grip, plus 64 recorded strokes in each delivery mode. The replay used synthetic touch events and a virtual clock.

The extracted package also passed 3,848 interaction cases. Comparing with the slow pickup build below, 3,844 traces matched after normalizing the module name. Eleven edge coordinates in four [Chromium swipe traces](../../verification/swipe-motion/interrupt/routed.mjs) differed by at most 0.18 CSS px. Five additional runs per build covered both reading directions and both sides. All 40 cases agreed on every event, target, label and action. The largest shift in a median edge coordinate was 0.02 CSS px. Ten other reports matched the previous build byte for byte and the expanded slider projection matched the new saved report.

#### Slow slider pickup and search rotation build

Three builds of the [slider](../../verification/slider-response/README.md#slow-pickup-on-wide-screens) and [Search](../../interaction/convergence/search-mobile/compact/rotation/README.md) update produced the same 481,713-byte preview ZIP. Its SHA-256 is `fe54e6ee95ef1f280caeae259ad92e7d17a93d507c754ef3eb29c701b4c2e676`. All 85 manifest checks passed.

The standalone consumer passed against source and the extracted ZIP in Chromium 161, Firefox 162 and WebKit 27.2. The React package also passed, including WebGPU and WebGL 2 with software adapters in Chromium and solid fallback on all three browsers. All three browsers also replayed Quill, Studio, Notebook and Lightbox with identical reports to the previous build. The [selection checks](../../verification/menu-focus/selection/README.md) passed 60 cases and 12 mixed-editor sequences. Eleven comparison reports from the extracted modules matched the editing build byte for byte.

The 3,848 interaction cases passed again. After normalizing the module name, 3,844 traces were identical to the editing build below. The only differences were nine edge coordinates in four [Chromium swipe traces](../../verification/swipe-motion/interrupt/routed.mjs), at most 0.08 CSS px. Five additional runs of each build in both reading directions and on both sides agreed on every event, target, label and action. The first differing edge ranged from 7.55 to 7.70 px on the earlier build and 7.49 to 7.70 px on the new one. The timing of those samples can vary within a single build.

#### Editing build

The previous Web consumer passed from source and from the extracted ZIP in Chromium 161, Firefox 162 and WebKit 27.2. Both reports matched byte for byte. Two builds produced the same 481,103-byte ZIP with SHA-256 `3f5b7f3d3c2bdd64197bb5e84e05c18d09625683894403badbc8a8b2242edec3`. All 85 manifest checks passed. Separate imports from the extracted ZIP tested the default entry and both optional Library controllers. A previous test that restored only the direct device preset in a temporary module failed as expected.

All 3,848 interaction replays passed. After accounting for the module name, 3,831 records matched the previous run. Four swipe traces differed by at most 0.05 CSS pixels at an edge. Thirteen old picker records had sampled focus before paint. With the [current focus check](../../verification/lazy-picker-handoff/README.md#focus-after-teardown), all 648 picker records matched across both packages, and three runs of the new package matched byte for byte.

The [Library keyboard replay](../../../site/scripts/test-library-consumer.mjs) passed 40 times on each package in Firefox 162.0.1, split evenly between light and dark appearances. After a resize, the profile input received a trusted Escape keydown and the result list kept its selection through the next bare key. The cause of the earlier intermittent missing keydown remains open.

### Command dispatch

A closed menu used to look up the target again after checking availability. The target could change between those calls. The shared dispatcher now checks and invokes the same object. [Repeated commands](web-actions.jsonl) produced identical counts per engine across the three browsers. The test uses programmatic toolbar invocation and synthetic shortcuts. It counts callbacks and does not measure latency.

| Input | Context reads before | Context reads now | Availability checks before | Availability checks now | Actions executed per run |
| --- | ---: | ---: | ---: | ---: | ---: |
| Toolbar | 2,000 | 1,000 | 1,000 | 1,000 | 1,000 |
| Keyboard shortcut | 3,000 | 1,000 | 2,000 | 1,000 | 1,000 |

### Unchanged replacements

In each browser the same [test](web-actions.jsonl) replaced 4,096 occurrences of a line with equivalent text 30 times. It rotated through LF, CR and CRLF endings. The old build marked the document dirty and allocated 30 full style buffers totaling 245,760 bytes. The revised build left the document clean and allocated zero full style buffers. An actual edit changed 4,096 matches with one buffer in each build. This counts full-length `Uint8Array` allocations during replacement, excluding strings, other objects and rendering.

The [editing tests](../../verification/menu-focus/selection/README.md#paste-between-a-note-and-a-title) also preserved formatting, selection and history and kept marked text out of menu commands.

### Catalog

The default directory went from 170,525 to 81,198 bytes of uncompressed HTML by moving comparison details to a separate page. The two pages together contain more data. All three engines checked the 104 entries, both directions of the Paste link, the full set of API names, and every platform evidence link.

## Repeat

Run from the repository root with the site dependencies installed.

```sh
python3 scripts/audit-control-usage.py
node site/scripts/audit-control-usage.mjs
```

To compare command callbacks and style buffers, pass the two extracted module directories to [the measurement script](../../../site/scripts/measure-command-dispatch.mjs).

```sh
node site/scripts/measure-command-dispatch.mjs "$PREVIOUS_MODULE_DIR" "$CURRENT_MODULE_DIR"
```

Inspect the listed files before changing scope. Pass `--write` to refresh either inventory after review. The release workflow also checks the actual extracted entry for app-specific exports and eager imports.

Three builds with [pen cancellation](../../verification/button-ownership/pen/README.md) and [protected material color](../../verification/material-balance/README.md) produced the same 503,494-byte ZIP. SHA-256 was `6e4347b3f4f06aab574b0c6ad2f18f0486946c49cabd2c4216a9b3efa298541f`. All 86 checksums and the 90-export inventory passed. The source and extracted [consumer reports](../../web/consumer.json) matched exactly in Chromium, Firefox and WebKit on macOS 27.3.1. The extracted package passed the React example, 18 window profiles, tab grip and focus, settings, surface lifecycle, material history, photo and chart checks.

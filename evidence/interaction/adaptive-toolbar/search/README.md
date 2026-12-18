# Editing search through toolbar overflow

Select the final two letters in `lake`, shrink the toolbar and widen it again. Typing `g` tells us whether the original selection survived.

| Observation | SwiftUI navigation item | Glassloom content toolbar |
| --- | --- | --- |
| 520 pt | [Field editor selects ke](swiftui/middle.png) | [Selection retained](mac/light/search/middle.png) |
| 360 pt | [Field removed](swiftui/compact.png) | [Editor and More](mac/light/search/compact.png) |
| 240 pt | [Only the title and overflow remain beside the window controls](swiftui/narrow.png) | [172 pt field](mac/light/search/narrow.png) |
| Back to 640 pt | [Query restored without an active editor](swiftui/restored.png) | [Selection retained](mac/light/search/restored.png) |
| Type g | [lake](swiftui/replace.png) | [lag](mac/light/search/replace.png) |

The [SwiftUI fixture](../../../../reference/interaction/AdaptiveToolbar.swift) clicks a custom navigation TextField once. It resizes the window programmatically with Keyboard Navigation enabled. The [binding](swiftui/search.json) retained the text when AppKit removed the field. SwiftUI’s focus binding stayed false even during editing. The checker uses the actual first responder, editor text and selected range. A range of `[2, 2]` represents location 2 and length 2 in UTF-16. The absent editor is recorded as `[-1, -1]`.

The [Glassloom example](../../../../crates/glassloom/examples/adaptive_toolbar/scene.rs) gives initial focus to a retained search entity and resizes a pane inside a fixed 640 × 240 pt client area. Keeping the editor available while commands move to More is a deliberate difference. The two examples use different placements. These recordings do not establish titlebar geometry, live window dragging, composition or screen reader parity.

## Search across three desktops

The [49 shared steps](../../../../ports/toolbar_search.steps) run in 12 configurations, giving 588 observations. macOS and Windows each use light and dark at 1×. X11 runs at 1×, 1.25×, 1.5× and 2×. Wayland uses light and dark at 1× and 2×.

- Compare [AppKit accessibility and NSTextInputClient](mac/light/search/tree.json), [UI Automation](windows/light/search/tree.json) and [AT-SPI](linux/x11/1/tree.json). The checks follow the selected text, focused control, scope and highlighted completion. Windows exposes only the menu subtree while the modal menu is open. The checker reads the field before and after dismissal.
- Pixel checks cover selection paint, both sides of the focus ring and the highlighted row. The [64 pt editor](linux/wayland/light/1/tiny.png) hides its magnifier and clear control. The [last completion](linux/x11/1/eighth.png) scrolls into view. Its natural center at 263 pt would be below the window.
- Tab reaches More, then Shift-Tab returns to the field after the menu closes. Tab reaches Previous in the wide layout. Dismissing the menu fires no command.
- Ctrl+Page Down switches from All to Water with the query `l` intact. Up selects the last of two matches. Ctrl+Page Up restores eight matches and Up now reaches Lyon. The replay checks both wrap directions.
- Keyboard input submits Lagoon and Lyon. A click submits Lake under Water. Accessibility actions activate All and then Lake without moving the pointer. The [callback log](windows/light/search/app.log) must contain exactly four submissions in that order.

## Composition during window resizing

These probes resize the actual window from 640 to 240 and 180 pt and back. They compare the platform coordinates with pixels from the underline while the text is still marked. The preedit includes an emoji and Japanese text. Both platforms convert and commit text, then exercise undo and redo.

- On macOS the [first rectangle](composition/before/mac/tree.json) began at −129.4 pt in the narrowest window. The [corrected rectangle](composition/mac/light/composition/tree.json) starts at 46 pt, aligned with the [visible underline](composition/mac/light/composition/narrow.png). The probe calls NSTextInputClient and cross-checks the value and selection with Accessibility. Writing `🌊Lake` and selecting UTF-16 offsets 2 through 6 via Accessibility lets a typed `g` replace just `Lake`. There are 15 steps per appearance.
- On Wayland the [earlier request](composition/before/wayland/tree.json) stayed at 56 pt after the field scrolled. The editor now notifies the input method when the painted anchor changes. The [new trace](composition/wayland/light/1/tree.json) reads the committed rectangle from text-input-v3. Its left edge moves from 56 to 46 pt and back to 56 pt. The driver also checks for repeated commits at rest. A [fixture input method](../../../../ports/linux/examples/fixture_ime.rs) runs on an isolated Sway seat. There are 11 steps in each of four configurations.

These 74 observations use controlled marked text. Native Mac and Wayland candidate panels, Windows composition and continuous drag resizing remain open.

## X11 Pinyin candidates

The [driver](../../../../ports/linux/toolbar_xim.py) starts a fresh Fcitx 5.1.12 server with the Pinyin engine and Classic UI on a private Xvfb display. It enables inline composition, places the preedit caret at the end and types `la`, Ctrl+Space and `zhongguo`. Each image includes the entire candidate panel, which belongs to a different X11 window. The black area beside a narrow window is the X server background. The JSON contains physical screen coordinates, the accessible value, caret, selection and suggestions.

The [first startup](composition/before/x11-start/handshake.txt) requested a context between connecting and opening XIM. [The field](composition/before/x11-start/mark.png) received literal letters. After waiting for negotiation, [the next run](composition/before/x11/1/handshake.txt) produced Chinese candidates. With the initial positioning code the panel stayed near the end of the preedit as the field scrolled. Compare the [earlier](composition/before/x11/1/narrow.png) and [corrected](composition/x11/1/narrow.png) windows.

| Scale | Narrow underline x | Earlier panel x | Corrected panel x | Largest corrected horizontal error |
| --- | ---: | ---: | ---: | ---: |
| 1× | 46 px | 115 px | 47 px | 1.00 pt |
| 1.25× | 57 px | 143 px | 58 px | 0.80 pt |
| 1.5× | 68 px | 171 px | 69 px | 0.67 pt |
| 2× | 92 px | 230 px | 94 px | 1.00 pt |

Each [15-step replay](composition/x11/1/tree.json) covers three resizes without intervening keys, Space to commit 中国, Escape to discard `shui`, undo and redo. Select All and a second conversion replace the query. Undo restores both `la中国` and the 0–4 selection. The verifier checks the panel against the left edge of the painted underline at all six composing steps. It also checks that the top 39 pt are pixel-identical in the ten steps shared with each earlier run. These results cover one XIM server, one engine and stepped resizes.

## Orca speech

Orca 48.1 follows nine focus changes on X11 and Wayland at 1× and 2×. Compare the [X11](speech/x11-2/results.json) and [Wayland](speech/wayland-2/results.json) logs with the corresponding [X11](speech/x11-2/water.flac) and [Wayland](speech/wayland-2/water.flac) monitor recordings. The checks match focus and speech requests, including “Water selected radio button”, “Lyon” and “Find places entry Lake”. Decoding the recordings checks active audio duration. The quoted text comes from Orca’s requests.

The [first X11 2× attempt](speech/initial-x11-2/results.json) missed three announcements during an AT-SPI timeout. An isolated retry passed. The four complete runs cover 36 checkpoints. VoiceOver and Narrator remain open.

## Reproduce

Use the [original native comparison](https://github.com/cloakyard/glassloom/actions/runs/49228151809) for the SwiftUI frames above. The [expanded hosted comparison](https://github.com/cloakyard/glassloom/actions/runs/49245801621) supplied the Mac and Windows search recordings and the Mac composition trace. To check the saved data, install Pillow, NumPy and ffmpeg and run the following from the repository root.

```sh
python3 scripts/verify-toolbar-search.py
python3 scripts/verify-toolbar-composition.py
python3 scripts/verify-toolbar-xim.py
python3 scripts/verify-toolbar-activation.py
python3 scripts/verify-toolbar-speech.py --search --audio
```

For new Linux captures, run the following on a prepared host. The two Orca commands use Docker. The XIM study needs Xvfb, xdotool, xprop, ImageMagick, D-Bus, AT-SPI, Fcitx 5 with XIM and Classic UI, Pinyin and the libime dictionary and language model. For an unpacked dictionary, set `GLASS_FCITX_DICTIONARY` to the full path of `sc.dict`. The activation study also needs xmessage and GTK 3 introspection.

```sh
./scripts/compare-adaptive-toolbar-linux --search
./scripts/compare-adaptive-toolbar-linux --composition
./scripts/compare-adaptive-toolbar-linux --xim
./scripts/compare-adaptive-toolbar-linux --activation
./scripts/compare-adaptive-toolbar-linux --activation-load
./scripts/compare-linux --search-toolbar --orca x11
./scripts/compare-linux --search-toolbar --orca wayland
```

## Initial focus on Windows

In the [first scoped replay](https://github.com/cloakyard/glassloom/actions/runs/49225983248), the field [painted a ring](before/light/highlight.png) but the initial focus notification was missed. [Return sent the typed prefix](before/light/app.log). Clicking the field later enabled suggestions, which hid the problem in pointer-only testing. The editor now checks the focus handle during presentation. The [same key sequence](windows/light/search/app.log) tests the first edit before any click.

## Toolbar activation

The [sampler](../../../../crates/glassloom/examples/search_toolbar.rs) records render and focus events while a second client samples pixels. After the first nonblank capture it samples for another 1.5 seconds. A second window takes focus for at least 750 ms and returns it. Each `activation.json` lists event times and readback start and end times in microseconds relative to the same origin. Identical frames share one PNG. A readback bounds the sampling interval and cannot measure scanout.

The [X11 1× trace](activation/x11/1/activation.json) and the 1.5× trace each sampled one inactive image before activation. The other two X11 and all four Wayland runs first sampled an active image. The settled startup toolbar exactly matched the refocused state in every run. The verifier compares the original sweep against both states over the top 126 pt. The original X11 starts at 1×, 1.25× and 2× match the inactive state exactly. At 1.5× and in all four Wayland starts the active state matches exactly. Startup order can vary even at one scale. The material driver now waits for an active render before recording its initial frame. In a new 168-frame sweep, the active light toolbar matched between X11 and Wayland at both shared scales for the initial frame and all 20 steps after input.

In a separate [short observation](activation/short-window/x11/1.5/activation.json), the app logged an inactive render while the sampled pixels stayed active for the entire focus-away interval. The recorder now keeps the window unfocused until a different nonblank frame has settled for at least 350 ms, subject to a seven-second timeout per phase. It still requires a 750 ms minimum and checks the return to the original pixels. Timing out cannot make a missing state pass.

The optional `--activation-load` replay runs four private X11 displays at 1.5× concurrently. In [trial 1](activation/load/1/1.5/activation.json) and [trial 3](activation/load/3/1.5/activation.json), startup had already shown the inactive rim. The first inactive samples after the transfer finished within 114 ms. In [trial 2](activation/load/2/1.5/activation.json) and [trial 4](activation/load/4/1.5/activation.json), startup first showed active glass. The first inactive readbacks ran from 959 to 996 ms and 1125 to 1230 ms after focus transfer. All four settled pairs matched the original active and inactive images. These intervals describe software readbacks under contention. Hardware timing remains open.

## Shared material

The [sampler](../../../../crates/glassloom/examples/search_toolbar.rs) has one strength slider and one opacity switch. Choose Sunrise with search. The inline Next command changes Sunrise to Tidal pool. Narrowing the window from 520 to 300 pt moves Next into More. The same command then changes Tidal pool to Orchard.

The [original More trigger](material/x11/1/before-opaque.png) chose a separate fallback from the field. In light mode it used `#F3F3F3` beside `#E5E9EB`. In [dark mode](material/wayland/dark/1/before-opaque.png) it used `#343434` beside `#303034`. The toolbar now resolves one material for the field, the inline capsule and the overflow chevron. Compare the corrected [light](material/x11/1/compact-opaque.png) and [dark](material/wayland/dark/1/compact-opaque.png) faces. The menu panel keeps its own shape and treatment.

Each run records 21 frames. At both widths the slider moves through [Clear](material/x11/1/clear.png), [25%](material/x11/1/quarter.png), [Regular](material/x11/1/regular.png), [75%](material/x11/1/three-quarter.png) and [Frosted](material/x11/1/frosted.png). Every step increased the mean absolute color difference from Clear in each of the four regions. The exposed stripes stayed fixed. Attempting to edit the [disabled slider](material/wayland/dark/1/compact-disabled.png) left the opaque toolbar unchanged. After turning opacity off, the [restored toolbar](material/wayland/dark/1/compact-restored.png) matched the previous Frosted pixels exactly.

The table gives the mean absolute difference per RGB channel between Clear and Frosted, out of 255. Each region uses one fixed backdrop. The compact field sample avoids the placeholder text. These values measure the response to the shared setting. A native SwiftUI distance comparison remains open.

| Desktop and scale | Field | Arrows | Narrow field | More |
| --- | ---: | ---: | ---: | ---: |
| X11 light 1× | 18.50 | 35.60 | 35.24 | 14.34 |
| X11 light 1.25× | 18.50 | 35.66 | 34.88 | 14.24 |
| X11 light 1.5× | 18.44 | 35.36 | 35.01 | 13.63 |
| X11 light 2× | 18.49 | 35.56 | 35.13 | 14.15 |
| Wayland light 1× | 18.50 | 35.60 | 35.24 | 14.34 |
| Wayland light 2× | 18.49 | 35.56 | 35.13 | 14.15 |
| Wayland dark 1× | 63.36 | 49.51 | 52.86 | 59.19 |
| Wayland dark 2× | 63.32 | 49.46 | 53.02 | 59.43 |

Across the 168 observations, the 40 light-mode pairs after input at matching scales had identical pixels in the top 126 pt. The initial [X11](material/x11/1/start.png) and [Wayland](material/wayland/light/1/start.png) frames differed at the rim. The mean absolute channel error at startup was 5.643 for 1× and 5.702 for 2×. The verifier reports startup separately. See the separate [activation recording](#toolbar-activation) for the state of those frames.

Run `python3 scripts/verify-toolbar-material.py` to check the saved frames. On a prepared Linux host, `./scripts/compare-adaptive-toolbar-linux --material` builds the sampler, runs it on X11 and a private Wayland seat and grades the output.

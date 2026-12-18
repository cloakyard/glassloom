# Mixed-script toolbar and menu text

Read the [Arabic title](swiftui/ar/0-360.png) from the right. The city comes first, followed by Paris 24 with its digits still in order. The ellipsis belongs at the left. Compare the [original Windows title](before/light/ar-long.png), the [corrected window](windows/light/bidi/ar-long.png) and the [Hebrew menu](windows/light/bidi/he-share.png).

## Reproduce the comparison

From the repository root, run `python3 scripts/verify-toolbar-bidi.py` with Pillow and NumPy. This compares the recordings with the [saved measurements](results.json). Run `scripts/compare-adaptive-toolbar-linux --bidi` for fresh Linux windows. The [hosted workflow](../../../../.github/workflows/toolbar.yml) runs SwiftUI and both desktop drivers. The public example accepts `--bidi-study` for an interactive session.

The [original run](https://github.com/cloakyard/glassloom/actions/runs/49201937377) and [Windows change](https://github.com/cloakyard/glassloom/actions/runs/49202103496) retained their uploads when a separate focus check treated a static Mac title as a disabled command. The before images come from the first upload. The corrected Windows, Mac and native recordings come from the second. The [updated comparison](https://github.com/cloakyard/glassloom/actions/runs/49203034305) checks the title as static text and checks the enabled state of each command independently.

## What is measured

- SwiftUI receives the same [translated text](../../../../crates/glassloom/examples/adaptive_toolbar/bidi.tsv) as the Rust example. Only the system layout direction is forced. Each process tries five titles with six translated actions. The [Arabic](swiftui/ar/titles.json) and [Hebrew](swiftui/he/titles.json) sweeps approach every sample from 900 pt. Both show the first group at 388 pt, the second at 529 pt and the last command at 537 pt.
- At 360 pt the checker compares each desktop with its own isolated city, Latin text with digits, and ellipsis. It looks for those shapes at the expected ends of the combined and shortened lines. Cosine similarity of text contrast must reach 0.78 within 2 pt of each edge. This tolerance allows a change of raster phase or baseline. The [regression test](../../../../scripts/test_toolbar_bidi.py) rejects both original languages in both appearances.
- The [28 keyboard observations](../../../../ports/toolbar_bidi.steps) cover a translated title, the focused command, complete menu names, disabled Copy, the highlighted row, Return and Escape. Changing language on Share preserves the action and menu depth. The callback log records Share in Arabic and Next in Hebrew. Mac accessibility, UI Automation and AT-SPI provide control names. Windows exposes a modal subtree during menu tracking. The verifier requires the full title again when it closes.
- macOS and Windows each contribute light and dark at 1×. X11 contributes light at 1×, 1.25×, 1.5× and 2×. Wayland contributes light and dark at 1× and 2×. The 336 observations compare text, placement and commands. They leave optical parity, timing, rich text and bidirectional text editing open.

The Windows renderer now uses each DirectWrite glyph run's origin and direction. [The patch](../../../../patches/gpui-0.2.2-windows-bidi.patch) also preserves source indices when the renderer visits a run earlier in the string. A direction change affects the layout of the toolbar. The app owns its language, strings and custom artwork.

## Screen reader replay

Run `scripts/compare-linux --bidi-toolbar --orca x11` and repeat with `wayland`. Each run uses an isolated desktop at 1× and 2×. The Wayland app uses a virtual keyboard with a fixed US keymap. Orca reads that desktop through XWayland. Check the saved reports and decoded monitor audio with `python3 scripts/verify-toolbar-speech.py --audio`. The archive step compares the decoded FLAC samples with the original mono 16 kHz PCM.

Across 36 steps, AT-SPI focus and Orca's speech requests included the expected complete names. The [X11 report](speech/x11-2/results.json) and [Wayland report](speech/wayland-2/results.json) include the phrases after F1 changes the language while Share stays selected. Listen to the [Arabic](speech/x11-2/share.flac) and [Hebrew](speech/x11-2/translated.flac) recordings. The four-second windows measure audio activity. A long phrase can continue past the end of a window. Pronunciation, language detection and complete audible delivery need separate review.

The [first 2× X11 exit](speech/initial-shutdown.txt) failed during listener deregistration after the last checkpoint. Stopping Orca before closing the app left the reader blocked in the AT-SPI event loop on two X11 trials. The fixture now issues a final Tab after closing the last audio window and sending SIGTERM. All four repeated runs logged shutdown completion and returned exit code zero. The verifier rejects an interrupted session, a missing shutdown acknowledgement and a forced kill.

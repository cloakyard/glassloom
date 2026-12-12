# What reached Orca when typing in the Place Library

The library accepts the filter on all seven setups. Native Wayland Glassloom and the GTK control both report the text change. GTK also notifies the accessibility registry before the insertion. Only GTK echoes the letter in that pair. In Glassloom the repeated Find commands read the selected query independently of the original echo.

[Study and setup](../../../../docs/research.md#orca-key-delivery-and-focus-after-settings) · [Both scales](summary.json) · [Previous keyboard comparison](../keymap/README.md)

## Listen to the 1× recordings

Each link contains one action interval from the virtual audio monitor. A clip can include the end of an earlier message. Each transcript contains only the speech requests in its own interval.

| Setup | Type p | Close Settings | Find again |
| --- | --- | --- | --- |
| Native Wayland | [Missed](native/wayland-1/filter.flac) | [Window](native/wayland-1/closed.flac) | [Selection](native/wayland-1/refind.flac) |
| App and reader in X11 mode under Sway | [Echo](both-x11/wayland-1/filter.flac) | [Window](both-x11/wayland-1/closed.flac) | [Selection](both-x11/wayland-1/refind.flac) |
| Only the app switched | [Missed](app-x11/wayland-1/filter.flac) | [Window](app-x11/wayland-1/closed.flac) | [Selection](app-x11/wayland-1/refind.flac) |
| Only the reader switched | [Missed](reader-x11/wayland-1/filter.flac) | [Window](reader-x11/wayland-1/closed.flac) | [Selection](reader-x11/wayland-1/refind.flac) |
| GTK control on Wayland | [Echo](gtk/wayland-1/filter.flac) | — | — |
| X11 | [Echo](x11/x11-1/filter.flac) | [Window](x11/x11-1/closed.flac) | [Selection](x11/x11-1/refind.flac) |
| X11 with the legacy reader device | [Missed](legacy/x11-1/filter.flac) | [Window](legacy/x11-1/closed.flac) | [Selection](legacy/x11-1/refind.flac) |

## Regrade and listen offline

The [verifier](../../../../scripts/verify-library-keymap.py) checks the actual display, reader environment, scale, speech, audio, interrupted sessions and focused control against each saved report. With FFmpeg, `--audio` decodes every clip and recomputes active audio duration. The self-contained player works without network access. With JavaScript disabled it shows every action and scale.

```sh
python3 scripts/verify-library-keymap.py --delivery --audio --report target/orca-delivery.html
python3 -m unittest discover -s scripts -p test_library_speech.py
```

## Repeat in disposable desktops

Run the two capture commands independently. Each command runs all of its sessions even if an earlier checkpoint fails. The missing key echoes give both commands a nonzero exit on the recorded setup. Packing checks that all reports and actions are present and that the FLAC files decode to the original samples. Reproducing a failure preserves its failed verdict.

```sh
./scripts/compare-linux --library --orca wayland --delivery target/keyboard
./scripts/compare-linux --library --orca x11 --delivery target/keyboard
python3 scripts/verify-library-keymap.py target/keyboard --delivery --pack target/keyboard-archive
```

The recordings used the locked Linux examples and the same capture scripts in a network-disabled Debian 13 container with software Vulkan. Each session used a fresh home, accessibility bus and desktop. The [delivery probe](../../../../ports/linux/orca_delivery.py) profiles AT-SPI method and signal headers during the synthetic filter step. It keeps the message order and discards addresses, paths and timestamps. Keep raw reader logs outside the archive. The framework does not forward key events to reproduce speech.

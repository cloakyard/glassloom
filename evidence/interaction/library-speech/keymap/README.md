# Orca on a shared Xwayland display

Opening Settings from the Place Library worked with one persistent US keyboard on headless Sway at 1× and 2×. Orca announced both the window and the selected Home value. With a separate wtype device per gesture, the same reader exited with SIGSEGV. Activating the accessible button and using a minimal GTK client reproduced the interruption. In every run Profile received focus.

These are the 1× recordings from the virtual desktop monitor. Each link plays one unedited action interval. The [summary](summary.json) covers both scales, the active audio duration, reader requests, focused role, interruptions and missed steps. The [study](../../../../docs/research.md#wayland-keyboard-mapping-and-echo) explains the controls.

| Client | Input | Type p | Open Settings |
| --- | --- | --- | --- |
| Glassloom | Persistent keyboard | [No echo](fixed-shortcut/wayland-1/filter.flac) | [Ctrl-comma](fixed-shortcut/wayland-1/settings.flac) · [Button](fixed-button/wayland-1/settings.flac) |
| Glassloom | Temporary keyboards | [No echo](wtype-shortcut/wayland-1/filter.flac) | [Interrupted shortcut](wtype-shortcut/wayland-1/settings.flac) · [Interrupted button](wtype-button/wayland-1/settings.flac) |
| GTK | Persistent keyboard | [Echo](fixed-gtk/wayland-1/filter.flac) | [Ctrl-comma](fixed-gtk/wayland-1/settings.flac) |
| GTK | Temporary keyboards | [Echo](wtype-gtk/wayland-1/filter.flac) | [Interrupted shortcut](wtype-gtk/wayland-1/settings.flac) |
| Glassloom on X11 | xdotool | [Echo](x11-shortcut/x11-1/filter.flac) | [Ctrl-comma](x11-shortcut/x11-1/settings.flac) |

A recording can contain the end of an earlier utterance. The key echo check requires a separate “p” speech request within its own interval. Each step also requires the expected accessible focus and at least 50 ms of active audio. The insertion classification describes Orca’s handling of the text change. A skipped insertion can follow successful key echo.

## Reproduce

Use disposable desktops with synthetic data. The [runner](../../../../scripts/compare-linux) starts a fresh session per scale. These recordings used the locked example binaries and the same capture scripts in an offline Debian 13 container with software Vulkan. Orca used Xwayland on the same seat as the native Wayland client. The [GTK control](../../../../ports/linux/orca_gtk.py) has two fields and two windows, so it omits the list and row-selection steps.

Run the commands independently. A failing step returns a nonzero status and leaves the results in the output directory. Expect the missing echo in Glassloom on Wayland and the reader exit with wtype on this setup. The raw test directories contain local diagnostic logs. Archive only the reports and synthetic audio.

```sh
./scripts/compare-linux --library --orca wayland target/speech/fixed-shortcut
./scripts/compare-linux --library --orca wayland --settings-button target/speech/fixed-button
./scripts/compare-linux --library --orca wayland --gtk target/speech/fixed-gtk
./scripts/compare-linux --library --orca wayland --wtype target/speech/wtype-shortcut
./scripts/compare-linux --library --orca wayland --wtype --settings-button target/speech/wtype-button
./scripts/compare-linux --library --orca wayland --wtype --gtk target/speech/wtype-gtk
./scripts/compare-linux --library --orca x11 target/speech/x11-shortcut
```

The [verifier](../../../../scripts/verify-library-keymap.py) checks fixture identity and recomputes failures. Packing compares every decoded FLAC sample to the original WAV. With FFmpeg installed, use `--audio` to remeasure all 76 recordings. Use `--report` to generate a self-contained player. Choose an action and scale to compare focus, speech and failures across runs. Without JavaScript the player shows all twelve groups. Reproducing the recorded failures validates the archive and leaves the underlying checks open.

```sh
python3 scripts/verify-library-keymap.py target/speech --pack target/speech-archive
python3 scripts/verify-library-keymap.py --audio
python3 scripts/verify-library-keymap.py --report target/library-speech.html
python3 -m unittest discover -s scripts -p test_library_speech.py
```

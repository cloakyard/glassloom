# The cover shot

Fieldwork is a small Rust photo viewer for choosing a cover. The film follows one take from its macOS window. Fieldwork lets you drag its numeric zoom readout without moving keyboard focus. ScreenCaptureKit omits the system cursor. Both shots use the window footage directly. The moving slider thumb, zoom percentage and magnified surf show the edit. The gesture log sets the musical accents and the start of the close-up replay. Both landscapes were generated for the example. [Fieldwork source](../../crates/glassloom/examples/fieldwork.rs) · [Finished film](../../site/public/media/glassloom-0.1-preview.mp4)

## Render the introduction

The retained 30 fps window recording, gesture log and instrument samples are the production inputs. With Python 3, NumPy, Pillow and FFmpeg available, run this command from the repository root.

```sh
python3 scripts/render-preview-film.py
```

The renderer writes a 24-second 1080p H.264 film with a 48 kHz stereo AAC mix and a WebP poster to `site/public/media/`. Its type uses the macOS system fonts and falls back to DejaVu Sans, Serif Italic and Sans Mono where available. The English captions live beside the film. Update their timings and the [transcript](../../site/src/pages/showcase/preview.astro) when editing.

## Record a new take on macOS

In a Glassloom development checkout with the renderer prepared, build the example and recorder. The recorder requires macOS 15 or newer and permission to capture its window and send accessibility input. Keep the Fieldwork window visible and uncovered for the nine-second take. Choose a new directory for each recording.

```sh
cargo build --locked -p glassloom --example fieldwork
xcrun swiftc -parse-as-library artwork/film/RecordFieldwork.swift -o target/record-fieldwork
target/record-fieldwork target/debug/examples/fieldwork target/fieldwork-take
```

The recorder checks an intermediate zoom value during the drag, 180% on release and the keep action. It also checks that the readout leaves the slider unfocused. After recording stops, it focuses the slider and verifies that Left Arrow adjusts it, then closes the example. Review the recording, then use the matching event log when replacing the take. The edit uses the 1800 × 1146 recording of the default window and crops the title bar. Check the edit points and captions against the new gesture times.

```sh
ffmpeg -i target/fieldwork-take/window.mp4 -an -vf fps=30 -c:v libx264 -crf 17 -pix_fmt yuv420p -movflags +faststart -y artwork/film/fieldwork.mp4
cp target/fieldwork-take/events.json artwork/film/fieldwork.json
```

## Music

The original arrangement in [score.py](score.py) starts with upright piano. Plucked bass and a swung shaker enter as the photo viewer opens. A short marimba phrase rises with the zoom, and the last chord rings out over the selected print. The timing of the marimba accents comes from the recorded application events.

The instrument recordings come from the CC0 Versilian Studios Chamber Orchestra Community Edition. Each source was trimmed to at most five seconds, resampled to 32 kHz and stored as 16-bit FLAC. [Pinned VSCO 2 CE recordings and credits](https://github.com/sgossner/VSCO-2-CE/tree/440300901dfe9275fd84e0b7763af1f8443ae62e)

| Local sample | Upstream recording |
| --- | --- |
| piano-f3, piano-f4, piano-f5 | `Keys/Upright Piano/Player_dyn1_rr1_016.wav`, `022.wav` and `028.wav` with the same prefix |
| bass-d1 | `Strings/Solo Contrabass/Pizz/BKCtbss_Pizz_D1_v1_rr1.wav` |
| marimba-c4 | `Percussion/Marimba/Marimba_hit_Outrigger_C4_loud_01.wav` |
| shaker-1, shaker-2 | `VSCO 1 Percussion/varWood/Camo's Shaker/shake1.wav` and `shake2.wav` |

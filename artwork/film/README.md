# Glassloom 0.2 film

[Film](../../site/public/media/glassloom-0.2-preview.mp4) · [18-second vertical film](vertical.mp4) · [English captions](../../site/public/media/glassloom-0.2.vtt) · [Transcript and chapters](../../site/src/pages/showcase/preview.astro) · [Original Fieldwork film](../../site/public/media/glassloom-0.1-preview.mp4)

## What is on screen

| Time | Source |
| --- | --- |
| 0:00 | Three playback controls join over moving bands of color. [The renderer](../../site/scripts/render-glass-plates.mjs) drives the Web port’s real circular group with the unmodified [WGSL shader](../../shaders/glass.wgsl). The ribbons, playback glyphs and motion are original to the film. Chromium renders the shot offline using SwiftShader. |
| 0:04 | Eight seconds of [Fieldwork](../../crates/glassloom/examples/fieldwork.rs) on Metal at original speed. A camera move follows the zoom. Both landscapes are generated illustrations. |
| 0:12 | [GlassSwitch and SwiftUI](../../evidence/interaction/switch/light) at half speed. Both recordings start 190 ms before the second press and retain the last completed screenshot at each timestamp. |
| 0:15 and 0:17.5 | A moving divider compares the same area of [Clear](../../evidence/macos/clear-rim) and [Regular](../../evidence/interaction/scroll-glass/regular-rim/charts) at 2×. The source windows supply the error measurements. |
| 0:20 | All 21 Dark Aqua Metal captures from the Regular study, shown at their recorded strengths. |
| 0:24 | A layout diagram and timings from the [Metal probe](../../docs/research.md#metal-frame-times). The renderer calculates the savings from the unrounded values. One run per mode on the built-in display with a 4K drawable. Time to screen includes presentation. |
| 0:32 and 0:36 | The [Lightbox](../../evidence/interaction/lightbox) panel, sketch and imported photo on macOS with reduced transparency, Windows with opaque surfaces and Linux on Wayland. The same WebGPU playback shot runs alongside Linux. |
| 0:40 | The playback group returns as the site and crates.io addresses appear. |

## Rebuild

Run from the repository root with Python 3, NumPy, Pillow, FFmpeg with libx264 and DejaVu Sans, Serif Italic and Sans Mono or the macOS equivalents. Install the [site dependencies](../../site/package.json) and Playwright Chromium for the WebGPU shots. Grade the original captures before encoding.

```sh
npm --prefix site ci
site/node_modules/.bin/playwright install --only-shell chromium
python3 scripts/verify-clear-rim.py evidence/macos/clear-rim --check-recorded
python3 scripts/verify-capsule-rim.py evidence/interaction/scroll-glass/regular-rim --check-recorded
node site/scripts/render-glass-plates.mjs target/film-plates
python3 scripts/render-preview-film.py --plates target/film-plates
python3 scripts/render-preview-film.py --export Glassloom-0.2-Showcase.mp4
python3 scripts/render-preview-film.py --plates target/film-plates --vertical Glassloom-0.2-Short.mp4
npm --prefix site run verify
```

The optional `--export` command copies the finished audio and video without re-encoding and embeds English captions and ten chapters. Choose a new filename. The [timeline](chapters.json) defines chapter boundaries and inspection frames for the browser shortcuts and encoder. Without `--plates`, the script renders the WebGPU sequence into a temporary folder.

The [portrait edit](portrait.py) recomposes the opening playback group, zoom slider, switch comparison, timing chart and end titles for a 720 × 1280 frame. It uses the original control captures and extracts five excerpts from the score. The checked-in short lives outside the site bundle.

Expect 1,320 frames at 1920 × 1080 and 30 fps, a 48 kHz stereo AAC mix, a poster in `site/public/media/` and two README comparisons here. Keep the captions, transcript, chapter times and seeking tests in sync with the edit. With the local Worker running on port 8787 and the Playwright browsers installed, check both editions, the new film chapters and the material scores.

```sh
npm --prefix site run test:film-delivery
SITE_URL=http://127.0.0.1:8787 npm --prefix site run test:showcase -- --preview-only
```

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

The original [120 BPM score](score.py) layers piano, plucked bass, marimba and shaker with synthesized chimes. The Fieldwork event log times the zoom and pick cues. The percussion drops out during the switch and material comparisons.

The instrument recordings come from the CC0 Versilian Studios Chamber Orchestra Community Edition. Each source was trimmed to at most five seconds, resampled to 32 kHz and stored as 16-bit FLAC. [Pinned VSCO 2 CE recordings and credits](https://github.com/sgossner/VSCO-2-CE/tree/440300901dfe9275fd84e0b7763af1f8443ae62e)

| Local sample | Upstream recording |
| --- | --- |
| piano-f3, piano-f4, piano-f5 | `Keys/Upright Piano/Player_dyn1_rr1_016.wav`, `022.wav` and `028.wav` with the same prefix |
| bass-d1 | `Strings/Solo Contrabass/Pizz/BKCtbss_Pizz_D1_v1_rr1.wav` |
| marimba-c4 | `Percussion/Marimba/Marimba_hit_Outrigger_C4_loud_01.wav` |
| shaker-1, shaker-2 | `VSCO 1 Percussion/varWood/Camo's Shaker/shake1.wav` and `shake2.wav` |

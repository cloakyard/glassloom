# Glassloom 0.2 film

[Film](../../site/public/media/glassloom-0.2-preview.mp4) · [English captions](../../site/public/media/glassloom-0.2.vtt) · [Transcript and chapters](../../site/src/pages/showcase/preview.astro) · [Original Fieldwork film](../../site/public/media/glassloom-0.1-preview.mp4)

## What is on screen

| Time | Source |
| --- | --- |
| 0:00 | River landscape from [Fieldwork](../../crates/glassloom/examples/fieldwork.rs). Both photos are generated illustrations. |
| 0:03 | Nine seconds from the recorded macOS window at original speed. The camera follows the zoom from 100% to 180%. The gesture log times the score. |
| 0:12 and 0:18 | Matched [Clear](../../evidence/macos/clear-rim) and [Regular](../../evidence/interaction/scroll-glass/regular-rim/charts) captures at 2× on macOS 27.2.1. The wipe magnifies the same pixels on each side. The before and after rim scores compare each renderer revision with its SwiftUI reference. |
| 0:24 | The 21 dark Metal captures in the Regular study, each shown at its recorded strength. |
| 0:29 and 0:35 | Metal, [Windows WARP](../../evidence/windows/warp/light/regular-hlsl.png), [Wayland](../../evidence/linux/windows/wayland-chart.png) and [WebGPU](../../evidence/web/glass/light-standard-backdrop-regular.png). These crops identify the available backends. Their scenes and labels differ. |
| 0:40 | The selected coast print and site address. |

## Rebuild

Run from the repository root with Python 3, NumPy, Pillow, FFmpeg with libx264 and DejaVu Sans, Serif Italic and Sans Mono or the macOS equivalents. Grade the original captures before encoding.

```sh
python3 scripts/verify-clear-rim.py evidence/macos/clear-rim --check-recorded
python3 scripts/verify-capsule-rim.py evidence/interaction/scroll-glass/regular-rim --check-recorded
python3 scripts/render-preview-film.py
python3 scripts/render-preview-film.py --export Glassloom-0.2.mp4
npm --prefix site run verify
```

The optional `--export` command copies the finished audio and video without re-encoding and embeds English captions and eight chapters. Choose a new filename. The [timeline](chapters.json) defines chapter boundaries and the first clean frame after each dissolve. The browser shortcuts and encoder both use those frames.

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

The original arrangement in [score.py](score.py) starts with upright piano. Plucked bass and a swung shaker enter as the photo viewer opens. A short marimba phrase rises with the zoom, and the last chord rings out over the selected print. The timing of the marimba accents comes from the recorded application events.

The instrument recordings come from the CC0 Versilian Studios Chamber Orchestra Community Edition. Each source was trimmed to at most five seconds, resampled to 32 kHz and stored as 16-bit FLAC. [Pinned VSCO 2 CE recordings and credits](https://github.com/sgossner/VSCO-2-CE/tree/440300901dfe9275fd84e0b7763af1f8443ae62e)

| Local sample | Upstream recording |
| --- | --- |
| piano-f3, piano-f4, piano-f5 | `Keys/Upright Piano/Player_dyn1_rr1_016.wav`, `022.wav` and `028.wav` with the same prefix |
| bass-d1 | `Strings/Solo Contrabass/Pizz/BKCtbss_Pizz_D1_v1_rr1.wav` |
| marimba-c4 | `Percussion/Marimba/Marimba_hit_Outrigger_C4_loud_01.wav` |
| shaker-1, shaker-2 | `VSCO 1 Percussion/varWood/Camo's Shaker/shake1.wav` and `shake2.wav` |

# Glassloom film

[Film](../../site/public/media/glassloom-0.2-preview.mp4) · [18-second vertical film](vertical.mp4) · [English captions](../../site/public/media/glassloom-0.2.vtt) · [Transcript and chapters](../../site/src/components/PlayerFilm.astro) · [Original Fieldwork film](../../site/public/media/glassloom-0.1-preview.mp4)

## Orbit

Orbit is a scripted music player designed for this film. The [two covers](camp.png) show the same campsite in daylight and at blue hour. The covers and [other woodland thumbnails](woodland.png) were generated with OpenAI image generation. The [player](player.py) uses the same images on the spinning records and in the queue.

The [landscape renderer](horizon.py) places firs at three depths along the shore. A [fragment shader](horizon.wgsl) moves the light through dawn, daylight, sunset and blue hour and reflects the trees and sky in the water. The lighting holds steady during each glass comparison. The track change switches both the material and the control colors from Light Mode to Dark Mode.

The full player changes from Clear to Frosted over 3.15 seconds, then back over 2.89 seconds after the track change. Each frame uses one strength value for the panel, playback controls, waveform and favorite button. The second pass samples the first, so the controls refract the softened player. Pause and switch between **Clear** and **Frosted** on the [homepage](https://glassloom.cloakyard.com/#film) to compare the trees on the right.

Each glass pass uses the unmodified [Glassloom shader](../../shaders/glass.wgsl) and [replay parameters](../../scripts/glass_replay.py). Overlapping surfaces sample the previous composite, including the waveform under the seek handle and the mini player behind its controls. The film renders offline through wgpu. It illustrates the material. For measured GPU time on actual controls, see the [Metal toolbar experiment](../../docs/research.md#metal-frame-times).

| Time | What to watch |
| --- | --- |
| 0:00 | Orbit opens on a record at dawn. The play icon changes to pause as the record starts turning. |
| 0:04 | First Light by June Vale plays in Light Mode. Watch the trees through the Clear player. |
| 0:08 | The player reaches Frosted as the heart lights up. |
| 0:09 | A clear handle travels across a minute of the waveform. |
| 0:13 | The queue opens at sunset. A second glass layer highlights Blue Hour. |
| 0:18 | Blue Hour begins in Dark Mode. The player gradually returns to Clear over the moonlit lake. |
| 0:22 | The player opens five equalizer sliders beside the record. |
| 0:26 | The light on the playback controls changes as the mini player moves across the lake. |
| 0:30 | The mini player stays in view above results from a [separate Metal toolbar benchmark](../../evidence/performance/metal/results.json). |
| 0:34 | Glass panels name the macOS, Windows, Linux and Web rendering paths. [Platform details and limits](../../README.md#platform-support) |
| 0:40 | The site address appears under the mini player. |

Keep the film, poster, captions and exported title independent of the release number. The media URLs keep their existing names for links in published packages. The [SwiftUI comparison](https://glassloom.cloakyard.com/#compare) sits below the player on the homepage.

## Rebuild

Run from the repository root with Python 3, NumPy, Pillow, wgpu-py 0.33, FFmpeg with libx264 and an adapter compatible with wgpu. The checked-in film used Mesa lavapipe on Linux with Liberation Sans for the film and DejaVu Sans, DejaVu Serif Italic and DejaVu Sans Mono for the comparison stills. The renderer can also use macOS system fonts.

```sh
python3 scripts/verify-clear-rim.py evidence/macos/clear-rim --check-recorded
python3 scripts/verify-capsule-rim.py evidence/interaction/scroll-glass/regular-rim --check-recorded
python3 scripts/render-preview-film.py
python3 scripts/render-landing-motion.py
python3 scripts/render-preview-film.py --export Glassloom-Orbit.mp4
python3 scripts/render-preview-film.py --vertical Glassloom-Orbit-Short.mp4
npm --prefix site ci
npm --prefix site run verify
```

The [spacing study](../../scripts/render-landing-motion.py) uses the same sunset and glass renderer to make 35 frames for the homepage slider. The film renderer streams frames to FFmpeg by default. For a repeat encode, `--plates DIRECTORY` reads pre-rendered 1920 × 1080 JPEG frames numbered from `0000.jpg` to `1319.jpg`. The checked-in cut used quality 97 with 4:4:4 chroma for those intermediates.

The [timeline](chapters.json) defines chapter boundaries and inspection frames. The landscape cut has 1,320 frames at 30 fps, 48 kHz stereo AAC, a poster in `site/public/media/` and two README comparisons here. The optional `--export` command copies the audio and video and embeds English captions and eleven chapters. Choose new filenames for exports.

The [portrait edit](portrait.py) renders Orbit through a narrower camera, rearranges the player for 720 × 1280 and takes four excerpts from the score. Review the short before replacing `artwork/film/vertical.mp4`. It stays outside the site bundle.

With the local Worker running on port 8787 and the Playwright browsers installed, check both film editions, the captions, the seek targets and the material scores.

```sh
npm --prefix site run test:film-delivery
SITE_URL=http://127.0.0.1:8787 npm --prefix site run test:showcase -- --preview-only
```

## Earlier Fieldwork footage

The archived Fieldwork take belongs to an earlier cut. To update that recording on macOS, use the following steps.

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

The original [120 BPM score](score.py) layers piano, plucked bass, marimba and shaker with synthesized chimes. The chimes follow the play button, heart, seek handle and track selection. A soft synthesized kick joins the bass as the player opens and drops out during the track change and macOS comparisons.

The instrument recordings come from the CC0 Versilian Studios Chamber Orchestra Community Edition. Each source was trimmed to at most five seconds, resampled to 32 kHz and stored as 16-bit FLAC. [Pinned VSCO 2 CE recordings and credits](https://github.com/sgossner/VSCO-2-CE/tree/440300901dfe9275fd84e0b7763af1f8443ae62e)

| Local sample | Upstream recording |
| --- | --- |
| piano-f3, piano-f4, piano-f5 | `Keys/Upright Piano/Player_dyn1_rr1_016.wav`, `022.wav` and `028.wav` with the same prefix |
| bass-d1 | `Strings/Solo Contrabass/Pizz/BKCtbss_Pizz_D1_v1_rr1.wav` |
| marimba-c4 | `Percussion/Marimba/Marimba_hit_Outrigger_C4_loud_01.wav` |
| shaker-1, shaker-2 | `VSCO 1 Percussion/varWood/Camo's Shaker/shake1.wav` and `shake2.wav` |

# Glassloom film

[Film](../../site/public/media/glassloom-0.2-preview.mp4) · [18-second vertical film](vertical.mp4) · [English captions](../../site/public/media/glassloom-0.2.vtt) · [Transcript and chapters](../../site/src/components/PlayerFilm.astro)

## Orbit

Orbit is a scripted music player designed for this film. The [two covers](camp.png) show the same campsite in daylight and at blue hour. The covers and [other woodland thumbnails](woodland.png) were generated with OpenAI image generation. The [player](player.py) uses the same images on the spinning records and in the queue.

The [landscape renderer](horizon.py) places firs at three depths and reflects them in moving water. The player, queue, waveform, seek handle and transport use the [shared Glassloom shader](../../shaders/glass.wgsl) with [replay parameters](../../scripts/glass_replay.py). Each overlapping control samples the previous composite.

The 44-second film renders offline. The [chapter list](chapters.json) sets the edit points. The Clear and Frosted slider appears only during Blue Hour, from 18.27 to 24 seconds. The glass moves from Clear to Frosted over 3.16 seconds with the same track, lighting and camera. Use the [homepage player](https://glassloom.cloakyard.com/#film) to inspect both stops.

At 31 seconds, the film shows results from a [separate Metal toolbar benchmark](../../evidence/performance/metal/results.json). The platform cards identify the rendering paths. See [platform support](../../README.md#platform-support) for hardware limits. Keep the film and export titles independent of the release number.

## Rebuild

Run from the repository root with Python 3, NumPy, Pillow, wgpu-py 0.33, FFmpeg with libx264 and an adapter compatible with wgpu. The checked-in film used Mesa lavapipe on Linux and [Inter](https://github.com/google/fonts/tree/main/ofl/inter) under the SIL Open Font License. Set `GLASSLOOM_FILM_FONT` to the path of the [variable font](https://raw.githubusercontent.com/google/fonts/main/ofl/inter/Inter%5Bopsz,wght%5D.ttf) with SHA-256 `29160a80ff49ddcab2c97711247e08b1fab27a484a329ce8b813d820dc559031`. Without it, the player uses Liberation Sans or Helvetica Neue. The comparison stills use DejaVu Sans, DejaVu Serif Italic and DejaVu Sans Mono on Linux.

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

The [spacing study](../../scripts/render-landing-motion.py) uses the same sunset and glass renderer to make 35 frames for the homepage slider. The film renderer streams frames to FFmpeg by default. For a repeat encode, `--plates DIRECTORY` reads pre-rendered 1920 × 1080 JPEG frames numbered from `0000.jpg` to `1319.jpg`. The checked-in cut uses the direct stream.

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

The original [120 BPM score](score.py) layers piano, plucked bass, marimba and shaker with synthesized chimes. The chimes follow the play button, heart, seek handle and track selection. A soft synthesized kick joins the bass as the player opens and drops out during the track change.

The instrument recordings come from the CC0 Versilian Studios Chamber Orchestra Community Edition. Each source was trimmed to at most five seconds, resampled to 32 kHz and stored as 16-bit FLAC. [Pinned VSCO 2 CE recordings and credits](https://github.com/sgossner/VSCO-2-CE/tree/440300901dfe9275fd84e0b7763af1f8443ae62e)

| Local sample | Upstream recording |
| --- | --- |
| piano-f3, piano-f4, piano-f5 | `Keys/Upright Piano/Player_dyn1_rr1_016.wav`, `022.wav` and `028.wav` with the same prefix |
| bass-d1 | `Strings/Solo Contrabass/Pizz/BKCtbss_Pizz_D1_v1_rr1.wav` |
| marimba-c4 | `Percussion/Marimba/Marimba_hit_Outrigger_C4_loud_01.wav` |
| shaker-1, shaker-2 | `VSCO 1 Percussion/varWood/Camo's Shaker/shake1.wav` and `shake2.wav` |

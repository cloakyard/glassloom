# Orbit during a drag and a rotation

On December 28, 2026, [Orbit](../../../../reference/Orbit/WebKit/Gestures.swift) ran in WKWebView on two fresh Xcode 27.3 (27C47) simulators. Both ran the same offline HTML with WebGL 2. WebGPU offered no adapter. Reduce Motion, increased contrast and Reduce Transparency were off.

| Simulator | DOM frames sampled | First panel readback, visible and changed | Graphics errors |
| --- | ---: | ---: | ---: |
| [iPhone 17, iOS 27.3](phone.json) | 592 | 256 of 256 | 0 |
| [iPad A16, iPadOS 27.3](pad.json) | 706 | 256 of 256 | 0 |

XCTest selected Frosted in portrait, pressed the seek thumb for 450 ms, dragged it at 180 pt/s and held it for 350 ms. It repeated the drag from Playing to Queue, returned to Playing, switched to light appearance, rotated into landscape, selected Clear and toggled Favorite. Both traces show live glass while the thumb lifts and the lens travels between tabs. The [checks](../../../../reference/Orbit/WebKit/replay.py) require the thumb to settle and the renderer to survive rotation.

An earlier iPhone run tapped the settings button while WebKit still reported a hittable 18 pt target. The page received no pointer down. The test now waits for two matching readings of the full button inside the correctly oriented viewport before each menu tap. This changes the test only.

These are synthetic touches and DOM samples. They leave physical touch latency, displayed frame cadence and [hosted WebGL memory failures](../../../../docs/roadmap.md) open. The simulator runtime comes from CoreSimulator. WebKit's user agent can report an older OS or a Mac.

## Check the saved runs

The HTML had SHA-256 `267de82ccdf323d91ac9fb9808b724a592036a143fc1c2f04b785a9b87e64221`. From the repository root, run the same assertions against both recordings.

```sh
python3 - <<'PY'
import json, runpy
from pathlib import Path

verify = runpy.run_path("reference/Orbit/WebKit/replay.py")["verify"]
folder = Path("evidence/interaction/convergence/orbit-webkit")
for name in ("phone", "pad"):
    trace = json.loads((folder / (name + ".json")).read_text())
    assert not any(trace[key] for key in ("contrast", "reducedMotion", "reducedTransparency", "graphics"))
    verify(trace)
PY
```

## Isolating the artwork read

On December 28, 2026, Xcode 27.3 (27C47) replayed the Web gestures above twice on each of three new simulators on macOS 27.3.1. Both launches used the HTML digest above. The first launch compared the panel with the source canvas. The second launched a fresh process, skipped the diagnostic artwork read and kept the 16 × 16 WebGL panel sample. All six runs used WebGL 2, kept live glass during seek, tab travel and rotation, and recorded no graphics errors. Both runs must pass. Only the first can verify changes from the backdrop.

| Simulator | DOM frames with artwork read | DOM frames without artwork read | Initial canvas size in pixels with → without read | Still comparison |
| --- | ---: | ---: | --- | --- |
| iPhone 17, iOS 27.3 | [512](paired/phone/contact.json) | [582](paired/phone/panel.json) | 1072 × 2331 → 1136 × 2199 | [Frosted and Clear](paired/phone/stills.json) |
| iPad A16, iPadOS 27.3 | [641](paired/pad/contact.json) | [706](paired/pad/panel.json) | 1318 × 1896 → 1348 × 1854 | [Frosted and Clear](paired/pad/stills.json) |
| iPhone 17, iOS 26.2, compatibility only | [587](paired/phone-26/contact.json) | [575](paired/phone-26/panel.json) | 1136 × 2199 → 1136 × 2199 | [Frosted and Clear](paired/phone-26/stills.json) |

On 27.3, the first two DOM samples in the second launch show a resize from 402 × 778 to 402 × 874 CSS px on iPhone and from 820 × 1128 to 820 × 1180 on iPad. Each first sample already had a live overlay. The first launches recorded only the final portrait size. Both 26.2 runs kept the 402 × 778 viewport until rotation. The two canvas sizes matched at the time of every panel read. Both modes sampled 256 visible pixels on every device. The three artwork comparisons each found 256 changed pixels.

The [hosted iPhone](https://github.com/cloakyard/glassloom/actions/runs/52187003988/job/161377998879) reported an invalid artwork read before context loss. The [hosted iPad](https://github.com/cloakyard/glassloom/actions/runs/52187003988/job/161377998739) failed the first glass pass before reaching the panel probe. Neither error recurred here. The traces leave open whether initial resizing or artwork readback affects memory on those hosted 26.5 runners. Launch order, shader caches and concurrent simulator work also varied. Use these recordings to check rendering and input, leaving latency comparisons to separate runs.

To recheck all six traces from the repository root, run the paired verifier.

```sh
python3 - <<'PY'
import json, runpy
from pathlib import Path

check = runpy.run_path("reference/Orbit/WebKit/replay.py")["verify_pair"]
root = Path("evidence/interaction/convergence/orbit-webkit/paired")
for device in ("phone", "pad", "phone-26"):
    folder = root / device
    check(folder)
    for name in ("contact", "panel"):
        trace = json.loads((folder / (name + ".json")).read_text())
        assert not any(trace[key] for key in ("contrast", "reducedMotion", "reducedTransparency", "graphics"))
        assert all(sample["visible"] == 256 and (name == "panel" or sample["changed"] == 256)
                   for sample in trace["pixels"])
PY
```

In all six pairs of screenshots, every RGB value matched outside the system clock area. The two iPhone Clear pairs matched across the whole frame. The [comparison](compare.py) applies PNG orientation first and allows differences only in the left half of the top 24 pt on iPad or the top 47 pt on portrait iPhone. The receipts retain file hashes, upright dimensions and the exact bounds of any differences. To repeat with original or newly captured PNGs, install Pillow and run `python3 evidence/interaction/convergence/orbit-webkit/compare.py captures/iPhone` or supply the iPad folder. The JSON traces alone cannot regrade pixels.

### Sampling the original artwork

On the [next hosted iPhone run](https://github.com/cloakyard/glassloom/actions/runs/52190144451/job/161388114359), the first diagnostic snapshot used almost the entire 15 s layout wait. The artwork read also reported an invalid state with both canvases at 1072 × 2331. That run cancelled the iPad job.

The [observer](../../../../reference/Orbit/WebKit/observe.js) now reads the original 16 × 16 tile directly at matching scales. It resamples only when sizes differ and rejects incomplete artwork. The layout wait allows 45 s and avoids passing the button as the expectation's diagnostic object. Two identical full-size readings and a hittable target are still required. Both launches still require live glass. The [synthetic tests](../../../../site/orbit/test-observer.mjs) passed six cases in each of Chromium 161, WebKit 27.2 and Firefox 162, including damaged artwork at both scales.

We repeated the paired WKWebView gestures on December 28 with Xcode 27.3 and the offline player built from `glassloom-10ab0f2a849e792b`. The [local results](direct.json) retain the HTML and trace hashes, panel samples, PNG hashes and difference bounds. They summarize the captures. The original movies, traces and screenshots remain local.

| iPhone 17 or iPad A16 simulator | DOM samples with artwork read | Without | Settled frame differences |
| --- | ---: | ---: | --- |
| iOS 26.2 | 571 | 611 | None |
| iOS 27.3 | 611 | 642 | None |
| iPadOS 27.3 | 687 | 726 | Clock area only in Frosted |

All six launches used WebGL 2 with no recorded graphics errors. Every sampled panel had 256 visible pixels. All 256 differed from the original artwork in each direct comparison. The iOS 26.2 pair checks compatibility only. Local results leave the hosted 26.5 failure open.

### Hosted iPad at the same backing size

In [job 161397790597](https://github.com/cloakyard/glassloom/actions/runs/52193156359/job/161397790597) on `5912322a6`, all five XCTest methods completed. The separate graphics checks rejected both WebKit launches. On the first, the direct artwork sample had incomplete alpha at 1318 × 1896. On the second, with artwork sampling off, WebGL could not allocate the panel sample at the same size. Both lost the context and fell back to opaque after a lens draw reported out of memory (0x505) at 820 × 1180. Removing the artwork read alone did not recover live glass. The iPhone job was cancelled.

Measure initial allocation and recovery separately on this runner. The failure also occurred at the smaller size after context loss. Starting there in a fresh process remains untested. Keep both panel checks and live Frosted and Clear assertions in the acceptance test.

### Initial backing size and the visible cost of 1×

The [three-launch replay](../../../../reference/Orbit/WebKit/Gestures.swift) adds a fresh process that requests 1× before the first draw. Only this process sees a different JavaScript pixel ratio. The screen density, offline player, native viewport and CSS hit targets stay the same. Each launch must independently pass the live WebGL or WebGPU and gesture tests. The 1× launch repeats the full artwork comparison. A recovery before the first sample fails that startup check.

On December 28, 2026, Xcode 27.3 (27C47) on macOS 27.3.1 ran the Web gestures above using the offline `glassloom-6c51160181dca8b9` player. The [results](allocation.json) preserve the HTML and trace hashes, backing sizes before the first sample and settled screenshot comparisons. XCTest supplied touch input. The screen settings were unchanged from the earlier pairs.

| Simulator | Normal, DOM frames | Without artwork read | Fresh 1× | First 1× panel |
| --- | ---: | ---: | ---: | ---: |
| iPad A16, iPadOS 27.3 | 716 | 725 | 731 | 820 × 1128 |
| iPhone 17, iOS 27.3 | 593 | 620 | 682 | 402 × 778 |

All six launches used WebGL 2 and reported zero graphics errors. The probe found 256 visible pixels each time. All 256 differed from the artwork on each of the four launches that read it. At normal scale the two sets of stills matched outside the clock area. The hosted 26.5 failure remains open.

On the iPad A16 the first normal launch alternated the artwork between 1348 × 1854 and 1318 × 1896 twice before allocating the first full overlay. The 1× launch sampled the panel at 820 × 1128 and resized to 820 × 1180 afterwards. A final screenshot alone would miss those changes. These launches shared a simulator and shader caches. The difference in startup work cannot be attributed to scale alone.

The [still analysis](allocation.py) uses the resting three-tab plate. It checks that Playing has the same bounds in both launches and reconstructs the centred bar from three equal slots with 4 pt padding. The tablet glass trims the vertical padding. Pixels are grouped by distance inside the capsule. The interior includes the text and any icons. Values are mean absolute differences per RGB channel on the 0–255 scale, comparing normal to 1×. The receipt also gives the 95th percentile of the largest channel difference per pixel. These differences quantify a change from the shipped rendering. A SwiftUI comparison requires a separate matched native recording.

| Simulator | Finish | Outer 2 pt | Interior |
| --- | --- | ---: | ---: |
| iPad A16 | Frosted | 2.152 | 4.462 |
| iPad A16 | Clear | 5.955 | 4.278 |
| iPhone 17 | Frosted | 2.582 | 3.284 |
| iPhone 17 | Clear | 8.011 | 2.333 |

To repeat with the original HTML and fresh captures, install NumPy and Pillow. The archived summaries alone cannot regrade pixels.

```sh
python3 evidence/interaction/convergence/orbit-webkit/allocation.py Orbit.html captures/iPad captures/iPhone
```

### Why a 1× retry can allocate more than a 1× start

On the same Mac, Chromium 161 with SwiftShader ran the identical file offline in a fixed 820 × 1180 touch viewport. The [probe](../../../../site/orbit/measure-allocation.mjs) disables the WebGPU adapter and counts explicit WebGL texture storage through the first live panel. On its second launch it injects one `OUT_OF_MEMORY` after actual draw calls. Two repetitions gave [identical counts](webgl-requests.json).

| Attempt | Canvas | Requested RGBA texture bytes |
| --- | --- | ---: |
| Normal or pre-failure | 1318 × 1896 | 13,444,092 |
| Automatic retry | 820 × 1180 | 9,060,964 |
| Fresh 1× | 820 × 1180 | 5,190,564 |

The previous retry kept layer copies off the system framebuffer. It requested a second 820 × 1180 RGBA texture, accounting for all 3,870,400 extra bytes. The counts include mip levels and foreground ink. They exclude canvas storage, driver alignment, temporary uploads and actual memory residency. SwiftShader cannot establish what the hosted simulator allocated or why WebKit lost its context.

In an isolated copy of `3ebeda647` we changed the initial `fullOverlay` value to `false` in `ports/web/webgl.mjs`. This keeps the full upload and per-pass error checks on recovery and tries the direct framebuffer path first. The [experimental retry](direct-pilot.json) requested 5,190,564 bytes, 42.7% fewer than the previous retry. The complete PNG hashes matched the previous retry initially, during a held seek touch and after release. The two players differed only in this experimental renderer change and the resulting version metadata.

### Recovery on dev

The [renderer](../../../../ports/web/webgl.mjs) now tries the canvas first. If the driver rejects the flipped copy on the 1× retry, the renderer keeps the snapshot and replays into one additional target. The [Chromium comparison](chromium/README.md) checks texture requests and three complete images against the previous player on both Metal and SwiftShader. The [iPhone and iPad replays](recovery/README.md) measure the same paths during seek, drag and rotation. The first iPhone context restoration returned `0x501` during setup. Three isolated repeats passed, including two instrumented starts. Keep this failure open.

### Hosted phone recovery and dock overlap

The [hosted iPhone run](https://github.com/cloakyard/glassloom/actions/runs/52195829143/job/161406332041) finished five UI tests, then failed the live-glass check. Both artwork settings lost the original WebGL context and failed the 402 × 874 retry with 0x505. The fresh 1× test was added after that run.

On the same revision, the [Ubuntu WebGPU test](https://github.com/cloakyard/glassloom/actions/runs/52195829143/job/161406332087) detected a difference between the player shown and hidden behind the dock. In the uploaded screenshots, 66 of 6,464 pixels changed by one level at most in any RGB channel. All differences fell within x 0–55 and y 2–30 around the left selection. This does not establish whether the cause was compositing or a real overlap.

The [browser check](../../../../site/orbit/test.mjs) now waits for consecutive identical crops with and without the player. Both must still match exactly. Removing the clip must visibly change the same crop. Restoring it must give the original bytes without a new glass submission. The updated offline player (`glassloom-84ed4bbe65a7583e`) passed on macOS 27.3.1 in Chromium 161 with WebGPU and WebGL 2 using SwiftShader. The opaque WebKit and Firefox replays also passed. Repeat on the Ubuntu runner.


The [next Ubuntu browser run](https://github.com/cloakyard/glassloom/actions/runs/52198625802/job/161416712277) passed with the stable crop comparison and the missing-clip control. On the [preceding hosted iPad](https://github.com/cloakyard/glassloom/actions/runs/52195829143/job/161406332066), both artwork settings still lost WebGL repeatedly. The browser result covers overlap only.

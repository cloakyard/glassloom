# Orbit after a first-frame WebGL failure

On December 28, 2026, the [WKWebView host](../../../../../reference/Orbit/WebKit/) ran the offline player in disposable iPhone 17 and iPad A16 simulators using Xcode 27.3 (27C47) on macOS 27.3.1. Both used the 27.3 runtime (24C64). XCTest supplied simulated touches. Reduce Motion, Reduce Transparency and Increase Contrast were off.

## What changed

| Simulator | Retry viewport | Old retry | Direct retry | Fewer requested RGBA8 bytes |
| --- | ---: | ---: | ---: | ---: |
| iOS 27.3 | 402 × 874 | 3,339,084 | 1,933,692 | 1,405,392 (42.1%) |
| iPadOS 27.3 | 820 × 1180 | 9,060,964 | 5,190,564 | 3,870,400 (42.7%) |

The [measurements](recovery.json) cover texture requests during the first recovery draw. They include all levels of the mipmapped snapshot and the uploaded ink. They exclude the failed draw, default framebuffer, artwork canvas, driver overhead and temporary storage. The difference is exactly one full-size RGBA8 overlay in each case. These numbers cannot establish peak GPU memory use or frame rate.

## What passed and what failed

Both simulators recovered after the injected memory error and the subsequent rejected copy. The iPad also recovered on the first lost-context test. The iPhone **failed the first lost-context test**. It restored the context after the transient 402 × 778 viewport changed to 402 × 874. The renderer then reported `WebGL glass pass failed (0x501)` during pipeline initialization, before requesting any recovery textures. None of the 696 sampled frames had live glass, even though XCTest could operate the solid controls. The replay rejected this result.

An isolated iPhone replay started at the settled 402 × 874 size and recovered. The failed run overlapped a second simulator startup. That observation does not establish the cause. The [receipt](recovery.json) retains the failed launch alongside the separate replay. Reliable recovery across every startup remains open.

Two [additional iPhone startup probes](startup.json) used the same HTML in a fresh simulator. A temporary diagnostic read the WebGL error at restoration and after each call until the renderer’s first error check, queuing any error for the original check. Both launches started at 402 × 874. Restoration, the 58 and 52 intervening WebGL calls respectively, and the renderer checks all returned zero errors. Both panel samples had 256 changed pixels. These two launches tested startup only. They did not repeat the gestures or reproduce the transient viewport.

The two old-player runs and six successful candidate launches each read 256 visible, changed pixels out of 256. All twelve successful candidate stills matched the old 1× recovery outside the system clock area. This compares two recovery paths at the same backing scale. It leaves the [quality difference from normal density](../README.md#initial-backing-size-and-the-visible-cost-of-1) unchanged.

## How the checks work

The [test script](../../../../../reference/Orbit/WebKit/memory.js) runs only in explicit diagnostic launches. It hides WebGPU from this page and lets WebGL 2 submit the initial high-density glass draw. It preserves driver errors and intervenes on the first successful error check after drawing.

* **Memory** reports one synthetic `OUT_OF_MEMORY` (0x505). The old player creates an overlay before its 1× snapshot. The candidate uses the snapshot directly.
* **RejectedCopy** repeats the memory probe, then reports `INVALID_OPERATION` (0x502) after the flipped copy from the default framebuffer. This run must add one overlay after the snapshot and finish the frame using that same snapshot allocation.
* **LostContext** uses `WEBGL_lose_context` to lose the context after drawing and requests restoration 50 ms after the loss event. Both WebKit events must arrive before the recovered panel sample. The probe skips the invalid context during readback.

Each launch must recover at one backing pixel per CSS pixel. The panel and artwork must match the viewport in both orientations. The [replay](../../../../../reference/Orbit/WebKit/replay.py) checks live glass during the held seek and the drag from Playing toward Queue, return to Playing, light appearance, menu exposure in both orientations, Clear selection and Favorite. The same replay checks the original and new paths. The injected conditions do not reproduce physical memory pressure, the hosted 26.5 runner or hardware touch latency.

The [follow-up iPhone experiment](transient.md) reproduced this error with a controlled native resize and verified automatic recovery in three candidate launches. It also records viewport timing misses and failed panel reads.

## Reproduce

Use two clean copies of the [WebKit test project](../../../../../reference/Orbit/WebKit/). Use the same current test host, artwork and audio in both. Place the earlier offline player in the first copy and the candidate in the second as `Orbit.html`. The [receipt](recovery.json) identifies both HTML files and the probe by SHA-256. In each copy, prepare the simulator build.

```sh
xcodegen generate
xcodebuild -quiet build-for-testing -scheme OrbitWeb \
  -destination 'generic/platform=iOS Simulator' -derivedDataPath build
```

Run the two copies in sequence. Both use fresh simulators and store local movies, traces, runtime details and PNGs in `memory-captures`. The default replay without these flags keeps the regular control suite.

```sh
(cd "$old" && python3 replay.py --memory --baseline iPhone iPad)
(cd "$new" && python3 replay.py --memory --reject --loss iPad iPhone)
```

From this evidence directory, pass those same WebKit directories to the [comparison](compare.py). It needs Python 3 and Pillow. The script verifies each raw trace, corrects screenshot orientation, requires matching color profiles and compares every RGB pixel outside the upper-left system clock area. It retains the full difference bounds.

```sh
python3 compare.py "$old" "$new" > results.json
```

For this recording, a separate `--loss iPhone` run used a fresh simulator. The comparison used `--phone-loss "$repeat/memory-captures/iPhone"` to retain the initial failure and inspect the second recording. The unmodified replay fails on the first recording.

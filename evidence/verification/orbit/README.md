# Orbit recovery and live gestures

On December 28, 2026, we tested the offline player built from `glassloom-22a8ab0343c0ae09` on macOS 27.3.1 (26C91). The HTML SHA-256 is `db1d238112b32344698e09650997d9a0b49853f407e2e72882c27d7284d2e6cf`. The build used FFmpeg for MP3 and cwebp for artwork on this Mac. Exact file hashes depend on encoder versions.

## WebGL 2 recovery

The [hosted allocation comparison](https://github.com/cloakyard/glassloom/actions/runs/52265770370/job/161636414739) reported an extra texture when the same requests arrived in a different order. Startup can upload foreground ink before the backdrop. Recovery validates the backdrop first. The [revised comparison](../../../site/orbit/measure-allocation.mjs) preserves the original sequence in each log and sorts copies for comparison. It checks every request including duplicates, dimensions, mip levels and foreground identity. Rejecting a copy must add exactly one full-size single-level target.

Chromium 161.0.8219.4 reproduced the order difference with both [SwiftShader](swiftshader.json) and [Apple M2 Max Metal](metal.json). We injected a memory error after WebGL draws on an emulated 820 × 1180 touch viewport, then compared the retry with a fresh 1× start. A separate run rejected the first direct copy.

| Path | Texture storage requested | Draws |
| --- | ---: | ---: |
| Fresh 1× | 5,190,564 bytes | 5 |
| Retry with direct copy | 5,190,564 bytes | 5 |
| Retry with rejected copy | 9,060,964 bytes | 7 |

For each renderer, both retry paths gave identical screenshots at rest, with the seek thumb held and after release. The held state differed from rest. The settled state returned to the original pixels. These measurements cover texture allocation requests. Resident memory can differ.

## Simulator comparison

Xcode 27.3 (27C47) ran the same player with XCTest on iOS and iPadOS 27.3 (24C64), one simulator at a time. Each passed all six tests and saved 28 stills. The native SwiftUI cases exercise edge pull, the music player and system controls. Three WKWebView launches check menu opening, the lifted seek thumb, tab travel, appearance, favorites and rotation from Frosted portrait to Clear landscape. Video encoding was off.

| Simulator | Artwork and glass | Glass only | Fresh 1× | Recorded DOM frames |
| --- | ---: | ---: | ---: | ---: |
| [iPhone 17](iPhone/device.json) | 606 | 640 | 672 | 1,918 |
| [iPad A16](iPad/device.json) | 686 | 729 | 728 | 2,143 |

All six Web launches used WebGL 2 and reported no graphics errors. The first sample in each launch had 256 visible points. WebGPU offered no adapter. DOM frames measure the state supplied by the player. Display timing, physical touch and exact SwiftUI optics remain separate checks. In particular, the Web portrait toolbar uses a compact finish icon while the native toolbar includes the finish name.

The [pixel comparison](../../interaction/convergence/orbit-webkit/compare.py) checks whether reading back the source artwork changes the rendered scene. For both Frosted and Clear, all pixels outside the status text matched between the first two launches on [iPhone](iPhone/stills.json) and [iPad](iPad/stills.json). The iPhone landscape frames matched in full. The records contain the image dimensions, difference bounds and hashes. Repeat the pixel comparison against original PNGs using `python3 evidence/interaction/convergence/orbit-webkit/compare.py captures/iPhone` or the equivalent iPad directory.

Run `python3 scripts/verify-orbit-replay.py` to recheck the compressed traces and both allocation reports. The [failure tests](../../../scripts/test_orbit_replay.py) cover duplicate requests, role and size changes, mismatched images and a missing live surface during gestures.

## Hosted iPhone comparison

The [earlier hosted iPhone 17 run](https://github.com/cloakyard/glassloom/actions/runs/52265770370/job/161636414621) used macOS 26.7.3, Xcode 26.6 and iOS 26.5. All six XCTest cases finished, but live WebGL failed on the artwork, panel-only and fresh 1× launches. The iPad job was canceled. To isolate one possible source of memory pressure the hosted replay now omits simultaneous video encoding. The script still requires all gesture traces, optical checks and screenshots. A clean hosted run is pending. The cause of the context losses remains unknown.

On December 29, the [hosted iPhone](https://github.com/cloakyard/glassloom/actions/runs/52447640157/job/162246526420) and [hosted iPad](https://github.com/cloakyard/glassloom/actions/runs/52447640157/job/162246526461) repeated the suite without recording on Xcode 26.6 and runtime 26.5 (23F77). Both lost live Frosted glass on all three launches. WebKit reported memory errors (0x505) or context loss and offered no WebGPU adapter. Each device also had a failed XCTest interaction, Show Now Playing on iPhone and Queue on iPad. Disabling recording alone did not resolve the failures.

The [workflow](../../../.github/workflows/orbit.yml) now saves an independent diagnostic after a failed suite. Run `python3 replay.py --cold-single iPhone iPad` in the built Orbit WebKit project to start the 1× player first on each new simulator. The ordinary suite starts it after other tests on the same simulator. Each diagnostic requires both drags, visible changed pixels and a working renderer through rotation. Its separate `cold-captures` folder preserves the original results. The full suite must still pass.

The new diagnostic passed locally on the same Mac and Xcode 27.3 with iOS and iPadOS 27.3 using XCTest touch input. The player used `glassloom-6b2c82d0aa282862` with HTML SHA-256 `a8e4870fd020c2ef834b4801412056b36631f6cd717698cba282fb180edadbc3`. The [iPhone 17](cold/iPhone/stills.json) trace had 608 DOM frames and the [iPad A16](cold/iPad/stills.json) trace had 699. Both reported 256 of 256 visible and changed points on first presentation, WebGL 2 through both drags and no graphics errors. The linked records list capture dimensions and SHA-256 hashes. The offline verifier reads the compressed traces alongside them. These local 1× results leave the hosted cause, physical memory pressure and full-resolution rendering open.

## Choosing an iOS 27 runtime

On December 30, 2026, the previous [hosted phone](https://github.com/cloakyard/glassloom/actions/runs/52682745973/job/163041653704) and [tablet](https://github.com/cloakyard/glassloom/actions/runs/52682745973/job/163041653710) jobs both stopped before creating a simulator. The runner listed `iOS-27-2-iPhone19-4` alongside the general 27.2 runtime. Parsing every suffix as a version raised an exception even for the tablet. The [replay](../../../reference/Orbit/WebKit/replay.py) now selects a general iOS 27 runtime by numeric version and a template by device type. The [tests](../../../scripts/test_orbit_replay.py) include the failing identifier, renamed devices, unavailable templates and 27.10 versus 27.9.

The new offline player used `glassloom-b0d7979184ed1a70`. Its HTML and the copy inside the simulator app matched byte for byte. On an M2 Max running macOS 27.3.1, Xcode 27.3 and runtime 27.3 (24C64), the isolated 1× tests passed sequentially with XCTest touch input and recording off. Each test exercised opening the menu in both orientations, dragging the seek thumb and tab lens, toggling Favorite and moving from Frosted to Clear. Both used WebGL 2, recorded no graphics errors and changed all 256 first-presentation samples relative to the artwork.

| Fresh simulator | Display scale | DOM frames | Captured evidence |
| --- | ---: | ---: | --- |
| iPhone 17 | 3× | 580 | [Trace](runtime/iPhone/single.json.gz) · [image hashes](runtime/iPhone/stills.json) |
| iPad A16 | 2× | 707 | [Trace](runtime/iPad/single.json.gz) · [image hashes](runtime/iPad/stills.json) |

The seek thumb grew from 37 CSS px to 58.34 on the phone and 58.28 on the tablet, then settled at 37 on both. The phone tab lens grew from 54 to 74.20 px tall and settled at 54 over Queue. The tablet lens moved from 44 to 55.94 and back to 44. Both traces include live glass between the tab centers. These are DOM measurements. The separate [offline browser suite](../../../site/orbit/test.mjs) passed Chromium WebGL 2 and WebGPU, plus solid controls in Firefox and WebKit.

The [Metal](runtime/metal.json) and [SwiftShader](runtime/swiftshader.json) runs used the same HTML digest as the [phone](runtime/iPhone/device.json) and [tablet](runtime/iPad/device.json). A direct retry requested 5,190,564 texture bytes and five draws. Rejecting the copy requested 9,060,964 bytes and seven draws. The screenshots matched at rest, during the hold and after settling within each renderer. These counts describe allocation requests. The isolated launches leave the complete hosted sequence and physical memory pressure open. Run `python3 scripts/verify-orbit-replay.py` to check both sets of local traces and the texture requests.

## Repeat the browser comparison

From the repository root, install the [player prerequisites](../../../site/orbit/README.md#run-the-player) and Playwright browsers. Choose a new file name.

```sh
node site/orbit/build.mjs target/Orbit-check.html
node site/orbit/measure-allocation.mjs target/Orbit-check.html --verify
node site/orbit/measure-allocation.mjs target/Orbit-check.html --verify --apple-gpu
```

The last command requires Apple silicon. Compare the three screenshot hashes within each renderer. Different adapters can rasterize the same scene differently.

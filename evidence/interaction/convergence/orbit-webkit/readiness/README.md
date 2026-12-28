# Replaying Orbit after a cold WebKit launch

Xcode 27.3 (27C47) ran the offline `glassloom-fcdf8b319e714007` player on macOS 27.3.1 with an Apple M2 Max on December 28, 2026. Each simulator used runtime 27.3 (24C64) and XCTest touch input. Reduce Motion, Reduce Transparency and Increase Contrast were off.

**All six tests passed on each simulator.** Each exported 28 stills and a full replay. The three Web launches on each device used WebGL 2 and recorded no graphics errors. All six first panel samples had 256 visible pixels. In the four launches that also read the artwork, all 256 sampled pixels differed from the background.

| Simulator | With artwork, DOM frames | Without artwork | Fresh 1× | 1× first panel in pixels |
| --- | ---: | ---: | ---: | ---: |
| iPhone 17, iOS 27.3 | 674 | 663 | 673 | 402 × 874 |
| iPad A16, iPadOS 27.3 | 715 | 729 | 729 | 820 × 1180 |

The [still comparison](../allocation.py) found no pixel differences outside the system clock region between the two normal-density launches on either simulator. Reducing the backing scale changed the rim. In the outer 2 pt of the Clear tab bar, mean absolute RGB error against normal density was 8.011 levels on the iPhone and 5.955 on the iPad. A 1× retry still has a visible cost. Rechecking the screenshots requires fresh PNGs or the original local captures.

**One earlier iPad attempt had repeated SpringBoard waits.** The artwork-read test passed in 329.385 seconds, including five 60-second waits for an animation-complete notification. The same test took 29.613 seconds in the fresh simulator. The earlier attempt was stopped during the following 1× test when those waits continued. Its [completed artwork-read trace](delayed.json.gz) passed the motion checks separately. The recorded gaps include time between XCTest actions. They cannot measure frame pacing.

## Recheck the archived gestures

From the repository root, use Python 3. No simulator or browser is needed.

```sh
python3 evidence/interaction/convergence/orbit-webkit/readiness/check.py
```

The [checker](check.py) verifies the digests of six compressed recordings against the hashes of their uncompressed JSON in [results.json](results.json). It runs the [same assertions as the simulator](../../../../../reference/Orbit/WebKit/replay.py) on each launch. It also rejects graphics errors and settings that could bypass the lens or motion checks. To check a new CI artifact, pass its extracted device directory containing `contact.json`, `panel.json` and `single.json`.

The Web player starts in portrait. The replay selects Frosted, holds the seek thumb, drags from Playing toward Queue, returns to Playing and switches to light appearance. It rotates to landscape, selects Clear and activates Favorite. The motion assertions require a live raised thumb, a live lens between the tabs before release and a return to rest. The native tests cover the edge pull, the SwiftUI player and the system control chart.

## What the waits cover

On the [hosted iPhone](https://github.com/cloakyard/glassloom/actions/runs/52209084470/job/161448856305) the fresh 1× launch failed to discover Glass settings within 15 seconds. The [gesture test](../../../../../reference/Orbit/WebKit/Gestures.swift) now counts first discovery inside the 45-second layout wait. It still needs matching button frames in the requested orientation, a full-size hit target inside the viewport and a hittable button. The [hosted iPad](https://github.com/cloakyard/glassloom/actions/runs/52209084470/job/161448856265) finished six tests but Xcode reached the 720-second process limit during export. The new limit is 960 seconds.

The earlier hosted iPhone also logged WebGL memory errors and lost contexts in separate launches. A longer XCTest wait cannot resolve those errors. Hosted 26.5 compatibility, hardware memory pressure, physical touch latency and display cadence remain open. The local simulator captures compare software behavior and do not establish device parity.

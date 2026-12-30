# Orbit

Try the music player from the [Glassloom film](../../artwork/film/README.md) in a single offline page. The [SwiftUI project](../../reference/Orbit) gives you Apple's rendering of the same scene for comparison.

The browser and SwiftUI builds use the same two WebP covers and the same MP3 of First Light. FFmpeg assembles the other two tracks from the included instrument samples.

## Run the player

Use Node.js LTS, npm and FFmpeg with MP3 encoding. Choose a new output name.

```sh
npm ci --prefix site
node site/orbit/build.mjs Orbit.html
```

Open **Orbit.html** in a browser that runs local JavaScript. You can also copy just that file to a phone. If a file viewer blocks scripts, serve the file over HTTPS. The local player sends no network requests.

1. Hold the timeline away from the thumb. The lens and time should preview your touch immediately. Drag, pause, then lift to seek. Press Escape during a drag to cancel. Tap **Play** and save a track with the heart. Favorites and playback history last until you reload.
2. Tap the stacked layers button or hold it and slide down. On a portrait phone, look for the round button at the top right. The checkmark stays on the current finish until you lift over a choice. Release outside the menu and button to cancel. When all rows fit, you can also slide between them after opening. With a keyboard, press ↓ on the button, use the arrow keys to change the finish and press Enter to close. **Solid** disables refraction. The sun or moon changes appearance without changing the photo.
3. Drag the record sleeve. Watch a bright edge of the landscape pass under the player. Let go, then catch it on the return. Reduce Motion keeps the player still.
4. Hold **Playing** and pull toward the left edge. The lens resists the pull. Slide slowly toward **Queue**. On touch the bar widens and the lens can tint parts of both tabs. With a mouse the accent moves between whole labels and the magnification eases out at the boundary. Release on Queue to switch, or release outside the bar to cancel. With a keyboard, use the arrow keys on the tabs and scrubber.

The [Web renderer](../../ports/web/README.md) refracts the supplied landscape, the scrubber track and the dock’s symbols and labels. The browser composites the finish menu over the artwork. Expand the renderer name in that menu for details. WebGL 2 can take over when WebGPU offers no adapter. Reduced transparency, increased contrast and graphics failures can also select solid controls.

## Compare with SwiftUI

```sh
node site/orbit/native.mjs Orbit
open Orbit/Orbit.xcodeproj
```

On a Mac with Xcode 26 or newer, select the Orbit scheme and a Mac, iPhone or iPad destination, then press **⌘R**. For a physical iPhone or iPad, choose your signing team under **Signing & Capabilities** and use an available bundle identifier. The project includes the media and requires no package downloads.

Start with **First Light** paused in dark appearance. The Mac window defaults to a 390 × 724 pt content area. Set the Web viewport to the same size. Compare the finish menu, the slider at one quarter, the player passing behind the dock and the selection halfway to **Queue**. Inspect the player rim and center separately.

In the Mac replay on macOS 26.7.3 (25G342, AppKit mouse, 1×, Reduce Motion off), the menu settled at 224 × 228 pt, 7 pt below the button. With a fine pointer at the same viewport and default text scale, the Web panel uses the same dimensions, gap and 44 px rows. Its surface and lettering grow together from beneath the button using the [Mac example’s spring settings](../../reference/Orbit/Orbit/Orbit.swift).

On a touch phone in portrait, the glass tilts away from the button before widening. The labels stay upright and the checkmark should remain inside the moving edge. Try sliding across rows, cancelling and reopening during dismissal. Then hold **Playing** and release without moving. Watch the selection fill return as the lens settles.

These motions approximate the supplied iPhone Dialer recordings at about 60 fps (touch, OS build unknown). Both appearances show the tab gesture. Only the light recording shows the menu. No recording is bundled.

The native player uses SwiftUI's Clear and Regular glass. Frosted combines Regular with a thick material, as in the [native reference](../../reference/SwiftUIGlass.swift). The Mac uses SwiftUI glass for a bottom dock and an expanding menu. iPhone and iPad use the system tab view and menu. All three use the system slider. The finish setting affects the native player panel. The Web version also adapts the toolbar and keeps a minimum frost on the dock for legibility.

For a device comparison, record the OS build, browser, viewport, scale, refresh rate, accessibility settings and input. Match the panel size before measuring. Simulator and software-renderer checks cannot establish physical-device parity.

## Verify the offline file

The [Orbit workflow](../../.github/workflows/orbit.yml) runs the full check on the first relevant `dev` push at least seven days after the last passing build. It watches the player, media, Web renderer, shared shader, calibration and build dependencies. A skipped check links to the previous build and leaves its date unchanged.

To test a change to the capture harness against an existing player, include `[replay orbit RUN_ID]` in the last commit of a watched push. Replace `RUN_ID` with the numeric ID of a completed Orbit push on `dev` that still has both **Orbit-browser-input** and **Orbit-Xcode**. The Apple replays use those artifacts with the updated harness. This leaves the build date unchanged and does not test newer player code.

For an immediate check after a risky change, include `[orbit]` in the last commit message of a push that touches a watched file. Once the workflow is on the default branch, you can also use **Actions → Orbit reference → Run workflow** and select `dev`. To test an existing HTML file locally, run the following from the repository root.

```sh
cd site
npx playwright install chromium firefox webkit
node orbit/test.mjs ../Orbit.html
node orbit/measure-allocation.mjs ../Orbit.html --verify
node orbit/test-relink.mjs ../Orbit.html
```

The last command uses real context loss in Chromium and injects a setup error. Only a single `INVALID_VALUE` on the restored context should recover automatically. A persistent failure leaves track controls editable and exposes Retry graphics. The [iPhone simulator runs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/orbit-webkit/recovery/transient.md) reproduce the error without injection.

The second check injects a memory error after real WebGL draws, then rejects the first direct copy on a separate launch. It compares [texture requests and screenshots](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/orbit-webkit/chromium/README.md) at rest, with the seek thumb held and after lift. Append `--apple-gpu` on an Apple silicon Mac to require Metal in Chromium. The first check also forces two consecutive memory failures, changes the track in opaque mode and retries graphics through the menu.

The test runs with networking disabled. Chromium checks WebGPU and WebGL 2 separately, including a simulated missing adapter, touch cancellation, catching the sleeve mid-return, changed panel pixels and idle GPU submissions during playback. Firefox and WebKit check solid controls, keyboard selection and small layouts.

The [mobile WebKit replay](../../reference/Orbit/WebKit) loads the offline file on the newest available 27 or 26 **iPhone** and **iPad** simulators. Check `device.json` for the runtime and `contact.json` for accessibility settings, renderer and `graphics` events before reviewing the stills. The hosted job uses `python3 replay.py --no-movie iPhone` or `iPad` to leave video encoding off. Omit `--no-movie` locally to save `replay.mp4` as well. The [recovery report](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/orbit/README.md) explains the hosted and local results.

With standard settings, the replay requires live Frosted glass in portrait, Clear in landscape and a live renderer after rotation. It checks for an active glass layer as the seek thumb lifts and the tab lens moves between destinations before selection changes. Reduce Motion skips travel checks. Increased Contrast and Reduce Transparency allow solid controls. These traces record control state. Use the PNGs to inspect settled states and an optional movie to review intermediate frames.

The simulator launches the native player separately. Compare `SwiftUIDarkClear.png` with `SwiftUILightClear.png` and `SwiftUIMenu.png` with `SwiftUILightMenu.png`. The native player uses the current checkout with audio and artwork from the selected build. Check the Web renderer independently.

For smaller controls, compare `ControlsLight.png` with `ControlsChanged.png` for the segmented picker, volume slider and switch. `ControlsDark.png` keeps the changed values while switching appearance. `ControlsReset.png` follows a held press on Reset. Above the controls, each row pairs a 144 pt capsule with a circle. The first two rows show Clear and Regular at 44 pt, followed by the same finishes at 32 pt.

When recording a movie, follow the selected segment from Playing to Favorites and back. Check that the lens crosses the lettering and the strip stays fixed. The dark switch follows the reset. Watch its rail through the lifted thumb in both directions. `PickerForward`, `PickerReturn`, `RepeatForward` and `RepeatReturn` show the release states. XCTest verifies each destination separately.

WebKit launches the same offline file in three fresh app processes. Check `pixels` for the first panel sample and `graphics` for context loss and memory warnings. The first 32 batches of canvas size changes appear in `sizes`. The `previous` entries preserve each canvas ID, attribute and old value, including allocations that shrink again before WebKit delivers the observer callback.

- In `contact.json`, the test compares 256 points inside the panel with the source artwork before the browser adds the text and cover art. It requires at least 192 visible samples and 32 changed samples. Inspect `OrbitFrosted.png` and `OrbitClear.png` alongside the movie for the final system composition.
- In `panel.json`, the observer skips the diagnostic artwork read. The page still paints the same artwork. The test requires at least 192 visible panel samples and repeats the live slider, tab and rotation checks. Inspect `PanelFrosted.png` and `PanelClear.png` for this launch. A successful second launch cannot replace a failed first comparison.
- In `single.json`, the test host records the original `displayScale` and sets the JavaScript `devicePixelRatio` to 1 before the page script runs. Both canvases must match the CSS viewport at the first read. This separates starting at 1× from falling back to 1× after context loss. It repeats the full artwork, panel, drag and rotation checks. Compare `SingleFrosted.png` and `SingleClear.png` with the normal-scale stills to judge the cost in detail. The shipped file keeps its automatic scale and 2.5 million pixel limit.

Compare all three runs on the same simulator before attributing a graphics failure to the observer or backing size. Launch order, shader warmup and memory pressure can affect the result. Each launch must pass independently. The [recorded comparisons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/orbit-webkit/README.md) include offline verification commands.

The test waits for all four menu row centres to accept hits after the reveal in each orientation. `exposed` records that hit test and `stable` also requires visible ink and a settled clip. DOM samples include recording overhead. A stalled frame or a Solid fallback cannot verify live optics.

The separate top-edge pull runs on a disposable simulator. Compare `BeforePull.png` and `AfterPull.png` with the intervening frames of `replay.mp4`. The neutral stripes pass under native SwiftUI Clear and Regular capsules. Check that Notification Centre actually appeared before interpreting the motion. Use the PNGs for colour comparisons because the movie can blur colour boundaries.

The [Clear](handheld-clear.calibration) and [Regular](handheld-regular.calibration) profiles target the light 248 × 64 pt capsules in the [iPadOS 26.5 simulator chart](https://github.com/cloakyard/glassloom/actions/runs/51506254527). Load one with `GlassProfiles.parse(text)` and pass it to the corresponding layer. Orbit uses the profiles on coarse-pointer header controls and the Regular dock. Smaller Clear controls cap the bend at their shorter dimension. The album panel and moving magnifiers retain their own settings.

Failed jobs can leave partial captures. A 26 runtime checks behaviour only. Validate touch on physical iOS 27 and iPadOS 27 devices in both appearances. Record the device, build, scale, renderer and accessibility settings. With private notifications hidden, pause a slow pull midway and reverse it. Inspect the curved shoulder separately from the straight edge. Compare the same positions on the return, then test release and an immediate re-grip.

The workflow checks that the macOS, simulator and device builds contain both images and all three tracks. **Orbit-Mac.zip** contains an ad hoc signed Apple silicon app for macOS 26 or later. It is not notarized. If macOS blocks it, build the included Xcode project from **Orbit-Xcode**.

The [Mac replay](../../reference/Orbit/Replay.swift) uses AppKit mouse events and exercises the system slider with Quartz. **Orbit-Mac-captures** has `dark` and `light` folders. Check `conditions.json` for the OS, scale, accessibility settings, control positions and actual seek result. A failed replay can leave partial captures.

Compare the custom SwiftUI panel in `menu-motion` separately from the SwiftUI Menu fixture in `system-menu`. These and `tab-motion` and `slider-motion` each pair tightly packed `frames.bgra` with a `timeline.json`. Frame offsets are `index × width × height × 4` bytes. Subtract the relevant event’s `ms` from each entry in `frames_ms` to measure elapsed time. ScreenCaptureKit may skip frames. Use physical devices to judge touch and display timing.

In the light macOS 26.7.3 replay (25G342, AppKit mouse, 1×, standard motion and transparency), the first captured frame showing the system menu already contained every row. The capture had no intermediate samples during the press. Glassloom uses a full-size first frame for desktop menu buttons. Orbit’s custom finish panel keeps its spring.

# Inspecting Glassloom from a coding agent

Historical runs are available [on demand](integration.md#recheck-the-archived-comparisons). Restore the listed inputs before running examples that read from `evidence/`.

**Available in the 0.3 development checkout.** The [local inspector](../site/scripts/inspect.mjs) runs a named interaction and returns JSON plus optional PNGs. Choose [Web](#first-replay) for display-free Chromium or [macOS](#inspect-native-controls-on-macos) for real GPUI scenes drawn into a private Metal texture. Both run without a listening server.

**[Drive your own Web app](agent-protocol.md).** Use `tree` for every light DOM node and its bounds, `verify` for the actual hit path, [`verify --edges`](agent-protocol.md#check-the-edges-of-a-control) for clipped or obstructed controls, and `drive` to act, edit and reload in one browser. The [motion matrix](agent-protocol.md#measure-a-gesture) compares slider, switch and button behavior across three backgrounds. Open either report offline to inspect the frame and the measured data together.

**[Check saved macOS controls](#verify-native-targets-offline).** Use Python alone to test a component's center and edges at every recorded checkpoint. Read the separate mouse and scroll stacks to identify the element blocking a control.

For a live Ubuntu ARM64 desktop, use the [Wayland and XWayland checks](integration.md#check-wayland-and-xwayland-on-ubuntu-arm64). They open windows on the guest display. You can [verify the saved Ubuntu reports](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ubuntu-arm/README.md) without a guest or display.

## First replay

Start in the root of a full `dev` checkout with the [site Node version](../site/.node-version). In a sparse checkout include `crates/glassloom/src`, `ports/web`, `shaders` and `site/scripts`. Keep the top-level license and the site's package and lock files. Install the locked tools once.

```sh
npm ci --prefix site --ignore-scripts --no-audit --no-fund
npm --prefix site exec -- playwright install --only-shell chromium
node site/scripts/inspect.mjs list --json
node site/scripts/inspect.mjs run audio/volume --scenario touch-cancel --capture frames
node site/scripts/inspect.mjs run editor/title-size --scenario invalid-cancel --viewport 390x520 --capture frames
node site/scripts/inspect.mjs run coast/search --scenario submit --viewport 402x874 --capture frames
node site/scripts/inspect.mjs run coast/search --scenario resume --viewport 820x1180 --capture frames
node site/scripts/inspect.mjs watch audio/volume --scenario step-right --jsonl
```

On a Linux host missing browser libraries, use Playwright's `install --with-deps --only-shell chromium` during setup. Use Ctrl+C to stop watching. Run `npm --prefix site run test:inspect` for the [regression suite](../site/scripts/test-inspection.mjs).

| Scene | Scenarios | What to inspect |
| --- | --- | --- |
| `audio/volume` | `step-right`, `drag-return`, `touch-cancel` | Horizontal range, focus, accessible value, target edges and input events |
| `material/strength` | Same three scenarios | Vertical fader, Regular and Frosted labels and reversal beyond the upper limit |
| `editor/title-size` | `step-undo`, `invalid-cancel` | Linked numeric field, range, heading size, focus, validation and undo availability |
| `editor/views` | `key-return`, `drag-switch`, `drag-reverse`, `drag-cancel` | Grouped tab tracking, visible panel, keyboard focus, accessible selection, release and rollback |
| `coast/search` | `submit`, `escape`, `back`, `resume` | Search from Route, field and rail bounds, hit targets, focus, result count, keyboard submission and return to Route |
| `scroll/soundings` | `wheel-overlap`, `touch-scroll`, `hold-scroll`, `touch-resize` | Nested scrolling, fixed overlay, hit order, fresh pixels, cancellation and recovery tap |
| `player/position` | `stretch-return`, `regrip` | Moving glass thumb, elastic rail, value feedback, return without a change, second grip during recoil |
| `player/repeat` | `drag-on`, `drag-cancel` | Switch travel, commit on release, rollback on cancellation |
| `player/play` | `press-exit`, `triple-tap` | Exit and cancel, or inspect lift across three taps with two releases between frames |

The first scenario in each row is the default. Keyboard and mouse use browser input. In the two range examples, the drag holds for two animation frames before moving beyond the maximum and returning. A simulated Chromium touch previews 100%, then cancels back to 50% without a committed change.

- `--capture always` saves the last viewport. Use `frames` for named checkpoints, `failure` for completed replays with failed assertions or `never` for structured state alone. Capturing intermediate frames changes timing.
- `--renderer webgpu` requests WebGPU. Use `webgl` for WebGL 2 or `opaque` to disable both APIs. A different observed mode cannot pass.
- The default `--adapter software` requests SwiftShader. Use `--adapter hardware` with WebGPU for local GPU acceleration. The runner follows the device configured on the glass canvas. A fallback or unidentifiable device cannot pass. Check `adapter` for vendor, architecture and fallback status.
- `--appearance dark`, `--reduced-motion`, `--viewport 1024x768` and `--scale 1` change the environment. Defaults are light, normal motion, 390 × 520 CSS pixels for ranges and the player or 390 × 844 for Coastline, the editor and scrolling scenes, and 2× scale. Scale accepts 1, 2 or 3.

### Inspect the search transition

Drag the window width past 700 CSS pixels in [Coastline](integration.md#expand-search-from-the-tab-bar) to compare the two layouts. For a reproducible comparison, pass one viewport width per run. In `submit`, compare the `initial`, `selected`, `editing`, `filtered` and `final` images. The agent taps Route and Search, types the fixed query **lake** and presses Enter. Only the selected place changes. `escape` preserves the query and keeps North Pier. `back` returns before editing.

Use `resume` to check what survives dismissal. On a phone the agent taps Close, selects Search again and returns to editing. On a tablet it taps the background to restore the centered row and reopens the field at the trailing edge. Compare `filtered`, `dismissed` and `reopened`. The query must still match **lake**, the results must still contain one place when visible and Route must remain the return destination. The report includes a match flag for the fixed query. It omits user text.

Each `field`, `rail` and `back` array records left, top, width and height in CSS pixels. A `focused` value of 0, 1 or 2 identifies Search, Back or the input. A value of −1 means another element holds focus. `returnHit` is null when the layout has no active Back or Close button. On the tablet, `closeHidden` must stay true. The inspector samples settled frames. Use the [trajectory test](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/README.md) for intermediate shapes and [WebKit on the simulators](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-mobile/README.md) for the software keyboard.

For a frame-by-frame comparison of Close above the phone keyboard, run the following commands from the checkout with NumPy and Pillow installed. They verify the stored SwiftUI and WebKit samples without booting a simulator.

```sh
python3 scripts/check-search-close.py
python3 scripts/check-webkit-close.py evidence/interaction/convergence/search-mobile/close --json
```

Read `closeHalfMs` alongside `keyboardHalfMs`. Compare `closeXPt` and `closeProgress` at `sampleMs`. The vertical fraction uses each host’s own keyboard height. A missing bracket produces `null`. These [saved timings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-mobile/close/timing.json) describe the recorded builds. To evaluate a local edit, capture a [new simulator pair](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-mobile/README.md#reproduce-the-movie-comparison) or run `node site/scripts/test-search-pressure.mjs` to exercise the overlay keyboard in the current browser build.

### Check motion on a shared Web surface

Run `node site/scripts/test-control-cadence.mjs` for software rendering or add `--hardware` on a WebGPU and WebGL 2 host. The [hardware audit](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/controls/README.md#hardware-re-grip-audit) tries two screen sizes, light and dark appearance, and simulated 60 and 120 Hz. It presses five controls, catches each return after six frames, skips a paint and cancels. A stale frame means the first draw used earlier styles. A missed frame means a style changed with no draw. Use an independent display trace to measure presentation latency.

### Diagnose a delayed Search lens

Check the [resting Search pixels](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/search-refocus/README.md#simulator-startup) separately from the accessibility frames. With both VMs stopped, run the following on the Mac using an extracted Web preview and a new output directory. Repeat with `iPad-A16` after the phone simulator exits.

```sh
scripts/check-webkit-search /path/to/glassloom-web iPhone-17 target/phone-start \
  --profile-startup --require-matched-rest
```

Read `rest.json` and the lossless `controls.webp` strip, even on a failed check. The first and last rows should show the same Search surface. A matching fallback color or a channel mean absolute difference over one level out of 255 fails strict mode. This is specific to Coastline’s blue artwork. Use `startup.json` to compare `interactiveToLive`, `lastLinkToFirstStatus` and `frameCheck` on both launches. A live renderer timestamp alone cannot establish what was on screen.

Start with the [paired iPad recordings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/presented/README.md) to see what reached the simulator display. Build a single offline file from the checkout using Python. Choose a new output path.

```sh
python3 scripts/view-search-pair.py target/search-pair.html
python3 scripts/view-search-pair.py target/search-press.html --press
python3 scripts/view-search-pair.py target/search-taps.html --taps
python3 scripts/view-search-pair.py target/search-rim.html --rim
python3 scripts/view-search-pair.py target/search-caps.html --caps
python3 scripts/view-search-pair.py target/search-pipeline.html --pipeline
repair=evidence/interaction/convergence/search-web/tablet/drag/presented/repair
python3 scripts/view-search-pair.py target/search-repair.html --pipeline --before "$repair/before" --after "$repair/after"
taps=evidence/interaction/convergence/search-web/tablet/clock/presented
python3 scripts/view-search-pair.py target/search-recovery.html --taps --before "$taps/ink" --after "$taps/recovery"
node site/scripts/test-search-pair.mjs target/search-pair.html target/search-press.html target/search-taps.html target/search-rim.html target/search-recovery.html target/search-caps.html target/search-pipeline.html target/search-repair.html
```

To check the effect of recording GPU completion, run the same extracted 0.3.0 Web package twice on the iPad simulator. Set `WEB` to the directory containing `SHA256SUMS`. The first run measures page dispatch and command submission. The second adds a nonblocking completion check.

```sh
out=$(mktemp -d target/search-timing.XXXXXXXX)
for mode in bridge completion
do
  scripts/capture-search-pair --matched --"$mode" "$WEB" "$out/$mode"
  python3 scripts/check-search-pair.py "$out/$mode" "$out/$mode-report" --press
done
python3 scripts/view-search-pair.py "$out/timing.html" --probe \
  --before "$out/bridge-report" --after "$out/completion-report"
node site/scripts/test-search-pair.mjs --probe "$out/timing.html" \
  "$out/bridge-report" "$out/completion-report"
```

Open `timing.html` and switch between press and lift in the WebKit timing table. A dash means the probe was off. Compare the visible change with the paired SwiftUI frame in each run. JavaScript can observe a completed command after the frame is visible. That observation includes scheduling and polling time. Keep the recordings local and remove the disposable directory after review.

Open `target/search-repair.html` for the [latest WebGL and SwiftUI comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/presented/repair/README.md). Use the two transfer reports to compare the area uploaded and the viewer to check visible timing. These are independent measures. For cold starts, the [optional simulator profiler](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-mobile/compact/draw/README.md) separates the time to an interactive bar from the time to live glass. Its `intervals.setupCheck` and `intervals.frameCheck` measure the two existing WebGL calls.

To compare the iPhone and iPad launches, build the [offline Search viewer](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-mobile/compact/parallel/README.md) from the repository root with Python and Pillow.

```sh
mkdir -p target
python3 scripts/view-webkit-startup.py target/Startup.html --matched --report target/startup.json
```

Open `target/Startup.html` and select a device, a visit and a screenshot. The first visit shows the transition from tabs to typing. The second visit times a system keyboard submission. The screenshots stay on the first visit so you can compare the same state. The viewer reports the smallest rectangle enclosing every changed pixel in that crop.

For automated review, read `devices.phone` and `devices.pad` in [the JSON report](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-mobile/compact/parallel/comparison.json). Check `changedControls` for moved or missing controls and `pixelBounds` for changes within each crop. An empty object and all null bounds mean identical geometry and pixels. The `--matched` option requires the same simulator runtime, submitted text and server delays throughout. It checks package hashes across devices for each build and requires a single successful request per asset across both visits.

For each visit, `changeMs` reports the new interval minus the old one. Compare `threeWayOverlapMs` with `changeMs.contextToCompile`. If downloads overlap but glass still appears late, check `lastLinkToFirstStatus` and `frameCheck` in each original trace. A negative `downMinusLive` in a trace means Search accepted the press before the canvas appeared. Omit `--matched` to view the earlier two-file experiment.

For the [latest local launches](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-mobile/compact/dock/README.md), supply two folders with matching phone and tablet captures. Each folder contains `iPhone-17` and `iPad-A16` from `scripts/check-webkit-search --profile-startup --require-matched-rest`.

```sh
captures=evidence/interaction/convergence/search-mobile/compact/dock
python3 scripts/view-webkit-startup.py target/Launch.html \
  --before "$captures/before" --after "$captures/after" --report target/launch.json
```

Check `devices.phone.restSamples.after.start` and `.returned` for the median RGB and fallback flag at both ends of the first visit. The viewer reads the lossless Search crops and checks them against the saved samples. A false `restMatched` result can come from either a solid fallback or a color change. Use `screenshotWindows[1].start.relativeToLiveMs` when available to tell whether the new opening screenshot request ended before the page reported live glass. A later successful press can still follow an opening miss. To compare the second run, append `/repeat` to the captures path.

Read `devices.phone.expansion.observed.after` for the latest phone launch or select `pad` and `submission` for the tablet revisit. Compare `maxCallbackGap` with each program’s `linkToFirstPoll` and `firstPollToReady`. A program can pass its first poll after waiting behind another program. For pending links, recent traces also show `flushBusy` and `flushToSecondPoll`. These separate the driver call from the delay before the browser checked again. Zero means the millisecond clock recorded no elapsed time. Older traces omit these fields. The gap measures the time between callbacks, so use a synchronized recording to confirm what reached the display.

Open `target/search-pipeline.html` for the [touch and rendering timeline](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/presented/pipeline/README.md). Select **From press** or **From lift** below the crops. Both columns start at UIKit receipt. The image strip always follows the press. **Completion seen** includes the time JavaScript took to learn that the GPU had finished. **Visible** uses the first changed frame or the disappearance of Search on lift. For headless comparisons read `aligned.down`, `aligned.up`, `firstMs` and `capGoneMs` from each Web take in `results.json`. Check `aligned.uncertaintyMs` and `movieClock.p90Ms` before interpreting small differences. Repeat with `--bridge` in place of `--completion` to check how much the fence changes the result.

Open `target/search-caps.html` for [matched titles and artwork](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/presented/caps/README.md). Choose light or dark and check **End** at sample 10. This measures the curved 12 pt strip at the left of the raised tab. **Issued** times the final command of the first render on the page clock. **First** measures the first visible change against the simulator touch clock. Inspect `response.down` and `response.up` in the report. A zero `issueFrameDeltaMs` means that the draw and first contact callback used the same animation timestamp. The display can still lag.

Open `target/search-rim.html` to inspect [the held lens](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/presented/rim/README.md). Start at sample 10. **Inspect rim** magnifies the first tab and reports the largest adjacent-row changes on its upper and lower edges. The sampling windows stay fixed when you scrub. Compare each Web capture with its own SwiftUI reference.

Open the press viewer to compare [the first touch on the two builds](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/presented/README.md#first-touch). **First** and **Broad** show when more than 0.5% and 8% of the rail changed. **Page** marks the first visible change to a plain patch set by the page's pointer listener. If this appears with the glass, investigate presentation before speeding up the spring. Zoom to tabs to inspect the first lift. The optional Node check needs the site dependencies and three Playwright browsers.

Open the file and step through lift. In the earlier Web frames a second magnifier travels across the gap between the tab bar and the right edge. The revised Web frames should keep that gap empty while the lens settles. Compare the measured times beside each crop. Matching sample numbers can represent slightly different times. Repeat with both sweep speeds and both pause lengths. The [capture instructions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/presented/README.md#reproduce) describe how to test a new build.

For a [live iPad tap or hold](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/clock/presented/README.md), use `python3 scripts/view-search-pair.py target/search-taps.html --taps`. Choose which app launched first. Compare samples 11 and 12 with **Zoom to tabs** enabled. The revised recording keeps the inactive titles steady through the last contraction. The viewer marks frames that still missed the 550 ms check. To see a miss between previews, grade the movies with `python3 scripts/check-search-pair.py MOVIES REPORT --taps --record-late`. Inspect [the actual late frame, final frame and difference mask](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/clock/presented/ink/README.md). Each `lateChanges` entry in `results.json` identifies the row in `late.png`. Omit `--record-late` for strict validation.

For [stationary taps and holds](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/clock/README.md), compare the Web selection against the same SwiftUI frame twice. The first replay starts when the app receives the touch. The other starts on the first visible change. Run the following with NumPy, Pillow and the site dependencies installed.

```sh
mkdir -p target
python3 scripts/check-search-tap-clock.py
python3 scripts/compare-search-tap-clock.py --viewer target/tablet-clock.html
node site/scripts/test-tablet-clock.mjs target/tablet-clock.html
node site/scripts/test-search-tablet.mjs --tap-clock
```

Open `target/tablet-clock.html` and choose a session and gesture. **Early peak** finds the largest center difference in the first 100 ms after receipt. **Release** selects the first frame at or after lift. Use the arrow keys on the slider to step through the recording. When either edge disappears, the viewer leaves the native bar and differences blank. Compare these submitted bounds with [displayed changes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/presented/glide/README.md) before tuning a spring.

Run these checks from the checkout with the site dependencies installed. The Python check uses NumPy and Pillow to verify the retained native recordings and [widths at matching positions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/repeats/README.md#comparing-shape-at-matched-positions). The browser checks use the packaged controls with solid rendering. Set `GLASSLOOM_WEB_PACKAGE` to an extracted `glassloom-web` folder to inspect a particular build. Otherwise each command builds a temporary copy.

```sh
python3 scripts/check-tablet-repeats.py --compare transit --check --viewer target/search/returns.html
python3 -m unittest scripts.test_tablet_repeats
node site/scripts/test-search-pressure.mjs
node site/scripts/test-search-modality.mjs
node site/scripts/test-search-tablet.mjs
node site/scripts/test-search-tablet.mjs --landing
node site/scripts/test-search-tablet.mjs --drag
python3 scripts/check-search-hold-release.py
python3 scripts/check-search-drag.py
python3 scripts/check-tablet-drag.py --viewer target/search/drag.html
python3 scripts/check-search-drag-clock.py
python3 scripts/check-tablet-drag.py --timed --viewer target/search/timed.html
python3 scripts/check-tablet-drag.py --dwell --viewer target/search/dwell.html
node site/scripts/test-search-tablet.mjs --timed-drag
node site/scripts/test-search-tablet.mjs --dwell
node site/scripts/test-search-hold.mjs
node site/scripts/test-tab-landing.mjs
```

Start with `target/search/timed.html`. The purple steps show the last position the app received. Jump to **Places**, choose **Width** and step through the pause. The lens can keep widening while the finger stays still. Repeat in `target/search/dwell.html` with the pauses exchanged. Both pages use [recorded touch positions and times](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/timed/README.md). The live commands replay the same samples against the current build.

To inspect the older recordings, open `target/search/drag.html` offline. Choose the slower or faster turn and its repeat. Jump to **Listen**, **Places** or **Lift**, then step one frame at a time. Compare both edges at the same moment on the SwiftUI strip and the two Web spans. Switch between center and width to separate a misplaced lens from one that opens too soon. Expand the phase table to check whether a change helped both directions. Shaded samples lack a complete native contour.

The [drag replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/README.md) aligns both turns to the last detached Search button. The first changed pixels precede the inferred press by 15–45 ms. Avoid tuning the launch from this clock alone. For stationary contact, [five holds](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/hold/release/README.md) isolate contraction before and after lift. The live browser checks use the current package. The Python commands regrade saved measurements.

Open `target/search/returns.html` offline. Choose one of six taps. **By position** compares widths at the same eight centers. **By time** shows the width or center against time from inferred lift. Use the scrubber or arrow keys to inspect gaps in the native contours. Time playback runs at one eighth speed.

Start with the [width at matching positions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/repeats/README.md#width-at-the-same-position). The Python checks regrade saved measurements. Use the [new package replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/repeats/README.md#reproduce) to score a build. If the center is early on one contact and late on another, inspect the alignment before changing spring speed. Hold the same destination to separate expansion during travel from the release response. The [hold test](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/hold/README.md) also drags, reverses, cancels, catches the moving return and checks focus after lift.

Use `--landing` for the full [Search return](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/README.md#full-landing-and-recovery). Compare the first 66.7 ms after lift separately. The [ordinary tab test](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/desktop/ordinary/README.md#web-replay) also exercises jitter, catching the lens, a direction change and disabling the selected tab. Add `--compare "$OLD_PACKAGE" target/taps.json` to that test for the worst sample on each route. Read the capture, gesture and stamp alongside the mean error.

On a GPU host, inspect the values sent to the shader as well. The first two commands use the same tablet inputs and controlled clock. The queue trace uses the current checkout and runs on the browser’s own clock.

```sh
mkdir -p target/search
node site/scripts/test-search-tablet.mjs --landing --hardware target/search/gpu.json
node site/scripts/test-search-tablet.mjs --landing --webgl target/search/gl.json
node site/scripts/test-search-hold.mjs --hardware target/search/holds.json
node site/scripts/measure-search-cadence.mjs --frames --tab-return > target/search/landing.json
node site/scripts/measure-search-cadence.mjs --frames --back > target/search/back.json
node site/scripts/measure-search-cadence.mjs --summarize target/search/back.json
```

Use `--tab-return` to press Guide directly from Search on the tablet. In the `tabs` phase, `up` records the observed release time since pointer down. The `rim` array follows visible transform changes as the lens settles. Compare `afterLiftMs` and `idleSubmits` in the [queue report](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/README.md#cost-of-the-tablet-return). The bar can finish folding before the rim stops.

Compare the [submitted lens](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/README.md) with its final rectangle on the same tick before tuning a spring. Stale pressure can leave an apparently smooth animation a frame behind. For a [queue pause](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/README.md#checking-pauses-against-browser-frames), inspect the `gaps` for that phase. Check whether animation callbacks continued and whether the dock changed before the next submission. Omit `--back` to measure editing and Close. These traces end at the queue. Display timing needs a separate capture.

### Recheck Orbit gestures without Xcode

Run `python3 scripts/verify-orbit-replay.py` to check [the WebGL recovery requests and the simulator gestures](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/orbit/README.md). It compares the complete texture lists regardless of upload order, checks the held and settled image hashes, then replays the recorded iPhone and iPad traces without booting a simulator. These captures ran with video encoding off.

The [saved iPhone and iPad traces](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/orbit-webkit/readiness/README.md) include the lifted slider, tab travel and rotation into Clear glass. Use Python 3 from the repository root. The first command checks the recordings in Git. The second accepts a folder from an extracted Orbit mobile WebKit artifact.

```sh
python3 evidence/interaction/convergence/orbit-webkit/readiness/check.py
python3 evidence/interaction/convergence/orbit-webkit/readiness/check.py captures/iPhone
```

Check each launch separately. `contact` compares the panel with its artwork. `panel` skips reading the artwork. `single` requests 1× from the first allocation. The checker requires live glass during both drags and rejects graphics errors or settings that skip the motion checks. A DOM sample records page state. Use the movie to check when the change reached the display.

## Inspect native controls on macOS

Run from a trusted 0.3 checkout in a logged-in Mac session with WindowServer, Metal, Xcode, stable Rust, Git, Python 3.11 or newer, curl and tar. The Python runner needs no browser, Screen Recording or Accessibility permission. For a [sparse Rust checkout](integration.md#run-the-development-slider), run `git sparse-checkout add reference/inspection crates/glassloom/examples` to include the scenes, Glass Studio and both embedded photographs. Add `site/scripts` and use the site's [Node version](../site/.node-version) for the Node entry point and regression suite.

```sh
python3 scripts/inspect-macos.py list --json
python3 scripts/inspect-macos.py run native/scroll --scenario touch-scroll --capture frames
python3 scripts/inspect-macos.py run native/strength --scenario touch-retry --capture frames
python3 scripts/inspect-macos.py watch native/views --scenario lost-button --capture failure --jsonl
```

**Sixteen scenes cover 455 scenarios.** The first scenario listed for each scene is its default for `run` and `watch`. Fourteen [fixtures](../reference/inspection/scenes.rs) mount Glassloom controls in a 360 × 200 pt host. Glass Studio opens the actual example at 980 × 640 pt. Place Library opens a 680 × 400 pt window and a 440 × 218 pt Settings panel. The [scroll fixture](../reference/inspection/scroll.rs) adds a moving button and a fixed glass panel.

| Scene | Scenarios | What to inspect |
| --- | --- | --- |
| `native/library` | `settings-return`, `settings-reopen`, `settings-fast-close` | [Follow the filter, selection and profile](#inspect-place-library) across two windows. |
| `native/studio` | `drag-reverse`, `off-center`, `corner-clamp`, `lost-button`, `over-controls`, `river-circle`, `river-tile`, `resize-grip`, `escape`, `deactivate`, `regrip-rim`, `morph-grip` | Check grip, focus transfer, lens position, lifted size, corners and refraction after release. |
| `native/context` | `mouse-select`, `touch-select`, `mouse-drag-select`, `mouse-transfer`, `touch-transfer`, `mouse-transfer-burst`, `touch-drag-transfer-burst`, `mouse-key-takeover`, `mouse-key-before-paint`, `touch-key-takeover` | [Follow command and focus changes](#inspect-a-context-menu) after right-clicking Atlas. |
| `native/context` | `mouse-lost-row`, `mouse-lost-outside`, `mouse-gap-restart`, `touch-cancel-row`, `mouse-drag-return`, `mouse-held-release`, `mouse-hidden`, `touch-hidden`, `mouse-escape-row`, `touch-escape-row`, `mouse-deactivate-row`, `touch-deactivate-row` | Lose the mouse button, replace the press in the padding, cancel a contact, leave and return, hold or interrupt a menu. |
| `native/menu` | `touch-reveal`, `touch-reveal-hold`, `touch-during-reveal`, `touch-instant`, `touch-branch`, `mouse-reveal`, `mouse-reveal-hold`, `mouse-instant`, `mouse-branch`, `mouse-drag`, `mouse-drag-hidden`, `mouse-drag-shown`, `keyboard` | [Check Notes](#inspect-a-menu-during-reveal) for hidden presses, holds, submenus and release during a trigger drag. |
| `native/menu` | `mouse-row-disabled`, `touch-row-disabled`, `mouse-row-replace`, `touch-row-replace`, `mouse-row-restore`, `touch-row-restore`, `mouse-incidental-tap`, `mouse-incidental-outside` | Change an open command while held or tap with a second device. |
| `native/menu` | `touch-trigger-escape`, `touch-trigger-key`, `touch-deactivate`, `touch-trigger-relocate`, `touch-opening-escape`, `mouse-opening-escape`, `mouse-reverse-branch`, `touch-reverse-branch` | Interrupt the trigger, move it or close the panel during reveal. |
| `native/menu` | `mouse-replace-branch`, `touch-replace-branch`, `mouse-restore-branch`, `touch-restore-branch` | [Replace the parent of Notes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/ownership/README.md) during a press. Check that `late-up` leaves both panels open and dispatches no command. |
| `native/menu` | `touch-incidental-tap`, `touch-incidental-outside`, `touch-incidental-same`, `touch-incidental-cancel` | [Hold Notes through a mouse click](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/touch-owner/README.md). Check the highlighted row, release order and cancellation. |
| `native/menu` | `mouse-row-reenable`, `touch-row-reenable`, `mouse-row-navigate`, `touch-row-navigate`, `mouse-row-cross` | Restore a disabled command, drag to another row or transfer control to the keyboard. |
| `native/split` | `mouse-resize`, `touch-resize`, `touch-vertical-resize`, `mouse-rtl-resize`, `mouse-drag-transfer`, `mouse-drag-transfer-burst`, `touch-drag-transfer`, `touch-drag-transfer-burst`, `mouse-drag-rtl-transfer-burst`, `touch-drag-vertical-transfer-burst`, `touch-transfer`, `touch-transfer-burst`, `touch-claim-transfer-burst`, `mouse-hold-away`, `mouse-hold-tap`, `touch-drag-escape`, `touch-drag-key`, `touch-cancel`, `mouse-lost-release`, `touch-jitter`, `touch-jitter-escape` | Compare the painted pane size with the saved preference through drag, focus transfer, mixed input and release. |
| `native/scroll` | `wheel-return`, `touch-scroll`, `touch-cancel`, `touch-hold-scroll` | In the [wheel replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/tree/README.md#check-what-a-glass-panel-blocks), fixed glass blocks the covered button and passes scrolling. Wheel reversal restores the image. A pan cancels the button press and a fresh tap works at its new position. |
| `native/stepper` | `touch-escape`, `touch-key`, `touch-deactivate`, `touch-blur` | Cancel a touch preview or hand the edit to the keyboard or a different window. |
| `native/stepper` | `touch-drag-escape`, `touch-drag-key`, `touch-drag-deactivate`, `touch-drag-blur`, `touch-reverse`, `touch-drag-cancel`, `touch-drag-stray-up` | Drag to the other arrow, then change focus, cancel or release an unrelated mouse button. |
| `native/stepper` | `mouse-away`, `mouse-owner`, `mouse-takeover`, `mouse-blur`, `mouse-key`, `mouse-escape`, `lost-button`, `restart-outside` | Check the highlighted arrow after a competing press, lost button or focus change. |
| `native/stepper` | `touch-repeat-key`, `touch-repeat-escape`, `touch-repeat-deactivate`, `touch-repeat-blur`, `touch-repeat-cancel` | Interrupt the live repeat timer. Check the value before and after the delayed lift. |
| `native/stepper` | `mouse-relocate`, `mouse-down-relocate`, `touch-relocate`, `touch-drag-relocate`, `touch-repeat-relocate` | Move the control back under a held pointer. Check the first moved frame, wait past the repeat deadline, lift and retry. |
| `native/stepper` | `touch-blur-burst`, `touch-drag-blur-burst` | Move focus to Reset and release without an intervening paint. |
| `native/range` | `drag-far`, `escape-burst`, `lost-button`, `key-commit`, `touch-far`, `touch-reverse`, `touch-cancel`, `cancel-retry`, `restart-outside`, `touch-tap`, `mouse-owner`, `mouse-away`, `mouse-takeover`, `touch-escape`, `touch-deactivate`, `touch-key`, `touch-drag-escape`, `touch-drag-deactivate`, `touch-drag-key` | The segmented picker previews Near, Mid and Far. Check each segment separately and count commits after cancellation or retry. |
| `native/range` | `mouse-space-burst`, `touch-drag-space` | [Press Space during a pointer preview](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker-mac/keyboard/README.md). Lifting must keep Near selected. Right then Space commits Mid once. |
| `native/range` | `mouse-choice-replace`, `touch-choice-replace`, `touch-choice-expanded`, `mouse-choice-restore`, `touch-choice-restore`, `key-choice-replace`, `key-choice-restore` | Replace or restore the highlighted choice before releasing or confirming. |
| `native/range` | `mouse-choice-origin`, `touch-choice-origin`, `mouse-choice-target`, `touch-choice-target`, `mouse-choice-other`, `touch-choice-other`, `key-choice-other` | Replace the origin, the destination or an unrelated choice during a preview. |
| `native/range` | `mouse-queued-repeat`, `mouse-queued-return`, `mouse-queued-next`, `mouse-queued-key`, `mouse-queued-cancel`, `mouse-queued-drag` | Send another input before the window paints the first click. Compare selection callbacks and the new pressed state. |
| `native/range` | `mouse-queued-redirect`, `mouse-queued-reject`, `mouse-queued-replace` | Let the host redirect or reject a change, or replace a choice. |
| `native/range` | `key-queued-repeat`, `key-queued-return`, `key-queued-next`, `key-queued-mouse` | Repeat and reverse a keyboard selection or follow it immediately with a click. |
| `native/range` | `mouse-shared-return`, `touch-shared-return`, `mouse-shared-left`, `touch-shared-left`, `mouse-shared-unselected`, `touch-shared-unselected` | Return the shared capsule to the exact pickup point from both directions or from an unselected choice. |
| `native/range` | `mouse-shared-catch-inner-left`, `touch-shared-catch-inner-left`, `mouse-shared-catch-inner-right`, `touch-shared-catch-inner-right`, `mouse-shared-catch-outer-left`, `touch-shared-catch-outer-left`, `mouse-shared-catch-outer-right`, `touch-shared-catch-outer-right` | [Catch the returning capsule](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker-native/README.md#catching-a-moving-capsule) on either side of a divider. Compare `capsuleCenterPt` at `returning`, `catch`, `resume` and `reverse`. A 15 pt move should translate the capsule by 15 pt with motion enabled. |
| `native/range` | `mouse-transfer`, `mouse-transfer-burst`, `touch-transfer`, `touch-transfer-burst`, `touch-drag-transfer`, `touch-drag-transfer-burst` | Move focus to Pin before release. Repeat without a paint between the two events. |
| `native/check` | `click`, `key-toggle`, `touch-tap`, `lost-burst`, `restart-outside`, `mouse-owner`, `mouse-away`, `mouse-takeover`, `touch-escape`, `touch-deactivate`, `touch-key`, `mouse-key-burst` | Check the checkbox mark and count value changes after a click, Space, a tap and an interrupted press. |
| `native/check` | `mouse-transfer`, `mouse-transfer-burst`, `touch-transfer`, `touch-transfer-burst` | Move focus to Pin before release. Repeat without a paint between the two events. |
| `native/toggle`, `native/check`, `native/soundings` | `mouse-rapid-double`, `mouse-rapid-triple`, `mouse-rapid-next`, `mouse-rapid-away`, `mouse-rapid-far-click`, `mouse-rapid-reject`, `key-rapid-reject`, `key-rapid-double`, `key-rapid-click`, `mouse-rapid-space`, `touch-rapid-click`, `mouse-rapid-tap`, `touch-rapid-double` | Inspect every requested value, including a rejected request, mixed input before a render and the next press held across it. |
| `native/toggle` | `touch-rapid-padding`, `touch-rapid-padding-click`, `mouse-rapid-padding` | Tap the extra touch area of a real toggle button alone or alongside a mouse click. |
| `native/soundings` | `mouse-rapid-stay`, `mouse-rapid-reverse` | Follow a click with a drag to the requested side or back to the original side before the next paint. |
| `native/command` | `press-return`, `press-exit`, `key-press`, `lost-burst`, `touch-tap`, `touch-scroll`, `touch-interrupt`, `touch-slide`, `touch-slide-return`, `touch-slide-exit`, `touch-slide-cancel`, `touch-slide-interrupt`, `touch-slide-hold-exit`, `touch-slide-hold-return`, `touch-slide-left`, `touch-slide-right`, `mouse-owner`, `mouse-away`, `mouse-takeover`, `touch-escape`, `touch-deactivate`, `touch-key`, `mouse-key-burst`, `touch-drag-escape`, `touch-drag-deactivate`, `touch-drag-key` | The [nine slides](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/command/README.md#first-movement-outside-after-a-hold) keep the face raised through travel, including a first sample 64 pt outside after 200 ms. Lifting inside commits once. Outside lifts, lost presses, cancellation and a second finger must leave the counter unchanged. Check the recovery tap separately. |
| `native/command` | `mouse-transfer`, `mouse-transfer-burst`, `touch-transfer`, `touch-transfer-burst`, `touch-drag-transfer`, `touch-drag-transfer-burst` | Move focus to Pin before release. Repeat without a paint between the two events. |
| `native/tabs` | `click-mid`, `edge-click`, `lost-button`, `drag-far`, `restart-outside`, `touch-owner`, `mouse-owner`, `touch-covered`, `mouse-covered`, `mouse-rim-owner`, `touch-rim-cross`, `touch-rim-release`, `touch-rim-reverse`, `touch-rim-cancel`, `touch-rim-replace`, `mouse-queued-repeat`, `mouse-queued-return`, `mouse-queued-next` | Desktop tab edges accept clicks. Losing the held mouse button cancels selection. Compare the bar with the visible page. |
| `native/views` | `drag-far`, `click-mid`, `lost-button`, `key-burst`, `edge-click`, `gap-click`, `touch-far`, `touch-reverse`, `touch-cancel`, `cancel-retry`, `restart-outside`, `touch-owner`, `mouse-owner`, `touch-covered`, `mouse-covered`, `mouse-drag-transfer`, `mouse-drag-transfer-burst`, `touch-drag-transfer`, `touch-drag-transfer-burst`, `mouse-drag-escape`, `touch-drag-escape`, `mouse-arrow-burst`, `mouse-home-burst`, `mouse-rim-owner`, `touch-rim-cross`, `touch-rim-release`, `touch-rim-reverse`, `touch-rim-cancel`, `touch-rim-replace`, `mouse-queued-repeat`, `mouse-queued-return`, `mouse-queued-next` | The grouped tab lens can cross to Notes while Today stays visible. Check all three faces after release. The tab edge accepts a click and the gap ignores it. |
| `native/strength` | `step-right`, `drag-return`, `restart-outside`, `restart-inside`, `touch-far`, `touch-reverse`, `touch-cancel`, `touch-retry`, `touch-tap`, `mouse-owner`, `mouse-away`, `mouse-takeover`, `touch-escape`, `touch-deactivate`, `touch-key`, `touch-drag-escape`, `touch-drag-deactivate`, `touch-drag-key` | The stepped slider publishes each new stop. Check the thumb and material preview as the value changes. A second press either takes over immediately or ends the edit outside the slider. |
| `native/strength` | `mouse-transfer`, `mouse-transfer-burst`, `mouse-move-transfer-burst`, `touch-transfer`, `touch-transfer-burst`, `touch-claim-transfer-burst`, `touch-drag-transfer`, `touch-drag-transfer-burst`, `touch-move-transfer-burst` | Move focus to Pin during a press or drag. Check the rail tint on the first frame, the glass preview and which control receives Space. |
| `native/timeline` | `fast-right`, `fast-left`, `slow-right`, `slow-left`, `precise`, `stepped`, `reduced`, `cancel`, `regrip`, `keyboard`, `correction`, `deactivate`, `return`, `escape`, `rail`, `resize` | Check release distance, editing callbacks and final thumb pixels. Interrupt the release before its first frame. |
| `native/timeline` | `pickup`, `pickup-return`, `pickup-inside`, `pickup-edge` | Grip off center, reverse and compare a thumb grip with a rail press one point away. |
| `native/timeline` | `glide-regrip`, `glide-keyboard`, `glide-correction`, `glide-escape`, `glide-disable`, `glide-resize`, `glide-deactivate`, `glide-reduced` | Interrupt after a frame advances the value. Check the new owner and the last published position. |
| `native/soundings` | `drag-on`, `drag-reverse`, `deactivate`, `touch-on`, `touch-reverse`, `touch-cancel`, `touch-retry`, `touch-short`, `touch-short-return`, `touch-short-left`, `touch-short-tie`, `touch-short-tie-left`, `touch-tap`, `mouse-owner`, `mouse-away`, `mouse-takeover`, `touch-escape`, `touch-deactivate`, `touch-key`, `touch-drag-escape`, `touch-drag-deactivate`, `touch-drag-key` | The switch previews a new position while its binding keeps the initial value. A successful lift commits once. Reversal, cancellation and loss of activation restore the original value and pixels. |
| `native/soundings` | `mouse-transfer`, `mouse-transfer-burst`, `touch-transfer`, `touch-transfer-burst`, `touch-drag-transfer`, `touch-drag-transfer-burst` | Move focus to Pin before release. Repeat without a paint between the two events. |
| `native/check`, `native/command`, `native/range` | `mouse-relocate`, `touch-relocate` | Hold through a layout change and a return. The first lift must do nothing, then retry once. |
| `native/command`, `native/range` | `touch-drag-relocate` | Check the displaced command and segmented picker after sliding across the control. |
| `native/range` | `mouse-drag-relocate` | Verify that the active segment and both dividers return to their resting appearance. |
| `native/strength`, `native/soundings` | `mouse-relocate`, `mouse-drag-relocate`, `touch-relocate`, `touch-drag-relocate` | Move the host 32 pt and back. Check the lowered lens, late release and next press. |
| `native/timeline` | `touch-disable-retry`, `touch-drag-disable-retry` | Disable the continuous slider during a hold or drag, then start a new edit and cancel. |
| `native/soundings` | `touch-claim-transfer-burst`, `touch-move-transfer-burst` | Check that a deferred focus request cannot reclaim focus from Pin. |
| `native/soundings` | `mouse-disable`, `mouse-drag-disable`, `touch-disable`, `touch-drag-disable`, `mouse-drag-finish-disabled`, `touch-drag-finish-disabled` | Compare cancellation with the explicit finish-while-disabled policy. |

The [button, checkbox and picker replays](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/native-press/README.md) also compare the first displaced frame with the resting control. Inspect this frame before checking the callback count after retry.

[Compare the paired frames](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/range-feedback/README.md) for the switch and both sliders. Inspect the first changed frame as well as the final value. A host can restore the original location before lift, masking a stale press.

To check [live stepper repeat](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/stepper/README.md), run `python3 scripts/inspect-macos.py run native/stepper --scenario touch-repeat-blur --capture frames`. Copies advances from 5 to 6. The first frame after focus moves to Reset should show neither arrow pressed. After another 570 ms and a late lift, the value must still be 6.

To inspect [mixed mouse and touch input](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/control-ownership/README.md), run `mouse-owner`, `mouse-away` and `mouse-takeover` on the button, checkbox, picker, slider or switch. At `maintain`, the original mouse press must still be visible. At `final`, verify the intended action or value. Compare with `touch-tap` to check that the same control still accepts a finger on its own.

Run `python3 scripts/inspect-macos.py run native/views --scenario mouse-rim-owner --capture frames` to check [the tab border](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/tab-edges/README.md). At `intruder-up`, the tap on Map must leave Today selected and Notes in preview. In the padded flat scene, inspect the edge at y = 21 pt and the raised lens center at y = 31.5 pt. The original mouse release should select Notes once. For the opposite direction, try `touch-rim-reverse` in both layouts. It should end on Today without a callback. Use `mouse-queued-next` to check two presses separated by a selection update.

For [interrupted tab drags](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/tab-ownership/README.md), check `native/tabs` and `native/views`. Today must stay visible until the original drag releases over Notes. In `touch-owner` and `mouse-owner`, the other device taps Map during the drag. Check that `intruder-up` still shows zero changes. In `touch-covered` and `mouse-covered`, `covered-up` must see the panel over the release point. Only the retry after the panel closes can select Notes. In `restart-outside`, look for the new press in the page inside the `lost` burst.

### Inspect a menu during reveal

```sh
python3 scripts/inspect-macos.py run native/menu --scenario touch-reveal-hold --capture frames
python3 scripts/inspect-macos.py suite native/menu --capture frames
```

Compare [the recorded menu frames](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/menu-reveal/README.md) with your replay. At `early-press` the finger is over the future Notes row. The fixture reads `notesVisible` from glyph edges in the captured image. It should change from false to true at `revealed` without highlighting the row. Check that `early-release` leaves the menu open and `changes` at zero. A fresh press on the visible label should invoke Notes once on release, with `value` 2 and `changes` 1.

Run `touch-branch` to repeat the check in a child panel. With transparency enabled, two glass panels should remain in `lenses` after the early release. Compare `mouse-drag-hidden` with `mouse-drag-shown`. Both drags begin on the trigger. Only the one that releases on a visible label may invoke it. With Reduce Motion enabled the commands appear immediately and the replay skips hidden presses.

For a [command replaced while held](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/README.md), run `python3 scripts/inspect-macos.py run native/menu --scenario mouse-row-replace --capture frames`. At `late-up`, the old press should have produced zero changes. A new selection of Notes should produce the only change. Compare with `touch-trigger-escape` to check that a late lift cannot open a cancelled menu.

To test [two rapid clicks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker-queued/README.md), run `python3 scripts/inspect-macos.py run native/range --scenario mouse-queued-return --capture frames`. Expect both changes, from Near to Mid and back. In `mouse-queued-repeat`, expect one change. For a held second press, inspect Far before releasing it in `mouse-queued-next`.

For a [picker reversal](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker-native/README.md#returning-to-the-pickup-point), run `python3 scripts/inspect-macos.py run native/range --scenario touch-shared-return --capture frames`. Compare the capsule center at pickup with the return frame. Use `touch-choice-restore` to confirm that restoring a replaced label cannot revive a cancelled gesture.

### Inspect a context menu

```sh
python3 scripts/inspect-macos.py run native/context --scenario mouse-transfer --capture frames
python3 scripts/inspect-macos.py run native/context --scenario mouse-key-before-paint --capture frames
python3 scripts/inspect-macos.py suite native/context --capture frames
```

Every replay opens a menu by right-clicking Atlas. The touch scenarios use direct contact on that open menu. In `mouse-transfer`, press Notes and move focus to Pin. At `transfer`, require `pinFocused` to be true and both `popupOpen` and `regions.panel.changed` to be false. The latter checks the actual command area against the initial image. The [paired frames](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/context-interruptions/README.md) show how a closed menu could still be visible for a frame.

In `mouse-key-before-paint`, Home moves the highlight to Map just before mouse release over Notes. At `late-up`, the popup must remain open with no command delivered. Space chooses Map once. At `choose`, check that `value` and `changes` are both 1 and `sourceFocused` is true. Compare `mouse-lost-outside` with `mouse-drag-return`. Only the drag that keeps the button down may choose Notes without a fresh press.

### Inspect keyboard and window interruptions

The [29 interruption replays](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/control-interruptions/README.md) cover the button, checkbox, segmented picker, slider and switch. Start with a stationary contact and repeat after the first drag movement where supported.

```sh
python3 scripts/inspect-macos.py run native/range --scenario touch-key --capture frames
python3 scripts/inspect-macos.py run native/strength --scenario touch-drag-escape --capture frames
python3 scripts/inspect-macos.py run native/command --scenario mouse-key-burst --capture frames
```

- In `touch-escape` and `touch-deactivate`, compare `cancelled` with `late-up`. The old lift must leave both `value` and `changes` alone. The fresh tap at `retry` and `release` commits once.
- In `touch-key`, compare `key` with `late-up`. On the picker, Right moves the cursor to Mid. Lifting on Far must leave Near selected until Space commits Mid.
- The button, picker, slider and switch also support `touch-drag-escape`, `touch-drag-deactivate` and `touch-drag-key`. The slider reaches 75% during the drag. Escape or deactivation restores 50% once. Right advances to 80% and the old lift must preserve it.
- On the button and checkbox, `mouse-key-burst` dispatches a mouse press, Space and a mouse release before the next paint. Check for exactly one change at `burst` and `final`.

### Inspect an installed starter

Use `--starter-src` to replay edits in a trusted 0.3 starter without copying them back into this checkout. Pass the app’s **`src` directory**. The [macOS runner](../scripts/inspect-macos.py) accepts `run`, `watch` and a single-scene `suite` for the two scenes below. The [Node entry point](../site/scripts/inspect.mjs) forwards the same commands with `--backend macos`. Web scenes, `list` and a suite spanning all scenes cannot use this option.

| Scene | Files read relative to `--starter-src` | Available checks |
| --- | --- | --- |
| `native/library` | `library/scene.rs`, `library/settings.rs` | [Three Library and Settings scenarios](#inspect-place-library), including closing in the same update as an edit |
| `native/studio` | `main.rs`, `fieldwork/coast.jpg`, `fieldwork/river.jpg` | [Eleven Glass Studio scenarios](#inspect-glass-studio), including resize, interrupted drags and both River delta silhouettes |

From the checkout root, choose fresh destinations for the [installer](../scripts/install). Skip installation if you already have these apps and substitute their current paths, including after moving a folder.

```sh
python3 scripts/install --starter library "../My Library"
python3 scripts/install --starter glass-studio "../My Studio"
python3 scripts/inspect-macos.py run native/library --starter-src "../My Library/src" --scenario settings-fast-close --capture frames
node site/scripts/inspect.mjs suite native/studio --backend macos --starter-src "../My Studio/src" --jobs 3 --capture failure
python3 scripts/inspect-macos.py watch native/studio --starter-src "../My Studio/src" --scenario resize-grip --capture frames --jsonl
```

While watching, save a change to `../My Studio/src/main.rs` and inspect the next generation. Stop with Ctrl+C. Check `starterSources` for the absolute paths used and `implementation` for the main scene file in each result. The `input` fingerprint covers the selected starter files and the remaining checkout inputs. Editing a replaced checkout file has no effect. A missing starter file produces `reason: source-read` with its path in `error`. Restore the file to resume watching. [Regression tests](../scripts/test_inspect_macos.py) cover relocation, edits, deletion and recovery.

**Scope.** The inspector compiles and runs the selected Rust code in its private workspace. The checkout supplies Glassloom, patched GPUI and the scenario drivers. It skips the starter’s Cargo files, build script, vendored dependencies, extra modules and Library’s `src/main.rs`. Keep the scene types, input targets and expected initial values compatible with the drivers. A deliberate layout or model change can break compilation or a checkpoint. Run the installed app separately to verify its own build, startup and system focus.

### Inspect Place Library

For the [Linux two-window check](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings-return/fast-close/README.md#repeat), use `./scripts/compare-studio-linux --library-settings-fast-close`. It tests consecutive edit and close events at two display scales. The compositor decides which events arrive in a single update.

```sh
python3 scripts/inspect-macos.py suite native/library --capture frames --jobs 3
python3 scripts/inspect-macos.py watch native/library --scenario settings-fast-close --capture failure --jsonl
```

The inspector opens the example’s own [Library](../crates/glassloom/examples/library/scene.rs) and [Settings](../crates/glassloom/examples/library/settings.rs) with both windows hidden. Use `window` and `viewport` on each checkpoint to identify the image and its dimensions in points. The top-level viewport is the Library’s. The Settings PNG preserves transparent pixels where AppKit normally paints the panel background.

Compare `value.profile` at `edited` and `returned`. Both should read `atlas` even when the edit and Command-W share a single update. At `guard`, typing Z must leave the query at `p`. Command-F returns focus to search, then I replaces the query. In `settings-reopen`, check that Pine stays selected, previews stay off and the label stays Large after the second dismissal. [Review the recorded states and images](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/library/README.md) or repeat the visible SwiftUI comparison to test system focus.

### Inspect Glass Studio

```sh
python3 scripts/inspect-macos.py suite native/studio --capture frames
python3 scripts/inspect-macos.py watch native/studio --scenario off-center --capture failure --jsonl
```

The [default replay](../reference/inspection/studio.rs) opens [Glass Studio](integration.md#try-glass-studio) with the default capsule over Black sand. In `drag-reverse`, focus starts on Reset at the `focus` checkpoint. On press, `rootFocused` and `held` become true. With transparency enabled, compare `paintedSize` at `initial`, `hold` and `final`. Expect 245 × 105, 261 × 121 and 245 × 105 pt respectively. The spring can still be expanded at release.

In `off-center`, release, press again and move twice between paints. At `regrip` the center should be (370, 405) for a pointer at (315, 395). Compare `value` with `paintedCenter` when available. `changes` counts center changes between samples. `regions.left.coverage` and `regions.right.coverage` measure the fraction of each 16 × 16 pt patch that changed from the initial image. At least a quarter of each patch must change by more than four levels in one RGB channel. The `inspector` values must stay fixed even as the lens passes over the controls.

Use these four replays to check interruptions. Each one starts in a fresh window.

| Scenario | Expected result |
| --- | --- |
| `resize-grip` | At `compact` the viewport shrinks from 980 × 640 to 830 × 590 pt while the center stays at (555, 420). A 2 pt move on both axes moves the center to (557, 422). Read `viewport` at each checkpoint when comparing PNGs. The inspector drives GPUI’s bounds observer on a hidden window. |
| `escape` | Escape restores the position from before pickup. Further motion and mouse-up have no effect until a new press. |
| `deactivate` | Simulated deactivation and a focus transfer to Reset each end a drag. An old release cannot move the lens after either interruption. |
| `morph-grip` | Choose Circle and grab the visible capsule before the next paint. Hold the original shape through a drag, release, then verify the [140 pt circle](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/morph/README.md). |
| `regrip-rim` | Press the lifted outer rim before the old release paints. The center remains at (500, 420) until the pointer moves. |

For real Linux window resizes and keyboard interruption, [run the X11 and Wayland grip replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/glass-studio-grip/README.md#repeat). It uses isolated displays and checks actual window pixels.

Run `python3 scripts/inspect-macos.py run native/studio --scenario river-circle --capture frames` for the clear lens in the film. Repeat with `river-tile` to change only the silhouette. Both start with the lens parked over the controls to expose the original photo. The first press centers the lens over the river. Check the 200 → 216 → 200 pt footprint before pickup, during the hold and after the release spring settles. At rest the four corner samples stay clear for the circle and change for the rounded tile.

After the second release, the replay clicks **Refraction** twice. With transparency enabled, `flat` should differ from `settled` at the ridge and river. `final` should restore the full face. [Compare the same frames in the visible Mac app](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/studio/README.md) or [repeat the circle on Linux](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/linux/glass-studio/README.md).

For X11 and Wayland, follow the [Linux replay steps](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/ubuntu-arm/README.md#repeatable-lens-checks) to capture a fresh run or check its saved PNGs.

### Inspect a slider after lift

Run a quick release and a slower one on the [same 252 pt track](../reference/inspection/timeline.rs). Set the Mac to standard motion to see the glide.

```sh
python3 scripts/inspect-macos.py run native/timeline --scenario fast-right --capture frames
python3 scripts/inspect-macos.py run native/timeline --scenario slow-right --capture frames
python3 scripts/compare-slider-momentum.py --check evidence/macos/inspection/momentum/traces.json
```

Follow `press`, `drag`, `move` and `lift` through `observations.checkpoints`. Synthetic contact timestamps control velocity independently of the time spent capturing PNGs. The final move and lift share a timestamp. The quick stroke advances another 20 pt by `final`. The slower one moves briefly, then returns to the lift value. Both keep `edits` at `[true]` until settling and finish at `[true, false]`. A fresh grip starts a separate edit. The `reduced` case forces Reduce Motion for this slider even if the Mac allows animations.

The hidden host advances one batch of GPUI frame callbacks at a time. At `glide`, `glideMs` and `glideObservedMs` bracket the sample in elapsed wall time. Compare position against that interval. Use `railPt`, `value` and `lenses` to locate the thumb, then inspect `originCap` and `settledCap` in the final frame. A very late wake can skip to the settled value. The benchmark requires an active glide and rejects a missed one.

The third command runs without a window. It tests the production Rust spring against [16 SwiftUI simulator strokes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/momentum/README.md) from the measured lift values. Those strokes and the synthetic Metal scenarios have different input paths. Neither measures physical touch latency or display cadence.

### Inspect the grip and an interrupted release

```sh
python3 scripts/inspect-macos.py run native/soundings --scenario touch-short --capture frames
python3 scripts/inspect-macos.py run native/timeline --scenario glide-regrip --capture frames
python3 scripts/inspect-macos.py suite native/timeline --capture frames
```

- For the [short switch drag](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/handoff/switch/README.md), look for `drag-started`, then a lens moving from x = 171 to 189 pt. The finger moves from 168 to 178 pt. `changes` stays zero until release. In `touch-short-return` it stays zero throughout. In `touch-short-tie` and `touch-short-tie-left`, exactly 9 pt of finger travel brings the gripped center to the midpoint. Both toggle on lift. See the [SwiftUI simulator observations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/handoff/boundary/README.md).
- Compare `pickup-inside` and `pickup-edge`. The centered resting thumb covers x = 170 up to, but excluding, 190 pt. Both contacts move to 222 and then 232 pt. Only the contact starting at 189 pt takes up the grip and glides. Ownership comes from the initial press, even if the lens grows over the finger.
- In the [eight interruptions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/handoff/metal.md), inspect the `glide` checkpoint first. Use the observed `value` to predict the next position. In the centered fixture, compare `capCenterPt` to `180 + (value - 0.5) * railPt`. The host correction sets 25% and Escape restores 50%. Six other outcomes depend on the time of the sample. Check the pixels against that run’s binding before comparing final images across machines.

To check the [full path from touch-down](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/handoff/scrubbing.md) without a Mac window, use Python and Rust. These commands verify the newer 16 strokes. Running the second command without `--traces` exercises 64 earlier strokes, including one known early timing miss.

```sh
python3 scripts/summary-slider-handoff.py --check evidence/macos/inspection/handoff/traces.json
python3 scripts/compare-slider-scrubbing.py --check --traces evidence/macos/inspection/handoff/traces.json
```

### Run a native suite

Use a scene name to run all its scenarios. Omit the name to run all 455. The first command saves every slider checkpoint. The second saves frames only for failed assertions.

```sh
python3 scripts/inspect-macos.py suite native/strength --jobs 3 --capture frames
python3 scripts/inspect-macos.py suite --capture failure
```

The runner builds once and pins the verified executable for the suite. Each scenario starts in a fresh GPUI process. `--jobs` accepts 1 through 4 and defaults to 4. Use `--jobs 1` for sequential replay. For a single scenario use `run` with `--scenario`.

Read the top-level `phase` and `status` first. Require `suite` and `passed`. The report counts successful scenarios in `passed` and individual checks in `checked`. Each entry in `results` has its own scene, scenario and status, in catalog order. Inspect its checkpoints, failures, artifacts or diagnostics just as for a single replay. If display or accessibility settings differ, or the viewport changes within a host, the suite fails with `reason` set to `settings-changed`. Restore consistent settings and rerun the suite.

The [full Mac replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/touch-owner/README.md#full-mac-replay) passed all 455 scenarios and 33,346 checks across 3,522 checkpoints on an M2 Max at 2×. The [menu suite](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/touch-owner/README.md) passed all 42 scenarios and 3,106 checks on macOS 27.3.1 in Light appearance using simulated input.

The earlier macOS 27.3.1 run passed all 447 scenarios and 32,668 checks on an M2 Max at 2× in Dark appearance. Across 3,432 checkpoints, the [31 stepper scenarios](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/stepper-relocation/README.md) accounted for 2,230 checks. The [102 switch, toggle button and checkbox scenarios](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/queued-toggles/README.md) covered 5,428 checks. The [72 picker scenarios](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker-native/README.md#catching-a-moving-capsule) covered 5,050 checks, including [queued changes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker-queued/README.md). The [22 context menu scenarios](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/context-interruptions/README.md) covered 1,710 checks. The [34 menu scenarios](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/README.md) covered 2,428 checks. The [21 split view scenarios](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/split-focus/README.md) accounted for 1,191 checks. The [two tab layouts](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/tab-edges/README.md) accounted for 3,793 checks and [sliders](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/slider-focus/README.md) for 3,391. Input and activation were simulated. The number of checks can vary with display and accessibility settings.

### Inspect focus transfer before paint

Run `python3 scripts/inspect-macos.py run native/range --scenario touch-drag-transfer-burst --capture frames`. The press starts on Near. Drag to Far, move focus to Pin and lift before the next paint. Compare with `touch-drag-transfer`, which paints between the transfer and lift. In both cases Near stays selected and Space toggles Pin once. The [recorded frames](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/focus-transfer/README.md) show the old unintended selection and the corrected result.

For split views, run `python3 scripts/inspect-macos.py run native/split --scenario touch-drag-transfer --capture frames`. At `cross`, the pane preview reaches 228 pt while the saved width stays at 180 pt. At `transfer`, require both `dividerPt` and `value` to read 180 with `changes` at zero. Compare `touch-drag-transfer-burst`, which sends the final motion and lift before paint. Both must leave focus on Pin. The [paired runs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/split-focus/README.md) include a vertical rule, a horizontal rule and a mirrored layout.

For [grouped tabs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/tab-focus/README.md), run `python3 scripts/inspect-macos.py run native/views --scenario touch-drag-transfer --capture frames`. The lens moves to Notes at `preview`. After focus moves to Pin, inspect `rest` while the contact is still down. The raised lens must be gone and Today must keep its resting fill. Compare `touch-drag-transfer-burst` and its mouse counterpart, which release before paint. Space must check Pin without changing the destination. In `mouse-home-burst`, Home stays on Today and cancels the pending release. The following Right opens Map once.

Repeat the transfer on the button, checkbox and switch. In Copies, use `touch-drag-blur-burst` to move to the other arrow before focus passes to Reset. The late lift must keep Copies at 5. Space can then activate Reset.

For the slider, run `python3 scripts/inspect-macos.py run native/strength --scenario touch-move-transfer-burst --capture frames`. The drag reaches 75% at `mid`. Move focus to Pin and drag toward 25% before paint. The [transfer frame](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/slider-focus/README.md) must show 50% with `changes` at 2, one callback for 75% and one for rollback. At `late-up`, the same value and count must remain. Space must select Pin.

Compare `touch-drag-transfer` with `touch-drag-transfer-burst`. Both clear the active rail tint at `transfer`. Without the burst, GPUI reports blur after drawing the 75% frame. The checkpoint then shows `strengthAtRender` of 75 and `value` of 50. The next paint must show 50%. With the burst, release arrives before paint and both readings must already be 50.

### Read a native replay

AppKit keeps the window hidden and non-key. The driver simulates activation, keys, mouse events, wheel input and direct contacts. [Contact samples](../reference/inspection/contact.patch) enter GPUI's macOS recognizer, which dispatches to the rendered hit targets. Each checkpoint redraws the complete GPUI scene into a [private Metal texture](../reference/inspection/metal.patch). The host inherits the Mac's display scale, appearance, contrast, transparency and motion preferences. Check `settings` before comparing runs. Web overrides are unavailable on this backend.

1. Walk through `observations.checkpoints` by `stage`. Compare `input`, `value` and the cumulative callback count `changes`. A `burst` sends several inputs before the next capture. For `contact`, read `actions` in order. A `drag-started` followed by `scroll-started` means the drag was offered and scrolling took over.
2. For `native/scroll` with `touch-scroll`, look for offsets of 24 pt at `pan` and 48 pt at `travel`. The button callback count `changes` should stay at zero until the recovery tap. Check `regions` for changes inside the backdrop and the panel. With Reduce Transparency enabled the panel interior should stay unchanged.
3. For both tab layouts, compare `landing` with `final`. A follow-up paint restores the resting face and shadow. A cancelled press can still leave the pointer hovering a different tab.
4. Compare `touch-retry` on the slider and switch. The slider reaches 75 and 100, rolls back to 50 and finishes a new drag at 25. Its final `changes` count is four. The switch previews on, rolls back to off and commits only on the second lift. At `rollback`, both scenes should match their initial pixels.
5. Match each `artifacts` PNG to its stage. `lenses` gives painted geometry in points, strength and flags. A resting thumb can have no lens. Region bounds are left, top, right and bottom in points. Multiply by `settings.scale` to locate them in the image. Use `failures` to find the expected and actual values for a failed check.

`--capture always` saves the final frame by default. Choose `frames` for every checkpoint, `failure` for all checkpoints on a failed assertion or `never` to skip PNGs. All modes read pixels for checks. Waits use elapsed time and capture only selected states. `gpuDrawMs` excludes the readback copy and is zero when unavailable. `drawAndReadbackMs` includes synchronous waiting. Testing AppKit event delivery, system focus, VoiceOver and display latency requires a visible window. Physical touch and SwiftUI fidelity need separate comparisons.

### Query a saved native frame

Save the inspector’s standard output on a Mac. A single replay, a suite and a completed JSONL watch all work. The report includes checkpoint geometry even with `--capture never`.

```sh
mkdir -p target
python3 scripts/inspect-macos.py run native/context --scenario mouse-transfer --capture frames > target/context.json
```

Copy the JSON to a machine with this checkout and Python 3.11 or newer. The following queries run offline without rebuilding Rust, starting an app or reading a PNG.

```sh
python3 scripts/inspect-macos.py query --report target/context.json --stage row-press --at 61,84
python3 scripts/inspect-macos.py query --report target/context.json --stage transfer --at 61,84
```

Use `--profile` to find a large movement or an expensive frame before requesting the full timeline. The profile includes each lens rectangle at the start and after every change of window or viewport. Between those baselines, read the removed and added bounds in points. A single replaced rectangle yields center and size deltas even when the drawing order changes.

```sh
python3 scripts/inspect-macos.py query --report target/context.json --profile
python3 scripts/inspect-macos.py query --report target/context.json --profile --timeline --at 61,84
```

Check `profile.costs` for the peak stage and sample count of each renderer measurement. GPU and readback intervals overlap. A zero GPU timestamp appears as `null`. The [Studio drag example](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/macos-inspection/offline-profile.md) shows 16 pt of expansion on hold followed by contraction on release. These samples cannot establish a refresh rate, persistent component identity or actual hit targets.

Use `--timeline` instead of `--stage` to read the entire interaction in one pass. For example, capture a click on a toggle button followed by a tap in its expanded touch area.

```sh
python3 scripts/inspect-macos.py run native/toggle --scenario mouse-rapid-padding --capture frames > target/toggle.json
node site/scripts/inspect.mjs query native/toggle --backend macos --report target/toggle.json --timeline --at 171,123
```

Read `frames` in order. In this example the `queued` frame shows `observations.toggleRequests` equal to `[true, false]`. The two contacts at the queried point have `eventPaths` of `[[2], [3]]` inside the burst. Follow each zero-based path through `input.args` to see where the tap occurred relative to the mouse click. Counts and requested values cover the entire checkpoint. Individual events have no separate callback timestamps.

Each frame keeps its own viewport, areas, observations and recorded artifact. In timeline mode, `point.samples` only includes events from that checkpoint. A point outside a resized viewport yields `null` for that frame. A point outside every viewport fails the query. [An eight-stage menu query](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/macos-inspection/offline-timeline.md) took a median 69 ms compared with 559 ms for eight separate CLI calls.

At `row-press` the coordinate falls inside the menu’s glass rectangle and the `panel` pixel probe. With Reduce Transparency enabled, the glass rectangle may be absent. At `transfer` focus has moved to Pin. The panel probe still covers the same coordinates, but `changed` is false and `observations.popupOpen` is false. A probe can remain in the report after the control disappears.

| Field | How to use it |
| --- | --- |
| `viewportPt`, `scale` | Use the selected frame’s window size, including a resized Studio or a Library settings window. |
| `areas` | `lens` entries describe painted glass. A `probe` is a named rectangle the fixture inspected for a pixel change or coverage. `boundsPt` lists left, top, right and bottom in window points. |
| `point.areaIndices` | Zero-based indices into `areas` containing the point. Left and top edges count. Right and bottom edges are excluded. `point.pixel` locates the corresponding image pixel. |
| `point.samples` | Exact coordinate matches from the same case, window and viewport, including contacts and events in bursts. Values and callback counts belong to the end of each listed checkpoint. |
| `reportStatus`, `caseStatus`, `failures` | Check the recorded outcome separately. A query can succeed on a failed replay. |
| `source`, `implementation`, `recordedArtifact` | Find the scenario, implementation and recorded PNG metadata. The query does not open these paths or verify that the PNG is still present. |

### Inspect native elements and hitboxes

Add `--tree` to a macOS `run`, `suite` or `watch`. The inspector records the GPUI dispatch tree during prepaint at every checkpoint. To [try the saved slider](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/tree/README.md) on another platform, skip the recording and use `--report evidence/macos/inspection/tree/slider.json` in the queries.

```sh
python3 scripts/inspect-macos.py run native/strength --scenario touch-retry --tree --capture never > target/slider-tree.json
python3 scripts/inspect-macos.py query --report target/slider-tree.json --stage press --at 180,100
node site/scripts/inspect.mjs query --backend macos --report target/slider-tree.json --profile
```

1. Start with `--profile` for `nodeCount`, `hitboxCount` and `focusedNodes`. Choose a stage or request `--timeline` for every frame’s `componentTree`. Without `--tree` the query returns a null tree.
2. Read `componentTree.nodes` in parent order. Each `parent` is an earlier zero-based index or null at the root. Inspect the Rust element type, `boundsPt`, `clipPt`, `tracksFocus` and `focused`. Both rectangles use left, top, right and bottom in window points. Element and hitbox indices apply only to this frame. Generic wrappers can hide a component's name. This tree omits text contents, application IDs, individual drawing operations and the OS accessibility hierarchy.
3. Use `--at` to get `point.mouseHitboxes` and `point.scrollHitboxes` in front-to-back order. Look each index up in `componentTree.hitboxes` and follow its `node` back to the owning element if present. GPUI includes the far edge of a clipped hitbox. `BlockMouse` stops both stacks and `BlockMouseExceptScroll` lets scrolling continue. Each tree includes a `probe` with one native hit test for checking the offline results.
4. Check input samples, callbacks and focus changes to confirm behavior. The stacks describe geometry and blocking. Listeners can still ignore an event, so `point.hitTarget` and `point.clickable` remain null. An empty sample list means the replay recorded no input at that exact coordinate in the selected window and viewport.

For a suite, select a single case with the scene and `--scenario`. Omit `--stage` to read `final` and list available `stages`. Omit `--at` to return all areas without a point query. Use `--report -` to read standard input until EOF. With JSONL the query reads the last generation and rejects stale or incomplete output. Ambiguous cases, missing stages and points outside the viewport return exit code 2.

```sh
python3 scripts/inspect-macos.py suite native/context --capture never > target/contexts.json
node site/scripts/inspect.mjs query native/context --backend macos --report target/contexts.json --scenario mouse-key-before-paint --stage late-up --at 61,84
```

### Verify native targets offline

Start with a passing report recorded with `--tree`. The following commands use the [saved examples](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/tree/README.md#check-one-edge-of-a-tab) on any platform. The slider should pass. The covered tab should fail at its right edge, then pass after the overlay closes.

```sh
trees=evidence/macos/inspection/tree
python3 scripts/inspect-macos.py verify --report "$trees/slider.json" --target GlassSlider --timeline --edges
node site/scripts/inspect.mjs verify --backend macos --report "$trees/covered-tab.json" --stage cover --hitbox 2 --edges
python3 scripts/inspect-macos.py verify --report "$trees/covered-tab.json" --stage uncover --hitbox 2 --edges
```

Choose the smallest target that answers the question.

| Selector | What counts as a hit |
| --- | --- |
| `--target GlassSlider` | Any hitbox owned by that Glassloom component or its descendants. The name must be unique. With `--timeline`, the inspector resolves the name again at each checkpoint. Two occurrences in different frames can represent different instances. |
| `--node 20` | A hitbox in one dispatch subtree. Use an index from `query` or the `candidates` in an ambiguous result. |
| `--hitbox 2` | That exact hitbox in the selected frame. Read `frames[].targetHitboxes` to find the bounds and owner of each part of a component, such as an individual tab inside a page container. |

Use `--stage` for one checkpoint (default `final`). Node and hitbox indices belong to that frame only. By default the inspector samples the full rectangle's center. Add `--edges` for the four side midpoints inset by 2 pt, capped at a quarter of the corresponding dimension. Using the full rectangle reveals clipped edges. Use `--at X,Y` instead to test a specific window point, including padding outside the layout bounds.

Read `frames[].hits[]`. A reachable sample means the mouse stack contains a target hitbox. Check `scrollReachable` separately. For example, `verify --report "$trees/scroll.json" --target GlassButton --timeline --edges` finds 20 blocked mouse samples across four checkpoints. All 20 still allow scrolling. Inspect `blockedBy` and, when present, `scrollBlockedBy` for the blocking hitbox, owner and behavior.

Exit 0 means every mouse sample was reachable. Exit 1 means a miss, including a missing target or empty bounds. Read `reason` to distinguish clipping, an obstruction, points outside the viewport and gaps in the hitboxes. Exit 2 means an invalid request or unusable evidence, including an ambiguous name or failed replay. A container can have empty space between its controls. Five samples can miss a narrow obstruction. Check the input, callback and focus observations in `query` before inferring how the control handled the gesture.

### Compare native component trees offline

To find which control moved after an edit, save a report with `--tree` before and after the edit. Use the same input sequence, display and appearance. Start with the [saved range control](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/tree/README.md#compare-the-same-gesture) to try this without a Mac, a rebuild or any screenshots.

```sh
trees=evidence/macos/inspection/tree
python3 scripts/inspect-macos.py diff --against "$trees/range-before.json" --report "$trees/range-after.json"
python3 scripts/inspect-macos.py query --report "$trees/range-after.json" --stage catch
```

The example intentionally exits 1. At `catch`, node 7 shifted 0.5 pt horizontally. Inspect the same index in both recorded trees, then follow `parent` to find its container. Indices describe paint order within one frame. Inserting an element can shift several later indices.

| Exit | Meaning | Next step |
| --- | --- | --- |
| 0 | Recorded component trees match exactly | Use `query --profile` to check lens motion and timings separately. |
| 1 | Tree differences were found | Read `changes`, `changedCheckpoints` and `maxEdgeDeltaPt`. Use the first 24 examples to select a scene, scenario and stage. |
| 2 | The reports cannot be compared | Check `reason`. Capture both runs with matching settings, successful checks and complete trees. |

Compare a whole suite or limit it to one interaction. The command pairs cases by scene and scenario, checks stage and input order and compares hierarchy, focus, bounds, clips, native hitboxes and the recorded pointer probe. It ignores timestamps and screenshot capture policy. A matching tree alone cannot establish visual parity or gesture timing. Use `-` for either file to stream a report from an agent. For a watch log the last generation must be complete.

```sh
node site/scripts/inspect.mjs diff native/range --backend macos --scenario touch-shared-catch-inner-right --against "$trees/range-before.json" --report "$trees/range-after.json"
```

### Distinguish a blocked click from scrolling

Try these two points in the saved [Soundings replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/tree/README.md#check-what-a-glass-panel-blocks).

```sh
python3 scripts/inspect-macos.py query --report evidence/macos/inspection/tree/scroll.json --stage covered-press --at 180,48
python3 scripts/inspect-macos.py query --report evidence/macos/inspection/tree/scroll.json --stage press --at 180,102
```

At the covered point only hitbox 3 accepts the mouse. The wheel stack continues through 2, 1 and 0. Compare the signed wheel deltas in `point.samples[].events[].args` to the positions in `point.samples[].value`. Once the button moves out from under the glass, the two stacks agree. The covered press leaves the pixels unchanged. The exposed press changes the button and its release delivers one callback.

### Watch native edits and clean the cache

The [runner](../scripts/inspect-macos.py) prepares a private workspace under `target/inspect-macos/`. The first build fetches the checksum-verified GPUI archive unless `GLASS_GPUI_ARCHIVE` points to a local copy. Only the staged GPUI gets the [hidden window](../reference/inspection/window.patch), contact and readback hooks. Each request runs Cargo incrementally. The runner reuses `target/inspect-rust/inspection-replay` only when its bytes match Cargo's output. The `build` hash identifies that executable.

`watch` follows changes to controls, the slider example, Library, Glass Studio, both JPEGs in `crates/glassloom/examples/fieldwork/`, renderer patches and replay sources. With [`--starter-src`](#inspect-an-installed-starter) it follows the selected files in the installed app. Read the newest generation and require `phase` to equal `replay` and `status` to equal `passed`. The runner checks the `input` fingerprint after compilation and again before publishing. A mismatch skips the replay or discards the superseded observations and captures, including the whole `results` array for a suite. Discard any report with `status` set to `stale` and `reason` set to `sources-changed`. Repeat `run` or `suite` after the edit settles. A watcher retries automatically. Open `diagnostics` for a build failure. Restart after editing the CLI itself. A watch session retains up to eight generations under `target/inspect/`.

Stop the watcher with Ctrl+C. Use the Node entry point for the same scenarios, run the regression suite and reclaim the isolated Rust build and executable cache when finished.

```sh
node site/scripts/inspect.mjs run native/range --backend macos --scenario cancel-retry --capture frames
node site/scripts/inspect.mjs suite native/soundings --backend macos --capture failure
python3 -m unittest scripts.test_inspect_macos
cargo clean --target-dir target/inspect-rust
```

To reduce disk use on macOS with APFS, first run `python3 scripts/compact-inspection.py` from this checkout. The [helper](../scripts/compact-inspection.py) scans completed native PNG captures under `target/inspect/session-*`. It skips recent directories and files, active or retained diagnostic logs, symbolic links, hard links and files with custom metadata. The reported `candidateBytes` counts logical duplicates. Physical space recovered depends on existing block sharing and snapshots.

Run `python3 scripts/compact-inspection.py --apply` to replace exact duplicates with independent copy-on-write clones. Each original path stays valid and editing one file leaves the others unchanged. The helper checks the bytes and modification time before replacement. File identity and metadata change time can change. The command leaves evidence in the repository and saved JSON reports untouched. A local run shared 33,844 duplicates. A manifest of 91,596 PNGs matched before and after, including paths, contents, sizes, permissions and modification times.

For measured performance, see the [native inspection study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/macos-inspection/README.md). Use `python3 scripts/check-inspect-captures.py` to check the archived PNGs and recorded regressions without a Mac.

See the [six checkbox and picker cases](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/selection/README.md), the [original 36 control replays](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/controls/README.md), the [11 additional slider, switch and button scenarios](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/contacts/README.md) and the [SwiftUI simulator references](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/README.md#swiftui-references).

## Compare editing on Windows and Ubuntu

Use this replay when a shortcut changes the wrong field, the selection disappears after Paste or Undo restores the text without repainting it. The [same sequence](../scripts/edit_replay.py) drives Library, standalone Search and Trail Notes. It covers empty Paste, mixed line endings, two redo shortcuts, three-line selections and a masked field. These are fixed examples with synthetic data. Use a test desktop because the Windows replay takes foreground focus and replaces the system clipboard.

### Record on Windows

From the checkout root, use a 96 DPI desktop at 100% scale. After the [Windows setup](integration.md#try-windows-d3d11), prepare GPUI with `./scripts/prepare` in Git Bash. Run the following in PowerShell with Python 3.

```powershell
python -m pip install -r ports/windows/requirements.txt
cargo build --locked -p glassloom --features windows-glass --example library --example search --example touch_edit
python ports/windows/edit_commands.py target/debug/examples target/edit-windows
```

For the [ARM64 guest](integration.md#validate-on-windows-11-arm64), build with `scripts/build-windows-arm64 library search touch_edit` on the Mac. Substitute the folder containing the three extracted executables for `target/debug/examples` in the Python command. Keep the repository's `ports/windows` and `scripts` folders together. The recording checks UI Automation text ranges against the actual selection paint.

### Record on Ubuntu

Follow the [Linux build setup](integration.md#linux-build-packages). The fixture creates a private X11 display and a D-Bus session for each application. Install the extra tools in the test guest, then run the rest as an ordinary user from the repository root. The [recorder](../scripts/record-edit-commands-linux) grades the screenshots and AT-SPI observations after each application exits.

```sh
sudo apt-get install -y xvfb openbox xdotool imagemagick dbus-x11 at-spi2-core python3-gi \
  gir1.2-atspi-2.0 gir1.2-gtk-3.0 python3-numpy python3-pil fonts-noto-core mesa-vulkan-drivers \
  xdg-desktop-portal xdg-desktop-portal-gtk gsettings-desktop-schemas dconf-gsettings-backend libglib2.0-bin
./scripts/prepare-linux
cargo build --locked --manifest-path ports/linux/Cargo.toml --target-dir target/ubuntu \
  --jobs 1 --example library --example search --example touch_edit
scripts/record-edit-commands-linux target/ubuntu/debug/examples target/edit-linux
```

### Compare saved frames without either desktop

Copy the two output directories into the same checkout. With Python, NumPy and Pillow installed, run the comparison on any host.

```sh
python3 scripts/compare-edit-commands target/edit-windows target/edit-linux target/edit-report.json
```

The command regrades the captures before writing JSON. Check the application and stage in the first failure, then inspect the matching PNG and `ranges.json`. The [example report](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/control-usage/editor-parity.json) groups stages by focus owner. The clipboard section separates normal operations that published a selection from protected operations that preserved the previous clipboard. Read `selectionXYWH` as x, y, width and height in client pixels. The four values in `maxAbsDeltaXYWH` give the largest absolute differences for each app. Rendering and font metrics can vary by host, so these measurements are separate from the exact text and focus checks. The masked example exposes no password text. Neither accessibility API verifies spoken announcements.

## Inspect motion

The [player](../site/scripts/inspect/fixtures/player.mjs) mounts three controls from the current Web build on one surface. These commands capture the glass at the same points in each gesture.

```sh
node site/scripts/inspect.mjs run player/position --scenario stretch-return --hz 120 --capture frames
node site/scripts/inspect.mjs run player/position --scenario regrip --reduced-motion --capture frames
node site/scripts/inspect.mjs run player/repeat --scenario drag-cancel --capture frames
node site/scripts/inspect.mjs watch player/play --scenario press-exit --adapter hardware --capture frames
```

Read `observations.checkpoints` in order. For the slider, compare [held](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/inspection/player-held.png), [stretched](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/inspection/player-stretched.png) and [recoil](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/inspection/player-recoil.png). The hit target stays fixed while the silhouette changes. During recoil the cap can compress even after the glass layer disappears. A return to 50% should end with zero change events. During a re-grip, look for two grips and one release at `caught`. These counts come from the slider's ownership callbacks.

- `ms` is elapsed gesture time. Only player scenes accept `--hz 60` (default) or `--hz 120`. A local clock steps synthetic touch pointer events and animation callbacks. The runner checks the starting hit before dispatch and flushes the surface at checkpoints. It skips painting intervening ticks. These samples cannot establish physical touch routing, actual frame delivery or screen reader behavior.
- `center`, `width` and `height` describe the visible element in CSS pixels. `centerSpeed` and `widthSpeed` are signed changes per second from the last two virtual frames. Compare geometry at the same time across rates. Speed estimates can differ with the sample interval.
- `material` records the layer requested at draw time, including lens opacity and magnification for a lifted thumb. `invalidations` counts cumulative control requests. `pending` counts queued animation callbacks. Check for a quiet finish and use the PNG to assess the visible result.

Run `node site/scripts/check-inspection-motion.mjs` for software WebGPU, WebGL 2 and opaque rendering. Add `--hardware` to require an additional verified hardware WebGPU pass. The [measurements and limits](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/inspection/README.md) include SwiftUI references on iPhone and iPad.

## Inspect scrolling and grouped tabs

Run the same interactions across compact and tablet layouts. Chromium delivers the touch events through its input system, including native scroll arbitration and implicit pointer capture. These scenes use the browser clock.

```sh
node site/scripts/inspect.mjs run scroll/soundings --scenario wheel-overlap --capture frames
node site/scripts/inspect.mjs run scroll/soundings --scenario hold-scroll --viewport 402x874 --scale 3 --adapter hardware --capture frames
node site/scripts/inspect.mjs run editor/views --scenario drag-reverse --capture frames
node site/scripts/inspect.mjs run editor/views --scenario drag-cancel --viewport 820x1180 --appearance dark --reduced-motion --capture frames
```

**Scroll and overlap.** The [fixture](../site/scripts/inspect/fixtures/scroll.mjs) mounts two large glass buttons. Scroll the lower one under its fixed twin. The top button must receive the click. After the reset, the moving button must respond again. `touch-scroll` and `hold-scroll` request an 80 or 720 ms hold before a 148 px upward stroke. Check the delivered `input.firstMoveMs`, `input.firstMoveWidth`, browser cancellation, final action count and reset position. Short viewports limit the travel and initial separation.

Run `node site/scripts/inspect.mjs run scroll/soundings --scenario touch-resize --capture frames` to shrink both axes during a pan. The browser cancels the pointer stream while the finger stays down. Inspect the new scroll offset and both canvas sizes, compare against fresh repaints, then look for a single action after the reverse scroll and recovery tap. The [resize study](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/inspection/contacts/resize.md) separates hardware and software runs.

Compare `scrollY` with `paintedY`, then `moving.y` with `moving.glassY`. A correct hit box can coexist with a stale glass layer. With `--capture frames` the inspector compares the scrolled PNG with a repaint forced by a new artwork revision. `matchesFresh` reports exact pixel equality. `repaint` gives the changed pixel count, total and largest channel difference. The `scrolled-no-shadow` and `fresh-no-shadow` captures remove only the CSS button shadows. Their pixels must match exactly. The full composite allows a one-level channel difference from shadow rounding. Any such difference is still reported. Geometry, hit targets and actions must also pass. Other capture modes skip pixel comparison. See the [before and after images](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/inspection/contacts/README.md#nested-scrolling).

**Editor tabs.** The [shipped editor](../ports/web/example/editor.html) keeps Edit selected when a finger crosses to Preview. At `crossed`, the second tab should be highlighted while the first still has focus and owns the visible panel. Only release over Preview changes the selection. Check `ax` for Chromium's accessible name, panel relation, focus and selected state. A hidden panel can be absent from the exposed tree, so the inspector checks both links in the DOM too. Wide windows that show both writing panes hide the tabs. Use a smaller viewport for these replays. This check does not exercise spoken feedback.

For a batch report, run `node site/scripts/check-inspection-contacts.mjs` for the software and opaque paths. Use `node site/scripts/check-inspection-contacts.mjs --hardware` for the phone and tablet viewports on a confirmed hardware WebGPU device. Each command writes its report as JSON to standard output.

## Trace a Metal presentation

Start with [a recorded restart](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/queue-timing/README.md) to diagnose a missed movement without launching a window.

```sh
trace=evidence/performance/metal/queue-timing/live/reverse-1920-travel-shared-120-2-restart.json
python3 scripts/presentation_trace.py "$trace" --step 73
```

The JSON separates the first 24 warmup inputs from the next 120. Without a selector it includes missed and recovered positions plus the five slowest measured presentations. Use `--all` to inspect all 144 inputs and their submissions. The command accepts ordered wheel traces that include drawable and GPU timestamps.

For each step, compare dispatch time, drawable wait, GPU work and time from GPU completion to first presentation. `intervening_steps` lists older presentations observed in that last interval. The optional callback clocks show when the host learned the result. Position 73 in this recording is `skipped`. Its command buffer finished but Metal returned a zero presentation time. A missing callback invalidates the trace. An input with no submission is `unsubmitted`, and a successful retry after a skipped first attempt is `recovered`. Check the missing list before comparing percentiles, which omit absent presentations.

### Check window movement independently

When step 73 returns a zero timestamp, the Metal callback alone cannot tell you whether the window compositor received the movement. Read both observations in [a sampled three-second restart](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/wake/README.md).

```sh
trace=evidence/performance/metal/wake/live/reverse-1920-sampled-120-before.json
python3 scripts/presentation_trace.py "$trace" --step 73
```

Compare `window_restart.sample_step` with `metal_step`. In this run the photograph moved by two pixels at step 73. The first positive Metal timestamp belonged to step 77. Both `sample_ms` and `metal_ms` start at the enqueue of step 73. The window sample time differs from the time the recording callback arrived, shown as `arrival_ms`. The `measured.missing` list always uses Metal timestamps. Unsampled traces omit `window_restart`.

For a fresh trace on a Mac with 2× scaling and a 120 Hz maximum refresh rate, keep the foreground test window active. This opt-in exercise samples only the probe's photograph. It keeps one 704-pixel green-channel row per sample around the restart. Use a new trace path for each run. Pass `--hz 60` for the other input rate.

```sh
./scripts/prepare
cargo build --release --locked --features presentation-trace --bin glassloom-probe
out=$(mktemp -d target/restart.XXXXXX)
python3 scripts/presentation_trace.py "$out/window.json" --step 73 \
  --capture-window "${CARGO_TARGET_DIR:-target}/release/glassloom-probe" --hz 120
```

To compare the window and display streams on the same input, use `--capture-paired` on a Mac with existing screen recording access. It captures the probe window and a filtered display strip that includes only that window. It stops if either stream is unavailable. Both capture modes accept `--photo coffee`, `brick`, `astronaut` or `chelsea`.

```sh
python3 scripts/presentation_trace.py "$out/paired.json" --step 73 \
  --capture-paired "${CARGO_TARGET_DIR:-target}/release/glassloom-probe" --photo brick --hz 120
python3 scripts/presentation_trace.py evidence/performance/metal/paired-photo/live/reverse-chelsea-120.json --step 73
```

In the [Chelsea trace](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/paired-photo/README.md), `window_restart.sample_step` is 73 and `display_restart.sample_step` is 74. The Metal timestamps first resume at 76. A display buffer can arrive before its scheduled presentation. Compare `sample_ms` and `arrival_ms` separately. A stream can miss an intermediate position or change timing. Compare unsampled runs separately. None of these observations establishes physical scanout.

Wait for the window to finish opening before reading capture coordinates. During the opening animation, ScreenCaptureKit can report a scaled window. The probe now reads both crops after its 450 ms warm-up. The minimum strip correlation stays at 0.8.

On macOS 27.3.1 (26C91), M2 Max at 2×, we repeated the paired command with `--photo brick --hz 60` and `--photo coffee --hz 120`. Each used 24 controls at 1080p and scripted wheel input after a three-second pause. Both pairs matched all 704 bytes of the stationary strip (correlation 1.0, previously 0.799351 on brick). Both streams showed the two-pixel shift at step 73. The window and display sample times were 17.500 and 29.479 ms on brick, 18.349 and 21.127 ms on coffee. Positive Metal timestamps resumed at steps 74 and 77 respectively. Keep the timing gate separate from this movement check.

To investigate unexpected redraws after the last wheel input, opt into scheduler tracing for one restart. Leave it off for budget measurements.

```sh
python3 scripts/presentation_trace.py "$out/scheduled.json" --step 144 --schedule \
  --capture-window "${CARGO_TARGET_DIR:-target}/release/glassloom-probe" --photo brick --hz 60
python3 scripts/presentation_trace.py "$out/scheduled.json" --step 144
```

Read `wheel_schedule.final_step` in order. Compare `encoded_after_wheel_ms` with `input_age_ms`. A smaller input age can indicate another event since the last scripted wheel. The trace records the scheduling reason and timing without recording the event payload. A `repeat_idle` during the initial keep-alive is distinct from a submission in the final idle second. Only the latter sets `final_idle`.

### Find repeated Metal draws

Run the [wheel trace comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/ordered-grace/README.md) on a saved frame study without opening a window.

```sh
trace=evidence/performance/moving-rows/live/forward-1920-independent-60-before.json
python3 scripts/presentation_trace.py "$trace" --repeats
```

Look at `repeat_work.events` and the corresponding `steps[].attempts`. A `recovered` draw supplied the first positive presentation after a skipped attempt. The `duplicates` group covers copies that did not supply the first presentation. Each entry in `late_refreshes` matches the timing of the scheduled refresh during a long hold. In this recording the second copy of step 1 was encoded after step 2 entered the queue but before its handler ran.

`prior_pending_at_enqueue` counts how many earlier distinct positions first reached the display after each measured wheel enqueue. A position with multiple drawables counts once. The histogram describes observed timing and cannot tell you how many drawable slots were occupied. Repeat counts include warmup and endpoint work. Missing positions remain in `steps` even if they had no submissions.

## Reading a result

1. Read each line as JSON. Match `schema` 1, `session`, `generation`, `scene` and `scenario`. Use the newest generation. `input` fingerprints source files including uncommitted edits. `build` fingerprints the Web package or the actual macOS executable. The Web `module` name alone misses host changes.
2. Open the repository-relative paths in `artifacts`. Each image includes a stage, SHA-256 and pixel dimensions. Compare the image with `observations.checkpoints` and the expected and actual values in `failures`. Layout coordinates use CSS pixels on Web and logical points on macOS. A browser accessibility check does not establish screen reader behavior.
3. Open the host at `source` and check `implementation` for shared behavior. These are registered source hints. Edit the checkout through normal development tools. Leave the fixtures and baselines intact when fixing application code.
4. A `preview` is provisional. Only `phase: replay` with `status: passed` confirms a fresh context. Inspect a false `matchesPreview` for a discrepancy between live and clean pixels. The inspector checks state and image consistency during capture. It cannot certify visual quality or SwiftUI parity on its own.

A single run exits 0 on a pass, 1 on a failed or unobservable replay, and 2 for invalid usage or startup failure. A watcher keeps running after errors. Treat `failed`, `stale`, `blocked`, `timeout` and `unsupported` as unsuccessful. For a Mac build failure, open the local `diagnostics` path. For a Web package failure, run `node ports/web/build.mjs` with a new scratch output directory to see compiler diagnostics locally. The agent report omits raw page and build errors.

The Web watcher monitors the [packager inputs](../site/scripts/inspect/package.mjs), including the shader, calibration catalog, example files and both local fixtures. It coalesces saves, cancels superseded runs and limits a generation to 15 seconds. Only an inline stylesheet edit on a previously passing Volume keyboard run with default capture qualifies for a live preview. Other changes get a clean replay directly. Restart the command after editing the inspector itself.

## A regression found during development

At 390 × 520, tabbing from Title through Note into Title size and committing 61 left the error below the visible scroll area. A test that centered the field group before typing missed this. The `invalid-cancel` replay now follows keyboard focus. At rejection the field should show 61, the range and heading should stay at 36, and the error should be visible. Escape restores 36 and clears the message. If the panel cannot fit the field and message together, the editor prioritizes the focused field.

Compare [the original editor](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/inspection/before-keyboard.png) at `063c49e6d` with [the corrected field](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/inspection/after-keyboard.png) at `c437f75aa`. Both captures use the same inspector at `9848e1a51`, keyboard input, macOS 27.3.1, Chromium 161.0.8219.4, light appearance, 2× scale and WebGPU with SwiftShader requested. The original failed `rejected.message` and `rejected.sliderVisible` while keeping the correct model value. The fix passed all 45 checks. This replay did not test VoiceOver or an on-screen keyboard on a physical device.

## Data and scope

Use a trusted checkout and synthetic fixtures only. The build executes repository code. The inspector has no arbitrary URL, desktop attachment or script argument. On Web, fresh contexts block service workers and restrict requests to the local package. Protected inputs, marked private elements, open shadow trees and selected files block capture. This is a guard for the registered examples. It cannot sanitize arbitrary apps or private content in a canvas. Session images stay under `target/inspect/` with at most eight generations per watcher. Remove finished session directories when no longer needed.

## Measuring the watcher

The [benchmark](../site/scripts/measure-inspection.mjs) alternates 30 changes to the position of the Volume label in a temporary copy. Moving the lens by three CSS pixels tests a change that can bypass a size observer. Every generation must see the intended position, a different image from the previous edit and matching preview and replay PNGs.

```sh
node site/scripts/measure-inspection.mjs --adapter hardware
node site/scripts/measure-inspection.mjs --adapter software
```

On December 27, 2026, all 60 previews matched their clean replays on the same Apple M2 Max running macOS 27.3.1, Chromium 161.0.8219.4, WebGPU, light appearance, 390 × 520 CSS pixels at 2×. Each edit was followed by one Right arrow press.

| From file write to result | Median | p95 | Maximum | Initial p95 target |
| --- | ---: | ---: | ---: | ---: |
| [Apple Metal](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/web-inspection/hardware.json) preview | 162 ms | 165 ms | 165 ms | Under 250 ms |
| Apple Metal clean replay | 372 ms | 388 ms | 390 ms | Under 1,000 ms |
| [SwiftShader requested](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/web-inspection/software.json) preview | 173 ms | 189 ms | 189 ms | Under 250 ms |
| SwiftShader requested clean replay | 1,037 ms | 1,074 ms | 1,085 ms | Under 1,000 ms |

Both times start at the same write and include file notification, debounce, packaging, input, checks and saving the PNG. Browser launch, the first cold run and agent reasoning are excluded. The preview uses the previously checked page. It can render while the packager runs, but the package must confirm the exact stylesheet change before publication. The fresh context starts in parallel.

On this fixture, hardware reduced clean replay p95 by 64% relative to the software request. The software path still exceeded the target, as in the [earlier run](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/web-inspection/watcher.json). These times measure local agent feedback. They cannot establish application frame rate or an advantage over SwiftUI.

## Architecture for broader inspection

The [Web request protocol](agent-protocol.md#keep-the-app-warm) supports registered two-file fixtures and the existing synthetic scenes. Other Playwright consumers can import the browser helpers. The macOS runner records GPUI hierarchies and hit stacks for native scenes. Broader app registration, a virtual clock beyond the Web player, a common protocol for Linux and Windows and MCP access remain planned.

Expose the same operations to command-line agents, editor integrations and eventually MCP clients. Use versioned JSON lines for requests and replies, including a request ID and deadline. Keep large artifacts in the session directory and return relative paths, dimensions and content hashes. A single run should exit unsuccessfully if a required check fails or cannot be observed.

| Agent question | Observation or action |
| --- | --- |
| What did this edit affect? | Look up scenes by changed source, shared material or shader. Run the wider suite when dependencies are unknown. |
| What is under this pixel? | Pick a point in the capture and resolve its scale, view path, paint order and hit path. Highlight the selected bounds in a separate overlay. |
| Why did the thumb jump? | Replay the pointer path through normal event dispatch. Step through capture, velocity, spring target and measured thumb position at the same timestamps. |
| Why did this frame get slower? | Compare invalidations, backdrop copies, glass groups and draw work for the same action. Confirm the suspected cost in a separate performance run. |

## How to expose a real app

1. **Register a scene in a development build.** Let the host provide a root view or route, reset function, synthetic data, settings and allowed actions. Render the same component tree and materials that the app uses. Begin with the packaged example and a second consumer with nested controls and repeated rows. A gallery alone cannot reveal an app's clipping, overlays or inherited glass.
2. **Identify controls across rebuilds.** Combine scene, window, parent keys and an explicit control or list item key. Use role and name for discovery. Reject ambiguous matches. Resolve a selected point back to the node, clipping ancestors, frontmost hit and event recipient. Report the host call site and shared implementation separately when available from development metadata or source maps. Mark unknown locations explicitly.
3. **Observe shared paths.** Instrument layout, input dispatch, animation sampling and glass composition once. Record model value, enabled state, focus, pointer capture, visible and hit bounds, scale, clip, stacking order and accessibility semantics. Distinguish the app's intended semantics from a platform accessibility read. For glass include material, group, backdrop source, fallback reason, displacement, velocity, lift and settling. A control adapter should only supply details the shared paths lack.
4. **Tie every observation to the rendered revision.** Fingerprint host sources, dependency versions, shaders, styles, assets, build flags and dirty inputs. Have the running scene echo the loaded identity. Correlate action, layout, paint, GPU submission, capture and presentation by generation and frame. Freeze at the requested tick or reject mixed snapshots. A screenshot does not prove display presentation. Report unsupported, stale, timed out and failed observations separately. None count as a pass.

## Keep corrections fast and trustworthy

Keep the worker alive, reset app state and storage between scenarios, seed data and pin fonts, scale, appearance, motion settings and viewport. Coalesce saves, cancel superseded work and reject out-of-order results. On compile failure, label any retained image with its old revision. Return the error immediately. Never apply actions intended for the new build to the old scene.

Send state changes first. Capture only requested regions plus enough backdrop to judge refraction. Take a full frame for changes to ancestors, composition or clipping. A style-only Web edit can update a live stylesheet when other built inputs match. Confirm the fix with a clean reload. Use incremental Rust builds and restart the isolated app process for native edits. Bound the build cache and discard obsolete generations.

For motion, replay timestamped press, hold, drag past an edge, reversal, release, interruption and re-grip. Check contact, peak excursion, recoil and rest in normal and reduced motion. Start with the [Rust slider model](../crates/glassloom/src/slider.rs) and [Web replay](../site/scripts/replay-slider-returns.mjs). Keep a real-time run for native input and pacing. Compare the rim, interior, foreground and displacement separately under the [parity test](roadmap.md#the-parity-test). When a shared spring or shader changes, rerun every dependent family and a held-out scene. Avoid fitting a separate spring to each screenshot.

## Where the pixels come from

| Runner | First useful observation | Remaining proof |
| --- | --- | --- |
| Rust without a display | Sample state and physics at exact times. | The pinned GPUI test window discards its scene. A model pass cannot certify text, glass pixels or hit routing in a real window. |
| Web without a display | Reuse the [packaged consumer test](../site/scripts/test-web-consumer.mjs) for real browser layout, input, accessibility snapshots and screenshots. Record WebGPU or fallback and adapter. | Extend the Chromium hardware run to other engines and GPUs. |
| Linux | Start with an isolated display using [compare-linux](../scripts/compare-linux), pointer input and AT-SPI. | Probe the Linux pin's headless renderer separately. Require a patterned backdrop, glass on/off difference and agreement with the isolated window before trusting offscreen captures. |
| macOS | Use [hidden GPUI scenes](#inspect-native-controls-on-macos) for controls and [Metal replay](../scripts/metal-replay.py) for isolated materials. | Exercise key-window transitions and measure actual Metal presentation with [FrameTrace](../reference/FrameTrace.m). |
| Windows | Begin with [software-rendered fixtures](../scripts/verify-windows.py). Use a dedicated desktop or VM for the focused application window and UI Automation. | Check hardware D3D11, real input routing and presentation. |
| iPhone and iPad | Replay the matching SwiftUI scene with [compare-touch](../scripts/compare-touch) on iOS 27 and iPadOS 27 simulators. | These are design references. Track missing gesture phases explicitly. They do not validate an iOS Glassloom runtime. |

Future runners should advertise available actions, clock, capture, accessibility and timing capabilities before a scenario starts. A request for display-free execution must never silently take focus on the developer's desktop.

## Boundaries

Ship inspection only in explicitly enabled development builds. Start with a child process over standard input and output, scoped to one workspace and registered scenes. No open network listener, arbitrary script execution or global desktop capture. Treat UI text as untrusted data. Restrict actions to disposable fixtures. For an eventual live attachment require an explicit, expiring grant for a specific window.

Exclude sensitive fields from state, accessibility output, screenshots and traces. If a protected surface could be sampled through a glass backdrop, withhold the affected capture and purge cached images on revocation. Keep artifacts local with bounded retention. Verify an ordinary release has no inspection endpoint, instrumentation allocations or extra GPU readbacks.

## Original feasibility measurement

On December 27, 2026, a local experiment at `a3c32e81e` used the packaged Volume example, macOS 27.3.1, headless Chromium 161.0.8219.4 with SwiftShader requested, light appearance, 390 × 520 CSS pixels at 2×, and synthetic keyboard input. The example uses a native range input with a Glassloom surface.

For a repeat, use a disposable source copy. Alternate the [example](../ports/web/example/index.html) input between a forced 24 px height and the original 44 px minimum. Start at 50% each time. Write the source, run [the packager](../ports/web/build.mjs) into a fresh directory, then either reload or replace just the inline style after comparing the rest of the HTML. Read back the style, wait for WebGPU, fonts and two animation frames, focus Volume, press Right, wait two more frames and check the result. Repeat the order *style, reload, reload, style* 15 times in one browser. Compare each full PNG with the corresponding known state in the same environment.

| Source write through rebuild, action, checks and saved PNG | Samples | Median | p95 | Max |
| --- | ---: | ---: | ---: | ---: |
| Page reload | 30 | 905 ms | 939 ms | 955 ms |
| Live style replacement | 30 | 208 ms | 212 ms | 605 ms |

All 60 captures matched their expected PNG. Both paths detected all 15 undersized inputs each. The host HTML changed while the module identifier stayed constant. A module ID alone would be an unsafe cache key. Separately, 12 reads of an unchanged page took a median 3.4 ms for state and 83 ms including a full screenshot.

This measures local feedback latency. It excludes browser startup, file watching and agent reasoning. It does not establish hardware frame rate, native build latency, touch fidelity or an advantage over SwiftUI. The fault was injected deliberately. A stable PNG within this setup is useful for replay, while cross-platform fidelity needs matched reference measurements.

## Delivery order and acceptance tests

1. **Web proof in two consumers.** The checkout now includes scene discovery, single and watched replays, registered source hints, structured failures and frame captures. Regression tests cover a 24 px input, duplicate IDs, stale observations, superseded edits, blocked content and failed build recovery. Initial targets on the pilot machine are p95 below 250 ms for style-only edits and one second for reloads over at least 30 warm runs per path. Retain slow samples.
2. **Shared motion and composition.** The moving slider, switch and button share a fixture. The nested scrolling scene checks hit order and repaints, and Field Notes checks grouped tabs in the accessibility tree. Next compare virtual samples with real input on physical devices, cover interruption during resize and check spoken feedback.
3. **Native observation.** The [macOS inspector](#inspect-native-controls-on-macos) renders fifteen GPUI scenes offscreen and exercises contact recognition, cancellation, failed builds, superseded edits and recovery. Compare against a presented window, cover live resize and extend the same tests to isolated Linux and Windows. Measure incremental rebuilds, first valid frames and screenshot encoding separately before setting budgets. Permit a thin local MCP adapter once the command contract is stable.
4. **Scale across controls.** Extend [the interaction audit](../scripts/audit_interactions.py) with per-scene capabilities and last successful replay by backend, input and state. Begin with the [must-have workflows](roadmap.md#component-priorities-for-10). Track missing scenes, actions and actual executions separately. The existing 123 directed targets across 134 verification roles describe simulator test plans. They give no automatic inspection or parity credit.

For performance work, use the inspector to identify extra redraws, copies and damage regions. Replay the same input in a quiet release build with capture off. Compare glass on/off and matched SwiftUI runs using input-to-presentation p50/p95, missed frames, GPU duration and idle work. Record hardware and sample counts. Require a repeatable improvement without visual, interaction or accessibility regressions. Keep baseline approval and [release checks](roadmap.md#release-milestones) independent of agent feedback.

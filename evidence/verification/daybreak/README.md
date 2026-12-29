# Daybreak on desktop and Web

On December 29, 2026 we replayed [Daybreak](../../../crates/glassloom/examples/daybreak/scene.rs) against SwiftUI. Its sun and a mesh vertex share a four-value track. A timed label follows the same clock. Two asynchronous landscapes can be replaced, cancelled or refreshed by pulling down. Run `cargo run -p glassloom --example daybreak -- --elastic` to try activation on crossing. Omit `--elastic` to activate on release. **X** unloads the artwork. **Clear** changes the glass finish.

## What ran

| Platform and evidence | Input and coverage |
| --- | --- |
| [macOS 27.3.1 (26C91)](mac/results.json) | Apple M2 Max, hidden Metal windows at 2×, light and dark. 61 states and 9 additional real-time playback states in each appearance. In-process pointer, key and AppKit accessibility actions, with system Reduce Motion and Increase Contrast off. |
| [Windows 11 ARM](guests/windows/results.json) | UTM, build 26300.10251 at 96 DPI. 61 foreground window states using pointer input, SendKeys and UI Automation. |
| [Ubuntu 26.10 ARM](guests/ubuntu/results.json) | UTM, X11 on Xvfb with software Vulkan at 1×. 61 states using xdotool and AT-SPI. |
| [Web](web.json) | 216 browser states on the same Mac, 36 per configuration. Headless Chromium 161 with software WebGPU at 1× and WebGL 2 at 2×. Firefox 162 and WebKit 27.2 with opaque fallback at both scales. Chromium emulated touch also checked retreat, cancellation, a second contact, release and native scrolling. |

The captures test a 704 × 304 pt sky over two rows of controls. [Original desktop playback](../../interaction/daybreak/README.md) still checks 36 steps including the full clock sequence on Windows, Mac, X11 and Wayland. The new Windows and Ubuntu captures focus on precise stepping, direction changes and automatic playback with Reduce Motion. Continuous guest playback was last measured in the older recordings.

## Image delivery and refresh

- **AsyncImage.** Replaying the [native image study](../async-image/swiftui/) on this Mac reproduced its 14 states byte for byte. First, replacement and nil-source frames show the same 160 × 80 pt two-tone image in each implementation. All visible tone pixels match after accounting for scale. The native failure replaces the image with a message. Daybreak deliberately keeps the last decoded image while showing an error in its status row. Cancelling a load also retains the image. `GlassAsyncImage::clear` drops the pending job, failure and displayed artwork. Clearing during a four-second load still left the image empty at 4.4 seconds.
- **Release.** Pulling 32 pt fills half the strip. Retreating after 88 pt and releasing below 64 pt leaves the existing image. A second release past 64 pt makes a single replacement. The button provides another path to the same action.
- **Elastic pickup.** [SwiftUI simulator recordings](../refresh-handoff/return/README.md) on iPhone 17 and iPad A16 with iOS and iPadOS 27.3 contain 34 downward pans. All decisions agreed with a threshold of 86.5 pt of recognized travel. The mounted mouse replay adds 10 pt of pickup. A 96 pt drag stayed below threshold and 97 pt refreshed once. Going farther, retreating and crossing again did not repeat the request. The image moved 38 pt for a 48 pt pull and 101 pt for a 145 pt pull. At each measured contact its position agreed with the [shared response](../refresh-desktop/README.md) to half a physical pixel. A sideways start cancelled the gesture. The image returned to rest by 750 ms. With Reduce enabled it was at rest in the first sampled frame after lift.
- **Controls.** Each desktop frame checks the labels, bounds, availability and focus of all 16 buttons. While loading, Slow, Missing and Refresh are disabled and Cancel is available. Both guests also check the status and phase labels, time, glass strength and progress indicator through accessibility. Windows reported focus on the invoked Refresh or Coast button, even while the subsequent load disabled Refresh. Mac and Linux retained Dawn. All 13 ordinary controls changed finish while the adjacent art stayed unchanged.

## Motion and rendering

[SwiftUI](../../../reference/interaction/DaybreakReference.swift) supplied two independent keyframe tracks, 25 periodic schedule entries and 10 native mesh images. The [motion comparison](motion.json) sampled the Rust and JavaScript implementations every millisecond for 1,201 positions. It checks the two screen coordinates, two normalized mesh coordinates, independent curve, phase number and phase progress in that order. The first five also have per-millisecond difference measurements.

- **TimelineView.** A 50 ms cadence handles late wake-ups, a 24-hour paused interval, resume, restart and final rest under controlled clocks. In real time on Metal, pausing preserved the entire sky through a 750 ms hold. Resuming reached dusk. Restarting and enabling Reduce finished automatically. A manual seek still moved to noon.
- **PhaseAnimator.** The labels change at 450 and 900 ms. All phase indexes matched that schedule, including exact boundaries. Interrupting at noon retraced the labels and reproduced the same sky pixels at the midpoint and start. This checks the authored finite sequence. SwiftUI's automatic repetition timing was not sampled.
- **KeyframeAnimator.** Retargeting the four values at every sample preserved all starting positions and reached the original dawn values after 600 ms. The largest Rust position error was below 0.000031 pt. The largest per-millisecond displacement error was below 0.000060 pt. The JavaScript differences rounded to zero at nine decimal places. The independent track mixes linear, held and smooth segments. Retargeting restarts with zero velocity.
- **MeshGradient.** The moving gold vertex and five sun positions were checked against the native 3 × 3 opaque mesh. The grader averages samples per logical pixel and measures the worst RGB channel on a 0–255 scale. It excludes the label, disk and the top 8 × 8 px compositor corners on Windows. The four-pixel outer band remains graded along every edge. Across all new runs the largest mean difference was below 1.87 levels, the largest 95th percentile was 7.5 and the largest exposed edge difference was 2.75.

Open comparisons include physical trackpad and finger input, hardware presentation cadence, spoken feedback, real provider failures, color-managed photos, custom transitions, continuous-velocity interruption and translucent or curved meshes. SwiftUI adjusts the loading inset during refresh. The host controls that inset in Glassloom. The guest and software browser timings do not measure physical GPU performance.

## Reproduce

From the repository root with the project Python dependencies, Rust and Node installed, regrade the stored evidence.

```sh
python3 scripts/verify-desktop-daybreak.py
python3 scripts/verify-daybreak-guests.py --captures evidence/verification/daybreak/guests/windows
python3 scripts/verify-daybreak-guests.py --captures evidence/verification/daybreak/guests/ubuntu
python3 scripts/verify-daybreak-motion.py
python3 -m unittest scripts.test_daybreak
python3 scripts/verify-daybreak.py
python3 scripts/verify-mesh-edges.py
```

For new captures use fresh output directories. Desktop PNGs are stored once per identical RGB frame in each sequence. The `image` field in each state names that PNG.

```sh
python3 scripts/verify-desktop-daybreak.py --capture target/new-daybreak
python3 scripts/verify-daybreak-guests.py --plan daybreak.json
```

Transfer the plan and matching desktop build to one guest at a time. On Linux run `bash scripts/capture-search-linux --daybreak daybreak.json captures /path/to/daybreak`. In a Windows PowerShell session run `.\ports\windows\search-panel.ps1 -Executable .\daybreak.exe -Plan .\daybreak.json -OutputDirectory captures`. After transfer, run `python3 scripts/verify-daybreak-guests.py --captures captures --archive target/graded-daybreak`.

With the built site served locally and Playwright browsers installed, run `SITE_URL=http://127.0.0.1:4321 node scripts/verify-daybreak-web.mjs target/new-daybreak-web.json`. This uses the site's own page and grades the PNGs before the browser harness removes its temporary files. The six Daybreak module imports matched the extracted Web package `glassloom-18dc2c8a3b86caab` byte for byte. Its animation module also passed the independent replay.

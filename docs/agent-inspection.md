# Inspecting Glassloom from a coding agent

**Available in the 0.3 development checkout.** The [local inspector](../site/scripts/inspect.mjs) runs a named interaction and returns JSON plus optional PNGs. Choose [Web](#first-replay) for display-free Chromium or [macOS](#inspect-native-controls-on-macos) for real GPUI scenes drawn into a private Metal texture. Both run without a listening server.

## First replay

Start in the root of a full `dev` checkout with the [site Node version](../site/.node-version). In a sparse checkout include `crates/glassloom/src`, `ports/web`, `shaders` and `site/scripts`. Keep the top-level license and the site's package and lock files. Install the locked tools once.

```sh
npm ci --prefix site --ignore-scripts --no-audit --no-fund
npm --prefix site exec -- playwright install --only-shell chromium
node site/scripts/inspect.mjs list --json
node site/scripts/inspect.mjs run audio/volume --scenario touch-cancel --capture frames
node site/scripts/inspect.mjs run editor/title-size --scenario invalid-cancel --viewport 390x520 --capture frames
node site/scripts/inspect.mjs watch audio/volume --scenario step-right --jsonl
```

On a Linux host missing browser libraries, use Playwright's `install --with-deps --only-shell chromium` during setup. Use Ctrl+C to stop watching. Run `npm --prefix site run test:inspect` for the [regression suite](../site/scripts/test-inspection.mjs).

| Scene | Scenarios | What to inspect |
| --- | --- | --- |
| `audio/volume` | `step-right`, `drag-return`, `touch-cancel` | Horizontal range, focus, accessible value, target edges and input events |
| `material/strength` | Same three scenarios | Vertical fader, Regular and Frosted labels and reversal beyond the upper limit |
| `editor/title-size` | `step-undo`, `invalid-cancel` | Linked numeric field, range, heading size, focus, validation and undo availability |
| `editor/views` | `key-return`, `drag-switch`, `drag-reverse`, `drag-cancel` | Grouped tab tracking, visible panel, keyboard focus, accessible selection, release and rollback |
| `scroll/soundings` | `wheel-overlap`, `touch-scroll`, `hold-scroll` | Nested scrolling, fixed overlay, hit order, fresh pixels, cancellation and recovery tap |
| `player/position` | `stretch-return`, `regrip` | Moving glass thumb, elastic rail, value feedback, return without a change, second grip during recoil |
| `player/repeat` | `drag-on`, `drag-cancel` | Switch travel, commit on release, rollback on cancellation |
| `player/play` | `press-exit` | Press, leave the button, return and cancel without activation |

The first scenario in each row is the default. Keyboard and mouse use browser input. In the two range examples, the drag holds for two animation frames before moving beyond the maximum and returning. A simulated Chromium touch previews 100%, then cancels back to 50% without a committed change.

- `--capture always` saves the last viewport. Use `frames` for named checkpoints, `failure` for completed replays with failed assertions or `never` for structured state alone. Capturing intermediate frames changes timing.
- `--renderer webgpu` requests WebGPU. Use `webgl` for WebGL 2 or `opaque` to disable both APIs. A different observed mode cannot pass.
- The default `--adapter software` requests SwiftShader. Use `--adapter hardware` with WebGPU for local GPU acceleration. The runner follows the device configured on the glass canvas. A fallback or unidentifiable device cannot pass. Check `adapter` for vendor, architecture and fallback status.
- `--appearance dark`, `--reduced-motion`, `--viewport 1024x768` and `--scale 1` change the environment. Defaults are light, normal motion, 390 × 520 CSS pixels for ranges and the player or 390 × 844 for the editor and scrolling scenes, and 2× scale. Scale accepts 1, 2 or 3.

## Inspect native controls on macOS

Use a trusted 0.3 checkout in a logged-in Mac session with Metal, Xcode, stable Rust, Git, Python 3.11 or later, curl and tar. The inspector never needs Screen Recording or Accessibility permission. The Node entry point uses the site's [Node version](../site/.node-version). You can also run the Python command directly without Node or Playwright. If you started with the [sparse Rust checkout](integration.md#run-the-development-slider), run `git sparse-checkout add reference/inspection site/scripts` first.

```sh
node site/scripts/inspect.mjs list --backend macos --json
node site/scripts/inspect.mjs run native/strength --backend macos --scenario drag-return --capture frames
node site/scripts/inspect.mjs watch native/soundings --backend macos --scenario drag-reverse --jsonl
python3 scripts/inspect-macos.py run native/soundings --scenario deactivate --capture frames
python3 -m unittest scripts.test_inspect_macos
```

| Scene | Scenario | What a pass checks |
| --- | --- | --- |
| `native/strength` | `step-right` | Move logical focus to the slider, show focus feedback, send Right and change 50 to 55 once. The preview uses strength 0.55. |
| `native/strength` | `drag-return` | Hold the thumb, drag past the right end to 100, return to 50 and release. The settled pixels match the initial frame. |
| `native/soundings` | `drag-on` | Move the lens right before the host commits. Release changes the binding exactly once. |
| `native/soundings` | `drag-reverse` | Move right and back before release. The host sees no change and the starting image returns. |
| `native/soundings` | `deactivate` | Lose simulated activation during the rightward preview. Release while inactive, reactivate and confirm the original value and pixels. |

The first scenario for each scene is the default. The [registered scenes](../reference/inspection/scenes.rs) use the original slider example and a small host that counts changes from the public switch. The [runner](../scripts/inspect-macos.py) stages the locked workspace and patched GPUI under `target/inspect-macos/`. The first build fetches the checksum-verified GPUI archive unless `GLASS_GPUI_ARCHIVE` points to a local copy. Only the staged copy gets the [hidden window](../reference/inspection/window.patch) and [Metal readback](../reference/inspection/metal.patch) methods. The normal library, installed apps and shared `.deps` tree stay untouched.

The Mac still needs WindowServer. AppKit keeps the window hidden and non-key. The driver sends synthetic mouse and keyboard events to GPUI and simulates activation for control painting and cancellation. Each checkpoint redraws the full scene, including text and any glass, into a private texture. Waits use elapsed time. This samples states without continuously playing every frame. It cannot validate system focus, native event delivery, VoiceOver, display cadence or physical touch.

Read `observations.checkpoints` in order. `value`, `changes` and the input describe the host. `lenses` contains the painted bounds in points, strength and flags. A resting white thumb can have no lens. PNG dimensions are in device pixels. The host sets a 360 × 200 pt viewport and inherits the Mac's scale, appearance, contrast, transparency and motion preferences. The runner reports these settings and rejects Web overrides. `gpuDrawMs` excludes the readback blit and is zero if unavailable. `drawAndReadbackMs` includes synchronous waiting. Neither measures input-to-display latency.

`--capture always` saves the final frame. `frames` saves every checkpoint, `failure` saves frames on a failed assertion and `never` saves none. Pixel checks still read the private texture in all modes. Use `watch` for saves to the Rust controls, the slider example, the renderer patches or the replay sources. Each generation builds incrementally and launches a fresh process. Check the newest JSON line. A changed source fingerprint discards superseded observations and images. A build failure reports a local diagnostics path. Changes to the CLI itself require a restart.

See [the native captures and simulator references](../evidence/macos/inspection/README.md) and [the timing measurements](../evidence/performance/macos-inspection/README.md). Stop watchers before reclaiming the isolated Rust build cache.

```sh
cargo clean --target-dir target/inspect-rust
```

## Inspect motion

The [player](../site/scripts/inspect/fixtures/player.mjs) mounts three controls from the current Web build on one surface. These commands capture the glass at the same points in each gesture.

```sh
node site/scripts/inspect.mjs run player/position --scenario stretch-return --hz 120 --capture frames
node site/scripts/inspect.mjs run player/position --scenario regrip --reduced-motion --capture frames
node site/scripts/inspect.mjs run player/repeat --scenario drag-cancel --capture frames
node site/scripts/inspect.mjs watch player/play --scenario press-exit --adapter hardware --capture frames
```

Read `observations.checkpoints` in order. For the slider, compare [held](../evidence/web/inspection/player-held.png), [stretched](../evidence/web/inspection/player-stretched.png) and [recoil](../evidence/web/inspection/player-recoil.png). The hit target stays fixed while the silhouette changes. During recoil the cap can compress even after the glass layer disappears. A return to 50% should end with zero change events. During a re-grip, look for two grips and one release at `caught`. These counts come from the slider's ownership callbacks.

- `ms` is elapsed gesture time. Only player scenes accept `--hz 60` (default) or `--hz 120`. A local clock steps synthetic touch pointer events and animation callbacks. The runner checks the starting hit before dispatch and flushes the surface at checkpoints. It skips painting intervening ticks. These samples cannot establish physical touch routing, actual frame delivery or screen reader behavior.
- `center`, `width` and `height` describe the visible element in CSS pixels. `centerSpeed` and `widthSpeed` are signed changes per second from the last two virtual frames. Compare geometry at the same time across rates. Speed estimates can differ with the sample interval.
- `material` records the layer requested at draw time, including lens opacity and magnification for a lifted thumb. `invalidations` counts cumulative control requests. `pending` counts queued animation callbacks. Check for a quiet finish and use the PNG to assess the visible result.

Run `node site/scripts/check-inspection-motion.mjs` for software WebGPU, WebGL 2 and opaque rendering. Add `--hardware` to require an additional verified hardware WebGPU pass. The [measurements and limits](../evidence/web/inspection/README.md) include SwiftUI references on iPhone and iPad.

## Inspect scrolling and grouped tabs

Run the same interactions across compact and tablet layouts. Chromium delivers the touch events through its input system, including native scroll arbitration and implicit pointer capture. These scenes use the browser clock.

```sh
node site/scripts/inspect.mjs run scroll/soundings --scenario wheel-overlap --capture frames
node site/scripts/inspect.mjs run scroll/soundings --scenario hold-scroll --viewport 402x874 --scale 3 --adapter hardware --capture frames
node site/scripts/inspect.mjs run editor/views --scenario drag-reverse --capture frames
node site/scripts/inspect.mjs run editor/views --scenario drag-cancel --viewport 820x1180 --appearance dark --reduced-motion --capture frames
```

**Scroll and overlap.** The [fixture](../site/scripts/inspect/fixtures/scroll.mjs) mounts two large glass buttons. Scroll the lower one under its fixed twin. The top button must receive the click. After the reset, the moving button must respond again. The two touch scenarios request an 80 or 720 ms hold before a 148 px upward stroke. Check the delivered `input.firstMoveMs`, `input.firstMoveWidth`, browser cancellation, final action count and reset position. Short viewports limit the travel and initial separation.

Compare `scrollY` with `paintedY`, then `moving.y` with `moving.glassY`. A correct hit box can coexist with a stale glass layer. With `--capture frames` the inspector compares the scrolled PNG with a repaint forced by a new artwork revision. `matchesFresh` reports exact pixel equality. `repaint` gives the changed pixel count, total and largest channel difference. The `scrolled-no-shadow` and `fresh-no-shadow` captures remove only the CSS button shadows. Their pixels must match exactly. The full composite allows a one-level channel difference from shadow rounding. Any such difference is still reported. Geometry, hit targets and actions must also pass. Other capture modes skip pixel comparison. See the [before and after images](../evidence/web/inspection/contacts/README.md#nested-scrolling).

**Editor tabs.** The [shipped editor](../ports/web/example/editor.html) keeps Edit selected when a finger crosses to Preview. At `crossed`, the second tab should be highlighted while the first still has focus and owns the visible panel. Only release over Preview changes the selection. Check `ax` for Chromium's accessible name, panel relation, focus and selected state. A hidden panel can be absent from the exposed tree, so the inspector checks both links in the DOM too. Wide windows that show both writing panes hide the tabs. Use a smaller viewport for these replays. This check does not exercise spoken feedback.

For a batch report, run `node site/scripts/check-inspection-contacts.mjs` for the software and opaque paths. Use `node site/scripts/check-inspection-contacts.mjs --hardware` for the phone and tablet viewports on a confirmed hardware WebGPU device. Each command writes its report as JSON to standard output.

## Reading a result

1. Read each line as JSON. Match `schema` 1, `session`, `generation`, `scene` and `scenario`. Use the newest generation. `input` fingerprints source files including uncommitted edits. `build` fingerprints the Web package or the actual macOS executable. The Web `module` name alone misses host changes.
2. Open the repository-relative paths in `artifacts`. Each image includes a stage, SHA-256 and pixel dimensions. Compare the image with `observations.checkpoints` and the expected and actual values in `failures`. Layout coordinates use CSS pixels on Web and logical points on macOS. A browser accessibility check does not establish screen reader behavior.
3. Open the host at `source` and check `implementation` for shared behavior. These are registered source hints. Edit the checkout through normal development tools. Leave the fixtures and baselines intact when fixing application code.
4. A `preview` is provisional. Only `phase: replay` with `status: passed` confirms a fresh context. Inspect a false `matchesPreview` for a discrepancy between live and clean pixels. The inspector checks state and image consistency during capture. It cannot certify visual quality or SwiftUI parity on its own.

A single run exits 0 on a pass, 1 on a failed or unobservable replay, and 2 for invalid usage or startup failure. A watcher keeps running after errors. Treat `failed`, `stale`, `blocked`, `timeout` and `unsupported` as unsuccessful. For a Mac build failure, open the local `diagnostics` path. For a Web package failure, run `node ports/web/build.mjs` with a new scratch output directory to see compiler diagnostics locally. The agent report omits raw page and build errors.

The Web watcher monitors the [packager inputs](../site/scripts/inspect/package.mjs), including the shader, calibration catalog, example files and both local fixtures. It coalesces saves, cancels superseded runs and limits a generation to 15 seconds. Only an inline stylesheet edit on a previously passing Volume keyboard run with default capture qualifies for a live preview. Other changes get a clean replay directly. Restart the command after editing the inspector itself.

## A regression found during development

At 390 × 520, tabbing from Title through Note into Title size and committing 61 left the error below the visible scroll area. A test that centered the field group before typing missed this. The `invalid-cancel` replay now follows keyboard focus. At rejection the field should show 61, the range and heading should stay at 36, and the error should be visible. Escape restores 36 and clears the message. If the panel cannot fit the field and message together, the editor prioritizes the focused field.

Compare [the original editor](../evidence/web/inspection/before-keyboard.png) at `063c49e6d` with [the corrected field](../evidence/web/inspection/after-keyboard.png) at `c437f75aa`. Both captures use the same inspector at `9848e1a51`, keyboard input, macOS 27.3.1, Chromium 161.0.8219.4, light appearance, 2× scale and WebGPU with SwiftShader requested. The original failed `rejected.message` and `rejected.sliderVisible` while keeping the correct model value. The fix passed all 45 checks. This replay did not test VoiceOver or an on-screen keyboard on a physical device.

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
| [Apple Metal](../evidence/performance/web-inspection/hardware.json) preview | 162 ms | 165 ms | 165 ms | Under 250 ms |
| Apple Metal clean replay | 372 ms | 388 ms | 390 ms | Under 1,000 ms |
| [SwiftShader requested](../evidence/performance/web-inspection/software.json) preview | 173 ms | 189 ms | 189 ms | Under 250 ms |
| SwiftShader requested clean replay | 1,037 ms | 1,074 ms | 1,085 ms | Under 1,000 ms |

Both times start at the same write and include file notification, debounce, packaging, input, checks and saving the PNG. Browser launch, the first cold run and agent reasoning are excluded. The preview uses the previously checked page. It can render while the packager runs, but the package must confirm the exact stylesheet change before publication. The fresh context starts in parallel.

On this fixture, hardware reduced clean replay p95 by 64% relative to the software request. The software path still exceeded the target, as in the [earlier run](../evidence/performance/web-inspection/watcher.json). These times measure local agent feedback. They cannot establish application frame rate or an advantage over SwiftUI.

## Architecture for broader inspection

Public registration for other apps, a virtual clock beyond the Web player fixture, Linux and Windows runners, a request protocol and MCP access are still planned.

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
3. **Native observation.** The macOS prototype now renders complete GPUI scenes offscreen and tests failed builds, superseded edits and recovery. Compare against a presented window, cover live resize and extend the same tests to isolated Linux and Windows. Measure incremental rebuilds, first valid frames and screenshot encoding separately before setting budgets. Permit a thin local MCP adapter once the command contract is stable.
4. **Scale across controls.** Extend [the interaction audit](../scripts/audit_interactions.py) with per-scene capabilities and last successful replay by backend, input and state. Begin with the [must-have workflows](roadmap.md#component-priorities-for-10). Track missing scenes, actions and actual executions separately. The existing 122 directed targets across 134 components describe simulator test plans. They give no automatic inspection or parity credit.

For performance work, use the inspector to identify extra redraws, copies and damage regions. Replay the same input in a quiet release build with capture off. Compare glass on/off and matched SwiftUI runs using input-to-presentation p50/p95, missed frames, GPU duration and idle work. Record hardware and sample counts. Require a repeatable improvement without visual, interaction or accessibility regressions. Keep baseline approval and [release checks](roadmap.md#release-milestones) independent of agent feedback.

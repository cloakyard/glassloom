# Inspecting Glassloom from a coding agent

**Proposal for 0.3 development.** Give an agent a way to launch one screen from a consuming app, interact with it, see the result and locate the code responsible. Start with a local command and a persistent Web worker. Add native runners behind the same protocol. The commands and data format below are proposed interfaces.

## What the agent should see

Consider a volume control. The agent loads the app's audio settings, presses Right and sees the model, the visible readout and the accessible value all move from 50% to 51%. The input still has focus. Did the layout survive the change?

In a headless experiment we deliberately reduced the Web example's input height from 44 to 24 CSS pixels. All four checks above still passed. The browser's layout box exposed the regression. An agent could now open the [host stylesheet](../ports/web/example/index.html), restore the minimum, replay the interaction and check the pixels. Testing the actual pointer route at the edges would establish how much of the box accepts input.

Here is a proposed sequence for that workflow. A checkout would provide the scene and its assertions.

```sh
glassloom inspect list --json
glassloom inspect run audio/volume --backend web --scenario step-right --capture failure
glassloom inspect watch audio/volume --scenario step-right --jsonl
```

A compact failure could look like this. The identifiers are illustrative.

```json
{
  "schema": 1, "session": "local-7", "generation": 12, "build": "demo-b",
  "scene": "audio", "window": "main", "node": "volume", "action": 1,
  "frame": 3, "stage": "captured", "clock_ms": 32, "clock": "virtual",
  "source": "ports/web/example/index.html#volume",
  "check": "layout.height", "expected_min": 44, "actual": 24, "unit": "css_px",
  "status": "failed", "crop": "12/3/volume.png"
}
```

The agent edits source through its normal workspace tools. The watcher rebuilds, reruns the same scenario against the new generation, and returns a small change report. The agent can request a full image, overlay or trace on demand. Stop on a clean replay and affected sibling checks, a repeated failure with no improvement, or an explicit attempt limit. Preserve the original failure and the final replay for review.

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
| Web without a display | Reuse the [packaged consumer test](../site/scripts/test-web-consumer.mjs) for real browser layout, input, accessibility snapshots and screenshots. Record WebGPU or fallback and adapter. | Repeat on hardware and in the other engines. |
| Linux | Start with an isolated display using [compare-linux](../scripts/compare-linux), pointer input and AT-SPI. | Probe the Linux pin's headless renderer separately. Require a patterned backdrop, glass on/off difference and agreement with the isolated window before trusting offscreen captures. |
| macOS | Use [Metal replay](../scripts/metal-replay.py) for isolated material fixtures. Capture an app-owned AppKit window for full GPUI, keyboard focus and accessibility. | Exercise key-window transitions and measure actual Metal presentation with [FrameTrace](../reference/FrameTrace.m). |
| Windows | Begin with [software-rendered fixtures](../scripts/verify-windows.py). Use a dedicated desktop or VM for the focused application window and UI Automation. | Check hardware D3D11, real input routing and presentation. |
| iPhone and iPad | Replay the matching SwiftUI scene with [compare-touch](../scripts/compare-touch) on iOS 27 and iPadOS 27 simulators. | These are design references. Track missing gesture phases explicitly. They do not validate an iOS Glassloom runtime. |

Each runner advertises available actions, clock, capture, accessibility and timing capabilities before a scenario starts. A request for display-free execution must never silently take focus on the developer's desktop.

## Boundaries

Ship inspection only in explicitly enabled development builds. Start with a child process over standard input and output, scoped to one workspace and registered scenes. No open network listener, arbitrary script execution or global desktop capture. Treat UI text as untrusted data. Restrict actions to disposable fixtures. For an eventual live attachment require an explicit, expiring grant for a specific window.

Exclude sensitive fields from state, accessibility output, screenshots and traces. If a protected surface could be sampled through a glass backdrop, withhold the affected capture and purge cached images on revocation. Keep artifacts local with bounded retention. Verify an ordinary release has no inspection endpoint, instrumentation allocations or extra GPU readbacks.

## Feasibility measurement

On December 27, 2026, a local experiment at `a3c32e81e` used the packaged Volume example, macOS 27.3.1, headless Chromium 161.0.8219.4 with SwiftShader requested, light appearance, 390 × 520 CSS pixels at 2×, and synthetic keyboard input. The example uses a native range input with a Glassloom surface.

For a repeat, use a disposable source copy. Alternate the [example](../ports/web/example/index.html) input between a forced 24 px height and the original 44 px minimum. Start at 50% each time. Write the source, run [the packager](../ports/web/build.mjs) into a fresh directory, then either reload or replace just the inline style after comparing the rest of the HTML. Read back the style, wait for WebGPU, fonts and two animation frames, focus Volume, press Right, wait two more frames and check the result. Repeat the order *style, reload, reload, style* 15 times in one browser. Compare each full PNG with the corresponding known state in the same environment.

| Source write through rebuild, action, checks and saved PNG | Samples | Median | p95 | Max |
| --- | ---: | ---: | ---: | ---: |
| Page reload | 30 | 905 ms | 939 ms | 955 ms |
| Live style replacement | 30 | 208 ms | 212 ms | 605 ms |

All 60 captures matched their expected PNG. Both paths detected all 15 undersized inputs each. The host HTML changed while the module identifier stayed constant. A module ID alone would be an unsafe cache key. Separately, 12 reads of an unchanged page took a median 3.4 ms for state and 83 ms including a full screenshot.

This measures local feedback latency. It excludes browser startup, file watching and agent reasoning. It does not establish hardware frame rate, native build latency, touch fidelity or an advantage over SwiftUI. The fault was injected deliberately. A stable PNG within this setup is useful for replay, while cross-platform fidelity needs matched reference measurements.

## Delivery order and acceptance tests

1. **Web proof in a consumer.** Extract a reusable runner from the browser tests. Deliver scene discovery, a single replay and a watcher with structured errors, source locations and image artifacts. Catch the 24 px fault, a stale frame, duplicate keys and a failed rebuild. Verify recovery after each. Initial targets on the pilot machine are p95 below 250 ms for style-only edits and one second for reloads over at least 30 warm runs per path. Retain slow samples.
2. **Shared motion and composition.** Add the moving media slider, a switch, a button group and an overlay above scrolling content. Catch a wrong spring, blocked hit, stale backdrop and missed accessibility update. Require repeatable checkpoints in both a fixture and an embedded app. Compare virtual samples with live input before expanding the matrix.
3. **Native observation.** Implement the same failure cases on macOS and isolated Linux, then Windows. Measure incremental rebuild, first valid frame and screenshot separately before setting native budgets. Prototype true offscreen GPUI rendering in parallel with the windowed checks. Permit a thin local MCP adapter once the command contract is stable.
4. **Scale across controls.** Extend [the interaction audit](../scripts/audit_interactions.py) with per-scene capabilities and last successful replay by backend, input and state. Begin with the [must-have workflows](roadmap.md#component-priorities-for-10). Track missing scenes, actions and actual executions separately. The existing 122 directed targets across 134 components describe simulator test plans. They give no automatic inspection or parity credit.

For performance work, use the inspector to identify extra redraws, copies and damage regions. Replay the same input in a quiet release build with capture off. Compare glass on/off and matched SwiftUI runs using input-to-presentation p50/p95, missed frames, GPU duration and idle work. Record hardware and sample counts. Require a repeatable improvement without visual, interaction or accessibility regressions. Keep baseline approval and [release checks](roadmap.md#release-milestones) independent of agent feedback.

## Where the project stands

<!-- progress:start -->
**[SwiftUI component parity](components.md)** · 0 of 134 verified on all 4 platforms. 134 partial and 0 planned.

536 of 536 component–platform pairs still need verification (100.0% pending). 430 have evidence (80.2%), including 430 partial and 0 verified comparisons. 106 have no recorded comparison.

**1.0 must-haves** · 0 of 45 components verified on all 4 platforms. 161/180 pairs have evidence (89.4%). 180 pairs still need verification.

[8 of 33 release checks remain open](#release-milestones). These checks cover different amounts of work and overlap with component testing.
<!-- progress:end -->

Applications can use the experimental surface on macOS Metal and on the separately pinned Linux wgpu port. The opt-in Windows D3D11 pass has run on Windows Server 2022 and passed 18 software-rendered comparisons with SwiftUI. It supports an adjustable Clear–Regular–Frosted scale and an explicit opaque treatment. The target is consistent optics, interaction and accessibility on macOS, Linux, Windows and [Web](#web). Native SwiftUI on a recorded macOS build is the comparison for each milestone.

| Phase | Work | Evidence required to advance |
| --- | --- | --- |
| 0 · Feasibility — complete for the baseline | Render one live surface, isolate refraction, compare both materials with SwiftUI and AppKit. | Eighteen matched macOS captures, six material comparisons against SwiftUI, two line-position tests and timings for one capsule. |
| 1 · Developer preview — available | Share the calibrated Rust surface, a consuming example, integration instructions, contributor skill and an Astro showcase of the genuine captures. | Clean checkout builds, example consumes the same GPUI, and the extracted API reproduces the native comparison scores. |
| 2 · Renderer portability — in progress | The first ordered Linux wgpu surface runs in Wayland and X11 windows. Metal and Linux now pass the live surface replacement checks. Next, exercise hardware Vulkan and device loss, measure larger shared groups, and verify Windows D3D11 on hardware. | Correct clip and paint order across overlap, scroll and resize. Recovery after resource loss. Verify a live app on Linux Wayland and X11 and on Windows D3D11. Compare fixtures at 1×, 1.5× and 2× where supported. |
| 3 · Controls and system behavior — in progress | Compare buttons, pickers, switches, menus, sheets and grouped surfaces with native controls. See the [control measurements](#control-measurements) for the results and open differences. | Match equivalent SwiftUI controls at rest, press, release, drag, cancellation and group merge. Verify keyboard, focus restoration, accessibility tree, system motion and transparency preferences on each OS. |
| 4 · Public release — in progress | Keep the 0.1 consumer API compatible and verify a versioned distribution against the published installation instructions. | One, eight and 24 controls at 1080p and 4K. Measure p95 end-to-end frame time, idle redraws and missed refreshes. Target 16.7 ms at 60 Hz and 8.3 ms at 120 Hz on supported hardware. |
| 5 · Web preview — experimental | Share the WGSL surface with browser apps. Replay controls using native HTML semantics and an opaque fallback. | Hardware and fallback checks across browser engines, accessible navigation and a reproducible consumer build. |

## After 0.1

**Release handoff · December 10, 2026.** Add the 0.1.0 developer preview to a Rust app with `cargo add glassloom@0.1.0`. Cargo selects the platform renderer. Enable `windows-glass` for D3D11 refraction. [Install guide](https://glassloom.cloakyard.com/docs/start-a-standalone-app/) · [Crate and checksums](../release/0.1.0/README.md)

The Linux and Windows preview checks use software graphics. Physical GPU validation, display scaling and input-to-display timing carry forward into 0.1.x. [Platform evidence](#platform-evidence)

| When | Work to pick up | Evidence to record |
| --- | --- | --- |
| Shared material calibration | The [workbench](integration.md#calibrate-a-shared-glass-profile) pairs SwiftUI and Metal recordings with a live [slider](integration.md#replay-slider-motion), [switch](integration.md#replay-switch-motion) or [striped toolbar](integration.md#measure-group-refraction). [Layers](integration.md#compare-overlapping-toolbars) uses the [paired profile](integration.md#tune-glass-by-appearance) on photographs and raster text. All [288 live crops](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/README.md#paired-layer-sweep) matched across X11 and Wayland. An independent [group shadow](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/README.md#group-shadow) reduced error below the outer arcs in all 18 matched photos. Some overlaps regressed. [Edge diffusion](research.md#diffusion-at-the-group-edge) reduced rim error across 500 adjacent pairs in four moving scenes. Light-mode paint order regressed. All four settings remain opt-in. | Run the [native layer sweep](integration.md#capture-a-native-layer-sweep) on a 2× Mac. Compare the default, paired and shadow-only profiles over text and photos, changing gaps and reversing paint order. Repeat the 1 pt sweep and [held switch measurements](https://github.com/cloakyard/glassloom/blob/dev/evidence/linux/calibration/README.md#switch-motion-playback) on native Metal, D3D11 and physical GPUs. Apply the [parity criteria](#the-parity-test) before changing defaults. |
| First 0.1.x parity pass | Finish the must-have window → navigation → settings workflow. Mac, Linux X11 and Wayland, and Windows at 96 DPI matched the SwiftUI filter and keyboard routing after two window closes. Orca announced the Places list and Pine on X11 and Wayland. Orca announced the selected profile, the library after closing Settings and the restored query. [Compare native Wayland key delivery](research.md#orca-key-delivery-and-focus-after-settings) on a physical desktop with compositor support for accessibility. Record VoiceOver and Narrator. | Paired SwiftUI and Glassloom observations on each desktop, including the control that regains focus. Update the affected rows in the [component inventory](components.md). |
| Next 0.1.x pass | The [linked controls](research.md#linked-range-controls) now cover interrupted edits and reverse drags at four software scales on X11 and Windows. Recheck slider and switch drag, interruption and final redraws on hardware. Repeat the [2× Wayland presentation trace](research.md#wayland-slider-presentation) on a physical display and test Windows display scaling and physical input. | Adapter, scale, input method, drag and release frames, and comparison with the native reference. Run the [performance measurements](#performance-before-release) separately. |
| Standard backgrounds | The [material chart](research.md#standard-material-thicknesses) matches all 30 solid swatches and checks blur, tint and profile isolation on changing backdrops. | Compare both appearances against translucent SwiftUI with Reduce Transparency off. Measure text vibrancy, edge spread and increased contrast. |
| Desktop controls | [Lightbox](research.md#desktop-controls-in-lightbox) checks status registration, menu and panel focus, command availability and toolbar changes on six configurations. | Test physical status clicks, device permissions and cancellation, and compare native toolbar placement and restoration. |
| Sharing and previews | [Postcard](research.md#sharing-in-postcard) checks preview fallbacks, copying, dismissal and recovery on six desktop configurations. | Compare with native previews and test installed destinations, cancellation and spoken feedback. |
| Swipe actions and presentations | [Dispatch](research.md#swipe-actions-and-sheets-in-dispatch) exercises mirrored actions, scroll handoff at three sheet heights and a nested cover. | Compare touch input, dismissal, motion and focus with an iOS reference. Check speech and physical trackpads. |
| Adaptive navigation | [Atlas](research.md#adaptive-tabs-in-atlas) exercises grouped tabs, an expanded or inline accessory, and split and overlay panes while a note stays selected. | Compare native tab customization and minimization, bidirectional layout, live resizing and spoken focus. |
| Multiline editing | [Quill](research.md#editing-in-quill) exercises wrapping, mixed formatting, search, replacement and shared field glass. | Compare live composition, bidirectional selections, assistive range geometry and system rich text transfer. |
| Calendar controls | [Almanac](research.md#calendar-selection-in-almanac) compares two graphical sizes, single and multiple selection, Help and a toolbar title menu. | Check native date entry, local formatting and other calendars. Repeat with a 2× display and compare multiple selection with iOS. |
| Animated glass backdrops | [Daybreak](research.md#daybreak-playback) exercises a moving mesh, a retained image and a shared material setting. Replay rapid reversals, refresh during scroll and reduced motion with a physical pointer. | Separate material response from the accent, mesh sampling errors and the time to present a new frame. Include a native capture with transparency enabled. |
| GPUI 0.3 compatibility | Port the glass paint operation to the standalone upstream on an isolated branch. Start with scene order and the Metal and wgpu backdrop passes, then exercise the D3D11 implementation. [Port investigation](research.md#standalone-gpui-03) | Compare the moving backdrop to SwiftUI, replay focus on each platform and rerun the single-dependency package checks before changing release pins. |
| Toward 1.0 | Work through the remaining must-have pairs in [workflow order](#component-priorities-for-10). Pick up good-to-have controls as their checks pass. Keep specialized components in the post-1.0 tier. | Promote a pair only when its [parity criteria](#the-parity-test) pass. Keep the [launch film](#launch-video) tied to demonstrated parity. |

At each release, update the [documentation](https://glassloom.cloakyard.com/docs/), support table and this handoff from the recorded results. Run `python3 scripts/progress.py` to choose the next open comparison.

## Component priorities for 1.0

Build first for people navigating a window, acting on a selection and editing settings. **Must have** covers the components those everyday desktop tasks depend on. **Good to have** covers additional workflows such as editing documents, choosing dates, importing files and using data tables. These can ship as their checks pass. **Post-1.0** covers specialized scenes, platform-specific conveniences and advanced animation. The [component inventory](components.md#release-priorities) assigns each target one tier and keeps its native comparisons visible.

Work through the must-haves in this order. Replay each workflow against SwiftUI on the three desktops. On Web, compare the same actions and record browser-specific differences.

1. **Open and navigate a window.** The [searchable library comparison](research.md#searchable-library-windows) gives `WindowGroup`, `Text`, `toolbar`, `ToolbarItem` and `ToolbarItemGroup` recorded Mac, Linux and Windows comparisons. Selection survived resize and closing a second window. Linux [disabled controls](research.md#linux-accessibility-cache-and-disabled-controls) now expose the expected availability flags and actions. Follow up on Mac focus reporting, native Wayland key echo, wider text and toolbar overflow. Existing grouped-glass measurements provide the optical baseline.
2. **Act on a selection.** The [row-action comparison](research.md#actions-on-a-library-row) covers `contextMenu`, `alert` and `confirmationDialog` across the three desktop platforms. Secondary clicks target the clicked row, Return accepts the review alert and leaves the destructive choice pending, and cancellation preserves selection. At 2× on one-CPU Wayland, the review count could remain stale in the first capture after dismissal. Measure loaded redraw latency alongside assistive announcements, long labels and motion.
3. **Edit settings and return.** The [Settings comparison](research.md#the-settings-window) covers an app shortcut, a settings link, four edits and the return to each of two library windows. The shortcut reuses the open window. Both libraries see the same preferences, and typing after close leaves search alone until Find is invoked again. The [Windows replay](research.md#the-settings-window) covers all 13 states at 100% scaling. On all three desktops the [interrupted settings replay](research.md#unavailable-choices-and-interrupted-edits) checks disabled options, Escape during a press and a direct focus transfer past two disabled rows. Compare the same interruptions with native SwiftUI and check spoken feedback on a physical desktop.

All 45 must-have components now have a first comparison on macOS, Windows and Linux. Every must-have still needs full verification.

Windows now covers navigation and row actions at 96 DPI. The [Windows assistive replay](research.md#windows-assistive-controls) follows field edits, row selection, dialog actions and restored list focus. The [field study](research.md#windows-text-ranges) compares Windows text selection, undo and password protection with SwiftUI. The [Settings comparison](research.md#assistive-editing-in-settings) exercises assistive edits in two already-open libraries. Windows now has [column form measurements](research.md#settings-forms) and [sidebar sections at three viewport heights](research.md#keyboard-scrolling-between-sections). The [link replay](research.md#links-and-labels) covers routing and client-directed focus, and the [stack study](research.md#stack-spacing-and-layer-order) covers row and column spacing, dividers and overlapping clicks. The [Windows navigation replay](research.md#windows-navigation-and-keyboard-focus) now covers stack paths, split detail and tab selection by pointer and assistive input. The [Windows search and wheel replay](research.md#windows-search-and-nested-scrolling) covers result filtering, Escape, assistive text selection and wheel handoff on both page axes. Windows now has [standalone menu and sheet comparisons](research.md#windows-menu-and-sheet-focus) covering keyboard dismissal, command tracking and restored focus. The [Windows drawing comparisons](research.md#windows-bitmap-color-and-shape-comparisons) cover bitmap placement, colors, four must-have shapes, contour hits and clipping. The [Windows progress comparison](research.md#windows-progress-and-capacity) covers values, waiting and timers. The [grouped toolbar replay](research.md#windows-grouped-toolbar-input) covers bridge geometry and overlapping hit targets in both orientations.

Next, check field, list and Settings announcements with Narrator. The [toolbar press comparison](research.md#toolbar-press-and-recoil) covers a 32 pt pair on all three desktops. The [shared toolbar capsule](research.md#shared-toolbar-capsule) adds before-and-after measurements of the join and a separate check of the moving rim. On Mac all 17 tested centerline clicks selected the same neighbor as SwiftUI or left selection alone. Trackpad and touch input, reduced motion, interrupted releases and presentation timing on physical Windows and Linux GPUs remain open. The [Preferences focus replay](research.md#keyboard-and-assistive-focus-in-preferences) covers keyboard traversal and client-directed edits on all three desktops. Check VoiceOver and Narrator, immediate radio selection feedback on physical Wayland and the moving thumb and recoil against SwiftUI. Keep pane navigation and durable preference storage as separate Settings checks.

## Web

[Glass in motion](../site/src/pages/showcase/layers.astro) · [Photo navigation](../site/src/pages/showcase/navigation.astro) · [Place Library](../site/src/pages/showcase/library.astro) · [Settings](../site/src/pages/showcase/web.astro) · [Browser measurements and reproduction](../ports/web/README.md)

Web adds one comparison for each of the 134 targets. The inventory grows from 402 to 536 pairs. Chromium, Firefox and WebKit supply evidence for the same Web column. The existing desktop release and its install checks keep their original scope.

The prototype shares the portable WGSL shader with Linux. The application supplies a canvas or bitmap behind the lens. HTML controls remain above it and work with an opaque surface when WebGPU is unavailable. The browser code currently lives in JavaScript modules. The published Rust crate supports the three desktop targets.

1. **Render an app-owned surface.** The [SwiftShader replay](../evidence/web/motion/results.json) compares 506 scroll steps and both toolbar orders with SwiftUI at 2×. After resizing, four stacked lenses matched full redraws at 1×, 1.25×, 1.5× and 2×. Next, repeat these checks on hardware and measure device recovery, idle draws and input latency on both glass and opaque surfaces.
2. **Navigate and edit.** The [Library replay](../evidence/web/library.json) checks 13 navigation states, 16 row actions and 13 Settings states in both appearances on Chromium, Firefox and WebKit. Open tabs share edits while keeping their own filters and selections. On Linux, [Orca and browser zoom](../evidence/web/access.json) cover all three engines, including the removal prompt and the empty list. The [Pinyin replay](../evidence/web/ime.json) checks composition, cancellation and native undo in Chromium and Firefox. WebKitGTK completed the Library replay by keyboard with Orca. The [photo browser](../evidence/web/navigation.json) adds 17 navigation states and 13 keyboard checkpoints for tabs, a saved path and a collapsible sidebar. Next, compare interactive transitions, three-column layouts, physical touch and input methods on other platforms.
3. **Ship a browser integration.** The [standalone build](../evidence/web/consumer.json) supplies versioned ES modules and a shader checked by SHA-256. Two clean builds matched byte for byte. The volume control worked with software WebGPU, a mismatched shader and no WebGPU. Evaluate a Rust/Wasm binding against the same controls and shader.

Run `python3 scripts/progress.py --remaining Web --tier must` to list the first Web comparisons still open.

## The parity test

For every optical or control change, pair the GPUI sample with a native SwiftUI implementation at matching size, shape, foreground and backdrop. Record the OS build, scale, key-window state, appearance, contrast and transparency settings. Keep an independent scene out of the material fit. Compare both renderers before updating a baseline, and retain the previous evidence in Git.

- **Optics.** Grade the material interior and outer 2 pt rim separately. Track the displaced orange line in logical points. Include uniform colors and gradients as well as text, photos and moving content. Repeat the [five system tint positions](research.md#system-tint-and-reduce-transparency) on additional displays and check reduced Clear foreground contrast. On the active Clear tonal steps, [rim calibration](research.md#clear-rim-calibration) reduced standard-contrast rim error from 31.10 to 7.99/255 on Metal and from 31.16 to 8.55/255 on software Vulkan at 2×. With Increase Contrast enabled the calibrated Metal rim scores 16.10/255.
- **Ordering.** Moving the backdrop must change the glass while foreground text remains sharp. Add clips, overlapping groups, fractional scale and a later opaque sibling to the ordering tests.
- **Motion.** Sample matched timestamps for lift, delay, spring settling and group merging. Repeat in Reduce Motion. Record interactive input sequences so another backend can replay them.
- **Accessibility.** Exercise keyboard and assistive technology, active and inactive windows, dark appearance, Increase Contrast and Reduce Transparency. Check both the semantic tree and the resulting image.
- **Performance.** Compare the same scene with glass on and off. Separate GPU command buffer timing from end-to-end frame latency. Record device, adapter, driver, resolution and sample counts.

Use the [behavior coverage table](research.md#liquid-glass-behavior-coverage) to track optics, motion, system controls and accessibility separately.

## Platform evidence

| Platform | Verified | Next measurement |
| --- | --- | --- |
| macOS | M2 Max, Metal, GPUI 0.2.2. Clear, Regular and composed Frosted references, in key windows, inactive windows and background apps. Verified 21 strength stops in each state in Aqua and Dark Aqua at 2×. The Metal material follows Increase Contrast across 21 strengths in key and inactive windows. Idle windows followed Increase Contrast and Reduce Transparency in both directions. Calibrated Regular at five tint positions in both appearances. [Circular-ended capsules](research.md#regular-capsule-calibration) now have paired rim and interior measurements at 40 and 76 pt heights. | The [opaque label comparison](research.md#opaque-surfaces-and-labels) covers a standalone capsule on two backdrops. Verify the paired treatment on controls and repeat the contrast and rim checks on another GPU and OS build. Measure larger groups, overlapping controls and animation timing. |
| Linux | Wayland and X11 GPUI windows rendered the same 18 states in light and dark at 1× and 2× on Mesa llvmpipe Vulkan, including an idle-window theme round trip. The [startup replay](research.md#linux-window-appearance-at-startup) covers first draw, a delayed reply and an unavailable portal. A second client took and returned keyboard focus for all three presets. Paint order, clipping, overlapping lenses, backdrop motion, fine strength adjustment and resize were checked. Controlled surface loss and replacement passed at both scales. The [desktop contrast study](research.md#linux-desktop-contrast) covers focus changes, inactive refraction, circular and continuous ends, three joined layouts and live preference changes during switch and slider drags. | Compare joined surfaces against native high-contrast captures. Measure on hardware Vulkan, including fractional desktop scaling, suspend/resume or device loss, scroll and grouped-surface cost. |
| Windows | The opt-in D3D11 pass compiled and ran on native Windows. WARP passed clipping, opacity and stacked draws. The [18 readbacks against SwiftUI](research.md#native-windows-readback) cover standard contrast, high contrast and inactive windows. The 100% desktop run compared live glass with the default opaque treatment through resize and replayed all four Settings edits across two windows. The library replay covered 13 navigation and 16 row-action states. | Verify optics, clipping, resize and display scaling on a physical GPU. |
| Web | [24 WebGPU capsule comparisons](../evidence/web/glass/results.json) on Chromium with SwiftShader. [42 Settings states](../evidence/web/preferences.json) on Chromium, Firefox and WebKit. Chromium retained focus and volume edits through a forced device replacement and a second loss. Six idle frames submitted no GPU work. | Repeat the shader checks on hardware and compare screen readers, physical touch and device recovery across platforms. |

## Release milestones

Each item counts once. Partial work stays pending until the stated check passes. Running a benchmark records evidence. Meeting a performance target requires a passing result. We report open checks separately from component verification to avoid counting the same work twice. The platform table and [behavior study](research.md#liquid-glass-behavior-coverage) describe the limits of the recordings.

### 0 · Feasibility

- **Done** Compare live macOS materials against SwiftUI and AppKit on three backdrops.
- **Done** Measure refraction with two independent line positions.
- **Done** Record baseline GPU timings for one capsule.

### 1 · Developer preview

- **Done** Expose Clear, Regular, composed Frosted, continuous strength and an opaque fallback in Rust.
- **Done** Build a consuming example and document integration with the pinned GPUI version.
- **Done** Provide an MIT license, contribution instructions and a repository agent skill.
- **Done** Publish the matched captures in a buildable Astro showcase using Cloakyard Air.

### 2 · Renderer portability

- **Done** Sample earlier paints in a live Metal window and preserve the foreground.
- **Done** Verify the ordered WGSL pass offscreen at 1× and 1.5× with clipping and overlap.
- **Done** Run Wayland and X11 window comparisons on software Vulkan at 1× and 2×.
- **Pending** Verify hardware Vulkan, including fractional scaling on a supported desktop.
- **Done** Exercise window resize, [surface loss and recovery](research.md#drawing-surface-recovery) on Metal and Linux wgpu. All 60 controlled replacements matched their pre-loss controls.
- **Done** Implement the [ordered D3D11 glass pass](research.md#windows-d3d11) in GPUI. The [Windows backdrop comparison](research.md#windows-backdrop-copies) matched Metal’s copy counts and areas in nine layouts. At 4K, 24 controls needed eight copies and 99.6% fewer source pixels than full-window rendering.
- **Pending** Verify live Windows output, clip order and scaling on hardware.

### 3 · Controls and system behavior

- **Done** Compare desktop [button presses, cancellation and focus](research.md#desktop-glass-button) with SwiftUI.
- **Done** Replay [segmented selection](research.md#desktop-segmented-picker) with drag reversal and keyboard input.
- **Done** Compare slider thumb movement and [switch travel](research.md#desktop-glass-switch) against native controls.
- **Done** Exercise toolbar joins, separation and [mid-motion reversals](research.md#toolbar-motion-and-interruption).
- **Done** Verify [menu selection](research.md#desktop-glass-menu) and [nested sheet dismissal](research.md#nested-review-and-confirmation).
- **Done** Record Mac window activation, Increase Contrast and [Reduce Motion](research.md#switch-reversals-and-reduce-motion) baselines.
- **Done** Verify Linux accessibility actions and keyboard traversal in X11 and Wayland fixtures.
- **Pending** Meet optical limits on held-out moving content, including text, highlights, shadows and [stripe motion](research.md#moving-grayscale-stripes-and-display-cadence).
- **Pending** Verify drag elasticity, interruption and reliable final redraws across supported input paths.
- **Done** Calibrate the [system glass strength settings and verify Reduce Transparency behavior](research.md#system-tint-and-reduce-transparency).
- **Pending** Verify platform focus recovery, screen reader navigation and announcements across all supported controls.

### 4 · Public release

- **Done** Stabilize the [0.1 Rust API](integration.md#api-compatibility) and install GPUI from clean macOS and Linux consumer projects.
- **Done** Measure [end-to-end frame times](research.md#metal-frame-times) for 1, 8 and 24 controls at 1080p and 4K on Metal.
- **Pending** Meet the Metal end-to-end p95 budgets of 16.7 ms at 60 Hz and 8.3 ms at 120 Hz while keeping idle submissions at zero. The [32 recorded runs](research.md#metal-frame-times) passed the idle check and missed both latency budgets. [Smaller Metal backdrop copies](research.md#metal-backdrop-copies) reduced GPU time on the virtual Mac. [Sharing copies between independent lenses](research.md#sharing-metal-backdrops) reduced 24 copies to eight. Retest end-to-end latency on a physical display.
- **Done** Publish a [support matrix](integration.md#platform-support) with reproducible visual, accessibility and performance checks.
- **Done** Publish Glassloom to crates.io and verify [`cargo add glassloom`](integration.md#install-from-cratesio) in a clean app on each supported platform.

### 5 · Web preview

- **Pending** Verify surface order, scaling, recovery and frame timing on physical WebGPU adapters with a working opaque fallback.
- **Pending** Replay library navigation, confirmation and Settings across Chromium, Firefox and WebKit with keyboard, touch and assistive technology.
- **Done** Verify a [clean browser consumer build](../evidence/web/consumer.json) with versioned shader assets and [documented browser support](../ports/web/README.md).

## crates.io release

Glassloom 0.1.0 and its twelve renderer dependencies are available from crates.io. Apps declare one dependency and use the GPUI renderer re-exported by Glassloom. The [release record](../release/0.1.0/verification.md) identifies the reviewed archives and records which adapters exercised the slider. [Published crate](https://crates.io/crates/glassloom/0.1.0)

For the next release, reproduce the [checksummed archives](../release/0.1.0/README.md), repeat the clean public install on all three desktops and review Cargo’s future-compatibility warnings for `block` and `proc-macro-error2`. On physical Linux and Windows GPUs, measure shader behavior, scaling, drag and presentation timing against the [platform baselines](#platform-evidence).

## Performance before release

The [Mac release probe](research.md#metal-frame-times) showed no submissions during 32 idle checks. At 4K and a requested 120 Hz, sharing the backdrop across each row of eight buttons reduced GPU p95 from 6.52 to 2.35 ms for 24 controls. Update-to-screen p95 stayed near 40 ms. A [two-buffer trial](research.md#metal-buffering) reduced the delay for shared glass but slowed independent 4K surfaces in both launch orders. Keep three buffers as the default. Repeat the test on a physical 4K display and retain the latency targets for release. Hardware Linux and Windows timings remain open.

The [Metal scheduler](research.md#sharing-metal-backdrops) keeps adjacent controls in order while sharing the backdrop across separated rows. With 24 independent controls at 4K, offscreen median GPU time fell from 6.82 to 3.05 ms and from 16.30 to 5.59 ms on repeat. Smaller layouts showed mixed results. The largest channel difference from ordered rendering was 1/255. The [live GPUI window](research.md#live-window-verification) confirmed eight copies in all 120 measured submissions with explicit lenses. Reduce Transparency kept the normal controls solid.

The [Linux backdrop comparison](research.md#linux-backdrop-copies) matched 192 offscreen image pairs in each pass. For a panel and moving thumb at 1920 × 1080 the renderer copied 91.74% fewer pixels. The median time for the software Vulkan draw fell from 10.12 to 7.34 ms and from 10.38 to 7.37 ms on repeat. [Direct rendering](research.md#direct-linux-rendering) then removed a full-window copy on readable surfaces. In a separate 1080p comparison median draw time fell from 7.49 to 4.58 ms and from 7.25 to 4.40 ms on repeat. All 200 window captures matched the previous renderer. Physical GPU timing, compositor delay and the intermittent 2× slider delays remain open.

## Launch video

The [0.1 developer preview film](../site/public/media/glassloom-0.1-preview.mp4) follows a cover pick in [Fieldwork](../crates/glassloom/examples/fieldwork.rs), a working Rust photo viewer. The macOS recording shows the surf magnifying behind the glass toolbar and the selected cover, then pairs the Rust surface call with a close-up of the moving slider. The [film sources](../artwork/film/README.md) include the capture, timing and original score. [Captions and transcript](../site/src/pages/showcase/preview.astro)

Once the [full SwiftUI component inventory](components.md) shows parity on all four platforms, produce the full-parity showcase film. This follows the post-1.0 component work. Show the same workflow on each platform and identify the renderer in use. Follow a drag as the switch stretches, bring toolbar buttons together, then open a sheet and follow keyboard focus. Pair selected moments with native SwiftUI at the same speed and scale.

Use real release-build footage, label any slow motion and include captions and a transcript. Feature the film on the landing page and link to the underlying comparisons. This is a launch deliverable after parity, separate from the engineering milestones.

## Control measurements

### Sliders and pickers

SwiftUI button, picker and slider fixtures run on Mac and iPhone simulator. The [public slider](research.md#desktop-glass-slider) stayed within 1 pt of the SwiftUI thumb width in five Mac snapshots. Mean width error over nine motion phases fell to 0.37 pt in Aqua and 0.40 pt in Dark Aqua. The stepped example passed Mac accessibility actions and Linux keyboard, AT-SPI, reversal, Escape and outside release checks. All 16 Linux drags showed stretch and recoil on software Vulkan. After the [slider redraw fix](research.md#slider-position-after-a-reversal), all 20 Mac recordings ended centered at 19 pt. In a separate [continuous tracking comparison](research.md#continuous-slider-travel), smoothing brought mean position error from 4.33 to 3.18 pt with early redraw enabled. The [stepped comparison](research.md#stepped-slider-travel) reduced mean thumb position error from 4.70 to 2.92 pt while preserving the full value sequence. [Linux frame tags](research.md#linux-slider-input-and-readback) located older X11 captures after the target paint. The earlier late Wayland step remains open. The [Windows range study](research.md#windows-layout-and-range-controls) checks UI Automation, keyboard steps and the painted track. Fast turns, hardware timing, Windows pointer tracking and touch behavior remain open. The desktop glass button has measured press, cancellation, keyboard and accessibility behavior on macOS. The GPUI segmented picker now matches the sampled Mac drag, reversal, release and keyboard selection. Its radio group has live macOS, X11 and Wayland checks.

### Toolbar geometry

Rows, columns and mixed-size circle trios share one backdrop on Metal and Linux wgpu. Both joins matched SwiftUI within 2 pt in the settled Mac sweeps. In six comparisons, mean absolute timing error after a reversal fell from 15.8 to 9.7 ms. Both apps skipped travel with animation disabled locally and with macOS Reduce Motion enabled. Across 9,216 cross-sections the mean join width error fell from 1.62 to 0.13 pt. With [independent gaps and partial overlaps](research.md#uneven-gaps-and-overlapping-buttons), both axes matched SwiftUI on 12 clicks and three drags.

The [adaptive toolbar comparison](research.md#adaptive-toolbar-commands) now covers automatic group collapse and restoration, fixed and flexible spaces, keyboard access to hidden commands and disabled items on all three desktops. The [keyboard replay](research.md#focus-during-toolbar-resizing) checks focus during pane resizing, open submenu movement and command removal. The [window resize study](research.md#toolbar-resize-thresholds) covers exact collapse and return widths for Places and the window focus route with Keyboard Navigation enabled. The [caption comparison](research.md#localized-toolbar-titles-and-menus) covers seven native titles, English and German commands, and nested menu sizing at 360 pt. The [window-edge drag](research.md#dragging-the-window-edge) separates live and programmed restoration and checks the settled frame after a fast reversal. The [right-to-left replay](research.md#right-to-left-toolbars) covers mirrored button targets, submenu keys, Tab traversal and live direction changes. The [mixed-script comparison](research.md#mixed-script-toolbar-text) covers Arabic and Hebrew title truncation, translated menu focus, full accessible names and Orca speech requests on Linux. The [editable search comparison](research.md#editing-search-during-toolbar-resizing) covers selection through reflow, Tab access to More, scrolling completions and scope changes. The [composition and speech study](research.md#search-composition-and-accessibility) checks marked ranges through window resizing on Mac and Wayland and Orca speech on Linux. The [shared toolbar material](research.md#shared-glass-through-toolbar-overflow) keeps More and the editor consistent through opacity changes. The [activation study](research.md#toolbar-activation) attributes the initial rim difference to focus. Track native candidate panels during continuous resizing and record VoiceOver and Narrator. Measure release latency and missed drag endpoints on hardware.

### Toolbar optics

On solid colors, [toolbar rim error](research.md#toolbar-rim-and-highlights) fell from 8.05 to 2.92 out of 255. On [moving stripes](research.md#refraction-under-moving-content), displacement error fell from 8.58 to 0.27 pt. GPUI missed one dark scroll position on the first run and showed all positions on the repeat. With [moving text and a photo](research.md#scrolling-text-photographs-and-separate-groups), face error fell in all four Mac comparisons. Separate pairs follow the SwiftUI stacking order. On [two held-out photographs](research.md#live-type-and-layered-glass), dark overlap error fell from 8.32 to 7.97 out of 255. The light SwiftUI return change appeared only in streamed captures. For [fine lines through two layers](research.md#fine-lines-through-two-layers), error fell from 10.75 to 5.71 in light and 10.28 to 6.01 in dark.

### Progress and capacity

[ProgressView and Gauge](research.md#progress-and-capacity) have linear and circular implementations. Both passed settled value and appearance checks in light and dark on Mac, X11 and Wayland. [Waiting and restart](research.md#waiting-for-progress) passed for linear bars and spinners across the same platforms. The Mac replay measures cycle lengths and pixel differences. Linux checks sampled motion and both fresh and persistent accessibility clients. [Timers](research.md#timed-progress) passed fill, countdown and interruption checks in active and inactive Mac windows and on Linux. [Linux desktop motion](research.md#linux-desktop-motion) now covers waiting indicators at startup and live changes with the GTK portal. System motion on other desktops, labeled gauge styles, spoken announcements, hardware Vulkan and native Windows checks remain open.

### Steppers

The [desktop stepper](research.md#desktop-stepper) matched SwiftUI’s value and callback count in 14 states in both appearances. X11 and Wayland passed pointer, keyboard and AT-SPI checks at 1× and 2× on software Vulkan. The Mac accessibility client operated both the parent and its two arrow buttons. The [Windows replay](research.md#windows-layout-and-range-controls) checks 14 reported values, pointer repeat, cancellation, keyboard changes and dimming at both limits. Check spoken values, disabled input and focus recovery next.

### Switches and menus

The [glass toggle button](research.md#glass-toggle-button) rounds out the three Toggle styles in the preview. SwiftUI uses the unselected face for a mixed group and exposes its state through accessibility. Compare more fonts, sizes and accents, then verify the button with a screen reader and on Windows.

The [desktop checkbox](research.md#desktop-checkbox) covers single values and mixed selections. Its face stays fixed while pressed. SwiftUI and Glassloom agreed on selecting all items from either mixed order. Linux checks include label clicks, Tab, Space and AT-SPI activation. Keep disabled focus, spoken output, hardware Vulkan and Windows open.

The [desktop switch](research.md#desktop-glass-switch) matched SwiftUI’s value changes through press, reversal, release, Space and accessibility actions. Its lifted lens stretches and settles on Mac. The [release study](research.md#switch-release-and-interruption) covers six Mac interruptions and Linux pointer travel across X11 and Wayland. Preparing the shader restored [first-press motion](research.md#first-switch-press-on-linux) in eight software Vulkan windows after a one-second pause. The [smaller lens shader](research.md#faster-switch-refraction-on-software-vulkan) cut median time to exact held pixels from 571 to 246 ms across 16 early presses. The white center took 14 ms longer to fade at the median. Five presses overlapped queue submission and eight reversals returned to off. Across [48 Mac crossings](research.md#repeated-switch-crossings), mean timing error fell from 12.46 to 8.94 ms and rim span error fell from 0.499 to 0.348 pt. The next [24 turns from both sides](research.md#short-switch-turns-and-reflections) reduced mean error at 90 ms from 0.582 to 0.333 pt. At 230 ms it rose by 0.050 pt. The dark rim improved on both teal and plum.

A [follow-up on release](research.md#switch-release-and-final-pixels) brought mean settling-time error from 166 to 17 ms across 20 Mac releases. All 80 Linux releases matched independent clicks at 600 and 1,000 ms on software Vulkan. In a fresh set of 24 turns, position error at 230 ms fell from 0.501 to 0.371 pt, while error at 150 ms grew by 0.015 pt. The next [48 turns](research.md#switch-stretch-through-a-turn) reduced width error at all six delays. At 150 ms, position error fell from 0.623 to 0.411 pt. The additional 120 ms case lost 0.033 pt and the worst turn grew by 0.074 pt. Check early turns, timing outliers, the first dark frame, final redraws on other paths, hardware Vulkan, physical touch and Windows before closing the drag milestone. [Rapid reversals and Reduce Motion](research.md#switch-reversals-and-reduce-motion) now have paired Mac recordings and a separate SwiftUI touch reference on the iPhone simulator. The latest reversal still varies between runs.

[GlassMenu](research.md#desktop-glass-menu) matches SwiftUI’s keyboard and pointer outcomes at 30 checkpoints per appearance. On Linux, disabled rows now clear both AT-SPI availability flags and expose no click action. [Preparing the first panel](research.md#first-menu-opening-on-linux) shortened all 24 matched software Vulkan openings. [Mixed windows](research.md#menus-and-switches-in-one-window) now prepare the switch first and retain the menu request in both paint orders. [Controls added later](research.md#controls-that-appear-later) can reuse a live window’s pipelines. [Immediate openings](research.md#immediate-menu-opening-during-shader-preparation) improved in 15 of 16 pairs with a smaller shader, though the live queue submission still took a median 310 ms. Skipping the worker draw did not reliably reduce that wait.

[Opaque menus](research.md#opaque-menu-colors) use a shared profile for tint, edge highlights, both trigger states and panel radius. In the **Menus** workbench, compare the live control and four color readings against SwiftUI. On six validation backgrounds at 1×, the [trigger and corner study](../evidence/interaction/menu/finish/README.md) brought mean trigger fill error to 0.5 RGB levels or less in both appearances. Whole-panel error fell 56% in light mode and 84% in dark mode from the original neutral panels. Keep text, live glass over textured hosts, shadows and native 2× geometry open.

[Textured menu backgrounds](research.md#textured-menu-backgrounds) now use a shared `GlassMenuSurface` in the workbench and each submenu. All 104 Linux workbench comparisons passed across two scales and appearances. Use `./scripts/compare-menu --textures` to measure the four scenes on a 2× Mac with standard transparency. Compare the bare host, panel face, rim and corners separately before changing defaults.

[Submenus](research.md#nested-menu-commands) now share the calibrated lens and support keyboard search, press-through selection and focus restoration. The [keyboard preview study](../evidence/interaction/menu/tree/previews/README.md) matched SwiftUI at 28 stops on a 1× Mac with Reduce Transparency and Reduce Motion. Linux passed 176 checkpoints across eight windows and Windows UI Automation passed 14 at 96 DPI. The [first visible Windows menu](research.md#first-menu-opening-on-windows) improved from 619 to 95 ms on the software runner after moving shader compilation into the build. Run `./scripts/compare-menu --tree` on a 2× Mac, compare opening motion with SwiftUI, and test physical pointer movement, spoken feedback and hardware rendering.

### Background colors and gradients

[Adaptive color and gradients](research.md#adaptive-color-and-gradients) covers sRGB swatches and six linear, radial and angular fills in both appearances. The Windows 96 DPI replay now includes the same six fills and three swatches. Compare gamut, half-opacity blends, angular seams at 1× and animated backgrounds on hardware. Measure the effect of a changing backdrop on the glass pass.

[Daybreak](research.md#daybreak-playback) adds convex mesh fills, timed phases, interruptible keyframes, async images and pull-to-refresh. It checks the complete scene after a reversal, including the atlas edges. Compare curves and scheduling under hardware load, then exercise image providers, cancellation and scroll handoff.

### Bitmap images

Decorative bitmaps now have SwiftUI comparisons for asset density, sizing, crop alignment, template tint and alpha on all three desktops. The largest measured edge difference was 0.5 pt. Limiting refraction in the default capsule brought the light Mac coastline rim error from 13.73 to 5.75 RGB levels. The compact Clear coastline rim now measures 6.24 in light mode and 6.79 in dark mode on Metal. The 140 × 64 pt Clear face, cold-frame latency on software Vulkan, two dark Regular color boundaries, interpolation, tiled and cap-inset assets, symbols, named accessibility images and fractional Windows display scales remain open. [Bitmap study](research.md#bitmap-layout-and-template-tint) · [Regular capsule refraction](research.md#refraction-in-the-default-capsule) · [Clear capsule sizes](research.md#clear-refraction-across-capsule-sizes) · [First Clear draw](research.md#first-clear-draw-on-software-vulkan)

### Vector drawing and nested corners

[Nested corners and vector paths](research.md#nested-corners-and-vector-paths) covers uniform padding, nearest-parent geometry, both fill rules, curve hits, clipped translations and drawing order. At 96 DPI the [Windows replay](research.md#windows-layout-and-range-controls) matched 32 pointer checks per appearance and improved the minimum red stroke overlap from 90.54% to 92.14%. Test uneven margins, transformed contours, arbitrary masks, stroke caps and joins, accessibility and larger windows using the four-sample fallback.

### Shape geometry

The [shape study](research.md#shape-outlines-and-glass) compares six filled shapes, inside strokes, three live glass silhouettes and 21 pointer positions per window. Single glass surfaces now support continuous corners. Stepped backdrops now test rim and interior changes separately. The [clipped glass replay](research.md#clipping-glass-while-the-backdrop-moves) tracked all 128 commanded Mac moves on sampled lens rims and interiors across two runs. The first fast step reached the window capture later in all four GPUI recordings. In the [buffering follow-up](research.md#metal-buffering-during-the-reversal), two drawables showed 64 of 64 moves and three showed 63 of 64. The latency benefit varied by launch. Rectangular clips and later foreground drawing also passed on software Linux. Improve the 1× gray rims, the opaque inner edge and the interior response, then measure wheel-driven motion, animated clips and hardware timing. Ellipses and uneven corners need live material support. At 96 DPI on [Windows](research.md#shape-hits-outlines-and-moving-glass), the ellipse border now meets its light target. The dark border and compact gray rim remain outside their targets. Curved masks, fractional clips and assistive interaction remain open.

### Tables

[Tables](research.md#table-selection-and-column-resizing) now cover selection, header resizing, hiding columns and moving nested rows on Mac, Windows, X11 and Wayland. Holding a row at either edge now scrolls the table. Windows UI Automation and Linux AT-SPI invoked sibling moves. On Mac, AppKit can sort columns, open row menus and [reveal offscreen rows](research.md#appkit-navigation-outside-the-viewport) without moving the selection. Investigate the [stale drop image](research.md#table-redraw-after-a-drop) and compare native gesture timing, menu tracking and screen reader speech. [Build a table](integration.md#build-a-table)

### Sidebar lists

[Selection and disclosure](research.md#sidebar-selection-and-disclosure) covers a single-selection list with two sections, stable row IDs, badges and nested folders. Clicks, arrow keys and three types of data edits matched the native sequence. Linux exposes working disclosure and selection actions but lacks the expanded flag. The [Orca replay](research.md#sidebar-speech-across-a-scroll-boundary) found the right focus and selection at all 44 steps. X11 missed the Inbox announcement on the first Tab at both scales. On Mac, the AppKit outline reports the expanded order and supports offscreen actions. Windows UI Automation covers the full list and two shorter viewports. Compare speech, transition timing, multiple selection and pinned headers next.

### Scrolling and grids

[Scrolling and grid placement](research.md#scrolling-and-grid-placement) covers fixed-size lazy stacks and grids on both axes, index jumps, clipped cells, explicit rows and a two-column span. The Mac and Linux runs matched all 200 pointer targets. [Windows](research.md#windows-layout-and-range-controls) matched another 40 and restored the original grid in both appearances. Mac also matched a 48 pt wheel step and reversal. [Wheel input behind glass](research.md#wheel-input-behind-glass) adds eager variable-size content, 40 Mac direction checks and settled Linux wheel steps through all three materials. [Nested wheel routing](research.md#nested-wheel-routing) matches all 54 precise SwiftUI positions for both vertical and horizontal pages in light and dark. Linux matched 432 precise Wayland positions and 136 discrete X11 positions. Open work includes phased trackpad handoff, input-to-display latency, momentum, variable-size lazy collections, adaptive tracks, focus and accessibility across recycled cells, and Windows wheel behavior.

[Pinned bars and inspector resizing](research.md#pinned-bars-and-inspector-resizing) adds an editable palette with scroll anchors, wheel input over controls, adjustable edges and a trailing inspector. Next, compare the soft and hard edges on a Mac with transparency enabled and measure the native divider, focus return and compact presentation.

### Application commands

[Field Notes](research.md#commands-in-field-notes) shares actions across glass menus, toolbar controls and shortcuts. Mac, Linux and Windows recordings cover named menus, group placement, sidebar and inspector toggles, toolbar customization and focused text editing. The Mac replay also dispatches through AppKit and checks keyboard equivalents. The SwiftUI comparison matches 12 shortcuts. Inspector dismissal, hidden-toolbar customization, spoken feedback and shortcut localization remain open.

[Writing Desk](research.md#writing-desk-windows) covers single-instance windows, a utility and visibility control, keyed documents, new-document activation and modeless alerts. Eight runs cover 296 states across three platforms. Under Sway's default activation policy four requests per run needed a focus grant. Next, compare native document scenes and relaunch, title-bar close and floating-window behavior.

[Folio](research.md#file-operations-in-folio) adds a launch window, recent files, templates, inline rename, edit and local paste actions. Six runs check import, export, move and cancellation against real files. X11 also exercises native GTK panels. Next, compare Mac and Windows panels, re-open saved documents after relaunch and test file-provider permissions and recovery.

### Popovers and color editing

[Anchored popovers and live color](research.md#anchored-popovers-and-live-color) covers a moving anchor, all four sides, reversible sRGB edits and focus return on Linux. The [picker](integration.md#anchor-a-popover-and-edit-a-color) uses the same popover, buttons, sliders and window calibration as the rest of the example. Next, compare the arrow and rim at 2× with Reduce Transparency off, test native dismissal across windows and extend color coverage beyond sRGB.

### Single-line fields

The [field comparison](research.md#single-line-fields) covers word editing, focus, masking and clipboard behavior on Mac and software Linux. Linux AT-SPI can read the name, select a word and move the caret. The [pointer and undo study](research.md#pointer-selection-and-undo) covers dragging within the field and grouped edits. The [Linux typography comparison](research.md#linux-field-typography) reduced the two-word selection gap to 1 pt. Check the two uppercase regressions, additional scripts and fonts, drag selection across a scrolling edge, undo across focus changes, validation, input methods, native clipboard commands, secure keyboard entry, autofill, assistive edits in mixed-direction text and higher Windows display scales before treating these fields as verified.

### Search and completion

The [search study](research.md#search-and-completion) covers 19 states including arrow-key completion, Return, scope filtering, dismissal and an empty result on Mac and software Linux. Investigate the two native differences in submission counts and painted scope. The [toolbar replay](research.md#search-composition-and-accessibility) adds pointer and accessibility activation on all three desktops, scoped keyboard navigation and Linux speech. On X11, [Fcitx Pinyin](research.md#search-composition-and-accessibility) follows marked text at four scales. Compare Windows composition and check native search placement and tokens.

### Navigation and tabs

The [navigation replay](research.md#navigation-and-restoration) covers a typed two-level path, cancelled and disabled links, in-memory restoration, tab selection and a two-column split on Mac and software Linux. Interactive transitions, focus and assistive navigation, automatic collapse, three columns, tab customization and native Windows tests remain open.

### Settings forms

The [column form study](research.md#settings-forms) covers shared labels, nested group boxes, per-child padding, mirrored layout and switch input on Mac and software Linux. Windows now covers column alignment, mirrored rows, group modifiers and switch input at 96 DPI. The [grouped settings study](research.md#grouped-settings) checks reflow, larger labels, mirrored sections and live control changes on six configurations. Wide marker positions match SwiftUI. Compact rows preserve the full label and take 24 pt more height. The pane reveals the focused control after reflow. Mac traversal with Keyboard Navigation on matched Windows and Linux. Orca read each option and the decimal stops. Check spoken label associations with VoiceOver and Narrator. The Linux label column still moves the switch 5 pt to the right.

### Stack layouts

[Stack spacing and layer order](research.md#stack-spacing-and-layer-order) covers horizontal, vertical and overlapping groups, flexible space and dividers. All measured edges matched at 2× in both appearances on Mac and software Vulkan. Windows reproduced the five pointer outcomes and spacer minimums in light and dark at 96 DPI. On Windows and Linux, some 1× edges differed by half a point. Baselines, layout priorities, focus and automatic direction changes remain open.

### Adaptive layout

The [adaptive layout study](research.md#adaptive-layout-and-coordinates) covers exact fits, one-point reductions, overflow, pointer routing and three coordinate spaces. Snapping half pixels to even device coordinates removed a one-pixel drift on [Windows](research.md#windows-layout-and-range-controls) and kept the X11 and Wayland measurements exact. Next compare flexible content, focus after replacement, safe areas, transforms and fractional display scales.

### Resizable panes

The [split view study](research.md#resizable-split-views) covers both axes, off-center grabs, missed drags, reversals and all four minimums on Mac and software Linux. Linux and [Windows](research.md#windows-layout-and-range-controls) also cover keyboard input and external resizing through AT-SPI and UI Automation. Compare live drag timing, parent resize, nested panes, persisted positions, Mac accessibility and spoken feedback before verification.

### Sheets

[Confirmation sheets](research.md#desktop-confirmation-sheet) match 18 settled Mac checkpoints per appearance. X11 and Wayland cover keyboard focus and accessible actions. [Sheet motion](research.md#sheet-motion-and-focus) now has frame-by-frame Mac comparisons with both motion settings. [Interrupted sheets](research.md#interrupted-sheet-presentation) match early Escape, rapid reopening and focus recovery with one surviving button on Mac. [Nested review sheets](research.md#nested-review-and-confirmation) match settled focus, dismissal and opener removal on Mac, X11 and Wayland. [Nested transitions](research.md#nested-sheet-motion) have Mac frame comparisons with both motion settings. [Interrupted confirmations](research.md#interrupted-nested-sheets) cover Escape and Space at two delays. [Focus recovery](research.md#focus-after-multiple-removals) skips a missing opener and successor.

### Link activation and label layouts

[Links and labels](research.md#links-and-labels) have Mac, Linux and Windows comparisons for destination changes, disabled actions, focus and all three title and icon arrangements. Windows exposes the destination through a read-only UI Automation value. Spoken names, additional accents, right-to-left layout and scaling remain open. The Mac icon-only accessibility roles still differ.

### Button interaction and focus

[Button styles and default actions](research.md#button-variants) cover bordered, plain, destructive glass and default glass actions on macOS and Linux. Space followed focus and Return activated the default across all four stops. Early Wayland frames, additional control sizes, destructive actions in other contexts and Windows input still need verification.

[Prominent buttons](research.md#prominent-glass-button) now cover five sizes, four backdrops and two appearances. The desktop action keeps its outline during drag. The light rim and ivory backdrop still diverge from SwiftUI. Custom accents, disabled keyboard behavior and live Windows comparisons remain open.

[Interrupted presses](research.md#interrupted-button-presses) match SwiftUI’s ten release decisions in both Mac appearances. A temporarily disabled button can finish a press, while a replacement cannot inherit one. Keep the broader interruption milestone open for other controls, touch paths and platform checks.

[Solid button presses](research.md#opaque-button-presses) now keep the label readable at five sampled strengths on macOS and Linux. macOS matches the native press change within 2.5 levels per channel on average across each measured Clear and Regular pair. SwiftUI retains more backdrop color. Windows and touch behavior still need separate runs.

[Five button sizes](research.md#glass-button-sizes) match SwiftUI’s focus ring heights at 2×. [Corner clicks and drags](research.md#button-corners-and-drag-tracking) match SwiftUI in 85 cases per appearance. [Focus after a click](research.md#button-focus-after-a-click) matches all 72 Mac checkpoints with Keyboard Navigation on and off. [Disabling and removing a focused button](research.md#disabling-and-removing-a-focused-button) matches 90 of 92 Mac checkpoints. GPUI blocks Space on a disabled button. [Batch removal and empty grids](research.md#focus-after-removing-several-buttons) match SwiftUI at 148 Mac checkpoints. X11 and Wayland passed 296 checks.

### Button optics

The [revised button reflection](research.md#reflection-at-the-button-edge) passed the 1.50 stripe motion limit in all four comparisons with SwiftUI, covering 1,360 adjacent pairs per renderer. Worst run averages were 1.335 for WGSL, 1.332 for Windows D3D11 WARP and 1.338 for [native offscreen Metal](research.md#replaying-the-metal-shader-on-moving-backdrops). The [grouped reflection](research.md#reflections-on-grouped-controls) improved the upper arc and its motion over text and photos. The [layered color study](research.md#color-through-overlapping-toolbars) reduced mean overlap error from 8.128 to 6.687 in light mode and 7.783 to 6.516 in dark mode. The inspector can adjust a toolbar’s frost, saturation, halo, highlight and rim width independently. Match the moving gap sweep against SwiftUI on a physical display next. A fresh live Metal run with the button label and presentation timing remains open.

The earlier [paired window and display recordings](research.md#button-rim-motion-on-the-display) matched at the sides across 1,037 shared transitions. The two pixels just inside the rim contribute the largest error against SwiftUI. Side motion measured 1.578–1.969 against the 1.50 limit.

[Disabled label error](research.md#disabled-labels-and-button-rims) fell from 13.35 to 4.37 in light mode and 17.04 to 1.82 in dark mode on four solid backgrounds. Over [photographs and lines](research.md#button-refraction-over-photographs-and-lines), side outline error fell from 19.53 to 6.60 in light mode and from 14.08 to 5.49 in dark mode. During [continuous scrolling](research.md#continuous-scrolling-behind-a-button), light disabled label error fell from 4.31 to 1.83 on three calibration photos. An [unseen photograph](research.md#an-unseen-photo-and-view-timing) exceeded the label targets in both appearances. X11 and Wayland agreed at all 96 steps at both scales.

### Scrolling and redraws

A [single Metal presentation path](research.md#one-metal-presentation-path) kept all 1,536 steps in order across both launch orders. The existing layer request showed four backward steps, including two before the turn. The queued probe’s median delay to the display capture was 24.4–24.9 ms against SwiftUI’s 16.8–17.0 ms. In [32 sustained scroll trials](research.md#queued-scrolling-after-idle) every window reached both resting positions. Both capture streams showed the first return step in all eight queued windows. At 120 Hz the queued display medians still trailed SwiftUI by 6.8–7.0 ms. Keep the default while investigating late submissions, latency, resize and recovery.

The [paired Brick replay](research.md#brick-redraw-order-on-the-display) caught two older display-link frames appearing after newer AppKit transactions in one dark trial with the optional layer request. Metal and the filtered display agreed on both reversals. All 24 trials settled at zero. Verify intermediate presentation order as well as final redraws before enabling the hint by default.

The [contrast and redraw study](research.md#contrast-across-a-button-and-redraw-timing) brought Astronaut inside all five limits and added an optional Mac layer request. [Drag and wheel replays](research.md#drag-and-wheel-events-behind-a-button) brought the Camera interior inside its target. Brick passed all five checks in both appearances. [Moving grayscale stripes](research.md#moving-grayscale-stripes-and-display-cadence) brought side error below 8 at both requested rates. Camera and Brick passed the photo recheck. In the [button exposure study](research.md#button-exposure-under-moving-stripes), the label, interior and interior motion passed at both rates in both appearances. Side motion exceeded 1.50 in those Metal recordings. The first dark Brick return on the optional schedule presented one step out of order. Two [settling runs](research.md#button-settling-and-capture-differences) found a light SwiftUI capture difference even before scrolling. All 144 short returns reached zero. [Metal presentation traces](research.md#metal-presentation-after-a-scroll-reversal) showed all 1,536 steps with default scheduling and 1,472 with the faster optional layer request. All 48 long reversals settled correctly. The original one-point miss remains open. [Deferring repeat presentations](research.md#deferring-repeated-presentations) reduced missed positions from 50 to six in a separate paired test.

[Sustained input and idle redraws](research.md#sustained-input-and-idle-redraws) exposed frozen windows in 11 of 16 experimental sweeps. SwiftUI, default GPUI and the existing layer request each reached the final position in all eight sweeps. Keep the default. In [28 independent launches](research.md#fresh-windows-and-layer-requests), three windows froze. All three combined altered repeats with a layer request at 60 Hz requested. Without the hint, disabling repeats presented 1,534 of 1,536 positions and eliminated idle submissions. In the [reverse-order replay](research.md#scrolling-after-idle), four windows froze with the same combinations and stayed frozen when input resumed. Default GPUI and disabling repeats alone both presented 182 of 192 return positions. Neither presented the first step in the Metal trace.

In [108 short bursts](research.md#single-wheel-events), default GPUI reached every resting position. Metal first reported the single step on submission four or five. Without repeats, the final Metal timestamp corresponded to 369 pt while window recordings and screenshots showed the 367 pt target. Keep repeat suppression confined to the probe.

In [matched window and display captures](research.md#window-and-display-capture), all 72 recordings showed the isolated movement. With repeats disabled, none of 16 Metal callbacks supplied a positive timestamp. Default GPUI submitted 110–120 frames per step and first reported the position on submission four or five.

Across the [adaptive redraw study](research.md#adaptive-redraws) and its [reverse-order replay](research.md#adaptive-redraws-in-reverse-order), submissions at rest fell from 1,856 to 107. All 32 trials settled at the intended position. The first frame after idle still arrived 16–25 ms later with the probe in dark mode at 120 Hz requested. Keep the default scheduler.

In the [paired wheel study](research.md#paired-wheel-input), SwiftUI evaluated all 288 comparable first positions in close pairs. Its window recordings showed none of them. Default GPUI evaluated 50 and its recordings showed 44. All 16 trials settled correctly. The [simultaneous display replay](research.md#paired-wheel-input-on-the-display) found no first positions in either app for 84 closely timed pairs matched within 0.25 ms. Of the 44 earlier GPUI first positions, 43 had at least 4 ms before the next input. Keep the default scheduler. Next, vary the pause while keeping both streams and the position order fixed to compare the sparsely sampled 2–8 ms range.

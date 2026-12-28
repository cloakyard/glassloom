# Navigation on four platforms

The December 28, 2026 review covers two pushes, Back, cancellation, saving and restoring a path, changing tabs, changing folders and hiding and restoring the sidebar. The representative **NavigationStack**, **NavigationSplitView** and **NavigationLink** checks passed on four platforms.

## Reference and scope

The [SwiftUI scene](../../../reference/interaction/NavigationReference.swift) runs in a 620 × 400 pt key window. The [conditions](../../interaction/navigation/light/swiftui/conditions.json) record macOS 27.2.1 (26B131), 2×, light and dark appearances and standard contrast, transparency and motion. The study compares centered destination cards, heading edges, visibility and selection, link activation and route changes. [Seventeen pointer states](../../interaction/navigation/results.json) generated twelve changes per run. Release outside, disabled actions and tab reselection produced none. Closing the 176 pt sidebar moved the detail center 88 pt and reopening restored it.

With [Keyboard Navigation on](../../interaction/navigation/focus/keyboard-on/light/swiftui/states.txt), Space on Open album moved focus to View photo. The next push focused Back because End of album was disabled. Back at the root kept its ring. With [Keyboard Navigation off](../../interaction/navigation/focus/keyboard-off/light/swiftui/states.txt), focus requests stayed on the SwiftUI window and Space did nothing. The explicit focus checks below use the enabled path as the reference. The native modes differ.

## Desktop observations

| Platform | Appearance and position | Input, motion and accessibility |
| --- | --- | --- |
| [Mac Metal](../../interaction/navigation/results.json) | Card edges within 0.5 pt and heading ink within 1 pt. | [32 sparse pairs](../../interaction/navigation/motion/motion.json) sampled Open album, Back, collapse and expansion at requested delays of 20, 100, 200 and 350 ms. All card edges were within 0.5 pt. |
| [X11](x11/access.json) and [Wayland](wayland/access.json) | Linux [light](../../interaction/navigation/linux/light/results.json) and [dark](../../interaction/navigation/linux/dark/results.json) at 1× and 2× on software Vulkan matched card edges exactly. Font edges differed by up to 5.5 pt. | Fresh AT-SPI focus requests and Space via xdotool or wtype produced four changes per desktop. All 32 checks of the link and Back outlines agreed with the focused node. |
| Windows Server 2022 build 20348, 96 DPI | [Light](../../interaction/navigation/windows/light/results.json) and [dark](../../interaction/navigation/windows/dark/results.json) card edges were within 1 pt. Link face samples differed by at most 3 levels out of 255. | [UI Automation and Space](../../interaction/navigation/windows/light/focus/rings-keyboard-on.json) matched all 13 keyboard states and eight changes in each appearance. Seven shared rings per appearance stayed within 2 pt. |

The new Mac run used macOS 27.3.1 (26C91), 2× light, Keyboard Navigation off. An external client explicitly focused and invoked named buttons through AX. The [first push](mac/opened.json) and [second push](mac/photo.json) transferred focus as in the keyboard-enabled reference. All [four changes](mac/events.txt) arrived once. After the final Back, [the window](mac/closed.json) took focus. The test does not establish identical Tab behavior or disabled focus across the two Mac keyboard modes.

The fresh Linux runs used Debian 13 and Mesa llvmpipe in disposable Docker desktops at 2× in light. The first [X11 startup capture](x11/startup.png) was blank while AT-SPI already exposed the controls. The [settled capture](x11/root.png) waits an extra second. This measures navigation after startup. It leaves the time to first paint open.

## Columns and Web

The separate Waypoints journal adds live divider movement, cancellation, compact selection, focus after a pane disappears, a mirrored layout and committed widths across launches. The grader checks [21 AX states](../../interaction/splits/macos/accessibility/waypoints.json) on [macOS 26.7.3](../../interaction/splits/macos/accessibility/environment.json) as supplementary implementation evidence. The SwiftUI reference remains version 27. The [X11](../../interaction/navigation/linux/columns.json), [Wayland](../../interaction/navigation/linux/wayland-columns.json) and [Windows](../../interaction/navigation/windows/columns.json) reports cover 140 states, with divider centers within one physical pixel. Some early Linux frames showed the previous layout or a black edge. The final geometry and [saved sizes](../../interaction/navigation/windows/windows-persistence.json) passed.

The [Web replay](web.json) used headless Chromium, Firefox and WebKit on macOS 27.3.1 with WebGL 2, in light and dark. It checked 102 pointer states and 78 keyboard states, including accessible names, selected tabs, enabled actions, browser history, reload, emulated touch and compact reflow. At the root, focus returns to the available Open album button. At 2× with ordinary and reduced motion, 192 animation callback samples retained the centered stack title or the expected 88 px sidebar displacement and focus. The browser observations measure relative layout, with the app’s own photographs and typography.

### Web navigation links

The [photo scene](../../../site/src/pages/showcase/navigation.astro) now mounts a real [glass button](../../../ports/web/button.mjs) for each destination. The navigation spring moves the face inside a stable 44 px minimum target. On desktop the face uses the [regular Rust dimensions](../../../crates/glassloom/src/button.rs) of 24 px height, 6 px corners, 12 px horizontal padding and a 13 px system font at default text size. Coarse pointers get a taller 44 px face. The live layer paints its own shadow.

| First glass pass | Desktop corners | Light press |
| --- | --- | --- |
| ![Full capsule](round.png) | ![Regular glass link](links/chromium/dark/root.png) | ![Held link](links/firefox/light/held.png) |

The [pixel replay](../../../site/scripts/test-navigation-link.mjs) replaced only the landscape pixels with the measured SwiftUI backdrop, RGB 233 or 48. It kept the app’s styles, shader, hit testing and route callbacks. At 2× the [grader](../../../scripts/verify-navigation-parity.py) checks both edges at seven heights, including the rounded corners, and two 20 × 2 pt strips above and below the text. Across Open album, View photo and disabled End of album in light and dark, 18 faces stayed within 1.5 pt of SwiftUI on those edges and within three levels per channel out of 255. The first fully rounded pass differed by up to 5 pt on the dark Open album sample. All 24 additional samples showed the expected pressure change, restoration outside, renewed press on return and cancellation without a push. These checks leave the complete rim, shadow and coarse-pointer optical match open.

Before the [input fix](../../../ports/web/navigation.mjs), holding Return generated Open album, View photo and Back in each engine. The key now activates just the first action until release. In a separate [shadow DOM test](../../../site/scripts/test-navigation-input.mjs), nested icon events previously delivered all 90 blocked actions. The corrected controllers rejected all 90 and delivered the 18 enabled actions once. Cases include capture cancellation, disabled fieldsets, hidden and inert hosts and ARIA-disabled hosts.

Interactive back gestures, display timing, physical touch, spoken navigation on VoiceOver and Narrator and additional Windows scales remain open. The comparisons measure route changes, reflow, focus and destination geometry. They cannot rule out a transient frame between samples. [WebKitGTK speech](../../web/waypoints-access.json) still omits the numeric width.

## Repeat

Run the archive check from the repository root. Use a built site for the live Web replay and a new output filename.

```sh
python3 scripts/verify-navigation-parity.py
node site/scripts/test-navigation-input.mjs
SITE_URL=http://127.0.0.1:4321 node site/scripts/test-navigation-parity.mjs target/navigation-web.json
SITE_URL=http://127.0.0.1:4321 node site/scripts/test-navigation-link.mjs target/navigation-links
python3 scripts/verify-navigation-parity.py --web target/navigation-web.json --links target/navigation-links
```

On a Mac with Accessibility access run `scripts/check-navigation-access`, then pass the printed output directory as `--mac`. For Linux, use the [review image and example](../../../scripts/compare-linux) and the [AT-SPI client](../../../ports/linux/navigation_focus.py). Run the capture in a private test session for each backend with `GLASS_NAVIGATION=1 GLASS_NAVIGATION_FOCUS=1 GLASS_SCALE=2 GLASS_APPEARANCE=light`. Place the resulting `x11` and `wayland` directories under the path passed as `--linux`.

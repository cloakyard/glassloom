# Changelog

User-facing changes are grouped by version, newest first. Dates refer to tagged previews or releases.

## Unreleased

**0.3.0** · [Try Glassloom 0.3 from source](docs/integration.md#try-glassloom-03) · [Open release checks](docs/roadmap.md#release-milestones)

Clear circular lenses keep a round outline at the top and bottom. The rim blends smoothly as a circle stretches into a capsule.

`GlassScrollView` now springs back after a precise pull at the outer edge. It respects Reduce Motion and supports `.scroll_bounce(false)`. Mac trackpad flicks travel a shorter distance after lift.

Adaptive Web tabs can now open the previewed panel when a finger lifts beyond the bar. Set `adaptive.outsideRelease` to `"select"` to opt in. The default is `"cancel"`.

Web tabs cancel a mouse or Space press if the tab or its container becomes unavailable before release. Calendar updates preserve focus on month navigation and Today while those actions remain available.

On the Web, consecutive press-and-drag gestures on a menu trigger no longer bring up the iOS text magnifier. Menus now contract according to their width and how far they opened. Pickers regain keyboard control when their surrounding fieldset is enabled again.

WebGL 2 reuses the read framebuffer across lenses and clears stale pixels when a new renderer takes over after an artwork upload fails.

Opening a submenu while its glass is expanding now preserves the reveal. A quick Back keeps the rows moving smoothly. Reduce Motion immediately hides the trigger beneath an open touch menu and restores it on dismissal. Changing the selection during focus transfer closes the stale menu.

Web sheets keep their lower edge attached when you release or catch a drag between heights. On wide layouts, hiding or disabling a panel after Search loses focus restores the tabs, including inside a shadow root.

The [Web npm candidate](docs/integration.md#install-glassloom-web-with-npm) includes the controls, styles, shader, grid engine and optional React 19 bindings. New React projects import `@cloakyard/glassloom` by default. Use `--standalone` for an embedded copy.

Quick Web swipes carry more momentum into the release when the row trails the finger. A full swipe cancels if the row moves, its command changes or another surface covers the release point. Menus follow their buttons when a scrolling Web Component wraps them in a slot. Scrolling a pane keeps Search clear of the keyboard. Held tabs and segmented pickers cancel a selection if a layout shift or scroll moves the control away and back before release.

Web controls now respect `hidden` during layout, menu tracking and keyboard navigation. A segmented picker closes the gap without renumbering values. Hiding another choice preserves keyboard preview, while a change to the strip during a drag cancels the gesture. Responsive layouts skip hidden alternatives.

Web menus cancel a held trigger or command if the host hides, suspends or disables it before release. Glass buttons also cancel when a form changes its destination or submit action. Switches and media sliders refresh on either `input` or `change`.

If a backdrop image is no longer usable, the Web surface clears the previous image and lens, reports `backdrop-error` and shows an opaque control. Supply a working source to resume glass without spending the device recovery attempt.

A Web swipe command cancels if its action or row becomes unavailable during a press, even when restored before release. Holding Return still activates once. Closing or replacing the tray restores focus to its row. On wide screens, removing a Search editor restores the tabs without taking focus from another control.

WebGL 2 skips a blur rebuild when a clear lens reads an updated layer and nearby changes cannot affect the frosted controls.

Adaptive Web labels restore their contrast backing after a host redraw without a second GPU read. They share row padding in WebGPU and use tightly packed rows in WebGL 2. Three adjacent labels now need half the readback memory in the photo test.

Web toolbar menus stay attached to their button if the layout shifts while the menu opens or closes. Holding an activation key selects a tree item or toggles a disclosure once. Holding an arrow key still moves through the tree.

Search now keeps the selected tab tint as the bar folds into the field. On iPad, the expanding field no longer shows a dark circle where you tapped. Interrupted Web menus finish shrinking smoothly, slow picker drags keep their stretch and swipes settle more consistently after a short hold.

Web calendars now cancel interrupted presses and use the visible grid width for swipes. Split dividers follow the pointer under zoom. Steppers preserve values such as `2.0` at a limit and regain keyboard access when a form is enabled. Search recovers after a field moves during text composition, and undo stays with the active, editable field.

Try the [three interactive Web examples](examples/web-launch/README.md) to arrange a sample issue, crop and save a photo, or edit and print a résumé. Text-only tabs and pickers now share the same label size. Hidden choices leave the glass artwork and stop accepting drags. Sliders and switches cancel stale gestures when a panel changes direction or scale. Zoomed menus stay in view and retain the drag across submenus.

Web tabs and dock pickers keep following your finger if you press an unrelated key. Returning to the selected tab with the keyboard restores focus without firing a second change. Thin and Ultra Thin materials soften moving stripes more consistently on Web and desktop.

Windows skips idle redraws once DXGI confirms the frame. A failed swap-chain resize can now retry at the same size.

Search now eases into its spring without a sudden change in acceleration. Web switches respond consistently when you drag the thumb halfway in either direction. Keyboard navigation in popovers skips disabled actions and reaches rich text and embedded editors. Adaptive labels follow their glass plate through slots and shadow roots.

On tablets, the Search glass stretches around the input during expansion and return. Web pickers and tabs stay keyboard accessible when the selected choice is hidden. Glass now follows controls as nested shadow panes scroll.

Scaled lists use the same full-swipe threshold relative to the row. Pull to refresh preserves release speed when input arrives late and stops the return immediately if you turn on Reduce Motion.

Adjustable Web sheets stay above the software keyboard. Search ignores a tap if its suggestion changes under your finger. Holding Escape preserves your draft. Pressing Shift during a menu reveal leaves the animation running, and Shift-Tab reverses it from the current position.

Web tabs, switches, pickers and sliders [recover from busy frames](docs/research.md#web-input-after-a-long-task) using the original input time. A delayed slider release uses the remaining glide time. When a narrower layout hides the selected tab, keyboard users can still reach the other tabs without changing the open panel.

Web buttons keep their press and release timing when a busy frame delays input. The entire face of a glass link accepts taps. Arrow keys skip hidden tabs and picker choices in responsive layouts. Pages with several demos can [pause offscreen glass](docs/integration.md#pause-offscreen-web-demos) in JavaScript or React.

Web menus count time already spent holding a finger or pen during a busy frame. The trigger lifts from contact time and the row highlight skips motion that has already settled. See the [loaded touch comparison](docs/research.md#web-menu-input-under-load).

Light Ultra Thick backgrounds use the same revised live tint in Rust and Web. The [SwiftUI photo comparison](docs/research.md#photo-reversals-on-web-and-swiftui) covers the center and curved edges as the backdrop reverses direction.

Web controls [leave room for scroll indicators](ports/web/README.md#leave-room-for-scroll-indicators). Tables keep a wide drag target around a slim indicator. Filtering a grid restores the space freed by a disappearing scrollbar. Search keeps the full highlight on short lists and avoids floating keyboards. You can catch a moving segmented selection where it appears, and menus follow their buttons during scrolling and dismissal.

Web menus stay in view when the keyboard opens or the page zooms. Resizing during reveal keeps the menu moving from its current size. Compact tabs stay closer to Search as they fold into Back on Web and Rust.

Ultra Thin through Thick [soften moving stripes](docs/research.md#standard-material-stripes-and-transitions) more consistently. Ultra Thick retains its existing blur to preserve fine motion.

A [shallow checkout](README.md#contributing) now includes the inputs needed by the calibration workbench and active tests. [Restore older studies](docs/integration.md#recheck-the-archived-comparisons) individually when needed.

WebGPU now skips the unused area between [distant glass controls](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/live-bands/README.md) on changing backgrounds. The toolbar and dock kept identical pixels while their 2× glass snapshot shrank from 1,154,400 to 266,778 pixels. The full artwork stays visible.

Run [the fractional movement comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/shapes/fractional/README.md) to inspect the same default lens in SwiftUI, Metal and Windows. New [material checks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-bars/README.md) report individual stripes and color transitions.

On Mac, the [Metal scheduler](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/ordered-grace/README.md) waits one extra refresh before drawing a speculative copy of a pending input frame. An edit or confirmed skip can still proceed on the previous schedule.

[Web tabs and pickers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/dock-pressure/README.md) share one spring calculation while both axes move together. Throwing the lens or catching it mid-flight still lets the two axes settle independently.

[Desktop tables](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/table-columns/README.md) reuse fitted columns while scrolling or changing the selection. [Web tabs and pickers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/dock-pointer/README.md) keep their lettering in place as the mouse lens moves across a destination, avoiding repeated canvas uploads.

The [shared Metal and Direct3D planner](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/moving-rows/README.md) can update a moving row of lenses together. Individual controls still update independently.

[Windows glass](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/arm64/plan/README.md) now reuses draw plans and transfers fewer backdrop pixels. Moving backgrounds still refresh on every draw. Oversized corners and sheet edges retain enough pixels for refraction.

A [held menu command](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/touch-owner/README.md) keeps its highlight when a mouse clicks elsewhere. [Web Search](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/search-focus-loss/split/README.md) restores the tab row when a field becomes unavailable as the layout widens, preserving the draft and selection.

Touching a native stack or grid now [stops a smooth jump immediately](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/stack-reader/mac/README.md#stopping-on-touch-down). Keep dragging to pan. On the Web, a [held tab lens](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/dock-occlusion/motion/README.md) keeps its correct width and resistance when Reduce Motion changes.

[Windows contrast themes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-preferences/windows/display/README.md) now supply the background and text colors for all five standard materials. Disabling overlapped content switches them to opaque fills.

When a Web app replaces panels during a drag, [both panels](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-preferences/replacement/README.md) now reflect the current appearance and contrast immediately. Explicit app preferences stay in effect. In the [native material chart](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-preferences/windows/README.md), press A to follow the system or pin the current appearance. Press D to switch and pin it.

[Regular menus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/diffusion/README.md) soften fine background detail between commands. The Web Almanac title picker now uses the live glass shader over the calendar artwork. Changing a [parent menu](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/ownership/README.md) during a press disarms the old command, even if it returns before release.

The [Web inspector](docs/agent-protocol.md) checks opacity and magnification at each active thumb frame. Motion reports identify the first failing tick even when the saved screenshots miss it.

[Web materials](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-preferences/handoff/README.md) keep the current colors when the host stops drawing during a system preference change. Explicit app overrides still take precedence.

[Adaptive text in Rust](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/material-solver/README.md#repeated-colors-and-press-feedback) reuses the same material calculation across contrast checks. Repeating two colors still affects the mean brightness, while the contrast search needs to inspect each distinct color only once.

[Desktop menu captions and edges](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/palette/README.md) align more closely with SwiftUI at 2×. A selected command now [tints the facing edge](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/visibility/README.md) as its submenu opens. The tint follows the app accent and respects the refraction and saturation settings.

[Nested desktop menus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/retina/README.md) now keep the glass visible behind a parent command while you navigate its submenu. Opaque panels keep their solid highlights. If the pointer [reaches a branch during the reveal](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/hover/README.md) and stops, the next submenu opens when the row becomes visible. Pressing an invisible row still cannot activate it.

[Cloning a retained menu](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/menu-copy/README.md) now shares the command tree. Appending a row copies only the edited level. Fresh construction adds one allocation per list.

[Windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/status-windows/motion/README.md) and [Linux](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/status-linux/README.md) status menus show their commands immediately on activation. Linux also restores a status item when the tray watcher changes. For a provider change in Rust, call `extra.invalidate_commands(cx)` before updating the owner. A held command stays cancelled even if the same scanner returns before release.

[Web device commands](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/device-import/commands/README.md) now cancel pending activation when a provider changes during a callback. Arrow keys follow the live row order without scanning the whole panel. Selected labels and shortcuts now have 4.58∶1 contrast in both appearances. Set `--selected` and `--gl-command-ink` together to customize its contrast.

[Mac status menus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/status-mac/motion/README.md) now support dragging directly from a held status item onto a command. The detached menu shows its rows on the first visible frame. On [Web](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/status-web/motion/README.md), a held touch opens the panel on release and `invalidateCommands()` cancels stale device actions.

[Help buttons](docs/integration.md#add-links-and-labels) can now pair the glyph and pressed surface with a known toolbar color. Use `.opaque_backdrop(color)` to keep the question mark legible on bright toolbars in dark windows. On [Linux X11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/help-routing/motion/linux/README.md), holding Escape dismisses one nested Help panel per press.

[Desktop sheets](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/dispatch-replay/motion/README.md) slide in and can reverse while opening. Catch the moving handle to change heights or press Escape to cancel a drag. [Mac popovers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/help-routing/motion/README.md) and [Web Help](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/help-web/motion/README.md) can reopen during dismissal. These transitions respect Reduce Motion.

[Postcard on Windows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/share-windows/README.md) now has a repeatable local receiver test for successful shares and focus return.

On macOS, [Help buttons](docs/integration.md#add-links-and-labels) can open named topics in an indexed Help Book. The [Web frame example](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/status-web/bridge/README.md) lets cooperating frames dismiss a panel after the editor handles its own Escape shortcuts. The offline tab viewer fits wider fonts at 320 px.

With Reduce Motion on, pressing a tab while Search is selected now shows a stationary preview under your finger. Dragging moves it between destinations and cancelling restores Search. The [same interaction](site/scripts/test-search-reduced.mjs) works in both reading directions.

WebGL 2 reuses texture bindings and mipmap settings for repeated draws. WebGL 2 surfaces mounted with [`eager: true`](ports/web/README.md#reduce-shader-startup-work) can draw as soon as the shader is ready. Input, resizing and backdrop changes still take priority.

[Coastline](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-mobile/compact/dock/README.md) starts with a smaller WebGL 2 shader for tabs and buttons. Use `preferStandalone: "dock"` in [mountSurface](ports/web/README.md) to opt in. The renderer switches to the full program if a new layer needs it. The offline Search viewer and its JSON report now show opening and return colors separately, including any solid fallback.

[Web status panels](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/status-web/README.md#when-focus-leaves-and-returns-immediately) now close when focus briefly moves to a field in the embedding page on the same origin. Typing in that field keeps focus there. Closing and immediately reopening a panel cancels the earlier dismissal.

[Standard materials](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-finish/README.md) adjust live text opacity by thickness. Solid and increased-contrast palettes stay unchanged. [Sliders](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/slider-moves/README.md) resolve motion and value together. [Web tabs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/tab-lens/web-grip/README.md) now use the shared drag thresholds and keep a settled selection still during a slight finger movement.

A vertical swipe over a tab now cancels even when the last movement arrives with the lift. Small movements on a settled tab keep the contact position without waking the view. [Desktop drawing](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/path-scene/README.md) reuses solid rim geometry and stores a single copy of each path per scene. [Web capsules](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/surface-lifetime/README.md) keep their shape through layer replacement and restore the original corners when the last layer leaves.

[Concentric glass](docs/integration.md#match-a-child-to-its-container) now follows its nearest marked parent on every desktop. Wrap a padded container in `GlassCornerScope` and use `GlassShape::concentric_glass` for the child. On the Web, `concentricLayer` tracks moving wrappers and reattached controls without repeating observer registrations along an unchanged path.

**Breaking changes in 0.3.** The [control catalog](docs/controls.md) groups actions and variants under their controls. Use `GlassButton::new` in place of `GlassFieldClipboard::paste_button` and `GlassDocumentGroup::new_document_button`. Use `GlassCommandMenu::view()` or compose your own groups in place of `GlassCommandGroup::inspector` and `GlassCommandGroup::toolbar`. Capture commands now belong to the app. The Rust `import_from_devices` helper, its three device actions and the Web `importFromDevices` export have been removed. See [Lightbox on desktop](crates/glassloom/examples/lightbox/scene.rs) and [Lightbox on Web](site/src/lightbox.ts).

An empty clipboard leaves the selection and undo history intact. Search accepts standard editing shortcuts without an application Edit menu. Folio shares recent notes across views. Web toolbar actions and keyboard shortcuts now validate and invoke the same target, even when a selection changes during dispatch.

**Web import change.** Import `mountLibrary` from `library.mjs` and `mountLibrarySettings` from `library-settings.mjs` inside the versioned folder. The Preferences demo now lives in the site. Build a custom form with the [shared controls](ports/web/README.md#load-only-the-controls-a-page-uses). This removes three app-specific imports from `index.mjs`.

Catching a moving switch or picker now updates the glass on the first animation tick. Glass in motion, Shapes and Postcard use these same controls. Desktop tables reuse validated cursor and range positions during keyboard navigation. Large Web inspector queries collect the tree in a single browser pass.

Web [grids](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/lazy-grid/README.md) keep the active editor and draft visible as the number of rows or columns changes. [Adaptive layouts](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/adaptive-layout/README.md) skip unavailable focus targets and report nested scrolling in Web components. [Form subtitles](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/labeled/web/README.md) wrap below the label without pushing its editor down.

Cancelling an [image request](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/async-image/README.md) resolves the pending call even if the producer ignores its abort signal. The [keyboard ring](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/orbit/overlap/README.md) on a live tab dock stays stable as glass moves behind it.

When a [Web search](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/unavailable/README.md) finds a match while the recovery action has focus, focus returns to the search field. Large text in an empty result can scroll from the first line. See the [grid examples](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/grid/web/README.md) for aligning rows with different baselines.

Web [swipe buttons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/appearance/README.md) now have separate rounded faces and retain the full tap area. You can give the leading and trailing actions different widths. Pressing an exposed action takes focus immediately, with activation on click.

Catching a [returning row](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/interrupt/README.md) now keeps the committed action visible. A tap or vertical interruption followed by a nudge can no longer run the command a second time. [Short flicks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/contact/sweep/README.md) now respond to how far the finger travels across the row and how long the row has been moving.

The [headless inspector](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/inspection-motion/scan/README.md) reuses each frame’s geometry when comparing adjacent samples. Tracking 15 targets relative to a moving reference over 602 samples took 55–56% less analysis time in two runs on M2 Max.

[Web swipe rows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/contact/README.md) ease into motion across longer action trays and carry their speed through release. [Delayed moves](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/late-move/README.md) and [delayed lifts](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/late-lift/README.md) preserve the last painted position.

[Native toolbars](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/toolbar-idle/phase/README.md) now sample lift and tint together. [Headless traces](docs/agent-protocol.md#find-jumps-and-delayed-callbacks) can report backward steps and gradual drift in a requested direction.

[Keyboard focus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/focus/README.md) stays visible when switching back from touch. [Virtual pickers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/lazy-picker-handoff/README.md) ignore superseded jumps and protect the active option from disabled navigation.

[Headless inspection](docs/agent-protocol.md#keep-the-app-warm) reports how long the first submitted glass work took to finish. [Native toolbars](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/toolbar-idle/README.md) skip two clock reads when an action has settled.

[Glass buttons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/button-motion/rolloff/README.md) now soften the reflection as the rim curves and keep moving detail quieter along the light edge. Windows also expands the three pull-sheet samples during shader generation. [Metal](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/mip-views/README.md) skips unused blur levels when reusing deeper textures.

[Web folder trees](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/tree-handoff/README.md) keep the selected row visible under scaling. Starting Rename from a selection change leaves focus in the editor. [Headless motion traces](docs/agent-protocol.md#find-jumps-and-delayed-callbacks) can now flag delayed callbacks and large moves relative to a parent.

[Fast swipes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/paired/README.md) now carry motion through lift on Web rows with full swipe enabled. They keep the chosen action visible during the return. Return and clicks on exposed buttons ignore commands that changed while the row was open.

[Search suggestions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/search-handoff/README.md) keep their record when reordered. Arrow keys skip unavailable choices. Clearing Search respects a transfer to a new editor and leaves the surrounding form unsubmitted.

[Headless touch input](docs/agent-protocol.md#interrupt-a-swipe-with-a-second-finger) supports up to five simultaneous contacts in Chromium. Inspect each finger’s events, lift contacts in either order and check for stale callbacks after cancellation.

[Short moving rows on Metal](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/plan/dependencies/groups/compact/README.md) use less temporary storage when recalculating a transfer plan. In M2 Max tests, planning a moving pair took 18.8–19.6% less CPU time and a moving triple took 11.7–13.4% less.

**Changed touch default.** On Web rows that opt into [full swipe](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/full/README.md), touch now arms the action at 52.5% of the row after pickup. Pass `fullThreshold: 0.65` to retain the previous distance. The row resists extra travel and springs back after activation. A replacement callback cannot inherit the previous action’s swipe.

The [headless inspector](docs/agent-protocol.md#drive-a-touch-gesture) now supports timed strokes and individual touch events. Agents can see when a browser takes over scrolling and compare delivered motion with the row position.

[Modeless alerts](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/window-handoff/README.md) preserve cancellation and leave focus in a replacement editor. Window controls inside forms no longer submit them.

[Two separate Metal rows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/plan/dependencies/groups/rows/README.md) with equal numbers of lenses can retain both transfer plans. Alternating eight-button rows took 87% less CPU planning time at rest on M2 Max. Moving entire two- or three-button rows took up to 19.2% longer.

[Swipe rows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/speed/carry/README.md) now adapt to the width of the action tray. You can catch the row as it stretches past a stop. A short pause before lifting keeps the visible position. Agents can exercise all three tray widths in [Inbox](docs/agent-protocol.md#inspect-swipe-actions-in-inbox).

[Share dialogs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/share-handoff/README.md) ignore buttons from a dismissed draft. You can immediately open the next draft without losing its preview or submitting the surrounding form.

When the [first lens in a group moves](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/plan/dependencies/groups/lead/README.md), the renderer can reuse its transfer plan. Planning time fell 68.5–82.2% on an M2 Max with alternating group sizes. Moving entire groups took up to 1.5% longer.

[Web swipe rows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/speed/README.md) carry motion through release and keep the inner action’s color visible when you pull past the open stop. The same drag now follows the same path when the browser delivers several moves together.

[Calendar swipes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/calendar-handoff/README.md) cancel when you turn to scroll, change focus or use the keyboard. [Confirmation dialogs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/confirmation-handoff/README.md) keep destructive actions out of initial focus. Use `fallbackFocus` to choose where to continue if the launcher disappears.

[Metal and Direct3D 11](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/plan/dependencies/groups/README.md) retain transfer plans for two alternating glass group sizes. On an M2 Max, static pairs used 84–91% less planning time with the simulators stopped. Resizing the smallest pair took up to 6.2% longer. Windows timings remain open.

[Swipe actions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/swipe-motion/travel/README.md) open on short touch pulls, stretch at both stops and settle from a hold. Catch a moving row to continue dragging. Pulling through the closed position leaves the opposite action hidden. Custom springs and Reduce Motion remain available.

[Sheets and popovers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/modal-handoff/README.md) keep the editor you focused during dismissal. [Pull to refresh](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/refresh-handoff/README.md) handles Chromium touch input and cancels a pending refresh if the view disappears while clearing progress.

[Moving a single glass control](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/plan/dependencies/coverage/README.md) can reuse the existing transfer plan while its sampling bounds and paint dependencies stay fixed. In M2 Max benchmarks, planning time fell by 27.5–51.3% for groups of 3–32 lenses.

[Tabs and pickers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/selection-handoff/README.md) cancel held selections when focus moves. [Tablet Search](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/search-shadow/README.md) stays active inside closed Web components. [Navigation columns](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/column-focus/README.md) keep the next keystroke in the editor the app selected.

[Web tables](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/table-scroll/README.md) keep the insertion line aligned when rows scroll under a held pointer. Moving to the edge continues from the visible rows.

[Range and media sliders](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/slider-focus/README.md) cancel an interrupted seek if keyboard focus moves away during a drag. [Place Library menus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/library-shadow/README.md) keep keyboard and touch actions working inside nested Web components.

The [shared Metal and Direct3D 11 planner](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/plan/dependencies/prefix/README.md) skips redundant overlap checks. On the M2 Max, a mixed group of 24 used 16.4–16.6% less planning time. Moving one lens among 24 or 32 used 22.6–30.5% less. Three moving lenses took about 2% longer in two of three runs.

[Touch command bars](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-focus/adjacent/README.md) can use `touchPlacement: "avoid-overlap"` to keep neighboring buttons reachable. Field Notes opts in. The default follows SwiftUI’s menu placement.

[WebKit editors](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-focus/selection/README.md) keep the selection when Edit returns focus, so Cut and Copy work on partial ranges.

[Web gradients](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/web-gradients/projections/README.md) reuse rows and columns. At 1280 × 720, horizontal and vertical linear fills used 87.5–97.7% less CPU time in measurable comparisons. Radial results varied by browser.

[Native inspection](docs/agent-inspection.md#inspect-native-elements-and-hitboxes) accepts `--tree` on macOS. Save element bounds, clips, focus and hitboxes at each checkpoint and query mouse and scroll stacks offline.

[Web menus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-focus/switch/README.md) recheck the destination when focus returns to the editor. A switch cannot activate a menu that was disabled, hidden or moved out of the bar during dismissal.

[Full angular gradients](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/web-gradients/full/README.md) took 53–65% less CPU time at 1280 × 720. All 12,298,897 sampled pixels matched the previous renderer in each browser.

[Web menus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-focus/README.md) respect focus redirects when a menu closes. If restoring focus disables a command or opens another menu, the old command stays cancelled.

[Partial angular gradients](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/web-gradients/cost/README.md) reuse column coordinates and skip angle calculations in flat areas. The tested 1280 × 720 sweep used 41–48% less CPU time in three browsers.

[Metal animations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/animation/README.md) use the original frame’s presentation callback to avoid drawing an unchanged scene during startup. When every refresh brings a new scene, [the scheduler](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/receipts/README.md) skips redundant requests until the next repeated scene.

The [Mac inspector](docs/agent-inspection.md) can build hidden windows again after the animation changes. The Metal workflow now checks whether the inspector patches still apply.

[Tablet Search](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/search-focus-loss/README.md) restores the tabs when an app disables or hides the focused field. [Angular gradients on the Web](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/web-gradients/seam/README.md) now blend the two sides of the seam at low pixel densities, reducing flicker during rotation.

[Web segmented pickers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker/travel/README.md) now follow fast drags more closely and stretch the glass with movement while keeping touch targets fixed. [Tabs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/tab-focus/README.md) preserve focus when an app opens an editor and skip stale selection callbacks when the destination changes. [Linear, radial and angular gradients](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/gradients/README.md) now have representative comparisons across all four platforms, including [Web](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/web-gradients/README.md).

[Rust gradients](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/gradient-raster/README.md) redraw faster, especially horizontal and vertical fills. [Web segmented pickers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker/motion/README.md) skip repeated position and lift writes during holds and drags. The [motion inspector](docs/agent-protocol.md#measure-a-gesture) can replay three rapid taps and show the button and lens at each press, release and recoil.

[Desktop tables](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/table-order/README.md) now sort large lists and open folders faster. On Retina displays, [restoring a column](docs/integration.md#build-a-table) can split an odd point evenly across neighboring columns with `toggle_column_at_scale`.

[Web toolbars and docks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/web-bands/README.md) can move together over the same artwork while refreshing only the exposed strips. [Web switches](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/thumb-lift/rail/README.md) skip repeated rail updates. [Rust buttons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/button-lift/coefficients/README.md) reuse pressure calculations through a hold or rapid re-grip.

[Mac sidebars](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/sidebar-projection/README.md) now track the selected row while flattening the list. [Web buttons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/button-ownership/tint/README.md) stop requesting frames during a steady touch once the face settles. [Web steppers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/control-updates/README.md#space-after-a-stepper-touch) keep the first Space press after a cancelled touch in Chromium. Agents can [inspect each Metal submission](docs/agent-inspection.md#trace-a-metal-presentation) to distinguish skipped positions from late presentations.

[Moving glass](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/plan/motion/README.md) on Metal reuses the transfer plan when fractional travel leaves the sampled pixels and dependencies unchanged. [Web steppers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/stepper/work/README.md) reuse native decimal calculations during a hold and handle all capitalizations of `step="any"` consistently.

[Metal glass](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/plan/README.md) reuses sampling bounds while the background moves and still reads fresh pixels on each draw. [Desktop tabs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/tab-lens/pressure/README.md) share spring coefficients across their layers. [Web switches and media sliders](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/thumb-lift/README.md) skip repeated lift updates while a raised thumb moves.

The [compact Linux calendar](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/date-picker/README.md) now rounds shared column boundaries for weekdays, day buttons and their tap areas. This brings Friday’s selection marker back into alignment at 1× on X11 and Wayland.

[Phone sheets](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/touch-scale/README.md) can now meet the screen edges at their largest height with `expandToEdges: true`. Releasing a short pull keeps focus on the grip in WebKit. Scaled switches track the actual drag distance.

The [Web inspector](docs/agent-protocol.md#inspect-a-native-modal) respects modal focus and stops suggesting actions on blocked controls. [Point queries](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/target-lookup/README.md#skipping-private-ids) skip unrelated page IDs while preserving the browser's hit stack.

[Web sheets](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/sheet-parity/README.md) now keep tablet detents 20 px above the lower edge by default. Set `--gl-sheet-extent: 640px` to keep the centred presentation area. [Segmented pickers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker-parity/README.md) preserve the resting selection until release with Reduce Motion. [Flat tabs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/tabview/README.md) keep steady text and rectangular corners during a pointer selection. Disabled Mac sliders use a [neutral thumb and track](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/slider-desktop/README.md).

The [Web inspector](docs/agent-protocol.md#inspect-how-glass-is-grouped) reports nested surfaces, moving selections and mismatched corner insets. Use [foreground protection](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/luminance-split/README.md) for labels spanning light and dark artwork. The [Linux text comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/text/README.md) shows how an application can choose a closer fallback font.

[Desktop steppers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/stepper-relocation/README.md) cancel a hold when the arrows move. A late release cannot restart repeat. [Disabling the control](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/stepper-disable/README.md) also blocks further edits, even during a hold. Stationary controls [reuse arrow paths](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/stepper-arrows/README.md) and skip invisible fills. The [native inspector](docs/agent-inspection.md#query-a-saved-native-frame) can now summarize lens movement, size changes and renderer peaks from a saved report with `--profile`.

[Shared segmented pickers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker-native/README.md#catching-a-moving-capsule) now follow the grip when a returning capsule is caught over a divider. [Picker and toolbar motion](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/pair-motion/README.md) skips redundant clock reads for repeated destinations and unused spring calculations during direct placement and Reduce Motion.

[Web menus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/menu/shadow/README.md) ignore late touch releases after cancellation. A completed drag still blocks the extra browser click.

On wide Web layouts, [disabling Search during an edit](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/disabled-exit/README.md) now lets you leave the field by tapping outside or tabbing away. The query stays intact and the destinations become available again.

The new [desktop text styles](docs/integration.md#choose-a-text-style) share sizes, weights and line heights across labels and containers. Web sheets, alerts, menus and document controls respond to larger text, including Dynamic Type on iPhone and iPad. Wrapped picker labels stay readable during a press. The [typography audit](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/typography/README.md) also covers sidebar contrast, Aperture settings and documentation search.

Linux keeps fractional line heights when wrapping scaled text. Web [calendars](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/typography/calendar/README.md) fit localized dates and [tables](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/typography/table/README.md) keep the active editor in view when text grows. Aperture labels stay readable over more of the [sampled wave footage](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/typography/aperture/motion/README.md).

[Desktop tables](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/table-snapshots/README.md) reuse selected and expanded row IDs during drags. On Mac, resizing a column also keeps the existing accessibility selection when the rows are unchanged. [Web inspector probes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/target-lookup/README.md) resolve named controls without rebuilding a full element map on every action.

[Web calendars](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/calendar/README.md) now update only the affected dates and navigation buttons when moving within a month. Compact Thai date labels fit in Linux Firefox. [Desktop editors](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/text-cells/README.md) reuse glyph positions when reporting character bounds to accessibility tools.

On Mac, [moving circles](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/radial/README.md) copy less of the backdrop. The 4K input latency check remains open. With a stationary lens, [Aperture](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/aperture/README.md) follows the movie frame rate between animations.

The [Aperture browser app](docs/aperture.md) now uses the same glass capsule and drag motion for scenes, materials and shapes. Web apps can opt in with the [picker dock option](ports/web/README.md#match-a-value-picker-to-a-tab-bar). The shared renderer keeps strong refraction at the edge of large clear lenses and tapers it toward the center. See the [iPhone and iPad comparisons with SwiftUI](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/aperture/swiftui-27/README.md).

### Added

- [Read a native replay](docs/agent-inspection.md#query-a-saved-native-frame) with `--timeline` to inspect every checkpoint, including callback order and exact pointer matches within rapid input. A new toggle button scene covers the extended touch target.

- [Adaptive glass](docs/integration.md#make-controls-follow-the-background) can switch the material and foreground together as content moves behind controls. It is opt-in through `setAdaptiveMaterial(true)` on the Web or `GlassAdaptiveMaterial::Enabled.apply(cx)` in Rust. Aperture includes an Adaptive glass switch in Lens settings.

- The [iPhone and iPad replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refresh/mobile.md) tests Aperture, WebGL recovery and opaque input with XCTest. It saves portrait and landscape frames on request.
- Rust pickers can place custom content on an existing plate with `GlassSegmentedPicker::on_shared_surface`. Web pickers accept `foreground: "dom"` to keep photos and icons visible during a drag.

- [Aperture](docs/aperture.md) lets you drag a glass lens over three scenes, interrupt its motion and switch shapes or materials on macOS, Windows, Linux and the Web. Compare refraction against a grid or [replay the same gesture headlessly](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/aperture/README.md#web-and-mobile). The Web app also runs from a single offline HTML file.

- [Windows ARM64 desktop builds](ports/windows/arm64.md) include the GPUI shaders and per-monitor DPI manifest. The [live D3D11 probe](ports/windows/live-window.md) compares rendered and presented pixels across resizes, clipping, overlapping lenses and device recreation. The [Edge harness](ports/windows/edge/README.md) can replay touch, cancellation and drag reversal at four scales.

- [Portable Windows D3D11 tests](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/arm64/README.md) run the real renderer on an ARM64 guest without GPUI or a guest toolchain. The [Edge check](ports/windows/edge/README.md) verifies a packaged Web build on a signed-in Windows desktop, including automatic text contrast and the Search transition.

- [Headless control for coding agents](docs/agent-protocol.md) on Web. Inspect element bounds, diagnose blocked taps, drive a synthetic app over standard input and keep one browser open across edits. Review snapshots and hit stacks offline.
- [Motion comparisons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/inspection/matrix/README.md) for five player gestures across three backgrounds at 60 and 120 virtual Hz. Web consumers can trace their own elements during a Playwright action. [Native replay queries](docs/agent-inspection.md#query-a-saved-native-frame) expose recorded Mac lenses, callbacks, focus and pixel probes.

- The [WebKit startup viewer](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-mobile/compact/parallel/README.md) compares iPhone and iPad Search screenshots offline. Agents can export timing, pixel and control differences as JSON. Use `--matched` to require consistent response delays and verify cache reuse on both devices.

- The [iPad Search viewer](docs/agent-inspection.md#diagnose-a-delayed-search-lens) shows how much time elapsed from a press or lift to WebKit input, drawing, observed completion and the first visible change. Agents can read the same values offline.

- An [offline iPad timing viewer](docs/agent-inspection.md#diagnose-a-delayed-search-lens) compares each SwiftUI frame with Web lens bounds. Jump to the largest early difference, step through release, and compare timings from touch receipt and first visible change.
- [Tablet Search reports](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/landing/early.md#locate-the-largest-difference-in-a-replay) identify each peak center and width difference by SwiftUI frame, inferred press and lift times, and direction. The comparison covers the opaque control and submitted WebGPU and WebGL 2 lenses.
- The [offline Search viewer](docs/agent-inspection.md#diagnose-a-delayed-search-lens) compares SwiftUI and WebKit on an iPad simulator at measured times around lift.

- The [offline device replay](docs/integration.md#test-on-a-phone-or-another-computer) tests layer order, scaling, recovery and a solid slider in one local HTML file.

- [`GlassNavigationPressure`](docs/integration.md#drive-search-from-a-rust-view) gives Rust hosts the touch response of Search, Back and Close on the Web. Standalone Web navigation buttons can opt in with `navigation: true`.

- [`GlassTabDrag`](docs/integration.md#drive-search-from-a-rust-view) brings the native tab lens to custom Rust rows. Estuary now previews a drag, supports reversal and switches pages on release.
- Web and React can opt into [`foregroundHistory`](ports/web/README.md#adapt-text-to-the-glass) to restore measured text colors and backings when the same artwork returns.

- [Estuary](docs/integration.md#drive-search-from-a-rust-view) demonstrates compact and wide Search in a GPUI photo library. `GlassTabSearch::frame` schedules redraws during motion and honors Reduce Motion.
- [`GlassTabSearch`](docs/integration.md#drive-search-from-a-rust-view) gives Rust views the compact Search dock and wide toolbar motion. The host draws the controls and owns the query, focus and keyboard. A shared Rust and Web replay checks interrupted transitions in both reading directions.
- [Coastline and `mountTabSearch`](docs/integration.md#expand-search-from-the-tab-bar) for the Web. Fold the tabs into the previous destination, expand the search field or move it to the edge of a tablet toolbar. The same input keeps its text when the keyboard closes.
- [Desktop tab motion](docs/integration.md#tune-the-tab-lens) can follow the input device or use an explicit touch or pointer response. Compare `--touch-motion` and `--pointer-motion` in Atlas.
- [Glass Studio](docs/integration.md#morph-a-glass-outline) and the [Web demo](examples/morph/README.md) keep a moving lens under your grip when the shape changes. Use `GlassMorph` or `createGlassMorph` for an interruptible transition with a shared width, height and radius response. Reduce Motion lands on the destination immediately.
- The [Mac inspector](docs/agent-inspection.md#inspect-glass-studio) now grabs the capsule while a shape change is pending. The [simulator replay](reference/web-editor/README.md) tests the shipped Web editor with the iPhone and iPad keyboards, rotation, solid controls and one-step undo.
- The [0.3 Cargo package](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/integration/0.3/packaged/README.md) includes 13 runnable examples. Estuary, Glass Studio, Fieldwork and Lightbox share the packaged photos. JPEG decoding is enabled for the examples only.
- [Moving Regular circles on Metal](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/travel/README.md) can share more backdrop copies. With 24 circles on an M2 Max, GPU time for the first displayed frames fell 26% at 1080p and 23% at 4K. Input latency still exceeded both refresh budgets.
- [Inspect an installed starter](docs/agent-inspection.md#inspect-an-installed-starter) on macOS with `--starter-src`. Watch Glass Studio and Library edits, including photo replacements, without copying files back into the development checkout.
- [Immediate-close comparisons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/library-settings-return/fast-close/README.md) check profile updates and keyboard focus across resized Library windows. The Settings form now follows SwiftUI’s row spacing.
- [Web Settings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/library-return.md) cancels a drag on Escape and keeps new edits when you reopen immediately. Opening search in the standalone and React editors preserves your draft, selection and undo.
- [Toolbar buttons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/buttons/toolbar/README.md) preserve lift and tint on taps that begin and end between paints.
- Metal waits briefly for a pending presentation before redrawing an unchanged scene. [Matched launches](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/idle-launch/README.md) needed 45% fewer draws before input. Active presentation latency remains above budget.

- [Ubuntu ARM64 in UTM](docs/integration.md#ubuntu-arm64-in-utm) with Mesa lavapipe is the 0.3 Linux validation target, alongside Windows 11 ARM64 in UTM for Windows. The launcher selects CPU Vulkan for a single command. Compare scripted gestures across Wayland and XWayland and check switch and slider behavior with AT-SPI.

- The Web media slider now paints its thumb at the measured [SwiftUI endpoint centers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/catalog/0.3/limits/README.md). This fixes a half-pixel offset in both reading directions on the tested touch layouts.
- Glass Studio can replay the filmed lens drag on macOS, X11 and Wayland. A [Metal comparison](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/studio/README.md) checks hidden and visible frames at the same size. The Web inspector can resize the viewport during a touch scroll.
- After ordered Metal input, a single idle refresh helped preserve the first movement after a pause. The [paired test](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/idle/ordered/README.md) measured 2.5% more total GPU time.
- [Native macOS inspection](docs/agent-inspection.md#inspect-native-controls-on-macos) for coding agents. 455 scenarios across sixteen scenes report callbacks, lens bounds, changed regions and PNGs. The new `suite` command runs up to four scenarios in parallel from one verified build. Replay keys, pointer input, wheel scrolling and simulated contacts, including interrupted drags. The hidden Metal window leaves the foreground app in focus. [Interrupted tab drags](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/tab-ownership/README.md) keep the original device in control and reject lifts over a covered tab or after another mouse press.
- [Relative thumb pickup](docs/integration.md#add-a-glass-slider) for continuous desktop sliders. Use `.touch_pickup(true)` to preserve where the finger grabbed the thumb, take up small movements and ease through the original value on reversal. Combine it with momentum or use it alone.
- [Touch momentum for continuous sliders](docs/integration.md#add-a-glass-slider) with `.touch_momentum(true)`. A slow release settles back at lift. A quick release carries the value forward. The [timeline fixture](docs/agent-inspection.md#inspect-native-controls-on-macos) checks the binding, editing callbacks and thumb pixels during interrupted and completed gestures.
- [Headless Web inspection](docs/agent-inspection.md) in the development checkout. Agents can replay 25 interactions across nine scenes, inspect state and PNGs, and follow edits with a persistent watcher. The player samples slider, switch and button motion at 60 or 120 Hz on a virtual clock. WebGPU inspection supports an opt-in hardware adapter. [Scroll and tab replays](docs/agent-inspection.md#inspect-scrolling-and-grouped-tabs) check rendered pixels, input routing and the browser accessibility tree.
- The installer can create [14 standalone Rust apps](docs/integration.md#choose-a-desktop-starter) for macOS, Windows and Linux. New choices include Estuary, Glass Studio, Library, Lightbox and Fieldwork. Use [`--export-bins`](docs/integration.md#build-and-export-all-starters) to keep each executable for testing.
- [Pull sheets and color separation](docs/integration.md#calibrate-a-shared-glass-profile) on desktop and Web. Use `GlassSurface::pull_sheet` or the Web material role `"pull-sheet"` for a moving sheet. [Share one calibration file](docs/integration.md#share-a-glass-profile-between-rust-and-web) across both implementations.
- Web sliders can [coast after a finger drag](ports/web/README.md#let-a-slider-coast-after-lift). Opt in with `touch.momentum` on a media timeline or `touchMomentum` on a continuous touch slider. On tablets, `touch.dragThreshold: "delivered"` can start the drag earlier when the browser groups moves. With delivered sampling, [late input recovery](ports/web/README.md#recover-delayed-touch-input) can skip an expired gesture or finish a delayed drag without replaying its animation. Precise seeking stays the default.
- [Orbit](site/orbit/README.md) brings the film’s player to an offline HTML file. Drag the sleeve, scrub three tracks and compare the same artwork with a native SwiftUI reference.
- [Touch menus](docs/integration.md#add-a-glass-menu) open from the button or contact point. Desktop apps can set `GlassMenuSurface::reveal_duration`. On Web, hold a toolbar or command button to lift it and slide to a visible choice. Dismissing a touch menu midway reverses its outline. Arrow keys reveal the focused command immediately.
- Desktop and Web tabs magnify the moving selection and preserve its shape through touch reversals. Configure [desktop sweep strength](docs/integration.md#tune-the-tab-lens) with `GlassTabElasticity::sweep`. [Web tab springs](ports/web/README.md#magnify-labels-under-a-moving-tab) independently control travel, resizing across unequal labels and the outline settling after a switch. The current destination stays visible until release.
- [Sample and retarget a spring](docs/integration.md#retarget-a-custom-spring) with `GlassSpring` on desktop or `createSpring` on Web. Both expose position and velocity.
- Active Web editors [start with a smaller WebGPU or WebGL 2 shader](ports/web/README.md#reduce-shader-startup-work). Volume, Field Notes and the React hook omit group, button and inactive shading before compilation. Mixed layouts switch to the full shader without another download.
- The GPU check identifies a stalled WebGPU step and lets you run the check again without reopening the file.
- Volume and Field Notes can retry glass without reloading the page. The [Web and React APIs](ports/web/README.md#renderer-selection-and-recovery) expose `canRetry`, `retry()` and a configurable startup deadline. A stalled WebGPU adapter can fall back to WebGL 2.
- The development Web ZIP includes an optional [React 19 starter](ports/web/README.md#try-the-react-editor) with a typed sidebar, precision field, responsive layout and a separate hook for approved artwork. [#25](https://github.com/cloakyard/glassloom/issues/25)
- Opt into [adaptive labels on Web and React](ports/web/README.md#adapt-text-to-the-glass) with `adaptiveForeground`. Short `gl-legible` spans now detect narrow details and add a backing where needed. Disabling restores the latest host styles.
- [Desktop labels](docs/integration.md#choose-label-contrast-on-desktop) accept a single background color with `with_foreground_over` or several with `with_foreground_over_samples`. Both can raise a partial content backing to improve contrast.
- Configure [editor breakpoints, sizing, colors and tab motion](ports/web/README.md#configure-an-editor) per Web editor. Desktop toolbar pairs accept [shared spring settings](docs/integration.md#animate-the-gap). Existing defaults are unchanged.
- Desktop text, secure, multiline and search fields support [custom placeholder colors and an optional focus ring](docs/integration.md#style-a-field-inside-a-card). Both can change during an edit. Existing defaults are unchanged. [#26](https://github.com/cloakyard/glassloom/issues/26)
- The Web frame study measures 1, 8 and 24 controls at 1080p and 4K. Run it with [the editor benchmark](docs/integration.md#measure-frame-times).
- Web and React editors can call [`invalidateLayout()`](ports/web/README.md#reuse-an-unchanged-backdrop) to remeasure moving panels without redrawing unchanged keyed glass.
- Web surfaces release frame textures when the tab is hidden. Use `surface.setSuspended(true)` to pause a covered panel and `false` to resume it.
- Field Notes can run from a [single HTML file](ports/web/README.md#take-the-demos-offline). The optional Device check switches between Auto and WebGL 2 on the same draft. Apps can skip WebGPU requests by passing `webgpu: false` to `mountSurface`.
- The offline toolbar demo supports grouped commands, mirrored layouts and cancelling a resize with Escape. Its slider fits the available space and announces the width in pixels.
- Web apps can set `increaseContrast: true` on a surface. The calibration page compares both contrast settings with SwiftUI and measures the curved shoulders separately.
- The Web package includes a searchable icon sidebar and a Field Notes example. Adaptive tabs, a responsive inspector and precision fields are in preview.
- Web apps can call `surface.setBackdrop(null)` to revoke artwork and `clear()` on the image loader to drop a pending or decoded photo. Field Notes demonstrates switching local backgrounds.
- The Web sidebar can disable tools while search is open. Precision fields support arrow keys and optional deferred commits on blur.

### Fixed

- Web segmented pickers keep the raised glass and its labels aligned when a parent scales the control, including during a drag or reversal.
- In Web menu bars, Left and Right skip unavailable menus and keep the current menu open if it is the only choice. Up opens the menu at its last enabled command.
- Web sliders keep an off-center grip when a parent scales the track. Tall Web menus now fold back toward their trigger as the labels fade.
- Layers sharing a Web element keep their own foreground and glass appearance in sync when adaptive material is enabled.
- Standard materials skip unnecessary blur samples and copy less of the backdrop at full tint or zero blur. Metal and Direct3D 11 can share the copy across nearby independent plates. [Metal and Web measurements](docs/research.md#standard-material-sampling-cost) cover both settings.
- Web switches, pickers and media sliders lift their glass on the first moving frame when you turn off Reduce Motion during a hold.
- Web materials honor changes to `protectText` while drawing is suspended or the backdrop is unavailable.
- Rounded table rows and the ring around today’s date stay stable when Chromium repaints them.
- Web switches and media sliders now follow the finger when a control and its surroundings use different text directions. Mirroring a rail during a drag cancels the preview.
- Calling `search.close()` keeps focus on a visible tab or another editor, even inside a shadow root. After a plain blur, focus returns to Search.
- [Web menus](docs/research.md#web-menu-return-timing) retain more width as they fold back into the button. A quick reversal stretches the menu toward the button before it settles.

- [Switches, checkboxes and toggle buttons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/queued-toggles/README.md) keep rapid requests in order across mouse, touch and keyboard input, even before the host redraws.
- [Web command menus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/menu/shadow/README.md) inside open, closed and nested shadow roots stay open on touch and invoke the keyboard-selected item.

- [Search](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/search-refocus/README.md) in Rust and Web keeps moving smoothly if focus returns while the software keyboard is disappearing.
- [Native tabs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/tab-edges/README.md) accept touch along the visible edge and keep the original drag in control when a second device taps another tab. The raised lens stays centered on the label when the host leaves enough room.
- [Web sheets](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/sheet-web/README.md) follow the finger when grabbed during opening and restore their selected height when the viewport grows again.
- [Web collections](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/collection-scroll/README.md) preserve drafts and selections in cells that stay visible during scrolling. A large leading inset no longer mounts offscreen cells.
- [Rapid picker clicks](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker-queued/README.md) respect the last requested selection before the window repaints. A second press stays visible when the first choice appears.
- [Tablet tabs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/dock-feedback/vertical/README.md) refresh their highlight when a held finger leaves the row vertically or returns at the same horizontal position.
- [WebGL 2](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/scene-work/README.md) uses fewer copies to draw overlapping glass on high-density canvases. Recovery under memory pressure keeps the original 128 px tile.
- [Adaptive glass](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/adaptive-reuse/README.md) reuses measurements for stationary controls on unchanged artwork and samples identical text rectangles once per transfer.
- [Aperture’s three selectors](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/aperture/swiftui-27/turns/README.md) share the iPad scene bar’s 44 px height and 36 px selection. Touch targets retain the full height and WebKit reports separate bounds for each tab.
- [Native pickers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/picker-native/README.md) cancel a press if its source or destination changes. Dragging back to the pickup point returns the capsule to its original position.
- [Web sliders](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/slider-web/README.md) discard a pending seek when a player loads a replacement track and skip redundant style updates during playback.
- [Adaptive labels](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/adaptive-motion/README.md) can follow changing artwork while a GPU reading is in flight. Enable adaptive material and foreground together and apply `gl-legible` to the text.
- [Menus on Mac](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-native/README.md) cancel a held command when its row is replaced or disabled. [Web menus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/menu-web/README.md) reject touches that start on invisible rows and ignore commands retained from an earlier opening.
- [Tablet Search](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/dismissal/README.md) keeps the keyboard dismissed during a return tap while other destinations remain available. Search skips redundant style and hit-target writes during motion.
- [Grouped controls on Mac](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/group/README.md) return to their original accessibility order when conditional children reappear.
- [Web Search](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/routing/README.md) keeps taps on the moving editor. Hidden commands no longer dismiss it, and Escape cancels a held Back or Close press.
- [Library Settings](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/settings/README.md) keeps keyboard traversal inside the dialog, ignores repeated Return on open and close, and restores the committed Profile after an interrupted composition.
- [Mac context menus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/row-actions/README.md#mac-menu-commands) accept accessibility focus on individual commands and reject actions from an earlier opening.
- [Display scale changes](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/native-press/README.md#wayland-output-scale-during-a-press) preserve presses when pixel rounding shifts a control’s edges.
- [Rust buttons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/button-lift/README.md) skip redundant lift calculations during a sustained press while preserving the motion on release.
- [Buttons, checkboxes and pickers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/native-press/README.md) stop tracking a press when layout moves the control. [Web buttons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/button-ownership/README.md) discard stale releases and submit once when Return is held.
- [Library row actions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/row-actions/README.md) use the shared touch reveal and ignore callbacks from a closed prompt. Mac alerts and destructive confirmations expose their title and message to accessibility clients.
- [Previous and Next](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/toolbar/README.md) share the library toolbar's glass surface, with separate action targets and a neutral gap.

- [Rust sliders and switches](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/range-feedback/README.md) lower their lenses when a host moves during a press. A late switch release can no longer toggle a relocated control or reclaim focus after a transfer.
- [Web media sliders and switches](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/control-updates/README.md) redraw after native defaults change. Steppers retain valid taps across repeated host writes and sliders discard releases from an old range.
- [Web trees](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/collections/README.md) keep a moved or replacement row visible and leave the SwiftUI end inset in short viewports.

- Mac accessibility clients can now read and select named items in a flat tab bar. An item keeps its identity when reordered and stops accepting presses when removed.
- Unavailable Web tabs now dim consistently in the page and the glass lens. Repeating the same attribute value preserves the active drag. Holding Return after a focus change no longer activates the next tab.
- Pressing Space while dragging a Rust segmented picker cancels its preview. Lifting no longer commits a second choice.
- Web steppers now match the iPhone and iPad control proportions, retain generous hit targets and keep the keyboard ring visible at a range limit. Mouse presses clear the ring.
- Web navigation links now use Glassloom buttons. Holding Return no longer opens a second destination as focus changes.
- Web pickers reject stale keyboard activations when a choice becomes unavailable and redraw disabled labels in the lens. Mac picker labels now align more closely with SwiftUI.
- Grouped forms scroll the focused editor into view when a stacked row is taller than the pane. Page Up still lets you scroll away.

- Web dialogs and menus ignore held Return after focus moves. A disabled Web link releases focus immediately. Pointer resizing keeps keyboard focus available without flashing the splitter ring.
- The stack example matches SwiftUI’s 57 pt row spacing. The Web layout example keeps keyboard focus visible over all three overlapping colors.

- [Aperture](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/refresh/README.md) now keeps the glass and lens position on the same Web animation callback. Each picker has one Tab stop and cancels a pending selection on Escape.
- Web Search and tab controls respect canceled input and unavailable choices. The mobile site menu opens without pushing the page down.

- [Context menu](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/context-interruptions/README.md) commands now disarm on interrupted pointer input, and focus transfer closes the menu on the same frame. Web touch releases no longer trigger an exposed control when a switch, segmented picker or slider removes itself.

- Pressing an unseen command during a [native menu reveal](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/menu-reveal/README.md) no longer activates it on release. Sliding from the opener to a visible command still works. [Web menus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/menu/README.md#pressing-before-a-command-appears) also ignore delayed clicks from a held touch and prevent a held Return from reopening the menu.
- The [Web tab lens](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/landing/early.md#starting-a-drag-after-holding-still) responds on the first animation callback when a drag starts or reverses after a stationary hold.

- A [split divider](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/split-focus/README.md) returns to its committed size when focus moves away during a drag. A tap with slight movement can focus the divider without resizing it or interrupting a mouse drag.
- In [Web Search](site/scripts/test-search-modality.mjs), holding Return after submission leaves the result open. Releasing a finger after keyboard navigation no longer activates the control that replaced the original button. Escape also works after an unfinished text composition loses focus.

- [Web overlays](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/presented/repair/README.md) restore just the affected artwork when the lower glass changes over a cached backdrop. The phone and tablet replays transferred about half as many background pixels.
- A [held tab](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/tab-focus/README.md) returns to the selected position when focus moves or a navigation key takes over. Releasing the finger or mouse no longer changes pages after cancellation.
- Web menus [ignore taps on invisible commands](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/menu/README.md#presses-on-hidden-commands) while opening. Long menus still scroll.

- [Phone Search](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/dark-contrast/phone/README.md) keeps selected labels, placeholders and held buttons legible over a wider range of artwork.
- WebGL stages [changed artwork](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/presented/pipeline/README.md#renderer-checks) before drawing glass. Live sources keep their draw order. This removes mid-draw transfers for cached labels and icons.

- A raised Web tab [shows the artwork behind the overhanging end](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/presented/caps/README.md) while the other end continues to refract the bar. The iPad viewer compares the same titles and backdrop in both appearances with `--caps`.
- Coastline’s dark tablet bar [keeps selected text more legible over bright backgrounds](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/dark-contrast/README.md). The lowest measured contrast rose from 3.10 to 4.61 across seven backgrounds.

- [Sliders](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/slider-focus/README.md) ignore late movement and release after keyboard focus moves. An interrupted touch drag restores its starting value once. The new control keeps focus even if the finger lifts before the next paint.
- [Buttons, checkboxes, switches, segmented pickers and steppers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/focus-transfer/README.md) cancel a pending press when keyboard focus moves, including a release before the next paint. The newly focused control still responds to Space.
- [Web Search](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/modality/README.md#keyboard-selection-and-input-methods) leaves reserved keys and input method composition alone. Choosing a Coastline result by keyboard returns focus to the search field.

- Tablet labels [return to their resting resolution earlier](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/clock/presented/recovery/README.md) after a quick tap. The bar and selection continue to move on their existing springs.

- A held Web tab [no longer pulls a dark stripe](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/presented/rim/README.md) through the upper and lower rim while the lens sits close to the bar. The offline iPad viewer can zoom in on both edges and report changes between rows.
- [Native steppers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/stepper/README.md) stop on Escape or focus transfer, clear the highlight on the first transfer frame and preserve a drag across unrelated releases. The new `native/stepper` scene covers both arrows and the repeat timer.
- Rapid tablet presses [reuse label textures](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/ink/README.md) while the bar settles. The renderer can keep one extra texture of up to 256 KiB during motion and releases it at rest.

- [Wide Web tab bars](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/clock/presented/README.md) sharpen the labels when the bar stops stretching. The selection can finish its return without changing neighboring titles in the last frame.
- [Native buttons, checkboxes, sliders, switches and pickers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/control-interruptions/README.md) discard interrupted presses. Lifting after a keyboard action can no longer overwrite the selection or trigger the same button twice.
- On a restored WebGL 2 context, Glassloom [rebuilds the shader programs once](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/orbit-webkit/recovery/transient.md) if setup reports `INVALID_VALUE`. This recovered three resize failures in the iPhone simulator. Repeated failures still leave usable opaque controls.
- [Native buttons, checkboxes, pickers, sliders and switches](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/control-ownership/README.md) keep a held mouse edit when a finger taps the control or elsewhere. A delayed tap release can no longer fire the action or drop the edit.
- [WebGL 2 overlays](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/orbit-webkit/recovery/README.md) reuse the snapshot on a low-memory retry. A driver that rejects the direct copy can still use a separate texture. Orbit requested 42.1% fewer texture bytes on the iPhone simulator and 42.7% fewer on iPad during the first 1× recovery draw.
- [Browser replays](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/hardware/coast/README.md#replaying-a-tap-after-garbage-collection) keep the same document clock when WebKit collects unused objects. The startup test checks the programs each example needs before drawing.
- [Flat and grouped tabs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/tab-ownership/README.md) keep the original input device in control and reject stale or obscured releases.
- [Web controls](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/controls/panels/README.md#keyboard-interruptions) discard interrupted Space presses before a switch, stepper, swipe row or sortable header can activate.
- [Web tabs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/hardware/coast/README.md) wake their glass on the first pressure frame even on the current tab. Coastline now uploads only the sampled part of its opaque landscape. The [offline Search viewer](docs/agent-inspection.md#diagnose-a-delayed-search-lens) also compares the first 235 ms of a press.

- [Wide Web tab bars](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/drag/presented/README.md) no longer send a second Search icon across the bar after a tab selection.
- [Switches, sliders and segmented pickers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/controls/panels/README.md) discard stale presses when a panel closes and reopens. WebKit can press a focused switch again.

- A [menu trigger](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/menu/README.md#releasing-during-the-reveal) stays raised through early release and gives way smoothly even if WebKit delays the hold timer.
- [Library and pane shortcuts](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/inspection/composition/README.md) now wait for text composition to finish. Unconfirmed search text preserves the active selection and Escape stays with the input method.

- On wide Web tab bars, the lens now contracts during a hold and carries momentum through a drag, reversal or release. [Compare eight iPad Search turns](docs/agent-inspection.md#diagnose-a-delayed-search-lens) offline with recorded touch positions, SwiftUI frames and the Web lens before and after the change.
- [Web menu buttons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/menu/README.md#held-trigger-and-slide) keep their pressed size as a slide opens the menu. A stationary hold reveals the menu after 200 ms.

- [Touch menus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/menu/README.md#return-from-a-settled-menu) keep more height when collapsing into an elongated button, including after a quick slide. Press again during the return to reopen from the visible shape.
- [Search, Back and Close](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/onset/README.md) respond earlier under a finger. Rust and Web carry the same pressure and velocity through early release.
- A [tab switch](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/desktop/ordinary/README.md#release-between-frames) now samples the moving rim at lift. Missing the preceding paint no longer changes its return.

- On wide Web and React docks, a [quick touch switch](docs/integration.md#tune-web-tab-motion) keeps stretching after release and compresses before settling. A small finger movement no longer cancels the rebound. Changing direction, disabling the tab or navigating by keyboard clears the old motion.
- Cancelling a held [Rust tab](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/desktop/README.md#stationary-cancellation) stops the lens at rest on its first return. After a one-second hold, the standard bar requests 9 more frames at 60 Hz, down from 41.

- On tablets the [selection lens](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/README.md) now lifts from Search and uses the current pressure when painting. A keyboard action during a hold keeps control after the finger lifts. On the Web, [long tab switches](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/tablet/hold/README.md#width-during-a-hold) now stay narrower during travel and expand on arrival without shifting the center.
- Search recovers a [missed Space activation](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/modality/README.md) after touch in Chromium. A delayed click from the same contact cannot reopen the field.

- [Submenu commands](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/menu/README.md#submenu-interruptions) no longer fire from an earlier press after a keyboard handoff, layout reversal or resize.
- [Compact Search](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/README.md#back-before-editing) now distinguishes Back before editing from Close with a keyboard. The returning rail inherits the button’s lift without expanding the tab targets.

- Compact Search keeps the query clear of returning tabs. Close travels toward the magnifier and releases its keyboard offset gradually on Web and in Rust. Coastline shows a read-only dock while the app loads.
- [Adaptive text on WebGL 2](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/luminance/web/README.md#moving-a-label-over-fixed-glass) can update during continuous label motion. A light-to-dark crossing can still lag by a frame.
- [Web Search](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/README.md) keeps the lift of a held magnifier as it expands. The input keeps its original hit area during lift. Wide fields stay onscreen through overshoot and the optional Close follows the moving field. Disabled Search controls reject activation.
- [WebGL 2 startup](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-mobile/startup/README.md#webgl-2-startup-calls) prepares the artwork for tab docks, switches, segmented pickers and media sliders alongside the glass. This avoids waiting for a separate shader link during the first draw or press. Plain surfaces still skip the artwork program.
- [Web buttons, sliders, switches and segmented pickers](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/controls/README.md) now submit the current touch position and pressure on the same animation tick. A stepped slider can resume a drag from rest without drawing its previous shape first.
- [Search](docs/integration.md#expand-search-from-the-tab-bar) shares the tablet tab bar and keeps keyboard focus when a split pane hides a control. Compact Search leaves 8 pt above the iPhone WebKit accessory. Use `wideClose: true` for an extra Close button on desktop.
- Rapid desktop tab selections stay in order when a second click or touch arrives before the first paint.
- [Coastline](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/README.md#search-material-on-a-matched-background) now uses one light-mode tint across the tab bar, Search and Close. The [Web inspector](docs/agent-inspection.md#inspect-the-search-transition) can dismiss and reopen a search to verify its query and focus.
- Web glass can follow a moving layer on every animation step even when its size stays constant. The [tablet Search trace](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-web/README.md#glass-submission-cadence) recorded 99 GPU submissions for 99 updates, up from 51.
- Removing the last glass layer from a live WebGPU canvas in [Firefox](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/hardware/README.md) now restores the bare backdrop. The empty frame needs one queue submission and no extra texture.
- [Desktop split views and tables](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/macos/inspection/lost-release/README.md) drop the previous drag when the next left press arrives without a release. [Web tables](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/selection/reorder.md) reject moves while disabled and cancel a reorder when the host locks and reopens the panel during release.
- [Web tables](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/selection/table.md) preserve drafts, focus and selected text in rows that stay visible while scrolling. A 48-step scroll through 10,000 rows needed 48 editor updates, down from 960.
- [Standalone glass buttons](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/buttons/exits/README.md) stay raised through a touch excursion 64 pt past either side on desktop after a short hold, or 64 CSS pixels on Web. Scroll views retain panning. Desktop requires release inside to activate. Web keeps native click handling.
- [Place Library](docs/agent-inspection.md#inspect-place-library) saves the latest profile before a fast close. Three headless Mac scenarios now check the real Library and Settings windows.
- [Web editors](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/library-return.md) keep decimal text, selection direction and undo history when the first slider drag is interrupted. Returning from Settings protects the search query from stray keys.
- The [touch tab lens](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/tabs/turns/gpui/README.md) joins a moving grip sooner. Across 443 matched drag frames, mean center error dropped from 15.26 to 5.44 pt. The lens uses the remaining sweep as it widens. Mean release width error fell from 4.13 to 3.96 pt.

- [Glass Studio](docs/integration.md#try-glass-studio) clears the previous control’s focus ring when you pick up the lens. Resizing and a quick second grip on the raised rim keep the pointer offset. Escape undoes the drag and changing focus ends it. Transparent corners let you press the photo, and a lost mouse button ends the drag even before the next frame.
- Sliders and switches now share a fading shadow under their resting thumbs on desktop. The white thumb stays visible on a white Settings panel at standard contrast.
- Moving up or down across a short line preserves the selected side of a mixed-direction text boundary, including at fractional glyph positions.

- A Wayland cursor acknowledgment can no longer clear marked text belonging to a different input method.
- Grabbing a moving tab lens at its right or bottom edge now preserves the grip on both desktop GPUI versions. Adjacent tab targets still share a single boundary.

- [Short switch drags](docs/integration.md#add-a-glass-switch) now use the original grip to decide which side the thumb reaches. Dragging back before lift restores the original setting without a callback.
- Touch hits on the right or bottom edge of a slider or switch thumb now belong to the rail, consistent with the other edges shared by adjacent hit targets.

- A second press can take over a slider after a lost release. Buttons and checkboxes now cancel their action if the mouse button is lost before the next paint. A press elsewhere clears any earlier checkbox or picker press.
- A picker or tab drag that loses the mouse button now stays cancelled through release, even when several events arrive before the next paint. The mouse can still select a tab along its border. Gaps between tabs stay inactive.
- Web glass follows nested scroll panes and padding or border changes inside the registered viewport. This fixes an empty lens left at the old control position.
- The Web toolbar updates open overflow menus when a command is renamed. A key or pointer held on the previous label cannot activate its replacement.

- Web media sliders keep their recoil when a drag returns to its starting value. Catching a moving thumb preserves its stretch and the offset of the rail.
- Cancelling a switch drag with Escape and releasing over a label no longer activates the switch. A new label press works even if the cancelled gesture ended outside the control.

- The Web editor keeps the focused precision field and its validation message above the footer when both fit. In a shorter panel, the field keeps priority. Press Escape to restore the last committed value.
- The Web slider’s optional [delivered pickup](ports/web/README.md#let-a-slider-coast-after-lift) now follows consecutive short moves on a fast tablet return stroke. Automatic pickup and the default release behavior stay the same.
- [Stepper arrows](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/ordered-input/controls/README.md) follow the compact macOS 27.3 symbol across pressed, disabled and limit states. The hit areas and VoiceOver actions stay the same.
- Web media sliders and switches hide the keyboard focus ring when a finger or pen takes over. The input keeps focus and the next keypress restores the ring.
- Field Notes suppresses the rectangular browser tap flash. The tab lens lifts under touch or pen, previews the destination and returns on cancellation. A quick tap after a drag works even when the browser omits the click.
- Desktop switches and sliders keep the original contact time when a drag starts before the first paint. Slider stretch includes the movement that claimed the drag and varies less between input rates. Held switches settle at zero velocity.
- Desktop tabs and docks follow the actual hold through release and a second press. Menu reveals start before command lookup and focus transfer. Toolbar highlights and paired edges start from the input timestamp, even when the first frame arrives late.
- The Web dock carries drag speed into a selection and follows the visible lens when grabbed mid-animation.
- Web editor sidebars preserve keyboard focus and search text when tools change. Pass a new `items` array in React or call `tools.setItems(next)` in JavaScript. Removing a command during focus restoration cancels its action.
- A late GPU read can no longer recolor a label after a keyed artwork change. Stalled label reads release their buffers and restore the original styles.
- WebGL 2 waits for shader linking without blocking on each shader. Editors can cancel a pending link and retry without losing edits.
- Web sliders and tables discard interrupted presses even when capture is lost outside the control. Moving, resizing or mirroring a nested split cancels the old drag.
- Moving or resizing a desktop split view on either axis cancels a pending drag. Releasing the old drag leaves the saved pane sizes intact.
- Removing the focused tab from a Web editor moves keyboard focus to the selected replacement. Focus elsewhere in the app stays put. [#25](https://github.com/cloakyard/glassloom/issues/25#issuecomment-7909375744)
- Reset restores the Web preview without adding a spurious undo entry. Section search preserves unfinished numbers, hidden tabs hand off keyboard focus, and open overflow menus reflect toggle changes. [#25](https://github.com/cloakyard/glassloom/issues/25#issuecomment-7903796651)
- Repeated desktop toolbar steps keep their momentum. Adaptive Web tabs now [spring from their visible position](docs/research.md#spring-travel-in-the-web-dock) when switching or cancelling a drag. Reduce Motion settles an active transition immediately.
- Web tables ignore interrupted taps and drags if the page freezes, the table moves, capture ends or focus returns to a cell editor while the grid takes focus. Updating the rows during selection cancels the drag, even when the same rows come back.
- A browser freeze or a briefly hidden, inert or disabled panel cancels Web gestures, including a slider still coasting after release.
- A Web slider no longer sends an old seek or rollback when `onEnd` sets the next track’s value. This also covers a replacement at the same position.
- Web editors discard unfinished graphics setup on a browser freeze. Revoking artwork mid-frame stops later layer and label reads, including during lens measurement and profile lookup. It also clears late painter writes.
- WebGL 2 releases per-layer buffers when a surface pauses, becomes opaque or loses its last visible layer. Resuming reuses the linked shaders.
- Refreshing a Web editor with the same selection preserves sidebar scrolling and tab drags. In wide layouts, changing the remembered tab keeps both writing panels visible.
- Web inspectors keep the active text field in view when the on-screen keyboard shrinks or pans the viewport. In short windows the heading, fields and actions scroll together.
- Web tool search keeps the query and focused result visible as the keyboard opens. It can sit beside a floating keyboard and reattach to the sidebar after zoom. A resting sidebar no longer measures the catalog every frame.
- Web tool search and toolbar title menus reject unavailable commands even when the app changes them during focus return. An app update takes precedence over a pending title selection.
- Web surfaces can restore glass offline after a device or context loss once the page has loaded the verified shader. Surfaces using the same package share one download.
- Web sliders ignore presses if focusing the control moves the track, redirects focus or changes the value, direction, limits or step. Arrow keys resume from the saved value after a move.
- Glass Studio and the website share an RGB lens made in Icon Composer. The site includes a captioned comparison of the same drag on macOS and Ubuntu ARM64.
- Metal preserves partially covered pixels on the bottom and right edges of glass surfaces at fractional scales.
- Linux can apply dark mode and high contrast on the first draw while the desktop is still reporting its motion preference.
- With Increase Contrast on, Clear capsules preserve more of the backdrop color. Clear and Regular highlights follow the curve into the rounded ends on wide horizontal capsules.
- Regular Liquid Glass picks up more backdrop color along wide capsule rims. The highlight turns inward at the rounded ends and stays near the edge on compact controls.
- Clear Liquid Glass capsules bend the backdrop closer to the SwiftUI reference. The highlight now turns inward as the straight edge meets each rounded end.
- Web editors restore unfinished numbers when a slider drag is cancelled or returns to its starting value. A page suspension or control removal during the final preview prevents a stale commit.
- The tab indicator realigns when the editor changes direction or a destination disappears.
- More rechecks disabled, hidden and removed toolbar actions before activation. Empty groups take no space. Keyboard navigation and focus restoration work inside a shadow root.
- Linux windows retry the current scene once after an outdated or suboptimal surface. A resize can now finish painting without another input event.
- Native tables cancel a row move if the table shifts or resizes. A late mouse release leaves a replacement column width set by the app intact.
- Web tables cancel column drags on a layout shift or keyboard takeover. Releasing a row after an app move no longer sends a second request. Touches that span a page suspension or row removal no longer select a row on return.
- Web dividers allow keyboard takeover during a drag and ignore presses that redirect focus, move the container or mirror the layout. Releasing the primary mouse button while another button stays down cancels the preview.
- Web split panes use the latest size for keyboard and pointer adjustments. Fractional widths no longer interrupt a new drag.
- Native sliders end a drag when the track moves or resizes. A late mouse release no longer overwrites keyboard or accessibility adjustments.
- WebGPU and WebGL 2 recover automatically once per mounted surface, including during startup. After a repeated loss, controls stay editable and apps can [offer a manual retry](ports/web/README.md#renderer-selection-and-recovery).
- Oversized Web panels lower their rendering scale to fit the GPU and return to the requested scale when space permits. Set `maxBackdropPixels` on `mountSurface` to adjust the default 16,777,216-pixel budget.
- Native glass and standard materials skip invalid canvas bounds. A NaN glass radius resolves to square corners.

### Changed

- [Coastline uses a smaller initial shader](ports/web/README.md#reduce-shader-startup-work) for active controls with button finishes. Set `preferStandalone: "controls"` to opt in. [Startup results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-mobile/compact/controls/README.md) vary by device.

- WebGL 2 [loads the renderer, generated GLSL and original WGSL together](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/search-mobile/compact/parallel/README.md) once it has a context. A failed import cancels the surface’s pending shader request. [Startup checks](site/scripts/test-dock-startup.mjs) also cover the first touch on switches, media sliders and pickers.

- [Web tab animations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/web-lift/glide/README.md) keep the same launch velocity and finish time with fewer keyframes near rest. Processing a synthetic tab switch took 14.5–17.6% less time on an M2 Max across Chromium, Firefox and WebKit.
- [WebGPU and WebGL 2](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/hardware/render-state/README.md) reuse graphics state across consecutive draws. WebGL 2 stages material updates before drawing.

- [Web menus](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/convergence/menu/README.md) narrow as they detach from a wide button. Dismissing or reopening during the first frames continues from the visible outline.
- Metal can draw [24 independent circular lenses](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/circles/README.md) from one backdrop snapshot. The previous schedule used eight at 1080p and 4K. GPU work fell in both launch orders. Time to screen remained above budget.
- [Web tree and Library selection](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/selection/README.md) update only the rows whose state changes. On a 512-row tree, 20 keyboard steps made 80 DOM mutations, down from 72,020.

- The [Metal renderer](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/backdrop-pool/README.md) reuses up to eight backdrop textures within the existing base pixel limit. Mixed rows with five to eight tested sizes required no new textures after warmup.
- [macOS editors](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/text-ranges/README.md) locate short accessibility ranges directly in logical text order, including wrapped lines and right-to-left runs.

- [Mac scrolling](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/idle/README.md) keeps one late refresh after movement stops. In 16 trials this cut GPU time on redraws of the already visible endpoint by 93.7%. All 40 returns from short pauses displayed the first new position in a separate comparison.
- Smooth sliders and their host share a pending frame request on Mac windows using two Metal drawables.
- [Web buttons, tabs, switches and sliders](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/web-lift/settling/README.md) skip unnecessary settling calculations. The pressure replay took 10.6–19.1% less CPU time across three browser engines and all 106,668 readings matched.
- New Mac windows [stop retrying the initial scene](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/startup/README.md) after Metal confirms a repeat. In 16 launch comparisons, photo submissions before the first handled input fell from 878 to 93. Dirty draws, explicit requests and retries for skipped frames remain available.
- Metal [shares the fill and clip across a path](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/compact-paths/README.md). This reduced the vertex and style data in a 68-path chart by 80.6% and roughly halved CPU encoding time versus the first direct uploader.
- On supported Apple silicon Macs, [multisample path storage](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/transient-paths/README.md) now stays in tile memory. The renderer [uploads geometry directly](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/path-upload/README.md) for clipped paths, icons and indicators.
- [WebGPU and WebGL 2 material preparation](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/web-materials/README.md) writes lens values directly into each uniform block. All 3,136 blocks in the browser replay matched the previous build in each engine.
- During tab drags the [Rust selection lens](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/tab-lens/followers/README.md) reuses each spring and its settling time until the period changes.
- On Mac, direct slider drags now [request a frame after the binding callback](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/ordered-depth/README.md). Apps can keep using `cx.notify()` without a separate frame request. [Two-drawable windows](docs/integration.md#choose-metal-buffering) now accept `request_glass_frame` with standard pacing. Three drawables remain the default.
- The [shared lift calculation](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/rust-lift/limits/README.md) for switches, sliders and toolbar actions uses fewer divisions. Positions and velocities matched in all 631,092 numeric comparisons.
- After a scroll, [the Mac input queue](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/ordered-repeats/README.md) stops redrawing an unchanged scene once Metal confirms it was displayed. A skipped image can still be retried. Run `./scripts/prepare` and rebuild to pick up the change.
- Rust [switches, sliders and toolbar actions](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/control-samples/README.md) reuse shared motion samples and skip calculations for resting channels. All 48,858 recorded sample states matched the previous implementation.
- On macOS, [input redraws](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/interaction/apple-27/ordered-input/README.md) now use the same Metal queue as ordinary frames. The API stays the same. Run `./scripts/prepare` before rebuilding the preview. [Rust tabs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/tab-lens/handoff/README.md) share one pressure sample at lift when the three layers have followed the same press.
- Switches, sliders and toolbar presses skip the velocity correction when it has no effect. [Rust tabs](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/tab-lens/input/README.md) reuse a single spring sample per movement for tracking and retargeting. Reversing direction keeps the incoming velocity.
- [Web controls](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/web-lift/README.md) reuse a settled lift and skip calculations while an overshoot stays above the visible limit. A later dip still schedules a frame.

- Metal restricts backdrop copies to the pixels a glass surface can sample. In [64 display runs on an M2 Max](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/transfers/live/README.md), GPU p95 improved in both launch orders for 10 of 16 workloads. Time from GPU completion to presentation still exceeded the frame budget at both refresh rates. The study isolates the copy change and excludes physical input latency.
- Metal [copies selected controls directly](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/uploads/README.md) into the instance buffer. WebGPU and WebGL 2 [reuse unchanged material data](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/material-writes.json) when moving glass. Desktop progress indicators reuse stationary geometry.
- On phone layouts the Web tab lens briefly contracts on both axes and rebounds less for a neighboring tab. [Tune the squeeze](ports/web/README.md#magnify-labels-under-a-moving-tab) with `switchCompression` or read `dock.compression` in a custom painter. [Replay a SwiftUI capture on Mac](docs/integration.md#compare-tab-motion-on-mac) to compare the bar and lens separately.
- [Desktop progress bars](docs/integration.md#show-progress-and-capacity) ease between known values and follow frequent updates. Set `.animation_duration(...)` to tune the transition. Reduce Motion and accessibility readings remain immediate.
- Regular glass buttons on macOS 26 share the unselected toggle’s material. [Give either a uniform backdrop](docs/integration.md#add-a-toggle-button) to adapt the reflection, press feedback and lettering together on desktop. Prominent buttons have separate press and rim colors.
- Slider and switch rims fade with the thumb during lift and release. [Held Web controls](docs/research.md#held-touch-controls) reflect the rail and backdrop colors around the curved ends. Linux keeps the moving lens centered at fractional scales. On macOS 26, the lifted Clear switch transmits more of the track in Aqua and retains the system accent in Dark Aqua.
- Segmented pickers center each line of text within its option. On macOS 26 the divider is subtler and a press distinguishes the selected segment from a drag preview.
- Web tabs share label and icon measurements across both ink colors. After an icon painter throws, the next draw rebuilds the artwork even when the selection and size are unchanged.
- [Web media sliders](ports/web/README.md#magnify-a-media-timeline) with `step="any"` adapt pickup to the viewport and initial finger travel. Set `touch.dragThreshold` to a fixed distance in CSS pixels or `0` for direct tracking. The solid cap rebounds once on touch release without seeking again.
- Web buttons and segmented pickers skip redundant surface draws during keyboard interaction. Switches and pickers stop repainting at full lift when the remaining spring motion is invisible. They retain release momentum and restore the held lens when Reduce Motion turns off during a drag.
- [Desktop sliders](docs/integration.md#add-a-glass-slider) shade the filled rail on contact and place ticks below it. Mac buttons, checkboxes, steppers, segmented pickers, switches and sliders can request an earlier frame on press.
- WebGPU and WebGL 2 [skip redundant draws](ports/web/README.md#reuse-an-unchanged-backdrop) when scrolling or resizing leaves keyed glass unchanged. Explicit refreshes still redraw.
- [Automatic label contrast](ports/web/README.md#adapt-text-to-the-glass) reuses one readback buffer per surface and shares layout measurements with the glass beneath each label.
- The Web editor [reuses its graphics renderer](docs/integration.md#update-an-editor-surface) when a panel or pixel budget changes. Search creates its rows on first use. The [React starter](ports/web/README.md#try-the-react-editor) updates live previews without rendering the whole editor and skips repainting an unchanged preview on commit.
- The standalone slider and Field Notes load only their own modules. Browsers without a WebGL 2 context skip the fallback renderer download.
- Dragging a returning tab indicator in the Web editor now picks it up at its visible position. Pointer moves within one frame share the [dock measurement](docs/research.md#spring-travel-in-the-web-dock).
- [Adaptive text on the Web](ports/web/README.md#adapt-text-to-the-glass) skips GPU reads for unaffected labels when the backdrop key stays the same.
- Wide Regular capsules keep more of the backdrop color along the light rim. The dark highlight softens as it rounds each end. The [shoulder adjustment](docs/research.md#regular-capsule-shoulders) uses the existing texture samples on desktop and Web.
- Updated the desktop, Linux and site dependency locks, including Playwright 1.66.1 and Wrangler 4.176.1.
- Glass buttons, joined controls and inactive windows can use fewer blur levels across desktop and Web. A default Clear button at 2× now skips filtering. See the [copy measurements](docs/research.md#sampling-only-the-required-levels).
- Web scroll edges reuse keyed artwork while their painted pixels stay unchanged. Editing lens strength over a stationary fade can skip both the backdrop paint and its upload.
- Linux glass controls can share backdrop copies and blur passes. Overlapping lenses still see earlier paints. The [4K toolbar study](docs/research.md#ordered-glass-batches) measured 44% fewer copied pixels for three shared rows of eight controls.
- Web overlays can skip the artwork between distant controls. A toolbar and bottom dock on a 390 × 740 canvas requested 77% fewer pixels per artwork change in the browser replay.
- WebGPU and WebGL 2 copy less of the backdrop for Regular capsules and standard materials. With `overlay: true` over visible, opaque artwork, diagonal drags and short reversals reuse existing pixels. Increasing blur copies only the area the overlay has filled.
- WebGPU and WebGL 2 reuse the lower glass from the first drag in both full frames and overlays. Controls sharing a keyed symbol use one texture per surface. Repeated placements of a [live canvas](ports/web/README.md#move-a-lens-over-a-stationary-panel) can share one upload within a draw. Removing the last lens releases the blur levels.
- WebGL 2 draws ordinary glass directly to the canvas in both modes, saving one full-size color texture. Joined circles keep the extra pass for contour accuracy.
- Metal, opt-in D3D11, Linux, WebGPU and WebGL 2 allocate only the mip levels needed for a new glass backdrop. Increasing frost can grow the texture. Web panes with a stable backdrop key keep their artwork on the GPU during that change.
- Linux reuses sampling regions for unchanged lenses and releases the backdrop and material buffers when the last glass surface closes.
- Native surfaces skip optical calculations when rendering a solid treatment.
- Web panels shrink the backing store before growing the other axis during rotation. Collapsed panels shrink both canvases to one pixel and keep compiled shaders. Opaque panels keep the backdrop visible. Suspending a page also releases the renderer.

## 0.2.0 — 2026-12-19

[Release notes](release/0.2.0/README.md) · [Upgrade guide](docs/integration.md#upgrade-to-02) · [Verification and limits](release/0.2.0/verification.md)

### Added

- Light and dark glass profiles that can be calibrated in the browser and shared across Rust controls.
- Adaptive toolbars with overflow menus, and tables with selection ranges, sorting, row moves and persistent column layouts.
- Touch targets that can extend beyond the painted control, with cancellation when a gesture loses capture.
- A standalone Web preview with WebGPU, WebGL 2 and opaque controls when neither renderer is available.

### Changed

- Adjusted the Clear and Regular rims to follow the SwiftUI reference more closely during scrolling.
- Reduced backdrop copying on Metal and D3D11. Linux reuses material buffers when the glass settings stay the same.
- Web surfaces reuse unchanged artwork while a lens moves. WebGPU also keeps unchanged layer buffers and keyed foregrounds when the backdrop resizes.

### Upgrade notes

- Split views now preview width changes during a drag and call `.on_resize` once on release if the displayed size changed.
- Custom macOS and Windows HTTP clients need the updated `gpui_http_client` trait. Linux apps that use wgpu directly should check compatibility with wgpu 31.0.1. [Migration steps](docs/integration.md#upgrade-to-02)

### Fixed

- Interrupted Web swipes, slider drags and pull-to-refresh gestures could commit stale actions. A sheet closed by a form could skip its dismissal callback.
- Web glass now hides when the backdrop canvas is lost and repaints when it returns.
- Web pickers release replaced data. Destroyed lists, trees and tables release their rows, and windows closed during setup run their cleanup hooks.

## 0.1.0 — 2026-12-10

[Tagged developer preview](https://github.com/cloakyard/glassloom/tree/v0.1.0)

- Introduced Clear, Regular and Frosted surfaces with continuous strength control for GPUI apps.
- Included Metal on macOS, experimental wgpu on Linux and opt-in D3D11 on Windows, with opaque Windows controls by default.
- Shipped examples for shared toolbars, searchable library windows, menus, sheets and settings.

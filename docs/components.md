# SwiftUI component parity

<!-- Generated from swiftui-components.json by scripts/progress.py --write. -->

**0 of 134 verified on all three platforms. 77 partial and 57 planned.**

402 of 402 component–platform pairs still need verification (100.0% pending). 215 have evidence (53.5%), including 0 verified. 187 have no recorded comparison.

| Platform | Verified | Partial | Planned | Still to verify |
| --- | ---: | ---: | ---: | ---: |
| macOS | 0 | 77 | 57 | 134 |
| Linux | 0 | 77 | 57 | 134 |
| Windows | 0 | 61 | 73 | 134 |

Each target needs a separate check on each desktop OS. Partial results stay open. These counts measure verification coverage. The time needed varies by control and platform.

The [release roadmap](roadmap.md) measures milestones separately. This inventory tracks user-facing SwiftUI controls, containers, scenes and selected presentation modifiers. It groups styles under their control. It covers the desktop equivalents we want to support, including some interactions with iOS references. Platform-specific references, legacy APIs and companion frameworks appear separately at the end.

Compare the native default first. Apply glass only where the reference uses it. Shared foundations, such as text and layout, can use GPUI directly when the comparison passes. A planned check can cover a capability GPUI already has.

A platform is **Partial** when an implementation has recorded evidence. **Verified** requires representative native comparisons for appearance, motion, input, keyboard focus and accessibility on that platform. Full parity requires verification on macOS, Linux and Windows. Linux results currently use software Vulkan. The Windows fallback earns no glass credit.

Sources include [Apple’s SwiftUI index](https://developer.apple.com/documentation/swiftui) and the SwiftUI and SwiftUICore interfaces in Xcode 27.2. Links point to Apple’s topic guides. See each API for platform availability. This is a component inventory, not an index of overloads, protocols or every modifier.

## Release priorities

Must have covers the desktop workflows required for 1.0. Good to have can ship as comparisons pass. Post-1.0 stays in the full parity backlog. See the [work order](roadmap.md#component-priorities-for-10).

| Priority | Components | Verified on all three | Pairs with evidence | Pairs still open |
| --- | ---: | ---: | ---: | ---: |
| Must have | 45 | 0 | 135/135 | 135 |
| Good to have | 53 | 0 | 66/159 | 159 |
| Post-1.0 | 36 | 0 | 14/108 | 108 |

## Glass and grouping

| Apple API | Priority | Rust | macOS | Linux | Windows | Next comparison |
| --- | --- | --- | --- | --- | --- | --- |
| [`glassEffect`](https://developer.apple.com/documentation/swiftui/applying-liquid-glass-to-custom-views) | Must have | `GlassSurface` | [Partial](../evidence/macos/contrast/metal/results.json) | [Partial](../evidence/linux/windows/results.json) | [Partial](../evidence/windows/warp/summary.json) | Compare clear, regular, tinted and interactive glass across shapes, appearances and accessibility settings. |
| [`GlassEffectContainer`](https://developer.apple.com/documentation/swiftui/applying-liquid-glass-to-custom-views) | Must have | `GlassSurface` | [Partial](../evidence/interaction/toolbar-group/pair/results.json) | [Partial](../evidence/interaction/toolbar-group/linux/light/results.json) | [Partial](../evidence/interaction/groups/windows/light/results.json) | GlassToolbarGroup covers circular actions. Compare arbitrary members, identity, union, morphing and interrupted separation. |
| [`Material`](https://developer.apple.com/documentation/swiftui/drawing-and-graphics) | Good to have | — | Planned | Planned | Planned | Compare the five translucent thicknesses, vibrancy and opaque fallbacks separately from Liquid Glass. |
| [`ControlGroup`](https://developer.apple.com/documentation/swiftui/view-groupings) | Good to have | — | Planned | Planned | Planned | Check grouped controls, compact menus, palettes, navigation and individual activation. |
| [`GroupBox`](https://developer.apple.com/documentation/swiftui/view-groupings) | Good to have | `GlassGroupBox` | [Partial](../evidence/interaction/forms/results.json) | [Partial](../evidence/interaction/forms/linux/light/results.json) | [Partial](../evidence/interaction/forms/windows/light/results.json) | Compare unlabeled boxes, alternate materials, focus order and accessibility groups. |
| [`Form`](https://developer.apple.com/documentation/swiftui/view-groupings) | Must have | `GlassForm` | [Partial](../evidence/interaction/forms/results.json) | [Partial](../evidence/interaction/forms/linux/light/results.json) | [Partial](../evidence/interaction/forms/windows/light/results.json) | Check grouped and sectioned styles, wrapping, scrolling and assistive navigation. |
| [`LabeledContent`](https://developer.apple.com/documentation/swiftui/view-groupings) | Good to have | `GlassLabeledContent` | [Partial](../evidence/interaction/forms/results.json) | [Partial](../evidence/interaction/forms/linux/light/results.json) | [Partial](../evidence/interaction/forms/windows/light/results.json) | Check long labels, subtitles, editable values, baselines and accessible associations. |
| [`Divider`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Must have | `GlassStack::divider` | [Partial](../evidence/interaction/stacks/results.json) | [Partial](../evidence/interaction/stacks/linux/light/results.json) | [Partial](../evidence/interaction/stacks/windows/light/results.json) | Check Clear, Frosted, high contrast, fractional scaling and system color changes. |

## Buttons and links

| Apple API | Priority | Rust | macOS | Linux | Windows | Next comparison |
| --- | --- | --- | --- | --- | --- | --- |
| [`Button`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Must have | `GlassButton` | [Partial](../evidence/interaction/button/results.json) | [Partial](../evidence/interaction/button/linux-atspi.json) | [Partial](../evidence/interaction/library-toolbar-drag/calibrated/windows/light/results.json) | Extend bordered and plain styles to other sizes. Check destructive actions in dialogs, custom accents, moving rims, early Wayland frames and Windows focus. |
| [`Link`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Must have | `GlassLink` | [Partial](../evidence/interaction/links/results.json) | [Partial](../evidence/interaction/links/linux/light/results.json) | [Partial](../evidence/interaction/links/windows/light/results.json) | Match URL activation, keyboard navigation, hover and disabled behavior. |
| [`SharePreview`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Good to have | — | Planned | Planned | Planned | Match preview title, image, icon and fallback for shared items. |
| [`ShareLink`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Good to have | — | Planned | Planned | Planned | Provide a share preview, native destination choice and cancellation. |
| [`HelpLink`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Post-1.0 | — | Planned | Planned | Planned | Compare help affordance, activation and accessibility label. |
| [`PasteButton`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Post-1.0 | — | Planned | Planned | Planned | Check availability by clipboard type, permission denial and multiple items. |
| [`RenameButton`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Post-1.0 | — | Planned | Planned | Planned | Start inline renaming and restore focus on commit or cancellation. |
| [`EditButton`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Post-1.0 | — | Planned | Planned | Planned | Reproduce the Edit and Done transition with list selection using an iOS reference. |

## Values and selection

| Apple API | Priority | Rust | macOS | Linux | Windows | Next comparison |
| --- | --- | --- | --- | --- | --- | --- |
| [`Toggle`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Must have | `GlassSwitch, GlassCheckbox, GlassButton::toggle` | [Partial](../evidence/interaction/switch/stretch/holdout/results.json) | [Partial](../evidence/interaction/switch/settle/linux/light/settle.json) | [Partial](../evidence/interaction/library-settings-access/windows/light/results.json) | Check 120 ms turns, left-start timing outliers, physical touch, the first dark frame, disabled checkbox focus, toggle button typography, hardware Vulkan, Windows drag and keyboard input, and spoken state changes. |
| [`Picker`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Must have | `GlassSegmentedPicker` | [Partial](../evidence/interaction/picker/results.json) | [Partial](../evidence/interaction/picker/linux-atspi.json) | [Partial](../evidence/interaction/library-settings-access/windows/light/results.json) | Extend segmented selection to menu, inline, radio group, palette, navigation link and wheel variants. |
| [`Slider`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Must have | `GlassSlider` | [Partial](../evidence/interaction/slider/stepped/results.json) | [Partial](../evidence/interaction/slider/presentation/summary.json) | [Partial](../evidence/interaction/library-settings-access/windows/light/results.json) | Measure fast turns and repeat the 2× Wayland presentation trace on hardware, check Windows redraws, then verify focus recovery and spoken feedback. |
| [`Stepper`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Good to have | `GlassStepper` | [Partial](../evidence/interaction/stepper/results.json) | [Partial](../evidence/interaction/stepper/linux/light/results.json) | Planned | Compare keyboard focus and spoken values, then verify Windows input and rendering. |
| [`DatePicker`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Good to have | — | Planned | Planned | Planned | Compare field, compact, graphical and wheel presentations with locale, calendar and range changes. |
| [`MultiDatePicker`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Post-1.0 | — | Planned | Planned | Planned | Compare multiple selection, calendar navigation and disabled dates using an iOS reference. |
| [`ColorPicker`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Good to have | — | Planned | Planned | Planned | Match swatch, color spaces, opacity, live changes and cancel. |

## Text and indicators

| Apple API | Priority | Rust | macOS | Linux | Windows | Next comparison |
| --- | --- | --- | --- | --- | --- | --- |
| [`Text`](https://developer.apple.com/documentation/swiftui/text-input-and-output) | Must have | `GlassText` | [Partial](../evidence/interaction/library/results.json) | [Partial](../evidence/interaction/library/linux/light/results.json) | [Partial](../evidence/interaction/library/windows/light/results.json) | Compare wrapping, truncation, attributed text, selection, dynamic sizing and contrast. Recheck the measured Linux text widths. |
| [`Label`](https://developer.apple.com/documentation/swiftui/text-input-and-output) | Must have | `GlassLabel` | [Partial](../evidence/interaction/links/results.json) | [Partial](../evidence/interaction/links/linux/light/results.json) | [Partial](../evidence/interaction/links/windows/light/results.json) | Compare title and icon arrangements, baseline, hidden labels and accessible name. |
| [`TextField`](https://developer.apple.com/documentation/swiftui/text-input-and-output) | Must have | `GlassTextField` | [Partial](../evidence/interaction/fields/results.json) | [Partial](../evidence/interaction/fields/linux/light/results.json) | [Partial](../evidence/interaction/fields/ranges/windows/light/results.json) | Check key echo with a compositor that supports screen readers on native Wayland. Compare drag scrolling, validation, undo across focus changes, composition, assistive editing and clipboard commands. |
| [`SecureField`](https://developer.apple.com/documentation/swiftui/text-input-and-output) | Must have | `GlassSecureField` | [Partial](../evidence/interaction/fields/results.json) | [Partial](../evidence/interaction/fields/linux/light/results.json) | [Partial](../evidence/interaction/fields/ranges/windows/light/results.json) | Verify secure keyboard entry, disclosure through accessibility, autofill and composition. |
| [`TextInputBorderShape`](https://developer.apple.com/documentation/swiftui/shapes) | Post-1.0 | — | Planned | Planned | Planned | Compare native text input outlines, corner adaptation and focus indication. |
| [`TextEditor`](https://developer.apple.com/documentation/swiftui/text-input-and-output) | Good to have | — | Planned | Planned | Planned | Check multiline selection, rich text, undo, find, scrolling and composition. |
| [`ProgressView`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Must have | `GlassProgressView` | [Partial](../evidence/interaction/indicators/results.json) | [Partial](../evidence/interaction/indicators/linux/light/results.json) | [Partial](../evidence/interaction/indicators/windows/light/results.json) | Check system Reduce Motion, time labels, spoken announcements, circular tint and hardware scaling. |
| [`Gauge`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Post-1.0 | `GlassGauge` | [Partial](../evidence/interaction/indicators/results.json) | [Partial](../evidence/interaction/indicators/linux/light/results.json) | [Partial](../evidence/interaction/indicators/windows/light/results.json) | Compare labeled and accessory styles, spoken range changes and hardware scaling. |
| [`ContentUnavailableView`](https://developer.apple.com/documentation/swiftui/controls-and-indicators) | Good to have | `GlassContentUnavailableView` | [Partial](../evidence/interaction/search/results.json) | [Partial](../evidence/interaction/search/linux/light/results.json) | [Partial](../evidence/interaction/search/windows/light/results.json) | Check custom labels, actions, wrapping, localization and accessibility. |

## Menus and commands

| Apple API | Priority | Rust | macOS | Linux | Windows | Next comparison |
| --- | --- | --- | --- | --- | --- | --- |
| [`Menu`](https://developer.apple.com/documentation/swiftui/menus-and-commands) | Must have | `GlassMenu` | [Partial](../evidence/interaction/menu/results.json) | [Partial](../evidence/interaction/menu/linux/light/results.json) | [Partial](../evidence/interaction/menu/windows/light/results.json) | Compare submenus, opening motion, press-through selection, dismissal and disabled accessibility state. |
| [`contextMenu`](https://developer.apple.com/documentation/swiftui/menus-and-commands) | Must have | `GlassMenu` | [Partial](../evidence/interaction/library-actions/results.json) | [Partial](../evidence/interaction/library-actions/linux/light/results.json) | [Partial](../evidence/interaction/library-actions/windows/light/results.json) | Compare offscreen and scrolling anchors, long press, submenus, previews, assistive invocation and dismissal. |
| [`CommandMenu`](https://developer.apple.com/documentation/swiftui/menus-and-commands) | Good to have | — | Planned | Planned | Planned | Match named application menus, command availability and shortcuts. |
| [`CommandGroup`](https://developer.apple.com/documentation/swiftui/menus-and-commands) | Good to have | — | Planned | Planned | Planned | Verify insertion, replacement, standard commands and keyboard equivalents. |
| [`SidebarCommands`](https://developer.apple.com/documentation/swiftui/menus-and-commands) | Good to have | — | Planned | Planned | Planned | Toggle sidebar visibility from the menu and restore focus. |
| [`InspectorCommands`](https://developer.apple.com/documentation/swiftui/menus-and-commands) | Post-1.0 | — | Planned | Planned | Planned | Match inspector visibility, menu state and shortcuts. |
| [`ToolbarCommands`](https://developer.apple.com/documentation/swiftui/menus-and-commands) | Post-1.0 | — | Planned | Planned | Planned | Match toolbar visibility and customization commands. |
| [`TextEditingCommands`](https://developer.apple.com/documentation/swiftui/menus-and-commands) | Good to have | — | Planned | Planned | Planned | Route undo, clipboard and selection to the focused editor. |
| [`TextFormattingCommands`](https://developer.apple.com/documentation/swiftui/menus-and-commands) | Post-1.0 | — | Planned | Planned | Planned | Compare font, alignment and attribute commands on mixed selections. |
| [`ImportFromDevicesCommands`](https://developer.apple.com/documentation/swiftui/menus-and-commands) | Post-1.0 | — | Planned | Planned | Planned | Map available device import actions and unavailable states to host capabilities. |

## Navigation and search

| Apple API | Priority | Rust | macOS | Linux | Windows | Next comparison |
| --- | --- | --- | --- | --- | --- | --- |
| [`NavigationStack`](https://developer.apple.com/documentation/swiftui/navigation) | Must have | `GlassNavigationStack` | [Partial](../evidence/interaction/navigation/results.json) | [Partial](../evidence/interaction/navigation/linux/light/results.json) | [Partial](../evidence/interaction/navigation/windows/light/results.json) | Check interactive transitions, system back actions and restoration across launches. |
| [`NavigationLink`](https://developer.apple.com/documentation/swiftui/navigation) | Must have | `GlassNavigationLink` | [Partial](../evidence/interaction/navigation/results.json) | [Partial](../evidence/interaction/navigation/linux/light/results.json) | [Partial](../evidence/interaction/navigation/windows/light/results.json) | Compare focused activation, accessibility and selection in lists. |
| [`NavigationSplitView`](https://developer.apple.com/documentation/swiftui/navigation) | Must have | `GlassNavigationSplitView` | [Partial](../evidence/interaction/navigation/results.json) | [Partial](../evidence/interaction/navigation/linux/light/results.json) | [Partial](../evidence/interaction/navigation/windows/light/results.json) | Match three columns, resizing, automatic collapse and compact selection. |
| [`TabView`](https://developer.apple.com/documentation/swiftui/navigation) | Must have | `GlassTabView` | [Partial](../evidence/interaction/navigation/results.json) | [Partial](../evidence/interaction/navigation/linux/light/results.json) | [Partial](../evidence/interaction/navigation/windows/light/results.json) | Compare keyboard navigation, page and sidebar variants, customization and minimization. |
| [`Tab`](https://developer.apple.com/documentation/swiftui/navigation) | Must have | `GlassTab` | [Partial](../evidence/interaction/navigation/results.json) | [Partial](../evidence/interaction/navigation/linux/light/results.json) | [Partial](../evidence/interaction/navigation/windows/light/results.json) | Check badges, roles, custom labels, focus and accessible selection. |
| [`tabViewBottomAccessory`](https://developer.apple.com/documentation/swiftui/navigation) | Post-1.0 | — | Planned | Planned | Planned | Verify expanded and inline accessory placement when a tab bar minimizes. |
| [`TabSection`](https://developer.apple.com/documentation/swiftui/navigation) | Post-1.0 | — | Planned | Planned | Planned | Compare tab grouping, headers, visibility and reordering. |
| [`inspector`](https://developer.apple.com/documentation/swiftui/navigation) | Good to have | — | Planned | Planned | Planned | Compare trailing detail presentation, resizing, dismissal and focus return. |
| [`searchable`](https://developer.apple.com/documentation/swiftui/search) | Must have | `GlassSearch` | [Partial](../evidence/interaction/search/results.json) | [Partial](../evidence/interaction/search/linux/light/results.json) | [Partial](../evidence/interaction/search/windows/light/results.json) | Compare window toolbar placement, tokens, focus recovery, composition and submit counts. |
| [`searchSuggestions`](https://developer.apple.com/documentation/swiftui/search) | Good to have | `GlassSearch::suggestions` | [Partial](../evidence/interaction/search/results.json) | [Partial](../evidence/interaction/search/linux/light/results.json) | [Partial](../evidence/interaction/search/windows/light/results.json) | Compare pointer selection, custom completions, long lists and assistive navigation. |
| [`searchScopes`](https://developer.apple.com/documentation/swiftui/search) | Good to have | `GlassSearch::scopes` | [Partial](../evidence/interaction/search/results.json) | [Partial](../evidence/interaction/search/linux/light/results.json) | [Partial](../evidence/interaction/search/windows/light/results.json) | Resolve the native scope highlight discrepancy and compare keyboard selection and compact placement. |

## Toolbars and chrome

| Apple API | Priority | Rust | macOS | Linux | Windows | Next comparison |
| --- | --- | --- | --- | --- | --- | --- |
| [`ToolbarItem`](https://developer.apple.com/documentation/swiftui/toolbars) | Must have | `GlassToolbar` | [Partial](../evidence/interaction/library/results.json) | [Partial](../evidence/interaction/library/linux/light/results.json) | [Partial](../evidence/interaction/library/windows/light/results.json) | Compare additional placements, overflow priority, customization and keyboard activation. |
| [`ToolbarItemGroup`](https://developer.apple.com/documentation/swiftui/toolbars) | Must have | `GlassToolbarGroup` | [Partial](../evidence/interaction/library-toolbar-capsule/results.json) | [Partial](../evidence/interaction/library-toolbar-capsule/linux-contour.json) | [Partial](../evidence/interaction/library-toolbar-capsule/windows-contour.json) | The navigation pair has outline, rim, face and Mac click-boundary measurements. Compare reduced motion, adaptive collapse, semantic grouping and access to overflowed actions. |
| [`ToolbarSpacer`](https://developer.apple.com/documentation/swiftui/toolbars) | Good to have | — | Planned | Planned | Planned | Check fixed and flexible space and separation of glass groups. |
| [`toolbar`](https://developer.apple.com/documentation/swiftui/toolbars) | Must have | `GlassToolbar` | [Partial](../evidence/interaction/library/results.json) | [Partial](../evidence/interaction/library/linux/light/results.json) | [Partial](../evidence/interaction/library/windows/light/results.json) | Compare native toolbar structure, dragging, background visibility, customization and overflow. |
| [`ToolbarTitleMenu`](https://developer.apple.com/documentation/swiftui/toolbars) | Post-1.0 | — | Planned | Planned | Planned | Compare title activation, menu alignment and dismissal. |
| [`ToolbarOverflowMenu`](https://developer.apple.com/documentation/swiftui/toolbars) | Good to have | — | Planned | Planned | Planned | Match overflow ordering, sizing and action delivery. |
| [`DefaultToolbarItem`](https://developer.apple.com/documentation/swiftui/toolbars) | Post-1.0 | — | Planned | Planned | Planned | Check placement, removal and replacement of system-provided items. |
| [`safeAreaBar`](https://developer.apple.com/documentation/swiftui/layout-adjustments) | Good to have | — | Planned | Planned | Planned | Compare content insets, edge backgrounds and scroll overlap. |
| [`scrollEdgeEffectStyle`](https://developer.apple.com/documentation/swiftui/scroll-views) | Good to have | — | Planned | Planned | Planned | Match soft, hard and hidden edge treatments as content moves under chrome. |

## Presentations and files

| Apple API | Priority | Rust | macOS | Linux | Windows | Next comparison |
| --- | --- | --- | --- | --- | --- | --- |
| [`sheet`](https://developer.apple.com/documentation/swiftui/modal-presentations) | Must have | `GlassSheet` | [Partial](../evidence/interaction/sheet/results.json) | [Partial](../evidence/interaction/sheet/linux/light/results.json) | [Partial](../evidence/interaction/sheet/windows/light/results.json) | Extend confirmation and nested review to arbitrary content, detents, resizing, interactive dismissal and focus recovery. |
| [`popover`](https://developer.apple.com/documentation/swiftui/modal-presentations) | Good to have | — | Planned | Planned | Planned | Match anchor edges, repositioning, arrow, outside click and keyboard dismissal. |
| [`alert`](https://developer.apple.com/documentation/swiftui/modal-presentations) | Must have | `GlassSheet` | [Partial](../evidence/interaction/library-actions/results.json) | [Partial](../evidence/interaction/library-actions/linux/light/results.json) | [Partial](../evidence/interaction/library-actions/windows/light/results.json) | Compare text entry, long and localized content, multiple actions, announcements and system accessibility settings. |
| [`confirmationDialog`](https://developer.apple.com/documentation/swiftui/modal-presentations) | Must have | `GlassSheet` | [Partial](../evidence/interaction/library-actions/results.json) | [Partial](../evidence/interaction/library-actions/linux/light/results.json) | [Partial](../evidence/interaction/library-actions/windows/light/results.json) | Check multiple destructive choices, other anchors, varying window sizes, assistive navigation and interrupted presentation. |
| [`fullScreenCover`](https://developer.apple.com/documentation/swiftui/modal-presentations) | Post-1.0 | — | Planned | Planned | Planned | Compare full-window presentation, interruption and focus restoration using an iOS reference. |
| [`presentationDetents`](https://developer.apple.com/documentation/swiftui/modal-presentations) | Post-1.0 | — | Planned | Planned | Planned | Compare selectable heights, dragging through stops, scroll handoff and settling. |
| [`fileImporter`](https://developer.apple.com/documentation/swiftui/documents) | Good to have | — | Planned | Planned | Planned | Map host file selection, multiple items, type restrictions and cancellation. |
| [`fileExporter`](https://developer.apple.com/documentation/swiftui/documents) | Good to have | — | Planned | Planned | Planned | Verify file names, formats, overwrite confirmation and completion. |
| [`fileMover`](https://developer.apple.com/documentation/swiftui/documents) | Post-1.0 | — | Planned | Planned | Planned | Match destination selection, permissions, errors and cancellation. |

## Lists and tables

| Apple API | Priority | Rust | macOS | Linux | Windows | Next comparison |
| --- | --- | --- | --- | --- | --- | --- |
| [`List`](https://developer.apple.com/documentation/swiftui/lists) | Must have | `GlassList` | [Partial](../evidence/interaction/sidebar/results.json) | [Partial](../evidence/interaction/sidebar/linux/light/results.json) | [Partial](../evidence/interaction/library/windows/light/results.json) | Linux now names single-section lists. Compare multi-section announcements, multiple selection, additional styles, drag reordering, scrolling and Mac accessibility. |
| [`OutlineGroup`](https://developer.apple.com/documentation/swiftui/lists) | Good to have | `GlassListRow` | [Partial](../evidence/interaction/sidebar/results.json) | [Partial](../evidence/interaction/sidebar/linux/light/results.json) | [Partial](../evidence/interaction/sidebar/windows/light/results.json) | Compare focus after deletion, deep scrolling and assistive navigation across levels. |
| [`DisclosureGroup`](https://developer.apple.com/documentation/swiftui/lists) | Good to have | `GlassListRow` | [Partial](../evidence/interaction/sidebar/results.json) | [Partial](../evidence/interaction/sidebar/linux/light/results.json) | [Partial](../evidence/interaction/sidebar/windows/light/results.json) | Compare standalone content, animation and native expanded state. Linux AT-SPI still omits the expanded flag. |
| [`Section`](https://developer.apple.com/documentation/swiftui/view-groupings) | Must have | `GlassListSection` | [Partial](../evidence/interaction/sidebar/results.json) | [Partial](../evidence/interaction/sidebar/linux/light/results.json) | [Partial](../evidence/interaction/sidebar/windows/light/results.json) | Compare pinned headers, footers, collapsible sections and non-list containers. |
| [`ForEach`](https://developer.apple.com/documentation/swiftui/view-groupings) | Must have | `GlassListSection` | [Partial](../evidence/interaction/sidebar/results.json) | [Partial](../evidence/interaction/sidebar/linux/light/results.json) | [Partial](../evidence/interaction/sidebar/windows/light/results.json) | Check focused edits, selection deletion, transition timing and non-list identity. |
| [`Group`](https://developer.apple.com/documentation/swiftui/view-groupings) | Must have | `GlassGroup` | [Partial](../evidence/interaction/forms/results.json) | [Partial](../evidence/interaction/forms/linux/light/results.json) | [Partial](../evidence/interaction/forms/windows/light/results.json) | Check conditional children, modifier order, identity and accessibility grouping. |
| [`badge`](https://developer.apple.com/documentation/swiftui/lists) | Good to have | `GlassListRow` | [Partial](../evidence/interaction/sidebar/results.json) | [Partial](../evidence/interaction/sidebar/linux/light/results.json) | [Partial](../evidence/interaction/sidebar/windows/light/results.json) | Check text badges, tab placement, dynamic count updates and announcements. |
| [`refreshable`](https://developer.apple.com/documentation/swiftui/lists) | Good to have | — | Planned | Planned | Planned | Compare pull threshold, progress, cancellation and completion. |
| [`swipeActions`](https://developer.apple.com/documentation/swiftui/lists) | Post-1.0 | — | Planned | Planned | Planned | Match edge actions, full swipe, cancellation and alternate keyboard actions. |
| [`Table`](https://developer.apple.com/documentation/swiftui/tables) | Good to have | — | Planned | Planned | Planned | Match row selection, sorting, column customization, keyboard movement and scrolling. |
| [`TableColumn`](https://developer.apple.com/documentation/swiftui/tables) | Good to have | — | Planned | Planned | Planned | Compare header, sorting, widths, resizing, alignment and visibility. |
| [`TableRow`](https://developer.apple.com/documentation/swiftui/tables) | Good to have | — | Planned | Planned | Planned | Check row identity, selection, context commands and drag behavior. |
| [`DisclosureTableRow`](https://developer.apple.com/documentation/swiftui/tables) | Post-1.0 | — | Planned | Planned | Planned | Match hierarchy, disclosure, keyboard expansion and focus recovery. |

## Layout and scrolling

| Apple API | Priority | Rust | macOS | Linux | Windows | Next comparison |
| --- | --- | --- | --- | --- | --- | --- |
| [`ScrollView`](https://developer.apple.com/documentation/swiftui/scroll-views) | Must have | `GlassScrollView` | [Partial](../evidence/interaction/scroll-glass/regular-rim/mac/results.json) | [Partial](../evidence/interaction/scroll-glass/regular-rim/linux/vertical/dark/results.json) | [Partial](../evidence/interaction/scroll-glass/windows/vertical/light/results.json) | Compare momentum, bounce, indicators, margins, snapping, nested gesture phases and input latency. |
| [`ScrollViewReader`](https://developer.apple.com/documentation/swiftui/scroll-views) | Good to have | `GlassScrollReader` | [Partial](../evidence/interaction/collections/results.json) | [Partial](../evidence/interaction/collections/linux/light/results.json) | Planned | Compare arbitrary IDs, animated jumps, content edits and focus after scrolling. |
| [`HStack`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Must have | `GlassStack::horizontal` | [Partial](../evidence/interaction/stacks/results.json) | [Partial](../evidence/interaction/stacks/linux/light/results.json) | [Partial](../evidence/interaction/stacks/windows/light/results.json) | Check text baselines, mixed priorities, contextual gaps and automatic direction changes. |
| [`VStack`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Must have | `GlassStack::vertical` | [Partial](../evidence/interaction/stacks/results.json) | [Partial](../evidence/interaction/stacks/linux/light/results.json) | [Partial](../evidence/interaction/stacks/windows/light/results.json) | Check custom alignment guides, dynamic text, compression and nested controls. |
| [`ZStack`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Must have | `GlassLayers` | [Partial](../evidence/interaction/stacks/results.json) | [Partial](../evidence/interaction/stacks/linux/light/results.json) | [Partial](../evidence/interaction/stacks/windows/light/results.json) | Check intrinsic sizing, noncenter alignment, focus and hit testing during animated changes. |
| [`LazyHStack`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Good to have | `GlassScrollView::horizontal` | [Partial](../evidence/interaction/collections/results.json) | [Partial](../evidence/interaction/collections/linux/light/results.json) | Planned | Compare variable widths, state retention, prefetching and pinned sections. |
| [`LazyVStack`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Good to have | `GlassScrollView::vertical` | [Partial](../evidence/interaction/collections/results.json) | [Partial](../evidence/interaction/collections/linux/light/results.json) | Planned | Check estimated heights, pinned sections and stable position through edits. |
| [`Grid`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Good to have | `GlassGrid` | [Partial](../evidence/interaction/collections/results.json) | [Partial](../evidence/interaction/collections/linux/light/results.json) | Planned | Compare intrinsic column widths, unsized axes and alignment guides. |
| [`GridRow`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Good to have | `GlassGridRow` | [Partial](../evidence/interaction/collections/results.json) | [Partial](../evidence/interaction/collections/linux/light/results.json) | Planned | Compare baselines, ragged rows and dynamic row insertion. |
| [`LazyHGrid`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Good to have | `GlassScrollView::horizontal` | [Partial](../evidence/interaction/collections/results.json) | [Partial](../evidence/interaction/collections/linux/light/results.json) | Planned | Check adaptive row counts, variable sizes, focus traversal and pinned headers. |
| [`LazyVGrid`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Good to have | `GlassScrollView::vertical` | [Partial](../evidence/interaction/collections/results.json) | [Partial](../evidence/interaction/collections/linux/light/results.json) | Planned | Check adaptive column counts, keyboard focus and pinned headers during resizing. |
| [`HSplitView`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Good to have | `GlassSplitView::horizontal` | [Partial](../evidence/interaction/splits/results.json) | [Partial](../evidence/interaction/splits/linux/light/results.json) | Planned | Compare resizing the parent, multiple panes, saved positions, native keyboard focus and screen readers. |
| [`VSplitView`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Good to have | `GlassSplitView::vertical` | [Partial](../evidence/interaction/splits/results.json) | [Partial](../evidence/interaction/splits/linux/light/results.json) | Planned | Compare resizing the parent, multiple panes, saved positions, native keyboard focus and screen readers. |
| [`ArrangementView`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Post-1.0 | — | Planned | Planned | Planned | Compare primary and secondary content under adaptive constraints. |
| [`ViewThatFits`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Good to have | `GlassViewThatFits` | [Partial](../evidence/interaction/adaptive/results.json) | [Partial](../evidence/interaction/adaptive/linux/light/results.json) | Planned | Compare flexible and localized content, keyboard focus and accessibility when the selected child changes. |
| [`GeometryReader`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Good to have | `GlassGeometryReader` | [Partial](../evidence/interaction/adaptive/results.json) | [Partial](../evidence/interaction/adaptive/linux/light/results.json) | Planned | Compare safe areas, transforms, nested scrolling and layout changes during animation. |
| [`Spacer`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Must have | `GlassStack::spacer` | [Partial](../evidence/interaction/stacks/results.json) | [Partial](../evidence/interaction/stacks/linux/light/results.json) | [Partial](../evidence/interaction/stacks/windows/light/results.json) | Check intrinsic minimums, nested stacks, fractional scale and underflow. |

## Images, drawing and motion

| Apple API | Priority | Rust | macOS | Linux | Windows | Next comparison |
| --- | --- | --- | --- | --- | --- | --- |
| [`Image`](https://developer.apple.com/documentation/swiftui/images) | Must have | `GlassImage` | [Partial](../evidence/interaction/images/results.json) | [Partial](../evidence/interaction/images/linux/light/results.json) | [Partial](../evidence/interaction/images/windows/light/results.json) | Check symbols, cap insets, tiling, interpolation, named assets and accessible labels. Check fractional Windows display scales. |
| [`AsyncImage`](https://developer.apple.com/documentation/swiftui/images) | Good to have | — | Planned | Planned | Planned | Match loading, failure, cancellation, replacement and transition behavior. |
| [`Canvas`](https://developer.apple.com/documentation/swiftui/drawing-and-graphics) | Good to have | `GlassCanvas` | [Partial](../evidence/interaction/paths/results.json) | [Partial](../evidence/interaction/paths/linux/light/results.json) | Planned | Compare symbols, blend modes, nonrectangular clips, transforms and accessibility. |
| [`TimelineView`](https://developer.apple.com/documentation/swiftui/drawing-and-graphics) | Post-1.0 | — | Planned | Planned | Planned | Match update schedules, pauses and reduced cadence. |
| [`PhaseAnimator`](https://developer.apple.com/documentation/swiftui/animations) | Post-1.0 | — | Planned | Planned | Planned | Verify phase progression, triggers, interruption and reduced motion. |
| [`KeyframeAnimator`](https://developer.apple.com/documentation/swiftui/animations) | Post-1.0 | — | Planned | Planned | Planned | Check duration, timing curves and retargeting of independent tracks. |
| [`Color`](https://developer.apple.com/documentation/swiftui/drawing-and-graphics) | Must have | `GlassColor` | [Partial](../evidence/interaction/gradients/results.json) | [Partial](../evidence/interaction/gradients/linux/light/results.json) | [Partial](../evidence/interaction/gradients/windows/light/results.json) | Compare wide gamut, system colors, contrast changes and translucent blending over glass. |
| [`LinearGradient`](https://developer.apple.com/documentation/swiftui/drawing-and-graphics) | Good to have | `GlassGradient::linear` | [Partial](../evidence/interaction/gradients/results.json) | [Partial](../evidence/interaction/gradients/linux/light/results.json) | [Partial](../evidence/interaction/gradients/windows/light/results.json) | Check repeated stops, alternate interpolation spaces, dynamic updates and compositing over glass. |
| [`RadialGradient`](https://developer.apple.com/documentation/swiftui/drawing-and-graphics) | Good to have | `GlassGradient::radial` | [Partial](../evidence/interaction/gradients/results.json) | [Partial](../evidence/interaction/gradients/linux/light/results.json) | [Partial](../evidence/interaction/gradients/windows/light/results.json) | Compare animated centers, reversed radii and clipped or transformed gradients. |
| [`AngularGradient`](https://developer.apple.com/documentation/swiftui/drawing-and-graphics) | Post-1.0 | `GlassGradient::angular` | [Partial](../evidence/interaction/gradients/results.json) | [Partial](../evidence/interaction/gradients/linux/light/results.json) | [Partial](../evidence/interaction/gradients/windows/light/results.json) | Resolve single-pixel seam differences at 1× and compare multiple turns and animated angles. |
| [`MeshGradient`](https://developer.apple.com/documentation/swiftui/drawing-and-graphics) | Post-1.0 | — | Planned | Planned | Planned | Match moving control points, edge colors and interpolation. |

## Shapes and masks

| Apple API | Priority | Rust | macOS | Linux | Windows | Next comparison |
| --- | --- | --- | --- | --- | --- | --- |
| [`Rectangle`](https://developer.apple.com/documentation/swiftui/shapes) | Must have | `GlassShape` | [Partial](../evidence/interaction/shapes/results.json) | [Partial](../evidence/interaction/shapes/linux/light/results.json) | [Partial](../evidence/interaction/shapes/windows/light/results.json) | Compare clipping, fractional pixel alignment and accessible hosts. |
| [`RoundedRectangle`](https://developer.apple.com/documentation/swiftui/shapes) | Must have | `GlassShape` | [Partial](../evidence/interaction/shapes/results.json) | [Partial](../evidence/interaction/shapes/linux/light/results.json) | [Partial](../evidence/interaction/shapes/windows/light/results.json) | Extend continuous glass corners to ordinary fills and strokes. Check animation and clipping. |
| [`UnevenRoundedRectangle`](https://developer.apple.com/documentation/swiftui/shapes) | Post-1.0 | `GlassShape` | [Partial](../evidence/interaction/shapes/results.json) | [Partial](../evidence/interaction/shapes/linux/light/results.json) | [Partial](../evidence/interaction/shapes/windows/light/results.json) | Compare interpolation, large radii and continuous corners. Live glass needs a shader with four independent radii. |
| [`ConcentricRectangle`](https://developer.apple.com/documentation/swiftui/shapes) | Post-1.0 | `GlassContainerShape::concentric` | [Partial](../evidence/interaction/paths/results.json) | [Partial](../evidence/interaction/paths/linux/light/results.json) | Planned | Compare uneven margins, minimum radii, automatic window corners and animated changes. |
| [`ContainerRelativeShape`](https://developer.apple.com/documentation/swiftui/shapes) | Good to have | `GlassContainerShape::relative` | [Partial](../evidence/interaction/paths/results.json) | [Partial](../evidence/interaction/paths/linux/light/results.json) | Planned | Compare noncircular containers, asymmetric margins, layout direction and automatic inheritance. |
| [`DefaultGlassEffectShape`](https://developer.apple.com/documentation/swiftui/shapes) | Good to have | `GlassSurface::default_shape` | [Partial](../evidence/interaction/shapes/results.json) | [Partial](../evidence/interaction/shapes/linux/light/results.json) | [Partial](../evidence/interaction/shapes/windows/light/results.json) | Compare continuous scrolling and more sizes, improve the 1× compact gray rim in Windows dark appearance. |
| [`Circle`](https://developer.apple.com/documentation/swiftui/shapes) | Must have | `GlassShape` | [Partial](../evidence/interaction/shapes/results.json) | [Partial](../evidence/interaction/shapes/linux/light/results.json) | [Partial](../evidence/interaction/shapes/windows/light/results.json) | Check clipping, edge highlights over moving content and accessible focus rings. |
| [`Ellipse`](https://developer.apple.com/documentation/swiftui/shapes) | Post-1.0 | `GlassShape` | [Partial](../evidence/interaction/shapes/results.json) | [Partial](../evidence/interaction/shapes/linux/light/results.json) | [Partial](../evidence/interaction/shapes/windows/light/results.json) | Improve 1× Windows border coverage, check extreme proportions and add a live glass mask. |
| [`Capsule`](https://developer.apple.com/documentation/swiftui/shapes) | Must have | `GlassShape` | [Partial](../evidence/interaction/shapes/results.json) | [Partial](../evidence/interaction/shapes/linux/light/results.json) | [Partial](../evidence/interaction/shapes/windows/light/results.json) | Compare continuous ends, changing insets and animated optical bounds. |
| [`Path`](https://developer.apple.com/documentation/swiftui/shapes) | Good to have | `GlassPath` | [Partial](../evidence/interaction/paths/results.json) | [Partial](../evidence/interaction/paths/linux/light/results.json) | Planned | Compare dashed strokes, caps, joins, curved masks, edge hits and transformed paths. |

## Scenes and windows

| Apple API | Priority | Rust | macOS | Linux | Windows | Next comparison |
| --- | --- | --- | --- | --- | --- | --- |
| [`WindowGroup`](https://developer.apple.com/documentation/swiftui/windows) | Must have | `GlassWindowGroup` | [Partial](../evidence/interaction/library-settings-return/results.json) | [Partial](../evidence/interaction/library-settings-return/linux/light/results.json) | [Partial](../evidence/interaction/library-settings-return/windows/light/results.json) | Verify restoration after relaunch, document identity, hardware display scaling, and Mac assistive focus on the reactivated editor. |
| [`Window`](https://developer.apple.com/documentation/swiftui/windows) | Good to have | — | Planned | Planned | Planned | Match single-instance opening, sizing, title bar, focus and dismissal. |
| [`UtilityWindow`](https://developer.apple.com/documentation/swiftui/windows) | Post-1.0 | — | Planned | Planned | Planned | Verify auxiliary window activation, floating behavior and lifetime. |
| [`WindowVisibilityToggle`](https://developer.apple.com/documentation/swiftui/windows) | Post-1.0 | — | Planned | Planned | Planned | Match menu state and visibility across reopen and close. |
| [`MenuBarExtra`](https://developer.apple.com/documentation/swiftui/windows) | Good to have | — | Planned | Planned | Planned | Compare menu and panel styles, activation, focus and dismissal. |
| [`Settings`](https://developer.apple.com/documentation/swiftui/windows) | Must have | `GlassSettingsWindow` | [Partial](../evidence/interaction/library-settings/results.json) | [Partial](../evidence/interaction/library-speech/delivery/summary.json) | [Partial](../evidence/interaction/library-settings-access/windows/light/results.json) | Repeat Profile, close and return announcements with physical input. Compare pane navigation, reverse and conditional focus traversal, spoken updates and relaunch. |
| [`SettingsLink`](https://developer.apple.com/documentation/swiftui/windows) | Good to have | `GlassSettingsWindow, GlassButton` | [Partial](../evidence/interaction/library-settings/results.json) | [Partial](../evidence/interaction/library-speech/keymap/summary.json) | [Partial](../evidence/interaction/library-settings-access/windows/light/results.json) | Compare keyboard activation from different requesters and spoken focus after closing Settings. Orca announced Profile through the Linux button. |
| [`AlertScene`](https://developer.apple.com/documentation/swiftui/modal-presentations) | Post-1.0 | — | Planned | Planned | Planned | Check app-level alert presentation, action roles and dismissal. |
| [`DocumentGroup`](https://developer.apple.com/documentation/swiftui/documents) | Post-1.0 | — | Planned | Planned | Planned | Match document lifecycle, duplicate windows, saving and restoration. |
| [`DocumentGroupLaunchScene`](https://developer.apple.com/documentation/swiftui/documents) | Post-1.0 | — | Planned | Planned | Planned | Compare recent documents, templates and creation using the supported Apple reference. |
| [`DocumentLaunchView`](https://developer.apple.com/documentation/swiftui/documents) | Post-1.0 | — | Planned | Planned | Planned | Verify launch actions, template selection and accessible order. |
| [`NewDocumentButton`](https://developer.apple.com/documentation/swiftui/documents) | Post-1.0 | — | Planned | Planned | Planned | Match new-document action, availability and focus. |

## Platform-specific references

Reference only. Excluded from desktop parity totals.

| Apple API | Scope |
| --- | --- |
| [`TextFieldLink`](https://developer.apple.com/documentation/swiftui/text-input-and-output) | watchOS text entry handoff. |
| [`TouchBar`](https://developer.apple.com/documentation/swiftui/toolbars) | Mac Touch Bar hardware and focus-specific controls. |
| [`AssistiveAccess`](https://developer.apple.com/documentation/swiftui/scenes) | Apple’s Assistive Access scene and simplified interface. |
| [`ImmersiveSpace`](https://developer.apple.com/documentation/swiftui/immersive-spaces) | visionOS immersive scene presentation. |
| [`RemoteImmersiveSpace`](https://developer.apple.com/documentation/swiftui/immersive-spaces) | Remote immersive presentation on compatible devices. |
| [`GeometryReader3D`](https://developer.apple.com/documentation/swiftui/layout-fundamentals) | Spatial coordinates and volume-dependent layout. |
| [`WKNotificationScene`](https://developer.apple.com/documentation/swiftui/watchkit-integration) | watchOS notification scene lifecycle. |
| [`CameraCaptureAccessory`](https://developer.apple.com/documentation/swiftui/scenes) | Camera capture accessory integration on supported Apple devices. |
| [`ExternalNonInteractiveAccessory`](https://developer.apple.com/documentation/swiftui/scenes) | External display accessory content on supported Apple devices. |

## Legacy SwiftUI references

Reference only. Excluded from desktop parity totals.

| Apple API | Scope |
| --- | --- |
| [`NavigationView`](https://developer.apple.com/documentation/swiftui/navigation) | Check migration to NavigationStack and NavigationSplitView. |
| [`MenuButton`](https://developer.apple.com/documentation/swiftui/menus-and-commands) | Use Menu for new implementations. |
| [`ContextMenu`](https://developer.apple.com/documentation/swiftui/menus-and-commands) | Compare the contextMenu modifier on current releases. |

## Companion frameworks

Reference only. Excluded from desktop parity totals.

| Apple API | Scope |
| --- | --- |
| [`PhotosPicker`](https://developer.apple.com/documentation/photosui/photospicker) | PhotosUI image selection and transfer. |
| [`Map`](https://developer.apple.com/documentation/mapkit/map) | MapKit map view, annotations and camera gestures. |
| [`Chart`](https://developer.apple.com/documentation/charts/chart) | Swift Charts marks, scales, axes and selection. |
| [`WebView`](https://developer.apple.com/documentation/webkit/webview) | WebKit browsing and navigation controls. |
| [`VideoPlayer`](https://developer.apple.com/documentation/avkit/videoplayer) | AVKit playback and transport controls. |
| [`SignInWithAppleButton`](https://developer.apple.com/documentation/authenticationservices/signinwithapplebutton) | AuthenticationServices sign-in button and account flow. |
| [`StoreView`](https://developer.apple.com/documentation/storekit/storeview) | StoreKit merchandise and purchase presentation. |
| [`ProductView`](https://developer.apple.com/documentation/storekit/productview) | StoreKit product and purchase control. |
| [`SubscriptionStoreView`](https://developer.apple.com/documentation/storekit/subscriptionstoreview) | StoreKit subscription choices and terms. |

## Maintenance

Run `python3 scripts/progress.py --remaining` to list the backlog. Use `python3 scripts/progress.py --remaining Windows --tier must` for the Windows 1.0 backlog. The other tier keys are `good` and `post-1.0`. The release checks always cover the full project.

Edit [the inventory](swiftui-components.json). Add the Rust export and a platform result with its evidence path when a comparison lands. Run `python3 scripts/progress.py --write`, then `python3 scripts/progress.py`. On a Mac with the macOS, watchOS and visionOS SDKs, add `--sdk` to check the listed SwiftUI names. Review new APIs and explain any change to the denominator.

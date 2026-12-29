# Glassloom 0.3 controls

<!-- Generated from control-catalog.json and swiftui-components.json by scripts/progress.py --write. -->

Choose a control by task. On desktop, use the same Rust types on macOS, Windows and Linux. On Web, the table lists related exports from the versioned module directory. Some workflows also use HTML controls, CSS or application code.

[Platform setup](integration.md#try-glassloom-03) · [Web imports](../ports/web/README.md#load-only-the-controls-a-page-uses) · [Full verification record](components.md)

104 entries, 15 grouped variants, 5 shared actions and 10 deferred roles. Each variant and action retains its own verification record. [See the deferred capabilities and their current coverage](roadmap.md#deferred-capabilities).

## Glass and grouping

| Control | Rust | Web export | Variants and actions |
| --- | --- | --- | --- |
| [glassEffect](integration.md#put-glass-behind-content) | `GlassSurface`, `GlassSurface::default_shape` | `mountSurface` | `DefaultGlassEffectShape` |
| [GlassEffectContainer](integration.md#group-two-toolbar-buttons) | `GlassSurface` | `mountSurface` | — |
| [Material](integration.md#choose-a-standard-material) | `GlassMaterialThickness`, `GlassMaterialSurface`, `GlassMaterialForeground` | `materialLayer` | — |
| [ControlGroup](integration.md#adapt-a-toolbar-to-available-width) | `GlassControlGroup` | — | — |
| [GroupBox](integration.md#build-a-settings-form) | `GlassGroupBox` | — | — |
| [Form](integration.md#build-a-settings-form) | `GlassForm` | — | — |
| [LabeledContent](integration.md#build-a-settings-form) | `GlassLabeledContent` | — | — |
| [Divider](integration.md#lay-out-a-glass-panel) | `GlassStack::divider` | — | — |

## Buttons and links

| Control | Rust | Web export | Variants and actions |
| --- | --- | --- | --- |
| [Button](integration.md#add-a-glass-button) | `GlassButton`, `GlassFieldClipboard` | `mountGlassButton` | Paste |
| [Link](integration.md#add-links-and-labels) | `GlassLink` | `setLinkDestination` | — |
| [SharePreview](integration.md#share-a-postcard) | `GlassSharePreview`, `GlassShareItem::review` | `mountShareLink` | — |
| [ShareLink](integration.md#share-a-postcard) | `GlassShareLink`, `GlassShareItem`, `GlassShareResult` | `mountShareLink` | — |
| [HelpLink](integration.md#add-links-and-labels) | `GlassHelpLink` | `mountHelpLink` | — |
| [EditButton](integration.md#import-and-organize-documents) | `GlassButton::edit` | `mountDocumentLaunchView` | — |

## Values and selection

| Control | Rust | Web export | Variants and actions |
| --- | --- | --- | --- |
| [Toggle](integration.md#add-a-glass-switch) | `GlassSwitch`, `GlassCheckbox`, `GlassButton::toggle` | `mountSwitch` | — |
| [Picker](integration.md#add-a-segmented-picker) | `GlassSegmentedPicker` | `mountPicker` | — |
| [Slider](integration.md#add-a-glass-slider) | `GlassSlider` | `mountTouchSlider` | — |
| [Stepper](integration.md#add-a-stepper) | `GlassStepper` | `mountStepper` | — |
| [DatePicker](integration.md#choose-calendar-dates) | `GlassDatePicker` | `mountDatePicker` | — |
| [ColorPicker](integration.md#anchor-a-popover-and-edit-a-color) | `GlassColorPicker` | `mountColorPicker` | — |

## Text and indicators

| Control | Rust | Web export | Variants and actions |
| --- | --- | --- | --- |
| [Text](integration.md#choose-a-text-style) | `GlassText` | — | — |
| [Label](integration.md#add-links-and-labels) | `GlassLabel` | — | — |
| [TextField](integration.md#edit-single-line-fields) | `GlassTextField`, `GlassTextInputBorderShape`, `GlassRenameButton` | — | `TextInputBorderShape`, `RenameButton` |
| [SecureField](integration.md#edit-single-line-fields) | `GlassSecureField` | `mountSecureField` | — |
| [TextEditor](integration.md#edit-a-styled-note) | `GlassTextEditor`, `GlassCommandMenu::edit`, `GlassTextFormattingCommand` | `mountTextEditor` | `TextEditingCommands`, `TextFormattingCommands` |
| [ProgressView](integration.md#show-progress-and-capacity) | `GlassProgressView` | `setIndicator` | — |
| [ContentUnavailableView](integration.md#search-a-collection) | `GlassContentUnavailableView` | `mountSearch` | — |

## Menus and commands

| Control | Rust | Web export | Variants and actions |
| --- | --- | --- | --- |
| [Menu](integration.md#add-a-glass-menu) | `GlassMenu` | `mountCommands` | — |
| [contextMenu](integration.md#act-on-a-library-row) | `GlassMenu` | — | — |
| [CommandMenu](integration.md#add-a-glass-menu) | `GlassCommandMenu` | `mountCommands` | — |
| [CommandGroup](integration.md#route-application-commands) | `GlassCommandGroup`, `GlassCommandMenu::view`, `GlassCommand` | `placeCommandGroup` | Toggle inspector, Toggle toolbar or customize it, Import from a device |
| [SidebarCommands](integration.md#route-application-commands) | `GlassCommandGroup::sidebar` | — | — |

## Navigation and search

| Control | Rust | Web export | Variants and actions |
| --- | --- | --- | --- |
| [NavigationStack](integration.md#navigate-between-views) | `GlassNavigationStack` | `mountNavigationStack` | — |
| [NavigationLink](integration.md#navigate-between-views) | `GlassNavigationLink` | `mountNavigationStack` | — |
| [NavigationSplitView](integration.md#navigate-between-views) | `GlassNavigationSplitView` | `mountNavigationColumns` | — |
| [TabView](integration.md#navigate-between-views) | `GlassTabView` | `mountTabDock` | — |
| [Tab](integration.md#navigate-between-views) | `GlassTab` | `mountTabs` | — |
| [TabSection](integration.md#group-tabs-and-arrange-panes) | `GlassTabSection` | `mountTabDock` | — |
| [inspector](integration.md#pin-controls-and-show-an-inspector) | `GlassInspector` | `mountInspector` | — |
| [searchable](integration.md#search-a-collection) | `GlassSearch` | `mountSearch` | — |
| [searchSuggestions](integration.md#search-a-collection) | `GlassSearch::suggestions` | `mountSearch` | — |
| [searchScopes](integration.md#search-a-collection) | `GlassSearch::scopes` | `mountSearch` | — |

## Toolbars and chrome

| Control | Rust | Web export | Variants and actions |
| --- | --- | --- | --- |
| [ToolbarItem](integration.md#adapt-a-toolbar-to-available-width) | `GlassToolbar` | `mountToolbar` | — |
| [ToolbarItemGroup](integration.md#group-two-toolbar-buttons) | `GlassToolbarGroup` | `mountToolbar` | — |
| [ToolbarSpacer](integration.md#adapt-a-toolbar-to-available-width) | `GlassToolbarSpacer` | `mountToolbar` | — |
| [toolbar](integration.md#adapt-a-toolbar-to-available-width) | `GlassToolbar`, `GlassDefaultToolbarItem`, `GlassToolbarPlacement`, `GlassAdaptiveToolbar`, `GlassMenu` | `mountToolbar` | `DefaultToolbarItem`, `ToolbarOverflowMenu` |
| [ToolbarTitleMenu](integration.md#add-a-glass-menu) | `GlassMenu::toolbar_title` | `mountToolbarTitleMenu` | — |
| [safeAreaBar](integration.md#pin-controls-and-show-an-inspector) | `GlassSafeAreaBar` | `scrollEdgeLayer` | — |
| [scrollEdgeEffectStyle](integration.md#pin-controls-and-show-an-inspector) | `GlassScrollEdgeStyle` | `scrollEdgeLayer` | — |

## Presentations and files

| Control | Rust | Web export | Variants and actions |
| --- | --- | --- | --- |
| [sheet](integration.md#present-a-confirmation-sheet) | `GlassSheet` | `mountPresentation` | — |
| [popover](integration.md#anchor-a-popover-and-edit-a-color) | `GlassPopover` | `mountPopover` | — |
| [alert](integration.md#present-a-confirmation-sheet) | `GlassSheet` | `mountConfirmation` | — |
| [confirmationDialog](integration.md#present-a-confirmation-sheet) | `GlassSheet` | `mountConfirmation` | — |
| [fullScreenCover](integration.md#swipe-rows-and-present-details) | `GlassPresentation::full_screen_cover` | `mountPresentation` | — |
| [presentationDetents](integration.md#swipe-rows-and-present-details) | `GlassPresentationDetent`, `GlassPresentation::sheet` | `mountPresentation` | — |
| [fileImporter](integration.md#import-and-organize-documents) | `GlassFileImporter` | `createDocumentLibrary` | — |
| [fileExporter](integration.md#import-and-organize-documents) | `GlassFileExporter` | `downloadDocument` | — |

## Lists and tables

| Control | Rust | Web export | Variants and actions |
| --- | --- | --- | --- |
| [List](integration.md#build-a-sidebar) | `GlassList` | — | — |
| [OutlineGroup](integration.md#build-a-sidebar) | `GlassListRow` | `mountTree` | — |
| [DisclosureGroup](integration.md#build-a-sidebar) | `GlassListRow` | `mountDisclosure` | — |
| [Section](integration.md#build-a-settings-form) | `GlassListSection` | — | — |
| [ForEach](integration.md#scroll-through-a-collection) | `GlassListSection` | `mountForEach` | — |
| [Group](integration.md#build-a-settings-form) | `GlassGroup` | — | — |
| [badge](integration.md#build-a-sidebar) | `GlassListRow` | — | — |
| [refreshable](integration.md#load-and-refresh-an-image) | `GlassRefreshable` | `mountRefreshable` | — |
| [swipeActions](integration.md#swipe-rows-and-present-details) | `GlassSwipeActions`, `GlassSwipeAction` | `mountSwipeActions` | — |
| [Table](integration.md#build-a-table) | `GlassTable`, `GlassDisclosureTableRow` | `mountTable` | `DisclosureTableRow` |
| [TableColumn](integration.md#build-a-table) | `GlassTableColumn` | `mountTable` | — |
| [TableRow](integration.md#build-a-table) | `GlassTableRow` | `mountTable` | — |

## Layout and scrolling

| Control | Rust | Web export | Variants and actions |
| --- | --- | --- | --- |
| [ScrollView](integration.md#scroll-variable-sized-content) | `GlassScrollView` | — | — |
| [ScrollViewReader](integration.md#scroll-variable-sized-content) | `GlassScrollReader` | `mountLazyCollection` | — |
| [HStack](integration.md#lay-out-a-glass-panel) | `GlassStack::horizontal` | — | — |
| [VStack](integration.md#lay-out-a-glass-panel) | `GlassStack::vertical` | — | — |
| [ZStack](integration.md#lay-out-a-glass-panel) | `GlassLayers` | — | — |
| [LazyHStack](integration.md#scroll-through-a-collection) | `GlassScrollView::horizontal` | `mountLazyCollection` | — |
| [LazyVStack](integration.md#scroll-through-a-collection) | `GlassScrollView::vertical` | `mountLazyCollection` | — |
| [Grid](integration.md#scroll-through-a-collection) | `GlassGrid` | `loadIntrinsicGrid` | — |
| [GridRow](integration.md#scroll-through-a-collection) | `GlassGridRow` | `loadIntrinsicGrid` | — |
| [Lazy grids](integration.md#scroll-through-a-collection) | `GlassScrollView::vertical`, `GlassScrollView::horizontal` | `mountLazyCollection` | `LazyVGrid`, `LazyHGrid` |
| [Split panes](integration.md#resize-two-panes) | `GlassSplitView::vertical`, `GlassSplitView::horizontal` | `mountSplitPanes` | `VSplitView`, `HSplitView` |
| [ArrangementView](integration.md#group-tabs-and-arrange-panes) | `GlassArrangementView` | `mountArrangement` | — |
| [ViewThatFits](integration.md#adapt-to-available-space) | `GlassViewThatFits` | `mountViewThatFits` | — |
| [GeometryReader](integration.md#adapt-to-available-space) | `GlassGeometryReader` | `mountGeometryReader` | — |
| [Spacer](integration.md#lay-out-a-glass-panel) | `GlassStack::spacer` | — | — |

## Images, drawing and motion

| Control | Rust | Web export | Variants and actions |
| --- | --- | --- | --- |
| [Image](integration.md#draw-a-bitmap-behind-glass) | `GlassImage` | `drawBitmap` | — |
| [AsyncImage](integration.md#load-and-refresh-an-image) | `GlassAsyncImage` | `createAsyncImage` | — |
| [Canvas](integration.md#draw-a-path-in-a-canvas) | `GlassCanvas` | `mountCanvas` | — |
| TimelineView | `GlassTimelineView` | `createTimeline` | — |
| PhaseAnimator | `GlassPhaseAnimator` | `createPhases` | — |
| [Color](integration.md#place-color-behind-glass) | `GlassColor` | — | — |
| [Gradients](integration.md#place-color-behind-glass) | `GlassGradient::linear`, `GlassGradient::radial`, `GlassGradient::angular` | `createGradient` | `LinearGradient`, `RadialGradient`, `AngularGradient` |

## Shapes and masks

| Control | Rust | Web export | Variants and actions |
| --- | --- | --- | --- |
| [Rectangle](integration.md#draw-shapes) | `GlassShape` | `shapeLayer` | — |
| [RoundedRectangle](integration.md#draw-shapes) | `GlassShape` | `shapeLayer` | — |
| [UnevenRoundedRectangle](integration.md#draw-shapes) | `GlassShape` | — | — |
| [ContainerRelativeShape](integration.md#draw-a-path-in-a-canvas) | `GlassContainerShape::relative`, `GlassContainerShape::concentric` | `createContainerShape` | `ConcentricRectangle` |
| [Circles and ellipses](integration.md#draw-shapes) | `GlassShape` | — | `Circle`, `Ellipse` |
| [Capsule](integration.md#draw-shapes) | `GlassShape` | `shapeLayer` | — |
| [Path](integration.md#draw-a-path-in-a-canvas) | `GlassPath` | `mountCanvas` | — |

## Scenes and windows

| Control | Rust | Web export | Variants and actions |
| --- | --- | --- | --- |
| [WindowGroup](integration.md#open-a-searchable-library-window) | `GlassWindowGroup` | `createWindowGroup` | — |
| [Window](integration.md#open-a-searchable-library-window) | `GlassWindow`, `GlassWindow::visibility_toggle` | `createWindowGroup` | `WindowVisibilityToggle` |
| [MenuBarExtra](integration.md#add-a-status-item) | `GlassMenuBarExtra`, `GlassMenuBarStyle`, `GlassStatusItem` | `mountMenuExtra` | — |
| [Settings](integration.md#share-a-settings-window) | `GlassSettingsWindow` | — | — |
| [SettingsLink](integration.md#share-a-settings-window) | `GlassSettingsWindow`, `GlassButton` | — | — |
| [DocumentGroup](integration.md#import-and-organize-documents) | `GlassDocumentGroup`, `GlassButton` | `createDocumentGroup` | New document |

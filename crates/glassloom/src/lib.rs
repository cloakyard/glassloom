//! Liquid Glass surfaces and controls for native GPUI windows.
//!
//! # Start with a surface
//!
//! Add a [`GlassSurface`] as the first child of a sized, relative container.
//! Paint detailed content behind the container and add labels or controls after
//! the surface. The host owns input and accessibility. Use
//! [`GlassSurface::with_adaptive_foreground`] to pair text with a solid fallback.
//! For a translucent surface, use [`GlassSurface::with_foreground_over`] with one
//! known color or [`GlassSurface::with_foreground_over_samples`] for mixed artwork.
//!
//! - [`GlassMaterial`] selects Clear, Regular or Frosted. [`GlassSurface::at_strength`]
//!   interpolates between them at 0, 0.5 and 1.
//! - [`GlassProfiles`] shares calibration settings across controls.
//! - [`GlassAdaptiveMaterial`] opts sampled controls into a local glass appearance.
//! - [`GlassSlider`] and [`GlassButton`] handle interaction. [`GlassToolbarGroup`]
//!   lets several buttons share one surface.
//! - [`GlassAdaptiveToolbar`] adapts actions to the available width.
//!   [`GlassTable`] and [`GlassSplitView`] support resizable layouts.
//!
//! # Compatibility
//!
//! Import window and element types through `glassloom::gpui`.
//! The packaged Linux example also uses `glassloom::gpui_linux` for startup.
//! macOS uses Metal. Windows defaults to opaque controls and offers experimental
//! D3D11 glass through the `windows-glass` feature.
//!
//! See the [0.3 integration guide](https://github.com/cloakyard/glassloom/blob/dev/docs/integration.md#what-changed-for-existing-apps)
//! for action menus, adaptive label contrast and interrupted drags.

mod activity;
mod animation;
pub use animation::{
    GlassInterpolation, GlassKeyframeAnimator, GlassPhaseAnimator, GlassTimelineFrame,
    GlassTimelineView,
};
mod alert_scene;
pub use alert_scene::GlassAlertScene;
mod adaptive;
mod adaptive_material;
pub use adaptive_material::{GlassAdaptiveMaterial, GlassMaterialHistory};
mod arrangement;
pub use adaptive::{GlassGeometry, GlassGeometryReader, GlassViewThatFits};
pub use arrangement::{GlassArrangementFrames, GlassArrangementPlacement, GlassArrangementView};
mod calendar;
pub use calendar::{
    GlassCalendarLabels, GlassCalendarPicker, GlassCalendarSize, GlassDate, GlassDatePicker,
    GlassDateRange, GlassMultiDatePicker,
};
mod calibration;
use calibration::{Environment, Lens};
pub use calibration::{GlassCalibration, GlassParameter, GlassProfiles};
mod button;
#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
mod button_access;
mod checkbox;
mod collection;
mod color_picker;
mod control_style;
mod document;
pub use document::GlassDocumentGroup;
pub mod commands;
pub use checkbox::{CheckState, GlassCheckbox};
pub use collection::{
    GlassGrid, GlassGridRow, GlassIntrinsicGrid, GlassRowSize, GlassSafeAreaBar, GlassScrollAnchor,
    GlassScrollEdgeStyle, GlassScrollReader, GlassScrollView, GlassTrackSizes,
};
pub use color_picker::GlassColorPicker;
pub use commands::{
    GlassCommand, GlassCommandError, GlassCommandGroup, GlassCommandMenu, GlassCommandPlacement,
    GlassCommands,
};
mod direction;
pub use direction::GlassLayoutDirection;
mod corner_scope;
pub use corner_scope::GlassCornerScope;
mod drawing;
pub use drawing::{GlassCanvas, GlassContainerShape, GlassDrawing, GlassPath};
mod editor;
pub use editor::{
    GlassTextAttributes, GlassTextDocument, GlassTextDocumentError, GlassTextEditorMetrics,
    GlassTextFormattingCommand, GlassTextSpan,
};
mod extra;
mod field;
pub use extra::{GlassMenuBarExtra, GlassMenuBarStyle, GlassStatusItem};
mod share;
pub use share::{GlassShareItem, GlassShareLink, GlassSharePreview, GlassShareResult};
mod files;
pub use field::{
    GlassField, GlassFieldClipboard, GlassFieldSubmit, GlassSecureField, GlassTextEditor,
    GlassTextField, GlassTextInputBorderShape,
};
pub use files::{GlassFileExporter, GlassFileImporter, GlassFileMover, GlassFileResult};
mod focus;
mod form;
pub use form::{
    GlassForm, GlassFormSection, GlassGroup, GlassGroupBox, GlassGroupedForm, GlassLabeledContent,
};
mod bitmap;
pub use bitmap::{GlassAsyncImage, GlassImage, GlassImageData, GlassImagePhase};
mod refresh;
pub use refresh::GlassRefreshable;
mod gradient;
pub use gradient::{GlassColor, GlassGradient, GlassMeshError, GlassMeshGradient};
mod indicators;
mod progress_timer;
pub use indicators::{GlassGauge, GlassProgressView};
mod frame;
pub use frame::{
    GlassBuffering, GlassFramePacing, request_glass_frame, use_system_window_background,
    window_backdrop,
};
mod label;
mod launch;
mod typography;
pub use label::{GlassLabel, GlassLabelStyle, GlassText};
pub use launch::{GlassDocumentLaunchView, GlassRenameButton, GlassRenameEvent};
pub use typography::GlassTextStyle;
mod list;
#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
mod outline_access;
mod table;
pub use list::{GlassList, GlassListRow, GlassListSection, GlassListState};
pub use table::{
    EditTablePosition, GlassDisclosureTableRow, GlassTable, GlassTableColumn, GlassTableData,
    GlassTableGroupMove, GlassTableMove, GlassTableMoveDirection, GlassTablePosition,
    GlassTableRow, GlassTableSelection, GlassTableState, GlassTableWidthRange,
};
mod material;
mod menu;
pub use material::{GlassMaterialForeground, GlassMaterialSurface, GlassMaterialThickness};
mod navigation;
pub use menu::{GlassMenu, GlassMenuItems, GlassMenuSurface};
pub use navigation::{
    GlassNavigationColumn, GlassNavigationLink, GlassNavigationPressure,
    GlassNavigationPressureFrame, GlassNavigationSplitView, GlassNavigationStack,
    GlassNavigationVisibility, GlassTab, GlassTabAccessoryPlacement, GlassTabBarLayout,
    GlassTabBarMetrics, GlassTabDrag, GlassTabDragFrame, GlassTabElasticity, GlassTabLens,
    GlassTabMotion, GlassTabSearch, GlassTabSearchFrame, GlassTabSearchStage, GlassTabSearchTarget,
    GlassTabSection, GlassTabView,
};
mod morph;
pub use morph::{GlassMorph, GlassMorphFrame};
mod pair_motion;
pub use pair_motion::{GlassPairMotion, GlassPairSpring};
mod spring;
pub use spring::{GlassSpring, GlassSpringSample};
mod picker;
#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
mod picker_access;
pub use picker::GlassSegmentedPicker;
mod popover;
pub use popover::{GlassPopover, GlassPopoverDismissal, GlassPopoverEdge};
mod search;
pub use search::{GlassContentUnavailableView, GlassSearch, GlassSearchSubmit};
mod shape;
pub use shape::GlassShape;
mod swipe;
pub use swipe::{GlassSwipeAction, GlassSwipeActions};
mod presentation;
pub use presentation::{GlassPresentation, GlassPresentationDetent, GlassPresentationLayout};
mod sheet;
mod sheet_motion;
pub use sheet::{GlassSheet, SheetAction};
mod slider;
#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
mod slider_access;
mod value_range;
pub use value_range::GlassValueRange;
mod slider_control;
pub use slider_control::GlassSlider;
mod split;
pub use split::{GlassInspector, GlassSplitView};
mod stack;
pub use stack::{GlassLayers, GlassStack};
mod stepper;
pub use stepper::GlassStepper;
mod settings_window;
mod switch;
mod toolbar;
mod toolbar_group;
mod toolbar_highlight;
mod touch;
pub use touch::GlassControlPresentation;
mod window_group;
#[cfg(all(target_os = "windows", not(gpui_accesskit)))]
mod windows_access;
pub use button::{GlassButton, GlassButtonSize, GlassButtonStyle, GlassHelpLink, GlassLink};
pub use gpui;
/// Platform constructors for standalone GPUI desktop applications.
#[cfg(all(gpui_accesskit, any(target_os = "macos", target_os = "windows")))]
pub use gpui_linux as gpui_platform;
use gpui::{Axis, Bounds, Canvas, IntoElement, Pixels, Styled, Window, canvas, fill, px, rgb};
pub use settings_window::{GlassSettingsWindow, GlassWindow};
pub use slider::{GlassSliderThumb, GlassSliderThumbFrame};
pub use switch::{GlassSwitch, GlassSwitchFrame, GlassSwitchMotion, GlassSwitchThumb};
pub use toolbar::{
    GlassAdaptiveToolbar, GlassControlGroup, GlassDefaultToolbarItem, GlassToolbar,
    GlassToolbarAction, GlassToolbarMetrics, GlassToolbarPlacement, GlassToolbarSpacer,
};
pub use toolbar_group::GlassToolbarGroup;
pub use window_group::GlassWindowGroup;

// Rendering and foreground colors use the same per-window preferences,
// including changes delivered while the appearance stays light or dark.
fn reduced_transparency(window: &Window) -> bool {
    #[cfg(any(target_os = "windows", target_os = "macos"))]
    {
        window.reduced_transparency()
    }
    #[cfg(not(any(target_os = "windows", target_os = "macos")))]
    {
        let _ = window;
        false
    }
}

// Custom canvases can supply transient, invalid layout during resize.
// Validate before computing corners, submitting a lens or painting solid quads.
fn valid_surface_bounds(bounds: Bounds<Pixels>) -> bool {
    bounds.size.width > Pixels::ZERO
        && bounds.size.height > Pixels::ZERO
        && f32::from(bounds.right()).is_finite()
        && f32::from(bounds.bottom()).is_finite()
}

fn can_sample_backdrop(opaque: bool, reduced: bool) -> bool {
    #[cfg(target_os = "windows")]
    if !cfg!(feature = "windows-glass") {
        return false;
    }
    !opaque && !reduced
}

fn can_sample_material(opaque: bool) -> bool {
    can_sample_backdrop(opaque, false)
        && cfg!(any(
            target_os = "macos",
            target_os = "windows",
            gpui_accesskit
        ))
}

/// Named positions on the glass strength scale.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassMaterial {
    Clear,
    Regular,
    /// Project preset calibrated against thick SwiftUI material over regular glass.
    Frosted,
}

impl GlassMaterial {
    pub const fn strength(self) -> f32 {
        match self {
            Self::Clear => 0.,
            Self::Regular => 0.5,
            Self::Frosted => 1.,
        }
    }

    /// Approximate SwiftUI Regular glass at an app-supplied macOS 27 tint amount.
    /// This does not read or change system settings. Values clamp to 0..=1.
    /// Measured in active Aqua and Dark Aqua windows. The strongest tint
    /// exceeds the available frost range. NaN selects untinted Regular.
    pub fn regular_strength_for_tint(amount: f32, dark: bool) -> f32 {
        let stops = if dark {
            [0.5, 0.55, 0.55, 0.85, 1.]
        } else {
            [0.5, 0.6, 0.75, 0.95, 1.]
        };
        let position = if amount.is_nan() {
            0.
        } else {
            amount.clamp(0., 1.)
        } * 4.;
        let index = (position as usize).min(3);
        stops[index] + (stops[index + 1] - stops[index]) * (position - index as f32)
    }
}

/// A decorative background. Input and accessibility belong to its host control.
#[derive(Clone, Copy, Debug)]
pub struct GlassSurface {
    adaptive_material: Option<bool>,
    material_dark: Option<bool>,
    backing: f32,
    strength: f32,
    radius: Pixels,
    opaque: bool,
    paired_tones: Option<[u8; 2]>,
    #[cfg(all(target_os = "linux", gpui_accesskit))]
    reveal_white_ink: Option<bool>,
    refracts: bool,
    pull_sheet: bool,
    continuous: bool,
    axis: Axis,
    diameters: [Pixels; 3],
    explicit_gaps: Option<[Pixels; 2]>,
    members: u8,
    gap: Pixels,
    spacing: Pixels,
}

struct GroupGeometry {
    bounds: Bounds<Pixels>,
    length: Pixels,
    cross: Pixels,
    gap: Pixels,
    offset: Pixels,
    radius: Pixels,
}

// The resting thumb is painted over the live lens. Its uncovered fraction
// must transmit exactly `lift` of the lens, including for translucent thumbs.
// An opaque thumb would otherwise turn the lens on at full opacity the
// instant lift leaves zero, flashing its antialiased edge through the thumb.
// Ease in over the first 1/16. The center blend error is at most 1/64.
fn thumb_lens_opacity(lift: f32, resting_alpha: f32) -> f32 {
    let uncovered = lift + (1. - resting_alpha) * (1. - lift);
    lift / uncovered.max(1. / 16.)
}

fn paint_thumb_cap(window: &mut Window, bounds: Bounds<Pixels>, color: gpui::Hsla) {
    // The resting slider and switch need the same soft edge on a white
    // panel. Paint it after sampling the rail and fade it with the cap so
    // it cannot tint the refracted image or linger at full lift.
    if color.a > 0. && button::standard_contrast(window) {
        let shadow = gpui::BoxShadow {
            color: gpui::Hsla::from(gpui::rgb(0)).opacity(0.14 * color.a),
            offset: gpui::point(px(0.), px(1.5)),
            blur_radius: px(4.),
            spread_radius: px(0.),
            #[cfg(gpui_accesskit)]
            inset: false,
        };
        let radius = bounds.size.height * 0.5;
        #[cfg(gpui_accesskit)]
        window.paint_drop_shadows(bounds, radius.into(), &[shadow]);
        #[cfg(not(gpui_accesskit))]
        window.paint_shadows(bounds, radius.into(), &[shadow]);
    }
    #[cfg(all(target_os = "linux", gpui_accesskit))]
    window.paint_glass_thumb_cap(bounds, color);
    #[cfg(not(all(target_os = "linux", gpui_accesskit)))]
    window.paint_quad(fill(bounds, color).corner_radii(bounds.size.height * 0.5));
}

impl GlassSurface {
    pub fn new(material: GlassMaterial, radius: Pixels) -> Self {
        Self::at_strength(material.strength(), radius)
    }

    /// A clear, continuous surface for a sheet pulled over live content.
    /// Move the full panel under a clip. Its inner face stays sharp while
    /// the perimeter stretches the backdrop, including along straight edges.
    /// The host owns the gesture, foreground controls and any dimming outside.
    pub fn pull_sheet(radius: Pixels) -> Self {
        Self {
            pull_sheet: true,
            continuous: true,
            ..Self::new(GlassMaterial::Clear, radius)
        }
    }

    /// Set an app-controlled strength from 0 (Clear) through 0.5 (Regular) to 1 (Frosted).
    /// Out-of-range values clamp to the endpoints. NaN selects Regular.
    /// A NaN radius gives square corners. Invalid or empty bounds paint nothing.
    pub fn at_strength(value: f32, radius: Pixels) -> Self {
        let strength = if value.is_nan() {
            0.5
        } else {
            value.clamp(0., 1.)
        };
        Self {
            adaptive_material: None,
            material_dark: None,
            backing: 0.,
            strength,
            radius: if f32::from(radius).is_nan() {
                Pixels::ZERO
            } else {
                radius
            },
            opaque: false,
            paired_tones: None,
            #[cfg(all(target_os = "linux", gpui_accesskit))]
            reveal_white_ink: None,
            refracts: true,
            pull_sheet: false,
            continuous: false,
            axis: Axis::Horizontal,
            diameters: [Pixels::ZERO; 3],
            explicit_gaps: None,
            members: 1,
            gap: Pixels::ZERO,
            spacing: Pixels::ZERO,
        }
    }

    /// Attenuate busy content behind a single surface before sampling it.
    /// The backing follows the window appearance and leaves the lens and rim
    /// intact. Zero (default) preserves the backdrop. Solid fallbacks and
    /// multi-member groups ignore this setting.
    pub fn content_backing(mut self, opacity: f32) -> Self {
        self.backing = if opacity.is_nan() {
            0.
        } else {
            opacity.clamp(0., 1.)
        };
        self
    }

    /// Override [`GlassAdaptiveMaterial`] for this surface. Call before
    /// resolving a foreground over one or more known backdrop samples.
    pub fn adaptive_material(mut self, enabled: bool) -> Self {
        self.adaptive_material = Some(enabled);
        self
    }

    /// Select a solid background matching the window appearance, for example for reduced transparency.
    pub fn opaque(mut self, enabled: bool) -> Self {
        self.opaque = enabled;
        self
    }

    /// Show the surface when requested, keeping its host in the layout.
    ///
    /// While hidden, this child paints nothing. On Linux software Vulkan a
    /// visible host can prepare the single-surface shader after presentation,
    /// before the first reveal. Requests in one window share the same worker.
    /// If input arrives mid-preparation, a calibrated tint follows the current
    /// strength until the refracting surface is ready. Use this for likely
    /// interactions, since preparation can consume CPU even if the user
    /// never reveals the surface. This does not animate the
    /// transition or hide any siblings.
    pub fn reveal_when(self, visible: bool) -> Canvas<()> {
        if visible && !cfg!(all(target_os = "linux", gpui_accesskit)) {
            return self.into_element();
        }
        canvas(
            |_, _, _| (),
            move |bounds, _, window, cx| {
                #[cfg(all(target_os = "linux", gpui_accesskit))]
                if self.can_prepare_reveal(bounds, reduced_transparency(window)) {
                    if !visible {
                        window.prepare_glass(bounds, gpui::GlassPreparation::SURFACE);
                    } else if window.defer_glass_reveal(bounds) {
                        self.paint_reveal_tint(bounds, window, self.profile(window, cx));
                        return;
                    }
                }
                if visible {
                    self.paint_with_calibration(bounds, window, self.profile(window, cx));
                }
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }

    #[cfg(all(target_os = "linux", gpui_accesskit))]
    fn paint_reveal_tint(
        &self,
        bounds: Bounds<Pixels>,
        w: &mut Window,
        profile: &GlassCalibration,
    ) {
        let Some(g) = self.geometry(bounds) else {
            return;
        };
        let dark = self.dark(w);
        let tint = profile.reveal_tint(
            self.backing_color(dark),
            self.strength,
            calibration::SurfaceLight {
                dark,
                active: w.is_window_active(),
                contrast: !button::standard_contrast(w),
                adaptive: self.material_dark.is_some(),
            },
            self.reveal_white_ink,
        );
        // As for the thumb cap, a zero-blur shadow gives us an analytic
        // rounded rectangle without compiling a path or gradient pipeline.
        let face = gpui::BoxShadow {
            color: tint.into(),
            offset: Default::default(),
            blur_radius: Pixels::ZERO,
            spread_radius: Pixels::ZERO,
            inset: false,
        };
        w.paint_drop_shadows(g.bounds, g.radius.into(), &[face]);
    }

    #[cfg(any(test, all(target_os = "linux", gpui_accesskit)))]
    fn can_prepare_reveal(self, bounds: Bounds<Pixels>, reduced: bool) -> bool {
        self.members == 1
            && valid_surface_bounds(bounds)
            && can_sample_backdrop(self.opaque, reduced)
    }

    /// Resolve a surface and its label together during each render, after setting
    /// opacity. Apply the returned color to the foreground above this surface.
    ///
    /// With explicit opacity or macOS Reduce Transparency, this opts into a
    /// solid tone calibrated per material. Clear uses white text even in Aqua.
    /// Translucent surfaces retain the window's black or white foreground.
    /// For a known backdrop, use [`Self::with_foreground_over`].
    pub fn with_adaptive_foreground(self, window: &Window) -> (Self, gpui::Rgba) {
        let dark = matches!(
            window.appearance(),
            gpui::WindowAppearance::Dark | gpui::WindowAppearance::VibrantDark
        );
        self.resolve_foreground(dark, reduced_transparency(window))
    }

    /// Opt into black or white text over a known opaque sRGB backdrop.
    /// Supply the color behind the label each render. This estimates the
    /// interior of a single glass surface without reading the GPU or window.
    /// Use both returned values together as with [`Self::with_adaptive_foreground`].
    ///
    /// Assumes a locally uniform background. A partial content backing may
    /// increase to leave room for variation near its edge. For mixed artwork
    /// use [`Self::with_foreground_over_samples`]. Invalid or translucent colors,
    /// groups and solid fallbacks retain the usual foreground policy.
    pub fn with_foreground_over(
        self,
        backdrop: gpui::Rgba,
        window: &Window,
        cx: &gpui::App,
    ) -> (Self, gpui::Rgba) {
        self.with_foreground_over_samples(&[backdrop], window, cx)
    }

    /// Choose text and a backing together for mixed artwork. Supply representative
    /// opaque sRGB colors from under this label, including the darkest and
    /// brightest details. Keep both returned values together on every render.
    ///
    /// If neither black nor white has enough estimated contrast, increase
    /// the content backing. Mixed or partially backed fields target 5.5:1
    /// to leave margin for blur and light near the rim. The requested
    /// opacity is a floor. Empty or invalid sets, groups and solid fallbacks
    /// retain the usual policy. No framebuffer read is required. Unsampled
    /// details, blur across edges and the rim can still affect actual contrast.
    /// With [`GlassAdaptiveMaterial`] enabled this resolves a fresh material
    /// each call. For motion, use [`Self::with_material_over_samples`].
    pub fn with_foreground_over_samples(
        self,
        samples: &[gpui::Rgba],
        window: &Window,
        cx: &gpui::App,
    ) -> (Self, gpui::Rgba) {
        self.with_material_over_samples(samples, &mut GlassMaterialHistory::default(), window, cx)
    }

    /// Resolve the glass and its foreground over a moving backdrop. Pass an
    /// equal-area sample of opaque sRGB colors and keep one history per view.
    /// When [`GlassAdaptiveMaterial`] is enabled, the mean relative luminance
    /// selects the appearance, while the darkest and brightest details guide
    /// contrast. Turning adaptation off or supplying invalid samples clears
    /// the decision. This never reads back a window or changes its appearance.
    pub fn with_material_over_samples(
        self,
        samples: &[gpui::Rgba],
        history: &mut GlassMaterialHistory,
        window: &Window,
        cx: &gpui::App,
    ) -> (Self, gpui::Rgba) {
        self.with_feedback_over_samples(samples, history, 0, window, cx)
    }

    fn with_feedback_over_samples(
        self,
        samples: &[gpui::Rgba],
        history: &mut GlassMaterialHistory,
        press_alpha: u8,
        window: &Window,
        cx: &gpui::App,
    ) -> (Self, gpui::Rgba) {
        let (mut surface, fallback) = self.with_adaptive_foreground(window);
        surface.material_dark = None;
        if surface.paired_tones.is_some()
            || surface.members != 1
            || !can_sample_material(surface.opaque)
        {
            *history = GlassMaterialHistory::default();
            return (surface, fallback);
        }
        surface.material_dark = history.resolve(
            GlassAdaptiveMaterial::enabled(surface.adaptive_material, cx),
            samples,
        );
        surface.pair_with_feedback(samples, fallback, Lens::Surface, press_alpha, window, cx)
    }

    fn dark(&self, window: &Window) -> bool {
        self.material_dark
            .unwrap_or_else(|| GlassProfiles::dark(window.appearance()))
    }

    fn profile<'a>(&self, window: &Window, cx: &'a gpui::App) -> &'a GlassCalibration {
        GlassProfiles::current(cx).for_dark(self.dark(window))
    }

    fn pair_samples(
        self,
        samples: &[gpui::Rgba],
        fallback: gpui::Rgba,
        lens: Lens,
        window: &Window,
        cx: &gpui::App,
    ) -> (Self, gpui::Rgba) {
        self.pair_with_feedback(samples, fallback, lens, 0, window, cx)
    }

    fn pair_with_feedback(
        self,
        samples: &[gpui::Rgba],
        fallback: gpui::Rgba,
        lens: Lens,
        press_alpha: u8,
        window: &Window,
        cx: &gpui::App,
    ) -> (Self, gpui::Rgba) {
        let dark = self.dark(window);
        let light = calibration::SurfaceLight {
            dark,
            active: window.is_window_active(),
            contrast: !button::standard_contrast(window),
            adaptive: self.material_dark.is_some(),
        };
        let profile = self.profile(window, cx);
        let control;
        let profile = if matches!(lens, Lens::Surface) {
            profile
        } else {
            control = profile.control_response(self.strength, lens, &light);
            &control
        };
        let pair = profile.surface_pair_with_feedback(
            samples,
            self.backing_color(dark),
            self.strength,
            light,
            press_alpha,
        );
        match pair {
            Some((ink, opacity)) => self.content_backing(opacity).paired_with(ink),
            None => (self, fallback),
        }
    }

    fn backing_color(&self, dark: bool) -> gpui::Rgba {
        gpui::Rgba {
            a: self.backing,
            ..rgb(if dark { 0x19191c } else { 0xf8f8fa })
        }
    }

    fn resolve_foreground(mut self, dark: bool, reduced: bool) -> (Self, gpui::Rgba) {
        self.paired_tones = (self.opaque || reduced).then(|| {
            // Clear and Frosted are channel medians from the reduced SwiftUI
            // chart. Keep the established neutral Regular midpoint.
            let stops = if dark {
                [[14., 52., 52.], [107., 115., 113.]]
            } else {
                [[79., 248., 243.], [209., 255., 255.]]
            };
            let t = self.strength * 2.;
            stops.map(|[clear, regular, frosted]| {
                if t <= 1. {
                    (clear + (regular - clear) * t).round() as u8
                } else {
                    (regular + (frosted - regular) * (t - 1.)).round() as u8
                }
            })
        });
        let ink = match self.paired_tones {
            Some([tone, _]) => calibration::contrasting_ink(rgb(u32::from(tone) * 0x010101), 1.),
            None => rgb(if dark { 0xffffff } else { 0 }),
        };
        self.paired_with(ink)
    }

    fn paired_with(self, ink: gpui::Rgba) -> (Self, gpui::Rgba) {
        #[cfg(all(target_os = "linux", gpui_accesskit))]
        let surface = Self {
            reveal_white_ink: Some(ink.r == 1.),
            ..self
        };
        #[cfg(not(all(target_os = "linux", gpui_accesskit)))]
        let surface = self;
        (surface, ink)
    }

    /// Fill a horizontal pair of equal members inside the host bounds, sampling the backdrop once.
    /// `gap` is the edge-to-edge layout distance (negative values overlap). `spacing` is the
    /// blending range. The host positions its two controls independently over this background.
    pub fn horizontal_pair(self, gap: Pixels, spacing: Pixels) -> Self {
        self.horizontal_group(2, gap, spacing)
    }

    /// Share one backdrop across a row of equal members with a uniform edge gap.
    /// Zero members paint nothing. One member fills the entire host.
    pub fn horizontal_group(mut self, members: u8, gap: Pixels, spacing: Pixels) -> Self {
        let finite = |value: Pixels| {
            if f32::from(value).is_finite() {
                value
            } else {
                Pixels::ZERO
            }
        };
        self.axis = Axis::Horizontal;
        self.diameters = [Pixels::ZERO; 3];
        self.explicit_gaps = None;
        self.members = members;
        self.gap = finite(gap);
        self.spacing = finite(spacing).max(Pixels::ZERO);
        self
    }

    /// Like horizontal_group, with equal members arranged from top to bottom.
    pub fn vertical_group(self, members: u8, gap: Pixels, spacing: Pixels) -> Self {
        Self {
            axis: Axis::Vertical,
            ..self.horizontal_group(members, gap, spacing)
        }
    }

    /// Center three circles across the axis and distribute leftover length into two equal gaps.
    /// The diameters override the corner radius. Invalid or undersized layouts paint nothing.
    pub fn circle_trio(self, axis: Axis, diameters: [Pixels; 3], spacing: Pixels) -> Self {
        let valid = diameters
            .iter()
            .all(|&d| f32::from(d).is_finite() && d > Pixels::ZERO);
        Self {
            axis,
            diameters,
            ..self.horizontal_group(if valid { 3 } else { 0 }, Pixels::ZERO, spacing)
        }
    }

    /// Center three circles with independent edge gaps in display order.
    /// Negative gaps overlap. Each circle must extend past the preceding one.
    /// Invalid gaps, full containment and undersized hosts skip painting.
    pub fn circle_trio_with_gaps(
        self,
        axis: Axis,
        diameters: [Pixels; 3],
        gaps: [Pixels; 2],
        spacing: Pixels,
    ) -> Self {
        Self {
            explicit_gaps: Some(gaps),
            ..self.circle_trio(axis, diameters, spacing)
        }
    }

    fn geometry(self, mut bounds: Bounds<Pixels>) -> Option<GroupGeometry> {
        let (length, cross) = match self.axis {
            Axis::Horizontal => (bounds.size.width, bounds.size.height),
            Axis::Vertical => (bounds.size.height, bounds.size.width),
        };
        if self.members == 0 || !valid_surface_bounds(bounds) {
            return None;
        }
        if self.diameters[0] > Pixels::ZERO {
            let [a, b, c] = self.diameters;
            let largest = a.max(b).max(c);
            let (gap, offset) = if let Some([first, second]) = self.explicit_gaps {
                if !f32::from(first).is_finite()
                    || !f32::from(second).is_finite()
                    || first <= -a.min(b)
                    || second <= -b.min(c)
                {
                    return None;
                }
                let span = a + b + c + (first + second);
                if !f32::from(span).is_finite() || span > length {
                    return None;
                }
                let inset = (length - span) * 0.5;
                match self.axis {
                    Axis::Horizontal => {
                        bounds.origin.x += inset;
                        bounds.size.width = span;
                    }
                    Axis::Vertical => {
                        bounds.origin.y += inset;
                        bounds.size.height = span;
                    }
                }
                // Signed shift of the middle circle relative to the equal-gap layout.
                (first, (first - second) * 0.5)
            } else {
                let gap = (length - (a + b + c)) * 0.5;
                if gap < Pixels::ZERO {
                    return None;
                }
                (gap, Pixels::ZERO)
            };
            return (largest <= cross).then_some(GroupGeometry {
                bounds,
                length,
                cross,
                gap,
                offset,
                radius: largest * 0.5,
            });
        }
        let count = f32::from(self.members);
        let member = (length - self.gap.max(-length) * (count - 1.)) / count;
        if !f32::from(member).is_finite() || member <= Pixels::ZERO {
            return None;
        }
        let offset = (length - member) * 0.5;
        Some(GroupGeometry {
            bounds,
            length: member,
            cross,
            gap: self.gap.max(-length),
            offset,
            radius: self.radius.clamp(Pixels::ZERO, member.min(cross) * 0.5),
        })
    }

    /// Enable or disable edge displacement in both active and inactive windows.
    /// To adjust only the unfocused surface, tune
    /// [`GlassParameter::InactiveRefractionScale`]. Inactive groups stay flat.
    pub fn refraction(mut self, enabled: bool) -> Self {
        self.refracts = enabled;
        self
    }

    /// Draw manually with the built-in calibration. As a GPUI child, a surface
    /// automatically uses the app profile. In a custom canvas use
    /// [paint_with_calibration](Self::paint_with_calibration) to select a profile.
    pub fn paint(self, bounds: Bounds<Pixels>, window: &mut Window) {
        self.paint_with_calibration(bounds, window, &GlassCalibration::default());
    }

    /// Draw at the current paint position using an explicit profile, e.g.
    /// `GlassCalibration::for_window(window, cx)` in a canvas paint callback.
    pub fn paint_with_calibration(
        self,
        bounds: Bounds<Pixels>,
        window: &mut Window,
        calibration: &GlassCalibration,
    ) {
        let lens = if self.members > 1 {
            Lens::Group
        } else if self.pull_sheet {
            Lens::PullSheet {
                width: f32::from(bounds.size.width),
            }
        } else {
            Lens::Surface
        };
        self.paint_lens(bounds, lens, window, calibration);
    }

    fn paint_lens(
        self,
        bounds: Bounds<Pixels>,
        lens: Lens,
        window: &mut Window,
        calibration: &GlassCalibration,
    ) -> bool {
        self.paint_contour(bounds, lens, window, calibration, None)
    }

    fn paint_contour(
        self,
        bounds: Bounds<Pixels>,
        lens: Lens,
        window: &mut Window,
        calibration: &GlassCalibration,
        outline: Option<&shape::Outline>,
    ) -> bool {
        let Some(geometry) = self.geometry(bounds) else {
            return false;
        };
        let bounds = geometry.bounds;
        let dark = self.dark(window);
        let reduced = reduced_transparency(window);
        if (self.opaque || reduced)
            && let Lens::Menu { backdrop } = lens
        {
            let [face, rim] = calibration.opaque_menu(dark, backdrop);
            let inner = calibration.menu_inner_edge(dark, face);
            shape::paint_menu_panel(bounds, geometry.radius, face, rim, inner, window);
            return false;
        }
        let env = Environment {
            active: window.is_window_active(),
            dark,
            refracts: self.refracts,
            short_side: f32::from(bounds.size.width.min(bounds.size.height)),
        };
        let sample = can_sample_backdrop(self.opaque, reduced);
        if sample
            && self.backing > 0.
            && self.members == 1
            && (self.material_dark.is_some()
                || matches!(lens, Lens::Surface | Lens::PullSheet { .. }))
        {
            let base = self.backing_color(dark);
            window.paint_quad(gpui::fill(bounds, base).corner_radii(geometry.radius));
        }
        let painted = sample && {
            let mut optics = calibration.resolve(self.strength, lens, env);
            let mac_thumb = matches!(lens, Lens::Switch { .. } | Lens::Slider { .. })
                && env.active
                && control_style::macos_26()
                && button::standard_contrast(window);
            // The directional edge is calibrated in points before the
            // narrower 26.x interior highlight is applied. Do not infer
            // the control from its size, which also changes under drag.
            let thumb_edge = if mac_thumb {
                let width = optics.finish.rim_width;
                optics.apply_mac26_thumb(self.strength, dark, lens);
                width
            } else {
                0.
            };
            // A lifted switch reflects the rail back into its upper lip.
            // Keep the configured bend (including zero) and fade to the
            // ordinary ray at Regular. The slider has a much thinner rail.
            let return_depth = if mac_thumb && matches!(lens, Lens::Switch { .. }) {
                (-optics.bend).max(0.) * 0.75
            } else {
                -optics.sheet_depth
            };
            let glass = gpui::GlassLens {
                radius: geometry.radius,
                frost: px(optics.frost),
                bend: px(optics.bend),
                strength: self.strength,
                brightness: optics.brightness,
                center_offset: geometry.offset,
                spacing: self.join_spacing(optics.menu_diffusion),
                members: self.members,
                vertical: self.axis == Axis::Vertical,
                // The renderer scales both forms from logical to device pixels.
                diameters: if self.members == 1 {
                    [optics.dispersion, thumb_edge, return_depth]
                } else {
                    self.diameters.map(f32::from)
                },
                button: optics.button_rim,
                finish: optics.finish,
                group_edge: optics.group_edge,
            };
            if let Some(mask) = outline {
                window.try_paint_shaped_glass_surface_in(bounds, glass, dark, mask.radii())
            } else {
                window.try_paint_glass_surface_in(bounds, glass, dark)
            }
        };
        if !painted {
            // If the live lens is unavailable, keep the solid fallback on
            // the opposite side of the resolved button label's contrast.
            let dark = match lens {
                Lens::Button {
                    exposure: Some(pair),
                    ..
                } => pair.white_ink,
                _ => dark,
            };
            // Optical tuning must never override the solid contrast pairs.
            // A paired button already resolved its pressed tone with its ink.
            let brightness = if (self.opaque || reduced) && !matches!(lens, Lens::Button { .. }) {
                0.
            } else {
                GlassCalibration::default().brightness(
                    self.strength,
                    lens,
                    Environment { dark, ..env },
                )
            };
            // Leave the appearance-based fallback intact for hosts that
            // own their label colors and haven't requested the pair.
            let solid = match (self.paired_tones, reduced, dark) {
                (Some([tone, _]), _, _) => u32::from(tone) * 0x010101,
                (None, true, true) => 0x343434,
                (None, true, false) => 0xf8f8f8,
                (None, false, true) => 0x303034,
                (None, false, false) => 0xe5e9eb,
            };
            let mut color = rgb(solid);
            for channel in [&mut color.r, &mut color.g, &mut color.b] {
                *channel = (*channel + brightness).clamp(0., 1.);
            }
            if let Some(mask) = outline {
                mask.paint(color.into(), None, window);
                return false;
            }
            let mut start = Pixels::ZERO;
            for i in 0..self.members {
                let (len, breadth, radius) = if self.diameters[0] > Pixels::ZERO {
                    let d = self.diameters[usize::from(i)];
                    (d, d, d * 0.5)
                } else {
                    (geometry.length, geometry.cross, geometry.radius)
                };
                let inset = (geometry.cross - breadth) * 0.5;
                let (x, y, w, h) = match self.axis {
                    Axis::Horizontal => (start, inset, len, breadth),
                    Axis::Vertical => (inset, start, breadth, len),
                };
                let member = Bounds::new(bounds.origin + gpui::point(x, y), gpui::size(w, h));
                let mut quad = fill(member, color).corner_radii(radius);
                let mut rim = None;
                if let Some([_, edge]) = self.paired_tones {
                    // Reduced SwiftUI glass keeps a bright horizontal rim.
                    // Use the quad's own border, tapering around the caps.
                    // In Aqua, Regular and Frosted stay bright through
                    // the second row of pixels at 2×. Clear fades sooner.
                    let extra = if dark {
                        0.
                    } else {
                        0.6 * (self.strength * 2.).min(1.)
                    };
                    let width = px(0.8 + extra).min(h * 0.5);
                    rim = Some((width, rgb(u32::from(edge) * 0x010101)));
                    quad = quad
                        .border_widths(gpui::Edges {
                            top: width,
                            bottom: width,
                            ..Default::default()
                        })
                        .border_color(rgb(u32::from(edge) * 0x010101));
                }
                if self.continuous
                    && self.members == 1
                    && radius > Pixels::ZERO
                    && shape::paint_continuous(member, radius, color, rim, window)
                {
                    return false;
                }
                window.paint_quad(quad);
                let gap = match (i, self.explicit_gaps) {
                    (1, Some([_, second])) => second,
                    _ => geometry.gap,
                };
                start += len + gap;
            }
            return false;
        }
        true
    }
}

impl IntoElement for GlassSurface {
    type Element = Canvas<()>;

    fn into_element(self) -> Self::Element {
        canvas(
            |_, _, _| (),
            move |bounds, _, window, cx| {
                self.paint_with_calibration(bounds, window, self.profile(window, cx))
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn host(w: f32, h: f32) -> Bounds<Pixels> {
        Bounds::new(Default::default(), gpui::size(px(w), px(h)))
    }

    #[test]
    fn reveal_only_prepares_a_drawable_single_surface() {
        let surface = GlassSurface::new(GlassMaterial::Regular, px(16.));
        let bounds = host(72., 32.);
        assert_eq!(
            surface.can_prepare_reveal(bounds, false),
            can_sample_backdrop(false, false)
        );
        assert!(!surface.opaque(true).can_prepare_reveal(bounds, false));
        assert!(!surface.can_prepare_reveal(bounds, true));
        for members in [0, 2, 3] {
            assert!(
                !surface
                    .horizontal_group(members, px(2.), px(4.))
                    .can_prepare_reveal(bounds, false)
            );
        }
        for width in [0., -1., f32::NAN, f32::INFINITY] {
            assert!(!surface.can_prepare_reveal(host(width, 32.), false));
        }
    }

    #[test]
    fn thumb_fade_preserves_the_track_behind_a_translucent_cap() {
        // Composite the two quads at the center and at a half-covered
        // edge. At the first nonzero lift, neither can pop to full glass.
        for alpha in [0., 0.42, 0.85, 1.] {
            for coverage in [0.5, 1.] {
                for i in 0..=256 {
                    let lift = i as f32 / 256.;
                    let cap = alpha * (1. - lift) * coverage;
                    let lens = thumb_lens_opacity(lift, alpha) * coverage * (1. - cap);
                    let track = 1. - cap - lens;
                    assert!((0. ..=1.).contains(&track));
                    if coverage == 1. {
                        let ideal = (1. - alpha) * (1. - lift);
                        let tolerance = if lift < 1. / 16. { 1. / 64. } else { 1e-6 };
                        assert!((track - ideal).abs() <= tolerance);
                    }
                    if i < 2 {
                        assert!(lens <= 16. * lift * coverage);
                    }
                    if i == 256 {
                        assert_eq!(lens, coverage);
                    }
                }
            }
        }
    }

    #[test]
    fn paired_opacity_keeps_clear_readable_and_regular_unchanged() {
        for (dark, anchors) in [(false, [79, 248, 243]), (true, [14, 52, 52])] {
            for i in 0..=1000 {
                let surface = GlassSurface::at_strength(i as f32 / 1000., px(24.));
                let (live, ink) = surface.resolve_foreground(dark, false);
                assert_eq!(live.paired_tones, None);
                assert_eq!(ink, rgb(if dark { 0xffffff } else { 0 }));
                let (system, ink) = surface.resolve_foreground(dark, true);
                let (local, local_ink) = surface.opaque(true).resolve_foreground(dark, false);
                assert_eq!(system.paired_tones, local.paired_tones);
                assert_eq!(ink, local_ink);
                let [gray, edge] = system.paired_tones.unwrap();
                assert!(edge > gray);
                if i % 500 == 0 {
                    assert_eq!(gray, anchors[i / 500]);
                }
                let v = f64::from(gray) / 255.;
                let y = ((v + 0.055) / 1.055).powf(2.4);
                let white = 1.05 / (y + 0.05);
                let black = (y + 0.05) / 0.05;
                assert_eq!(ink, rgb(if white > black { 0xffffff } else { 0 }));
                assert!(white.max(black) > 4.5);
            }
        }
    }

    #[test]
    fn invalid_frame_does_not_poison_the_next_surface_or_group() {
        let full = host(144., 40.);
        let base = GlassSurface::at_strength(0.5, px(f32::NAN));
        assert_eq!(base.geometry(full).unwrap().radius, Pixels::ZERO);
        for surface in [
            base,
            base.horizontal_group(3, px(12.), px(32.)),
            base.circle_trio(Axis::Horizontal, [px(40.); 3], px(32.)),
        ] {
            for bad in [f32::NAN, f32::INFINITY, f32::NEG_INFINITY] {
                let mut displaced = full;
                displaced.origin.x = px(bad);
                for bounds in [displaced, host(bad, 40.), host(144., bad)] {
                    assert!(surface.geometry(bounds).is_none());
                }
            }
            assert_eq!(surface.geometry(full).unwrap().bounds, full);
        }
        let overflow = base.horizontal_group(3, px(-f32::MAX), px(32.));
        assert!(overflow.geometry(host(f32::MAX, 40.)).is_none());
    }

    #[test]
    fn layouts_preserve_edge_gaps_and_reject_invalid_circles() {
        let base = GlassSurface::new(GlassMaterial::Regular, px(20.));
        for (axis, bounds) in [
            (Axis::Vertical, host(60., 156.)),
            (Axis::Horizontal, host(156., 60.)),
        ] {
            let trio = base.circle_trio(axis, [36., 60., 44.].map(px), px(32.));
            let g = trio.geometry(bounds).unwrap();
            assert_eq!((g.gap, g.radius), (px(8.), px(30.)));
            assert!(trio.geometry(host(59., 59.)).is_none());
            assert_eq!(
                trio.horizontal_pair(px(8.), px(32.)).diameters,
                [Pixels::ZERO; 3]
            );
            for invalid in [-1., 0., f32::NAN, f32::INFINITY] {
                assert!(
                    base.circle_trio(axis, [36., invalid, 44.].map(px), px(32.))
                        .geometry(bounds)
                        .is_none()
                );
            }
        }
        let trio = base.circle_trio(Axis::Vertical, [36., 60., 44.].map(px), px(32.));
        assert!(trio.geometry(host(60., 139.)).is_none());
        assert!(trio.geometry(host(59., 156.)).is_none());
        assert_eq!(trio.geometry(host(60., 140.)).unwrap().gap, Pixels::ZERO);
    }

    #[test]
    fn independent_gaps_move_only_the_middle_and_preserve_the_outer_edges() {
        let base = GlassSurface::new(GlassMaterial::Regular, px(12.));
        for (axis, bounds) in [
            (Axis::Horizontal, host(160., 60.)),
            (Axis::Vertical, host(60., 160.)),
        ] {
            let trio = |gaps: [f32; 2]| {
                base.circle_trio_with_gaps(axis, [36., 60., 44.].map(px), gaps.map(px), px(32.))
            };
            for gaps in [[-8., 8.], [8., -8.]] {
                let shape = trio(gaps);
                let layout = shape.geometry(bounds).unwrap();
                assert_eq!(layout.offset, px(gaps[0]));
                assert_eq!(layout.gap, px(gaps[0]));
                assert_eq!(
                    layout.bounds,
                    if axis == Axis::Horizontal {
                        Bounds::new(gpui::point(px(10.), px(0.)), gpui::size(px(140.), px(60.)))
                    } else {
                        Bounds::new(gpui::point(px(0.), px(10.)), gpui::size(px(60.), px(140.)))
                    }
                );
                assert!(
                    shape
                        .vertical_group(2, px(4.), px(32.))
                        .explicit_gaps
                        .is_none()
                );
            }
            for invalid in [
                [-36., 4.],
                [2., -44.],
                [20., 20.],
                [f32::NAN, 0.],
                [0., f32::INFINITY],
            ] {
                assert!(trio(invalid).geometry(bounds).is_none());
            }
        }
    }

    #[test]
    fn uniform_groups_transpose_without_changing_their_spacing() {
        let base = GlassSurface::new(GlassMaterial::Regular, px(40.));
        for gap in [-8., 0., 8.] {
            let row = base
                .horizontal_group(3, px(gap), px(32.))
                .geometry(host(148., 44.))
                .unwrap();
            let column = base
                .vertical_group(3, px(gap), px(32.))
                .geometry(host(44., 148.))
                .unwrap();
            assert_eq!(
                (row.offset, row.length, row.radius),
                (column.offset, column.length, column.radius)
            );
            assert_eq!(column.length * 3. + column.gap * 2., px(148.));
            assert_eq!(column.radius, px(22.));
        }
    }

    #[test]
    fn regular_tint_interpolates_measured_appearance_curves() {
        for (dark, stops) in [
            (false, [0.5, 0.6, 0.75, 0.95, 1.]),
            (true, [0.5, 0.55, 0.55, 0.85, 1.]),
        ] {
            let strength = |value| GlassMaterial::regular_strength_for_tint(value, dark);
            for (index, expected) in stops.into_iter().enumerate() {
                assert_eq!(strength(index as f32 / 4.), expected);
            }
            for (index, pair) in stops.windows(2).enumerate() {
                assert!(
                    (strength((index as f32 + 0.5) / 4.) - (pair[0] + pair[1]) * 0.5).abs() < 1e-6
                );
            }
            assert_eq!(strength(f32::NAN), 0.5);
            assert_eq!(strength(-1.), 0.5);
            assert_eq!(strength(2.), 1.);
        }
    }

    #[test]
    fn strength_preserves_presets_and_bounds_untrusted_preferences() {
        for (preset, value) in [
            (GlassMaterial::Clear, 0.0),
            (GlassMaterial::Regular, 0.5),
            (GlassMaterial::Frosted, 1.0),
        ] {
            assert_eq!(GlassSurface::new(preset, px(38.)).strength, value);
        }
        for (input, expected) in [
            (-0.2, 0.),
            (0.37, 0.37),
            (1.4, 1.),
            (f32::NEG_INFINITY, 0.),
            (f32::INFINITY, 1.),
            (f32::NAN, 0.5),
        ] {
            assert_eq!(GlassSurface::at_strength(input, px(38.)).strength, expected);
        }
    }
}

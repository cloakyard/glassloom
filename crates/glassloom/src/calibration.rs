//! Shared, backend-independent inputs to the glass renderer.
//! Keep state, hit testing and animation clocks in their owning controls.
use gpui::{App, Rgba, Window, WindowAppearance, rgb};
use std::{fmt, str::FromStr};

// Define each stable file key, tuning range and measured default together.
// The inspector, parser and render path all consume this same catalog.
macro_rules! parameters {
    ($($name:ident: $key:literal, $default:expr, $min:expr, $max:expr;)+) => {
        /// A tunable part of a glass profile. Lengths use logical pixels,
        /// brightness uses signed 8-bit channel deltas and scales are multipliers.
        #[derive(Clone, Copy, Debug, PartialEq, Eq)]
        #[non_exhaustive]
        pub enum GlassParameter { $($name,)+ }

        impl GlassParameter {
            /// All parameters in inspector order.
            pub const ALL: &'static [Self] = &[$(Self::$name,)+];

            /// Stable key in a saved profile.
            pub const fn key(self) -> &'static str {
                match self { $(Self::$name => $key,)+ }
            }

            /// Inclusive editing limits.
            pub const fn range(self) -> std::ops::RangeInclusive<f32> {
                match self { $(Self::$name => $min..=$max,)+ }
            }
        }

        impl GlassCalibration {
            const BASELINE: Self = Self { values: [$($default,)+] };
        }
    }
}

parameters! {
    FrostScale: "frost.scale", 1., 0., 2.;
    RefractionScale: "refraction.scale", 1., 0., 2.;
    GroupRefractionScale: "group.refraction.scale", 1., 0., 2.;
    GroupFrostScale: "group.frost.scale", 1., 0., 2.;
    GroupSaturationScale: "group.saturation.scale", 1., 0., 2.;
    GroupHaloScale: "group.halo.scale", 1., 0., 2.;
    GroupHighlightScale: "group.highlight.scale", 1., 0., 2.;
    GroupRimWidthScale: "group.rim.width.scale", 1., 0.25, 2.;
    GroupEdgeFalloff: "group.edge.falloff", 0., 0., 1.;
    GroupEdgeFilter: "group.edge.filter", 0., 0., 1.;
    GroupEdgeDiffusion: "group.edge.diffusion", 0., 0., 1.;
    GroupShadow: "group.shadow", 0., 0., 1.;
    Brightness: "brightness", 0., -64., 64.;
    RimWidthScale: "rim.width.scale", 1., 0.25, 2.;
    HighlightScale: "highlight.scale", 1., 0., 2.;
    HaloScale: "halo.scale", 1., 0., 2.;
    Saturation: "saturation", 1., 0., 2.;
    ClearFrost: "frost.active.clear", 0.45, 0., 48.;
    RegularFrost: "frost.active.regular", 8., 0., 48.;
    FrostedFrost: "frost.active.frosted", 30., 0., 48.;
    InactiveClearFrost: "frost.inactive.clear", 18., 0., 48.;
    InactiveRegularFrost: "frost.inactive.regular", 12., 0., 48.;
    InactiveFrostedFrost: "frost.inactive.frosted", 32., 0., 48.;
    SurfaceRefraction: "surface.refraction", 45., 0., 90.;
    ButtonLightStrength: "button.light.strength", 0.35, 0., 1.;
    ButtonDarkStrength: "button.dark.strength", 0.5, 0., 1.;
    ButtonLightPress: "button.light.press", -20., -64., 64.;
    ButtonDarkPress: "button.dark.press", 21., -64., 64.;
    ButtonInactive: "button.inactive.brightness", 4., -32., 32.;
    MenuLightBrightness: "menu.light.brightness", 10., -32., 32.;
    MenuDarkBrightness: "menu.dark.brightness", 2., -32., 32.;
    SliderRefraction: "slider.refraction", 3., 0., 12.;
    SliderClearBrightness: "slider.light.clear.brightness", 16., -64., 64.;
    SwitchRefraction: "switch.refraction", 5.25, 0., 12.;
    LiftDispersion: "lift.dispersion", 0.2, 0., 1.;
    SurfaceDispersion: "surface.dispersion", 0., 0., 1.;
    SheetDepth: "sheet.depth", 25., 0., 64.;
    SheetDispersion: "sheet.dispersion", 0.8, 0., 1.;
    ThumbStretch: "thumb.stretch", 1., 0., 2.;
    SliderGrowth: "slider.growth", 1., 0., 2.;
    SwitchGrowth: "switch.growth", 1., 0., 2.;
    MenuOpaqueTint: "menu.opaque.tint", 1., 0., 1.;
    MenuOpaqueRim: "menu.opaque.rim", 1., 0., 1.;
    MenuOpaqueClosed: "menu.opaque.closed", 19. / 255., 0., 1.;
    MenuOpaqueOpen: "menu.opaque.open", 42. / 255., 0., 1.;
    MenuPanelRadius: "menu.panel.radius", 13., 0., 16.;
    MenuFrostScale: "menu.frost.scale", 1., 0., 2.;
    MenuRefractionScale: "menu.refraction.scale", 1., 0., 2.;
    MenuSaturationScale: "menu.saturation.scale", 1., 0., 2.;
    MenuShadowOpacity: "menu.shadow.opacity", 41. / 255., 0., 1.;
    InactiveRefractionScale: "inactive.refraction.scale", 1., 0., 2.;
    MaterialBlurScale: "material.blur.scale", 1., 0., 2.;
    MaterialTintScale: "material.tint.scale", 1., 0., 2.;
    MaterialBrightness: "material.brightness", 0., -64., 64.;
    MaterialSaturation: "material.saturation", 1.3, 0., 2.;
}

use GlassParameter::*;

pub(crate) fn solid_host(backdrop: Option<Rgba>) -> Option<Rgba> {
    backdrop.filter(|c| c.a == 1. && [c.r, c.g, c.b].into_iter().all(|v| (0. ..=1.).contains(&v)))
}

fn quantize(color: Rgba) -> Rgba {
    let [r, g, b] = [color.r, color.g, color.b].map(|v| (v * 255.).round() / 255.);
    Rgba { r, g, b, a: 1. }
}

// Relative luminance uses linear light. Keep it separate from the measured
// tint response, which interpolates the encoded sRGB components directly.
fn linear_srgb(channel: f32) -> f32 {
    if channel <= 0.04045 {
        channel / 12.92
    } else {
        ((channel + 0.055) / 1.055).powf(2.4)
    }
}

pub(crate) fn relative_luminance([r, g, b]: [f32; 3]) -> f32 {
    0.2126 * r + 0.7152 * g + 0.0722 * b
}

pub(crate) fn luminance(color: Rgba) -> f32 {
    relative_luminance([color.r, color.g, color.b].map(linear_srgb))
}

// Reuse the same exact sRGB levels for the rendered face and host pixels.
// Raw samples may also come from a floating-point gradient. Never round
// those to a nearby byte before comparing with a material threshold.
static LINEAR: std::sync::LazyLock<[f32; 256]> =
    std::sync::LazyLock::new(|| std::array::from_fn(|i| linear_srgb(i as f32 / 255.)));

fn byte_luminance(bytes: [u8; 3]) -> f32 {
    let table = &*LINEAR;
    relative_luminance(bytes.map(|v| table[usize::from(v)]))
}

// For normalized f32 components the only values whose product with
// 255 is integral are the exact byte levels. The two adjacent floats at
// every level bracket the integer strictly (tested below).
pub(crate) fn byte_sample(color: Rgba) -> bool {
    [color.r, color.g, color.b].into_iter().all(|v| {
        let scaled = v * 255.;
        scaled.trunc() == scaled
    })
}

pub(crate) fn sample_luminance(color: Rgba) -> f32 {
    if byte_sample(color) {
        byte_luminance([color.r, color.g, color.b].map(|v| (v * 255.) as u8))
    } else {
        luminance(color)
    }
}

pub(crate) fn contrasting_ink(fill: Rgba, alpha: f32) -> Rgba {
    let y = luminance(fill) + 0.05;
    let solid = rgb(if y / 0.05 > 1.05 / y { 0 } else { 0xffffff });
    if alpha == 1. {
        return solid;
    }
    // Retain the measured translucency where the rendered ink clears 4.5:1.
    let ink = Rgba { a: alpha, ..solid };
    let text = luminance(quantize(fill.blend(ink))) + 0.05;
    if y.max(text) >= 4.5 * y.min(text) {
        ink
    } else {
        solid
    }
}

#[derive(Clone, Copy)]
pub(crate) struct SurfaceLight {
    pub dark: bool,
    pub active: bool,
    pub contrast: bool,
    pub adaptive: bool,
}

/// Validated, app-local glass settings. Start from the measured defaults,
/// change individual parameters, then call [apply](Self::apply) outside render.
/// A profile round-trips through `to_string()` and `parse()`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassCalibration {
    values: [f32; GlassParameter::ALL.len()],
}

impl Default for GlassCalibration {
    fn default() -> Self {
        Self::BASELINE
    }
}

/// The light and dark glass settings installed in one app. Each window uses its
/// own effective appearance. Vibrant windows share the corresponding profile.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct GlassProfiles {
    pub light: GlassCalibration,
    pub dark: GlassCalibration,
}

// Keep the GPUI global private so updates always go through apply.
struct Installed(GlassProfiles);
impl gpui::Global for Installed {}

impl GlassProfiles {
    const BASELINE: Self = Self::uniform(GlassCalibration::BASELINE);

    /// Start both appearances at the same validated values.
    pub const fn uniform(profile: GlassCalibration) -> Self {
        Self {
            light: profile,
            dark: profile,
        }
    }

    pub(crate) fn dark(appearance: WindowAppearance) -> bool {
        matches!(
            appearance,
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        )
    }

    pub(crate) fn for_dark(&self, dark: bool) -> &GlassCalibration {
        if dark { &self.dark } else { &self.light }
    }

    /// Select a profile without changing the appearance of any window.
    pub fn for_appearance(&self, appearance: WindowAppearance) -> &GlassCalibration {
        self.for_dark(Self::dark(appearance))
    }

    /// Resolve the `[face, rim]` sRGB pair for a solid menu. Pass the same
    /// uniform backdrop as [GlassMenu::opaque_backdrop](crate::GlassMenu::opaque_backdrop)
    /// or `None` for a neutral panel. Useful for inspectors and custom accessories.
    pub fn opaque_menu_colors(
        &self,
        appearance: WindowAppearance,
        backdrop: Option<gpui::Rgba>,
    ) -> [gpui::Rgba; 2] {
        self.for_appearance(appearance)
            .opaque_menu(Self::dark(appearance), backdrop)
    }

    /// Resolve the solid menu trigger's `[fill, foreground]` for either state.
    /// The foreground applies to both the enabled label and its disclosure mark.
    pub fn opaque_menu_trigger_colors(
        &self,
        appearance: WindowAppearance,
        backdrop: Option<Rgba>,
        open: bool,
    ) -> [Rgba; 2] {
        let dark = Self::dark(appearance);
        let profile = self.for_appearance(appearance);
        let amount = profile.value(if open {
            MenuOpaqueOpen
        } else {
            MenuOpaqueClosed
        });
        // The two neutral hosts reproduce the previous unhinted resting colors.
        let host =
            solid_host(backdrop).unwrap_or_else(|| rgb(if dark { 0x373739 } else { 0xf3f3f6 }));
        let overlay = rgb(if dark { 0xffffff } else { 0 });
        let fill = quantize(host.blend(Rgba {
            a: amount,
            ..overlay
        }));
        let ink = contrasting_ink(fill, 216. / 255.);
        [fill, ink]
    }

    /// Edit only the matching profile. Apply the pair after editing.
    pub fn for_appearance_mut(&mut self, appearance: WindowAppearance) -> &mut GlassCalibration {
        if Self::dark(appearance) {
            &mut self.dark
        } else {
            &mut self.light
        }
    }

    /// Read both installed profiles, or the built-in pair.
    pub fn current(cx: &App) -> &Self {
        cx.try_global::<Installed>()
            .map_or(&Self::BASELINE, |p| &p.0)
    }

    /// Install both profiles in one update. Refresh cached content only on changes.
    pub fn apply(self, cx: &mut App) {
        if Self::current(cx) != &self {
            cx.set_global(Installed(self));
            cx.refresh_windows();
        }
    }

    /// Change just this parameter in both profiles, preserving other differences.
    pub fn set(&mut self, parameter: GlassParameter, value: f32) -> Result<(), String> {
        self.light.set(parameter, value)?;
        self.dark.set(parameter, value)
    }
}

impl GlassCalibration {
    /// Read the profile for GPUI's application appearance. Use [Self::for_window]
    /// when painting a window whose appearance may differ.
    pub fn current(cx: &App) -> &Self {
        GlassProfiles::current(cx).for_appearance(cx.window_appearance())
    }

    /// Resolve the installed profile at paint time, even after an appearance change.
    pub fn for_window<'a>(window: &Window, cx: &'a App) -> &'a Self {
        GlassProfiles::current(cx).for_appearance(window.appearance())
    }

    /// Install this profile for both appearances in every window.
    pub fn apply(self, cx: &mut App) {
        GlassProfiles::uniform(self).apply(cx);
    }

    /// Read one parameter in the units of its editing range.
    pub fn value(&self, parameter: GlassParameter) -> f32 {
        self.values[parameter as usize]
    }

    /// Reject non-finite and out-of-range inputs without modifying the profile.
    pub fn set(&mut self, parameter: GlassParameter, value: f32) -> Result<(), String> {
        if !parameter.range().contains(&value) {
            return Err(format!(
                "{} must be in {:?}",
                parameter.key(),
                parameter.range()
            ));
        }
        self.values[parameter as usize] = value;
        Ok(())
    }
}

const HEADER: &str = "glassloom-calibration-v1";

impl fmt::Display for GlassCalibration {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        writeln!(f, "{HEADER}")?;
        for &key in GlassParameter::ALL {
            writeln!(f, "{}={}", key.key(), self.value(key))?;
        }
        Ok(())
    }
}

const PAIRED_HEADER: &str = "glassloom-calibration-v2";

impl fmt::Display for GlassProfiles {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        if self.light == self.dark {
            return self.light.fmt(f);
        }
        writeln!(f, "{PAIRED_HEADER}")?;
        for &key in GlassParameter::ALL {
            let (light, dark) = (self.light.value(key), self.dark.value(key));
            if light == dark {
                writeln!(f, "{}={light}", key.key())?;
            } else {
                writeln!(f, "light.{}={light}", key.key())?;
                writeln!(f, "dark.{}={dark}", key.key())?;
            }
        }
        Ok(())
    }
}

impl FromStr for GlassProfiles {
    type Err = String;

    fn from_str(text: &str) -> Result<Self, Self::Err> {
        let mut lines = text.lines();
        let paired = match lines.next() {
            Some(HEADER) => false,
            Some(PAIRED_HEADER) => true,
            _ => return Err(format!("expected {HEADER} or {PAIRED_HEADER}")),
        };
        let mut profiles = Self::default();
        // Track each destination independently. A shared key and a scoped
        // assignment to it conflict in either order.
        let mut seen = [[false; GlassParameter::ALL.len()]; 2];
        for line in lines {
            let (name, raw) = line
                .split_once('=')
                .ok_or_else(|| format!("invalid setting {line}"))?;
            let (key, scope) = match name.split_once('.') {
                Some(("light", key)) if paired => (key, 0..1),
                Some(("dark", key)) if paired => (key, 1..2),
                _ => (name, 0..2),
            };
            let &parameter = GlassParameter::ALL
                .iter()
                .find(|p| p.key() == key)
                .ok_or_else(|| format!("unknown parameter {name}"))?;
            let value = raw
                .parse()
                .map_err(|_| format!("invalid number for {name}"))?;
            for index in scope {
                if std::mem::replace(&mut seen[index][parameter as usize], true) {
                    return Err(format!("duplicate parameter {name}"));
                }
                let profile = if index == 0 {
                    &mut profiles.light
                } else {
                    &mut profiles.dark
                };
                profile.set(parameter, value)?;
            }
        }
        Ok(profiles)
    }
}

impl FromStr for GlassCalibration {
    type Err = String;

    fn from_str(text: &str) -> Result<Self, Self::Err> {
        if text.lines().next() != Some(HEADER) {
            return Err(format!("expected {HEADER}"));
        }
        Ok(text.parse::<GlassProfiles>()?.light)
    }
}

#[derive(Clone, Copy)]
pub(crate) enum Lens {
    Surface,
    PullSheet {
        width: f32,
    },
    Group,
    Button {
        pressed: bool,
        adjust_inactive: bool,
        mac26_regular: bool,
        exposure: Option<ButtonExposure>,
    },
    Menu {
        backdrop: Option<gpui::Rgba>,
    },
    Slider {
        lift: f32,
    },
    Switch {
        lift: f32,
    },
}

#[derive(Clone, Copy)]
pub(crate) struct Environment {
    pub active: bool,
    pub dark: bool,
    pub refracts: bool,
    /// Shortest side of the resolved bounds in logical pixels.
    pub short_side: f32,
}

#[derive(Debug, PartialEq)]
pub(crate) struct Optics {
    pub frost: f32,
    pub bend: f32,
    pub dispersion: f32,
    pub sheet_depth: f32,
    pub menu_diffusion: f32,
    pub brightness: f32,
    pub button_rim: bool,
    pub finish: gpui::GlassFinish,
    pub group_edge: gpui::GlassGroupEdge,
}

impl Optics {
    // Both lifted controls have a directional edge on 26.7.3. Their
    // interiors differ because the slider already adds clear brightness.
    pub(crate) fn apply_mac26_thumb(&mut self, strength: f32, dark: bool, lens: Lens) {
        let clear = (1. - 2. * strength).max(0.);
        let (offset, gain) = match (lens, dark) {
            (Lens::Slider { .. }, false) => (6., 0.05),
            (Lens::Slider { .. }, true) => (-3., 0.05),
            (Lens::Switch { .. }, false) => (24., 0.10),
            (Lens::Switch { .. }, true) => (-2., 0.08),
            _ => return,
        };
        self.brightness += clear * offset / 255.;
        self.finish.saturation = (self.finish.saturation * (1. + clear * gain)).min(2.);
        // At 1× the 26.7.3 rim occupies one row. The wider highlight of
        // the 27 lens left a second white band inside the lifted glass.
        // Scale the user's finish instead of replacing it.
        let width = if dark { 0.50 } else { 0.55 };
        self.finish.rim_width = (self.finish.rim_width * (1. - clear * (1. - width))).max(0.25);
        self.finish.highlight *= 1. - clear * if dark { 0.75 } else { 0.85 };
        self.finish.halo *= 1. - clear * 0.75;
    }
}

// A regular button and a prominent one use the same backdrop cues.
// Keep the encoded sRGB response separate from label contrast.
pub(crate) struct ButtonField {
    y: f32,
    chroma: f32,
    pub shadow: f32,
    pub highlight: f32,
}

impl ButtonField {
    // The local background chooses the direction of a press. Its
    // brightness still affects the tint within each direction. Gray
    // reaches the dark midtone, while amber is partway to white.
    pub fn prominent_tint(&self) -> f32 {
        if self.shadow > 0. {
            ramp(0., 0.5, self.y)
        } else {
            ramp(0.32, 1., self.y)
        }
    }
}

/// Resolve the label and lens together. The host supplies the uniform
/// sRGB color behind this control. No sampling task or frame history.
#[derive(Clone, Copy)]
pub(crate) struct ButtonExposure {
    pub white_ink: bool,
    pub rim: Rgba,
    pub outside: Rgba,
    brightness: f32,
    saturation: f32,
}

impl ButtonExposure {
    // Mac 26 regular glass retains half the chroma of the larger button.
    const MAC26_CHROMA: f32 = 0.5;
    fn mac26_offset(dark: bool) -> f32 {
        if dark { -39. } else { 30. }
    }

    fn face(self, channels: [f32; 3], gray: f32) -> Rgba {
        let [r, g, b] =
            channels.map(|v| (gray + self.saturation * (v - gray) + self.brightness).clamp(0., 1.));
        quantize(Rgba { r, g, b, a: 1. })
    }

    // On a known field the narrow SwiftUI reflection continues around
    // the vertical sides. Preserve the backdrop hue in the bright band.
    fn reflection(self, face: Rgba, host: Rgba, strength: f32) -> Rgba {
        let peak = host.r.max(host.g).max(host.b);
        let chroma = peak - host.r.min(host.g).min(host.b);
        let vivid = ramp(0.04, 0.35, chroma);
        let channel = |v: f32, field: f32| {
            let rise = if self.white_ink {
                let neutral = 17. / 255. + 0.20 * v;
                let colored = field - v;
                neutral + (colored - neutral) * vivid
            } else {
                let hue = 1. - ramp(0.24, 0.60, peak - field);
                0.52 * (1. - v) * hue
            };
            (v + rise * strength.max(1.) / 0.85).clamp(0., 1.)
        };
        Rgba {
            r: channel(face.r, host.r),
            g: channel(face.g, host.g),
            b: channel(face.b, host.b),
            a: 0.85 * strength.min(1.),
        }
    }
}

fn ramp(low: f32, high: f32, x: f32) -> f32 {
    let u = ((x - low) / (high - low)).clamp(0., 1.);
    u * u * (3. - 2. * u)
}

// Approximate the interior of the default standalone button before the
// finish. On a uniform field, the wide and detail rays see the same color.
fn button_interior(channels: [f32; 3], y: f32, chroma: f32, dark: bool) -> [f32; 3] {
    let quiet = 1. - ramp(0.09, 0.22, chroma);
    if dark {
        let offset = 0.124 - (0.130 + 0.417 * y) * y + quiet * 0.08 * (y - 0.5).max(0.);
        return channels.map(|v| (1.099 * v + offset).clamp(0., 1.));
    }
    let vivid = ramp(0.43, 0.64, chroma) * (1. - ramp(0.42, 0.76, y));
    let dim = ramp(0.08, 0.22, chroma) * (1. - ramp(0.18, 0.43, y));
    channels.map(|v| {
        let clear = (1.04 * v - 0.15 * y + 0.16).clamp(0., 1.);
        let regular = (1.03 * v - 0.43 * y + 0.421).clamp(0., 1.)
            + quiet * 0.15 * (0.52 - y)
            + vivid.max(dim) * (0.090 + 0.27 * (v - y));
        0.3 * clear + 0.7 * regular.clamp(0., 1.)
    })
}

impl GlassCalibration {
    // Match the brightness and finish that the actual control will submit.
    // Size and edge refraction do not affect the flat interior response.
    pub(crate) fn control_response(&self, strength: f32, lens: Lens, light: &SurfaceLight) -> Self {
        let optics = self.resolve(
            strength,
            lens,
            Environment {
                dark: light.dark,
                active: light.active,
                refracts: false,
                short_side: 0.,
            },
        );
        let mut response = *self;
        response.values[Brightness as usize] = 255. * optics.brightness;
        response.values[Saturation as usize] = optics.finish.saturation;
        response
    }

    #[cfg(test)]
    fn surface_pair(
        &self,
        samples: &[Rgba],
        backing: Rgba,
        strength: f32,
        dark: bool,
        active: bool,
        contrast: bool,
    ) -> Option<(Rgba, f32)> {
        self.surface_pair_in(
            samples,
            backing,
            strength,
            SurfaceLight {
                dark,
                active,
                contrast,
                adaptive: false,
            },
        )
    }

    #[cfg(test)]
    fn surface_pair_in(
        &self,
        samples: &[Rgba],
        backing: Rgba,
        strength: f32,
        light: SurfaceLight,
    ) -> Option<(Rgba, f32)> {
        self.surface_pair_with_feedback(samples, backing, strength, light, 0)
    }

    // First try the requested transparency. On a mixed field, a single
    // foreground may be unreadable at one end of the range. Only then
    // raise the backing, leaving room for variation in the optical fit.
    pub(crate) fn surface_pair_with_feedback(
        &self,
        samples: &[Rgba],
        backing: Rgba,
        strength: f32,
        light: SurfaceLight,
        press_alpha: u8,
    ) -> Option<(Rgba, f32)> {
        let SurfaceLight {
            dark,
            active,
            contrast,
            adaptive,
        } = light;
        // Validate every point before any opacity trial can exit early.
        let first = solid_host(samples.first().copied())?;
        // Blurring saturated colors can make the mixture darker than
        // either end (e.g. red and green in encoded sRGB). Include the
        // component-wise bounds before applying the material response.
        let mut ends = [first; 2];
        for &c in &samples[1..] {
            solid_host(Some(c))?;
            ends[0].r = ends[0].r.min(c.r);
            ends[0].g = ends[0].g.min(c.g);
            ends[0].b = ends[0].b.min(c.b);
            ends[1].r = ends[1].r.max(c.r);
            ends[1].g = ends[1].g.max(c.g);
            ends[1].b = ends[1].b.max(c.b);
        }
        let mixed = ends[0] != ends[1];
        // Repeated samples affect the mean that selects the material,
        // but not the worst-case contrast. In a two-color field keep
        // both real colors, even if neither is a component bound.
        let pair;
        let samples = if mixed
            && samples.len() > 2
            && backing.a != 1.
            && let Some(i) = samples.iter().position(|c| *c != first)
            && samples[i + 1..]
                .iter()
                .all(|c| *c == first || *c == samples[i])
        {
            pair = [first, samples[i]];
            &pair[..]
        } else {
            samples
        };
        // A backing ends at the outline, so the optical footprint near
        // its edge includes some unbacked content. Reserve a margin when
        // inferring a variable field. Ordinary uniform colors stay exact.
        let target = if mixed || (backing.a > 0. && backing.a < 1.) {
            5.5
        } else {
            4.5
        };
        let response = self.response_curve(strength, dark, active, contrast);
        let evaluate = |opacity, paired| {
            let base = Rgba {
                a: opacity,
                ..backing
            };
            let measure = |sample| {
                let face = response(sample, base);
                if press_alpha == 0 {
                    let y = byte_luminance(face);
                    return (y, y);
                }
                // A shared button overlays its ink while held. Both choices
                // have their lowest contrast at the endpoint. Round toward
                // the ink and keep the resulting backing stable throughout.
                let dim = |v: u8| (u16::from(v) * u16::from(255 - press_alpha) / 255) as u8;
                (
                    byte_luminance(face.map(dim)),
                    byte_luminance(face.map(|v| 255 - dim(255 - v))),
                )
            };
            let pick = |low: f32, high: f32| {
                let black = (low + 0.05) / 0.05;
                let white = 1.05 / (high + 0.05);
                let white_ink = if paired { dark } else { white >= black };
                if white_ink {
                    (rgb(0xffffff), white)
                } else {
                    (rgb(0), black)
                }
            };
            // An opaque backing completely replaces the sampled color.
            if !mixed || opacity == 1. {
                let (low, high) = measure(first);
                return pick(low, high);
            }
            // Component bounds must participate even when absent from the
            // original artwork. Try them first. Extra samples can only lower
            // the worst contrast of either ink, never rescue a failed trial.
            // Only passing trials and full opacity need the final ink.
            let mut low = 1_f32;
            let mut high = 0_f32;
            for sample in ends {
                let (a, b) = measure(sample);
                low = low.min(a);
                high = high.max(b);
                let candidate = pick(low, high);
                if candidate.1 < target {
                    return candidate;
                }
            }
            for &sample in samples {
                if sample != ends[0] && sample != ends[1] {
                    let (a, b) = measure(sample);
                    low = low.min(a);
                    high = high.max(b);
                }
            }
            pick(low, high)
        };
        let (ink, ratio) = evaluate(backing.a, adaptive);
        if ratio >= target {
            return Some((ink, backing.a));
        }
        // The search interval already collapsed. Retain the paired ink
        // down to the same 4.5 threshold as the full-backing trial below.
        if backing.a == 1. {
            let ink = if adaptive && ratio < 4.5 {
                evaluate(1., false).0
            } else {
                ink
            };
            return Some((ink, 1.));
        }
        // Keep full backing as the fallback if a custom profile cannot
        // reach the extra margin. Six divisions resolve opacity to 1/64.
        let (mut lo, mut hi) = (backing.a, 1.);
        let (mut best, full_ratio) = evaluate(hi, adaptive);
        // Increased contrast can force Clear dark even over white. If a
        // complete backing cannot sustain the intended ink, prioritize
        // legibility and retain the original least-backing search.
        let paired = adaptive && full_ratio >= 4.5;
        if adaptive && !paired {
            let (ink, ratio) = evaluate(lo, false);
            if ratio >= target {
                return Some((ink, lo));
            }
            best = evaluate(hi, false).0;
        }
        for _ in 0..6 {
            let mid = (lo + hi) * 0.5;
            let (ink, ratio) = evaluate(mid, paired);
            if ratio >= target {
                hi = mid;
                best = ink;
            } else {
                lo = mid;
            }
        }
        Some((best, hi))
    }

    // Contrast checks use the continuous transfer function independently
    // of the solver's 8-bit lookup table.
    #[cfg(test)]
    fn surface_luminance(
        &self,
        backdrop: Rgba,
        backing: Rgba,
        strength: f32,
        dark: bool,
        active: bool,
        contrast: bool,
    ) -> Option<f32> {
        let host = solid_host(Some(backdrop))?;
        Some(luminance(self.surface_response(
            host, backing, strength, dark, active, contrast,
        )))
    }

    // Fit a single translucent fill to the calibrated black and white endpoints.
    // A straight-alpha fill over x yields lo + (hi - lo) * x. Constrain both
    // extremes when the host paired the surface with an explicit foreground.
    #[cfg(any(test, all(target_os = "linux", gpui_accesskit)))]
    pub(crate) fn reveal_tint(
        &self,
        backing: Rgba,
        strength: f32,
        light: SurfaceLight,
        white_ink: Option<bool>,
    ) -> Rgba {
        let endpoint = |host| {
            let face = self.surface_response(
                rgb(host),
                backing,
                strength,
                light.dark,
                light.active,
                light.contrast,
            );
            let gray = 0.2126 * face.r + 0.7152 * face.g + 0.0722 * face.b;
            // Leave room for 8-bit blending at the 4.5:1 contrast boundary.
            match white_ink {
                Some(true) => gray.min(116. / 255.),
                Some(false) => gray.max(120. / 255.),
                None => gray,
            }
        };
        let lo = endpoint(0);
        let hi = endpoint(0xffffff);
        let a = 1. - (hi - lo).clamp(0., 1.);
        let value = if a > 0. { (lo / a).min(1.) } else { 0. };
        Rgba {
            r: value,
            g: value,
            b: value,
            a,
        }
    }

    // Interior response of shaders/glass.wgsl on a flat patch. Both detail
    // and blur sample the same sRGB value. Omit refraction and the outer rim.
    // Apply the optical fit in encoded space, then choose ink in linear light.
    #[cfg(any(test, all(target_os = "linux", gpui_accesskit)))]
    fn surface_response(
        &self,
        host: Rgba,
        backing: Rgba,
        strength: f32,
        dark: bool,
        active: bool,
        contrast: bool,
    ) -> Rgba {
        let response = self.response_curve(strength, dark, active, contrast);
        let [r, g, b] = response(host, backing).map(|v| f32::from(v) / 255.);
        Rgba { r, g, b, a: 1. }
    }

    // Gain, offset and the material mix stay fixed for every sample
    // and backing trial in one decision. The solver consumes bytes directly.
    fn response_curve(
        &self,
        strength: f32,
        dark: bool,
        active: bool,
        contrast: bool,
    ) -> impl Fn(Rgba, Rgba) -> [u8; 3] {
        let t = strength * 2. - 1.;
        let blend = |clear: f32, regular: f32, frosted: f32| {
            if t < 0. {
                regular + (regular - clear) * t
            } else {
                regular + (frosted - regular) * t
            }
        };
        let unit = |v: f32| v.clamp(0., 1.);
        let (gain, offset) = if contrast {
            let (clear, regular, frosted) = match (active, dark) {
                (true, false) => ((0.41967, -7.288), (0.38221, 152.344), (0.18936, 195.239)),
                (true, true) => ((0.41967, -7.288), (0.33419, -2.472), (0.17025, 19.152)),
                (false, false) => ((1., 0.), (0.3527, 156.43), (0.1696, 198.99)),
                (false, true) => ((1., 0.), (0.3263, -1.38), (0.1520, 20.33)),
            };
            (
                blend(clear.0, regular.0, frosted.0),
                blend(clear.1, regular.1, frosted.1) / 255.,
            )
        } else {
            (1., 0.)
        };
        let saturation = if contrast { 1. } else { self.value(Saturation) };
        let brightness = self.value(Brightness) / 255.;
        move |host: Rgba, backing| {
            let Rgba { r, g, b, .. } = quantize(host.blend(backing));
            let w = 0.2126 * r + 0.7152 * g + 0.0722 * b;
            // Only an active Clear contribution needs the neutral correction.
            let neutral = if contrast || !active || t >= 0. {
                0.
            } else {
                let chroma = r.max(g).max(b) - r.min(g).min(b);
                let t = unit((chroma - 0.025) / (0.18 - 0.025));
                1. - t * t * (3. - 2. * t)
            };
            let face = [r, g, b].map(|v| {
                let clear = || {
                    if active {
                        let color = unit(1.04 * v - 0.15 * w + 0.16);
                        color + neutral * (unit(0.955 * v + 0.126) - color)
                    } else if dark {
                        0.935 * v - 0.259 * w + 0.110
                    } else {
                        0.888 * v - 0.246 * w + 0.292
                    }
                };
                let regular = match (active, dark) {
                    (_, true) if contrast => {
                        let curve = 0.358 + (0.379 - 0.145 * w) * w;
                        if active {
                            curve + 1.245 * (v - w)
                        } else {
                            curve - 0.025 + 1.224 * (v - w)
                        }
                    }
                    (true, true) => 1.099 * v + 0.124 - (0.130 + 0.417 * w) * w,
                    (true, false) => 1.03 * v - 0.43 * w + 0.421,
                    (false, true) => 1.087 * v + 0.090 - (0.099 + 0.421 * w) * w,
                    (false, false) => 1.138 * v + 0.405 - (0.580 + 0.046 * w) * w,
                };
                let frosted = || match (active, dark) {
                    (true, true) => 0.799 * v + 0.161 - (0.385 + 0.165 * w) * w,
                    (true, false) => 0.691 * v + 0.704 - 0.442 * w,
                    (false, true) => 0.790 * v + 0.146 - (0.376 + 0.160 * w) * w,
                    (false, false) => 0.718 * v + 0.678 - (0.475 + 0.022 * w) * w,
                };
                let regular = unit(regular);
                // Match the interpolation order above, evaluating only
                // the endpoint on the requested side of Regular.
                let channel = if t < 0. {
                    regular + (regular - unit(clear())) * t
                } else if t == 0. {
                    regular
                } else {
                    regular + (unit(frosted()) - regular) * t
                };
                unit(channel * gain + offset)
            });
            let gray = 0.2126 * face[0] + 0.7152 * face[1] + 0.0722 * face[2];
            face.map(|v| (unit(gray + (v - gray) * saturation + brightness) * 255.).round() as u8)
        }
    }

    pub(crate) fn button_strength(&self, dark: bool) -> f32 {
        self.value(if dark {
            ButtonDarkStrength
        } else {
            ButtonLightStrength
        })
    }

    pub(crate) fn button_field(&self, host: Rgba, dark: bool) -> Option<ButtonField> {
        if self.button_strength(dark) != Self::BASELINE.button_strength(dark) {
            return None;
        }
        let Rgba { r, g, b, .. } = solid_host(Some(host))?;
        let y = 0.2126 * r + 0.7152 * g + 0.0722 * b;
        let chroma = r.max(g).max(b) - r.min(g).min(b);
        // Mac 26.7.3 picks the same polarity in both appearances over
        // black, middle gray, white and amber. Saturated midtones such as
        // teal and plum retain the appearance. Ease through the gaps.
        let neutral = 1. - ramp(0.04, 0.24, chroma);
        let shadow = 1. - ramp(0.18 + 0.33 * neutral, 0.34 + 0.29 * neutral, y);
        let highlight = ramp(0.54 + 0.09 * neutral, 0.63 + 0.23 * neutral, y);
        Some(ButtonField {
            y,
            chroma,
            shadow,
            highlight,
        })
    }

    pub(crate) fn button_exposure(
        &self,
        host: Rgba,
        dark: bool,
        pressed: bool,
        mac26: bool,
    ) -> Option<ButtonExposure> {
        let ButtonField {
            y,
            chroma,
            shadow,
            highlight,
        } = self.button_field(host, dark)?;
        let Rgba { r, g, b, .. } = host;
        let amount = shadow + highlight;
        if amount == 0. && !mac26 {
            return None;
        }
        let raw = button_interior([r, g, b], y, chroma, dark);
        let gray = 0.2126 * raw[0] + 0.7152 * raw[1] + 0.0722 * raw[2];
        let (normal, gain) = if mac26 {
            (
                ButtonExposure::mac26_offset(dark),
                ButtonExposure::MAC26_CHROMA,
            )
        } else {
            (0., 1.)
        };
        // Use the repeated action and toggle samples after outside release.
        // Middle gray settled at 88 in both appearances on 26.7.3.
        let lightness = (19. + 137. * y) * shadow + (253. - 80. * (1. - y)) * highlight;
        let mut result = ButtonExposure {
            white_ink: false,
            rim: rgb(0),
            outside: host,
            brightness: (self.value(Brightness) + normal * (1. - amount) + lightness) / 255.
                - amount * gray,
            // Match the retained color of the amber field in both appearances.
            saturation: self.value(Saturation) * (gain * (1. - amount) + 0.53 * amount),
        };
        let face = result.face(raw, gray);
        result.white_ink = contrasting_ink(face, 1.).r == 1.;
        // The outer one-point shadow follows the rounded contour. The
        // darker face leaves slightly more of the host visible.
        let transmission = if result.white_ink { 0.99 } else { 0.97 };
        result.outside.r *= transmission;
        result.outside.g *= transmission;
        result.outside.b *= transmission;
        if pressed {
            let mut shift = if result.white_ink {
                let lift = 1. - (gray + result.brightness).clamp(0., 1.);
                let normal = if mac26 { 13. / 21. } else { 1. };
                self.value(ButtonDarkPress) * (normal + amount * (lift - normal))
            } else {
                self.value(ButtonLightPress)
            } / 255.;
            // Keep the resting ink throughout a hold. Only shorten the
            // shift near the contrast crossover, including custom profiles.
            let limit = if result.white_ink {
                1.05 / 4.5 - 0.05
            } else {
                0.05 * 4.5 - 0.05
            };
            let rest = result.brightness;
            loop {
                result.brightness = rest + shift;
                let y = luminance(result.face(raw, gray));
                if (result.white_ink && y <= limit) || (!result.white_ink && y >= limit) {
                    break;
                }
                if shift.abs() < 0.5 / 255. {
                    result.brightness = rest;
                    break;
                }
                shift *= 0.5;
            }
        }
        result.rim = result.reflection(result.face(raw, gray), host, self.value(HighlightScale));
        Some(result)
    }

    // Shared by the stationary geometry and the slider's release timing.
    pub(crate) const SLIDER_GROWTH: f32 = 7.;

    // Only the drawn lens grows or stretches. Hit bounds, value mapping and
    // motion reduction remain independent of the calibration.
    pub(crate) fn slider_size(&self, lift: f32, strain: f32, mac26: bool) -> (f32, f32) {
        let growth = lift * self.value(SliderGrowth);
        let strain = strain * self.value(ThumbStretch);
        // Measure the stationary lens between drag reversals. The outer
        // shadow below the thumb isn't part of the refracting surface.
        let (dx, dy) = if mac26 {
            (6., 4.)
        } else {
            (Self::SLIDER_GROWTH, 6.)
        };
        (20. + dx * growth + strain, 16. + dy * growth - 0.4 * strain)
    }

    pub(crate) fn switch_size(&self, lift: f32, stretch: f32, mac26: bool) -> (f32, f32) {
        let growth = lift * self.value(SwitchGrowth);
        let stretch = stretch * self.value(ThumbStretch);
        // The resting 32 × 20 pt cap is unchanged. The outer flank
        // and horizontal crest each stop a point earlier on macOS 26.
        let (dx, dy) = if mac26 { (18., 10.) } else { (20., 12.) };
        (
            32. + dx * growth + 1.3 * stretch,
            20. + dy * growth - 0.75 * stretch,
        )
    }

    /// SwiftUI on macOS 26 with Reduce Transparency. All six neutral fields
    /// gave identical panels. The primaries constrain the chroma response
    /// separately for the face and rim. Work in encoded sRGB, without any
    /// readback, so a solid host can supply its color even on opaque backends.
    pub(crate) fn opaque_menu(&self, dark: bool, backdrop: Option<gpui::Rgba>) -> [gpui::Rgba; 2] {
        let host = solid_host(backdrop).unwrap_or_else(|| rgb(0));
        opaque_tones(
            dark,
            host,
            self.value(MenuOpaqueTint),
            self.value(MenuOpaqueRim),
        )
    }
}

// SwiftUI's regular glass actions, unselected toggles and panels share a reduced fill on
// teal and plum. Share the color response without sharing menu overrides.
pub(crate) fn opaque_button(dark: bool, host: Rgba, pressed: bool) -> Option<[Rgba; 2]> {
    let mut colors = opaque_tones(dark, solid_host(Some(host))?, 1., 1.);
    if pressed {
        // The outer reflection reacts separately. The teal capture is
        // consistent with a white wash in Dark Aqua and a fixed cut in Aqua.
        for (color, (lift, cut)) in colors.iter_mut().zip([(0.08, 20.), (0.10, 11.)]) {
            for v in [&mut color.r, &mut color.g, &mut color.b] {
                *v = if dark {
                    *v + (1. - *v) * lift
                } else {
                    (*v - cut / 255.).max(0.)
                };
            }
        }
    }
    Some(colors)
}

fn opaque_tones(dark: bool, host: Rgba, tint: f32, rim: f32) -> [Rgba; 2] {
    let luma = 0.2126 * host.r + 0.7152 * host.g + 0.0722 * host.b;
    let (base, gain, edge, edge_gain) = if dark {
        (20., 69., 41., 136.)
    } else {
        (242., 44., 252., 52.)
    };
    let channel = |value: f32, is_rim: bool| {
        let chroma = (value - luma) * tint;
        let face = (base + gain * chroma).clamp(0., 255.);
        let target = (edge + edge_gain * chroma).clamp(face, 255.);
        let mix = if is_rim { rim } else { 0. };
        (face + (target - face) * mix).round() / 255.
    };
    [false, true].map(|is_rim| gpui::Rgba {
        r: channel(host.r, is_rim),
        g: channel(host.g, is_rim),
        b: channel(host.b, is_rim),
        a: 1.,
    })
}

impl GlassCalibration {
    // Aqua retains a four-level lift one point inside the outer highlight.
    // Dark falls back to the face there. Both bands follow the same rim dial.
    pub(crate) fn menu_inner_edge(&self, dark: bool, face: Rgba) -> Rgba {
        if dark {
            return face;
        }
        let lift = 4. * self.value(MenuOpaqueRim) / 255.;
        let [r, g, b] = [face.r, face.g, face.b].map(|v| (v + lift).min(1.));
        quantize(Rgba { r, g, b, a: 1. })
    }

    // All roles share the same material curve, then apply measured deviations.
    // GPUI converts these logical lengths to device pixels exactly once.
    pub(crate) fn resolve(&self, strength: f32, lens: Lens, env: Environment) -> Optics {
        let [clear, regular, frosted] = if env.active {
            [ClearFrost, RegularFrost, FrostedFrost]
        } else {
            [
                InactiveClearFrost,
                InactiveRegularFrost,
                InactiveFrostedFrost,
            ]
        }
        .map(|key| self.value(key));
        let frost = if strength <= 0.5 {
            clear + (regular - clear) * (strength * 2.)
        } else {
            regular + (frosted - regular) * (strength * 2. - 1.)
        };

        // Keep the glass band fixed when a full-height sheet moves under a clip.
        // Even the longest (red) ray must stay inside a small sheet.
        let sheet_depth = match lens {
            Lens::PullSheet { width } if env.active && env.refracts => self
                .value(SheetDepth)
                .min(width / 16.)
                .min(env.short_side / 4.),
            _ => 0.,
        };
        // Negative displacement selects the minifying shader for raised thumbs.
        let bend = match lens {
            _ if !env.refracts => 0.,
            // Losing focus diffuses the face, but keeps the edge ray. The
            // SwiftUI chart gives about 45, 30 and 22.5 pt at the three stops.
            Lens::Surface if !env.active => {
                self.value(SurfaceRefraction) * self.value(InactiveRefractionScale)
                    / (1. + strength)
            }
            _ if !env.active => 0.,
            Lens::PullSheet { .. } => sheet_depth,
            Lens::Slider { lift } => -self.value(SliderRefraction) * lift,
            Lens::Switch { lift } => -self.value(SwitchRefraction) * lift,
            Lens::Group => self.value(SurfaceRefraction) * self.value(GroupRefractionScale),
            _ => self.value(SurfaceRefraction),
        };
        let mut bend = bend * self.value(RefractionScale);
        if !env.active {
            // Limit the diffuse sample to 1.25 half-spans, even after profile
            // scaling. This keeps the edge ray inside a small surface.
            bend = bend.min(env.short_side * 0.625);
        }
        let active_group = matches!(lens, Lens::Group) && env.active;
        // Keep the renderer's existing finish bounds after composing edits.
        // The painted rim remains adjustable when the inward ray is disabled.
        let group_scale = |shared: GlassParameter, local| {
            let base = self.value(shared);
            if active_group {
                let (min, max) = shared.range().into_inner();
                (base * self.value(local)).clamp(min, max)
            } else {
                base
            }
        };
        let mut group_edge = gpui::GlassGroupEdge::default();
        if active_group {
            if bend > 0. {
                group_edge = gpui::GlassGroupEdge::new(
                    self.value(GroupEdgeFalloff),
                    self.value(GroupEdgeFilter),
                )
                .with_diffusion(self.value(GroupEdgeDiffusion));
            }
            // The shadow lies outside the lens and needs no displacement.
            if strength > 0. && strength < 1. {
                group_edge = group_edge.with_shadow(self.value(GroupShadow));
            }
        }
        // Scale the shared lens after the material curve. A menu-specific
        // adjustment must never re-enable displacement on an inactive window.
        let menu_scale = |key| match lens {
            Lens::Menu { .. } => self.value(key),
            _ => 1.,
        };
        let frost = frost * group_scale(FrostScale, GroupFrostScale) * menu_scale(MenuFrostScale);
        // Active menus diffuse the sharp ray into the existing footprint.
        // Respect a reduced blur and retain the shared Clear and Frosted
        // endpoints. The actual detail tap only contributes above Clear.
        let menu_diffusion = if matches!(lens, Lens::Menu { .. }) && env.active {
            (frost / 8.).min(1.) * (2. - 2. * strength).min(1.)
        } else {
            0.
        };
        let mut optics = Optics {
            sheet_depth,
            menu_diffusion,
            frost,
            bend: bend * menu_scale(MenuRefractionScale),
            dispersion: match lens {
                _ if !env.active || bend == 0. => 0.,
                Lens::Group => 0.,
                Lens::PullSheet { .. } => self.value(SheetDispersion) * bend,
                Lens::Switch { lift } | Lens::Slider { lift } => {
                    self.value(LiftDispersion) * lift.clamp(0., 1.)
                }
                _ => self.value(SurfaceDispersion),
            },
            group_edge,
            brightness: self.brightness(strength, lens, env),
            finish: gpui::GlassFinish {
                rim_width: group_scale(RimWidthScale, GroupRimWidthScale),
                highlight: group_scale(HighlightScale, GroupHighlightScale),
                halo: group_scale(HaloScale, GroupHaloScale),
                saturation: (group_scale(Saturation, GroupSaturationScale)
                    * menu_scale(MenuSaturationScale))
                .min(2.),
            },
            button_rim: matches!(lens, Lens::Button { .. }),
        };
        if sheet_depth > 0. && bend > 0. {
            optics.frost = 0.;
        } else {
            optics.sheet_depth = 0.;
        }
        if let Lens::Button {
            exposure: Some(exposure),
            ..
        } = lens
        {
            optics.finish.saturation = exposure.saturation;
            optics.brightness = exposure.brightness;
            // The face draws one continuous inner reflection. Keep a soft
            // directional halo below it, without a second horizontal stroke.
            optics.finish.highlight = 0.;
            optics.finish.halo *= 0.18;
        } else if let Lens::Button {
            mac26_regular: true,
            pressed,
            ..
        } = lens
            && env.active
            && strength == Self::BASELINE.button_strength(env.dark)
        {
            // Regular faces on 26.7.3 retain about half the chroma of
            // the larger button. Offset the live sample after the material
            // curve, preserving the ray, blur, host edits and solid fallback.
            optics.finish.saturation *= ButtonExposure::MAC26_CHROMA;
            optics.brightness += ButtonExposure::mac26_offset(env.dark) / 255.;
            if pressed && env.dark {
                // A 13-level lift on press in the dark regular style.
                optics.brightness -= self.value(ButtonDarkPress) * (8. / 21.) / 255.;
            }
        }
        optics
    }

    pub(crate) fn brightness(&self, strength: f32, lens: Lens, env: Environment) -> f32 {
        let mut brightness = self.value(Brightness) / 255.;
        match lens {
            Lens::Button {
                pressed,
                adjust_inactive,
                ..
            } => {
                if pressed {
                    brightness += self.value(if env.dark {
                        ButtonDarkPress
                    } else {
                        ButtonLightPress
                    }) / 255.;
                }
                if !env.active && adjust_inactive {
                    brightness += self.value(ButtonInactive) / 255.;
                }
            }
            // The popup shadow has already darkened the sampled backdrop.
            Lens::Menu { .. } => {
                brightness += self.value(if env.dark {
                    MenuDarkBrightness
                } else {
                    MenuLightBrightness
                }) / 255.
            }
            // Clear Aqua is lighter than the switch lens. Fade by Regular.
            Lens::Slider { .. } if env.active && !env.dark => {
                brightness +=
                    (1. - 2. * strength).max(0.) * (self.value(SliderClearBrightness) / 255.);
            }
            _ => {}
        }
        brightness
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const ACTIVE: Environment = Environment {
        active: true,
        dark: false,
        refracts: true,
        short_side: 76.,
    };
    const INACTIVE: Environment = Environment {
        active: false,
        ..ACTIVE
    };
    const DARK: Environment = Environment {
        dark: true,
        ..ACTIVE
    };
    #[test]
    fn reveal_tint_matches_calibrated_endpoints_and_keeps_the_paired_ink_readable() {
        let profile = GlassCalibration::default();
        for dark in [false, true] {
            for active in [false, true] {
                for contrast in [false, true] {
                    let light = SurfaceLight {
                        dark,
                        active,
                        contrast,
                        adaptive: false,
                    };
                    for step in 0..=20 {
                        let strength = step as f32 / 20.;
                        for a in [0., 0.45, 1.] {
                            let base = Rgba {
                                a,
                                ..rgb(if dark { 0x19191c } else { 0xf8f8fa })
                            };
                            let tint = profile.reveal_tint(base, strength, light, None);
                            assert!((0. ..=1.).contains(&tint.a));
                            for host in [rgb(0), rgb(0xffffff)] {
                                let face = profile
                                    .surface_response(host, base, strength, dark, active, contrast);
                                let estimate = host.blend(tint);
                                assert!((luminance(face) - luminance(estimate)).abs() < 0.001);
                            }
                            for white_ink in [false, true] {
                                let tint =
                                    profile.reveal_tint(base, strength, light, Some(white_ink));
                                let ink = if white_ink { 1.05 } else { 0.05 };
                                for host in [0, 0xffffff, 0x808080, 0xff0000, 0x00ff00, 0x0000ff] {
                                    let y = luminance(quantize(rgb(host).blend(tint))) + 0.05;
                                    assert!(y.max(ink) / y.min(ink) >= 4.5);
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn every_rendered_channel_decodes_exactly() {
        for value in 0..=255 {
            for multiplier in [1, 0x100, 0x10000, 0x10101] {
                let color = rgb(value * multiplier);
                assert_eq!(
                    byte_luminance([color.r, color.g, color.b].map(|v| (v * 255.) as u8)).to_bits(),
                    luminance(color).to_bits()
                );
            }
        }
    }

    #[test]
    fn only_byte_levels_use_the_table_even_one_float_from_an_endpoint() {
        for byte in 0..=255 {
            let level = byte as f32 / 255.;
            for v in [level.next_down(), level, level.next_up()] {
                if !(0. ..=1.).contains(&v) {
                    continue;
                }
                let base = rgb(0x594b65);
                for color in [
                    Rgba { r: v, ..base },
                    Rgba { g: v, ..base },
                    Rgba { b: v, ..base },
                ] {
                    assert_eq!(byte_sample(color), v == level);
                    assert_eq!(
                        sample_luminance(color).to_bits(),
                        luminance(color).to_bits()
                    );
                }
            }
        }
    }

    #[test]
    fn repeated_colors_do_not_hide_a_late_third_color_or_invalid_pixel() {
        let profile = GlassCalibration::default();
        let [a, b, c] = [rgb(0x0c14ed), rgb(0x66c8bd), rgb(0xf1edc5)];
        let light = SurfaceLight {
            dark: false,
            active: true,
            contrast: false,
            adaptive: true,
        };
        for alpha in [0, crate::button::SHARED_PRESS] {
            for opacity in [0., 0.35, 1.] {
                let solve = |samples: &[Rgba]| {
                    profile.surface_pair_with_feedback(
                        samples,
                        Rgba {
                            a: opacity,
                            ..rgb(0xf8f8fa)
                        },
                        0.5,
                        light,
                        alpha,
                    )
                };
                assert_eq!(solve(&[a, a, a, c, c, a]), solve(&[a, c]));
                assert_eq!(solve(&[a, c, a, c, a, b]), solve(&[a, c, b]));
                assert_eq!(solve(&[a, c, a, c, a, Rgba { a: 0.5, ..b }]), None);
            }
        }
    }

    #[test]
    fn passing_component_bounds_still_require_the_actual_artwork() {
        let profile = GlassCalibration::default();
        let samples = [rgb(0x0c14ed), rgb(0x66c8bd), rgb(0xf1edc5)];
        let ends = [rgb(0x0c14bd), rgb(0xf1eded)];
        let light = SurfaceLight {
            dark: false,
            active: true,
            contrast: false,
            adaptive: true,
        };
        let resolve = |samples: &[Rgba], a| {
            profile.surface_pair_in(samples, Rgba { a, ..rgb(0xf8f8fa) }, 0.5, light)
        };
        assert_eq!(resolve(&ends, 0.), Some((rgb(0), 0.)));
        let expected = Some((rgb(0), 1. / 64.));
        assert_eq!(resolve(&samples, 0.), expected);
        assert_eq!(resolve(&[samples[2], samples[0], samples[1]], 0.), expected);
        assert_eq!(
            resolve(&[ends[1], samples[1], ends[0], samples[0], samples[2]], 0.),
            expected
        );

        // Even a completely opaque backing must reject an unknown sample.
        for i in 0..samples.len() {
            let mut invalid = samples;
            invalid[i].a = 0.9;
            assert_eq!(resolve(&invalid, 1.), None);
        }
    }

    #[test]
    fn adaptive_material_keeps_rendered_face_contrast_on_both_scroll_directions() {
        let profile = GlassCalibration::default();
        let mut history = crate::GlassMaterialHistory::default();
        for active in [false, true] {
            for contrast in [false, true] {
                for strength in [0., 0.25, 0.5, 0.75, 1.] {
                    for tone in (0..=255).chain((0..=255).rev()) {
                        let host = rgb(tone * 0x010101);
                        let dark = history.resolve(true, &[host]).unwrap();
                        let mut base = Rgba {
                            a: 0.,
                            ..rgb(if dark { 0x19191c } else { 0xf8f8fa })
                        };
                        let env = SurfaceLight {
                            dark,
                            active,
                            contrast,
                            adaptive: true,
                        };
                        let (ink, opacity) = profile
                            .surface_pair_in(&[host], base, strength, env)
                            .unwrap();
                        if !contrast {
                            assert_eq!(ink, rgb(if dark { 0xffffff } else { 0 }));
                        }
                        base.a = opacity;
                        let fill = profile
                            .surface_luminance(host, base, strength, dark, active, contrast)
                            .unwrap()
                            + 0.05;
                        let text = luminance(ink) + 0.05;
                        assert!(
                            fill.max(text) / fill.min(text) >= 4.5,
                            "host={tone} strength={strength} active={active} contrast={contrast} ink={ink:?}"
                        );
                    }
                }
            }
        }
    }

    #[test]
    fn shared_press_keeps_the_question_mark_readable_on_both_endpoints() {
        let profile = GlassCalibration::default();
        let alpha = crate::button::SHARED_PRESS;
        let mut history = crate::GlassMaterialHistory::default();
        for mode in [Some(false), Some(true), None] {
            for strength in [0., 0.25, 0.5, 0.75, 1.] {
                for host in (0..=255).map(|v| rgb(v * 0x010101)).chain([rgb(0xf2f4f5)]) {
                    let dark = mode.unwrap_or_else(|| history.resolve(true, &[host]).unwrap());
                    let env = SurfaceLight {
                        dark,
                        active: true,
                        contrast: false,
                        adaptive: mode.is_none(),
                    };
                    let mut base = Rgba {
                        a: 0.,
                        ..rgb(if dark { 0x19191c } else { 0xf8f8fa })
                    };
                    let (ink, opacity) = profile
                        .surface_pair_with_feedback(&[host], base, strength, env, alpha)
                        .unwrap();
                    if host == rgb(0xf2f4f5) && strength == 0.5 {
                        assert_eq!((ink, opacity), (rgb(0), 0.));
                    }
                    base.a = opacity;
                    let face = profile.surface_response(host, base, strength, dark, true, false);
                    for a in [0., f32::from(alpha) / 255.] {
                        let fill = luminance(face.blend(Rgba { a, ..ink })) + 0.05;
                        let text = luminance(ink) + 0.05;
                        assert!(
                            fill.max(text) / fill.min(text) >= 4.5,
                            "{mode:?} strength={strength} host={host:?} alpha={a} ink={ink:?}"
                        );
                    }
                }
            }
        }
    }

    #[test]
    fn adaptive_material_keeps_the_requested_backing_and_handles_mixed_artwork() {
        let profile = GlassCalibration::default();
        for dark in [true, false] {
            let mut base = Rgba {
                a: 0.2,
                ..rgb(if dark { 0x19191c } else { 0xf8f8fa })
            };
            let samples = [rgb(0), rgb(0xffffff), rgb(0x00ff00), rgb(0xff00ff)];
            let env = SurfaceLight {
                dark,
                active: true,
                contrast: false,
                adaptive: true,
            };
            let (ink, opacity) = profile.surface_pair_in(&samples, base, 0., env).unwrap();
            assert!(opacity > base.a && opacity < 1.);
            assert_eq!(ink, rgb(if dark { 0xffffff } else { 0 }));
            base.a = opacity;
            for host in samples {
                let fill = profile
                    .surface_luminance(host, base, 0., dark, true, false)
                    .unwrap()
                    + 0.05;
                let text = luminance(ink) + 0.05;
                assert!(fill.max(text) / fill.min(text) >= 5.5);
            }
        }
    }

    #[test]
    fn adaptive_material_reserves_contrast_for_button_press_and_menu_reveal() {
        let profile = GlassCalibration::default();
        let mut history = crate::GlassMaterialHistory::default();
        let button = |pressed| Lens::Button {
            pressed,
            adjust_inactive: false,
            mac26_regular: false,
            exposure: None,
        };
        for tone in 0..=255 {
            let host = rgb(tone * 0x010101);
            let dark = history.resolve(true, &[host]).unwrap();
            let light = SurfaceLight {
                dark,
                active: true,
                contrast: false,
                adaptive: true,
            };
            for lens in [button(true), MENU] {
                for strength in [0., 0.2, 0.35, 0.5, 1.] {
                    let mut base = Rgba {
                        a: 0.,
                        ..rgb(if dark { 0x19191c } else { 0xf8f8fa })
                    };
                    let profile = profile.control_response(strength, lens, &light);
                    let (ink, opacity) = profile
                        .surface_pair_in(&[host], base, strength, light)
                        .unwrap();
                    assert_eq!(ink, rgb(if dark { 0xffffff } else { 0 }));
                    base.a = opacity;
                    for at_rest in [false, true] {
                        let frame = if at_rest && matches!(lens, Lens::Button { .. }) {
                            GlassCalibration::default().control_response(
                                strength,
                                button(false),
                                &light,
                            )
                        } else {
                            profile
                        };
                        let fill = frame
                            .surface_luminance(host, base, strength, dark, true, false)
                            .unwrap()
                            + 0.05;
                        let text = luminance(ink) + 0.05;
                        assert!(
                            fill.max(text) / fill.min(text) >= 4.5,
                            "host={tone} strength={strength}"
                        );
                    }
                }
            }
        }
    }

    #[test]
    fn foreground_tracks_the_rendered_face_instead_of_the_raw_backdrop() {
        // Center pixels of a 100x100 Glassloom WebGPU lens with radius 18
        // on a solid sRGB canvas, read before drawing text (Chromium, SwiftShader).
        let profile = GlassCalibration::default();
        let transparent = Rgba { a: 0., ..rgb(0) };
        for (host, strength, dark, active, contrast, pixel) in [
            (0x000000, 0., false, true, false, 0x202020),
            (0xffffff, 0., true, true, false, 0xffffff),
            (0x000000, 1., false, true, false, 0xb4b4b4),
            (0xffffff, 1., true, true, false, 0x696969),
            (0xff0000, 0., false, true, false, 0xff2121),
            (0x0000ff, 0., false, true, false, 0x2626ff),
            (0x444444, 0.25, true, true, false, 0x5e5e5e),
            (0xbbbbbb, 0.75, true, true, false, 0x7e7e7e),
            (0x555555, 0.5, true, false, false, 0x5f5f5f),
            (0x004488, 0.5, false, false, false, 0x4592e0),
            (0xffffff, 0., true, true, true, 0x646464),
            (0x005588, 0.5, false, true, true, 0xb6d7eb),
            (0xbbbbbb, 0.5, true, true, true, 0x2d2d2d),
            (0xcccccc, 1., true, false, true, 0x232323),
            (0x888888, 0.25, false, false, true, 0xc0c0c0),
        ] {
            let (ink, opacity) = profile
                .surface_pair(&[rgb(host)], transparent, strength, dark, active, contrast)
                .unwrap();
            assert_eq!(opacity, 0.);
            let face = luminance(rgb(pixel)) + 0.05;
            let text = luminance(ink) + 0.05;
            assert!(
                face.max(text) / face.min(text) >= 4.5,
                "{host:06x} at {strength}"
            );
            assert_eq!(ink, contrasting_ink(rgb(pixel), 1.));
        }
    }

    #[test]
    fn foreground_respects_backing_and_calibration_and_rejects_unknown_colors() {
        let mut profile = GlassCalibration::default();
        let ink = |profile: &GlassCalibration, host, opacity| {
            profile
                .surface_pair(
                    &[host],
                    Rgba {
                        a: opacity,
                        ..rgb(0xf8f8fa)
                    },
                    0.,
                    false,
                    true,
                    false,
                )
                .map(|(ink, _)| ink)
        };
        assert_eq!(ink(&profile, rgb(0x333333), 0.), Some(rgb(0xffffff)));
        assert_eq!(ink(&profile, rgb(0x333333), 0.8), Some(rgb(0)));
        profile.set(Brightness, 64.).unwrap();
        assert_eq!(ink(&profile, rgb(0x333333), 0.), Some(rgb(0)));
        assert_eq!(ink(&profile, Rgba { a: 0.5, ..rgb(0) }, 0.), None);
        assert_eq!(
            ink(
                &profile,
                Rgba {
                    g: f32::NAN,
                    ..rgb(0)
                },
                0.
            ),
            None
        );
    }

    #[test]
    fn mixed_foreground_keeps_the_requested_minimum_and_protects_both_extremes() {
        let p = GlassCalibration::default();
        let samples = [rgb(0), rgb(0x888888), rgb(0xffffff)];
        for dark in [true, false] {
            let base = Rgba {
                a: 0.1,
                ..rgb(if dark { 0x19191c } else { 0xf8f8fa })
            };
            let pair = |fields: &[Rgba], base| p.surface_pair(fields, base, 0., dark, true, false);
            let (ink, alpha) = pair(&samples, base).unwrap();
            assert!(alpha > base.a && alpha < 1.);
            assert_eq!(pair(&[samples[2], samples[0]], base), Some((ink, alpha)));
            let applied = Rgba { a: alpha, ..base };
            assert_eq!(pair(&samples, applied), Some((ink, alpha)));
            for sample in samples {
                let y = p
                    .surface_luminance(sample, applied, 0., dark, true, false)
                    .unwrap();
                let ratio = if ink.r == 0. {
                    (y + 0.05) / 0.05
                } else {
                    1.05 / (y + 0.05)
                };
                assert!(ratio >= 5.);
            }
            assert_eq!(pair(&samples[..1], base).unwrap().1, base.a);
            assert_eq!(pair(&[], base), None);
            assert_eq!(
                pair(
                    &[
                        samples[0],
                        Rgba {
                            a: 0.9,
                            ..samples[2]
                        }
                    ],
                    base
                ),
                None
            );
        }
    }

    #[test]
    fn colored_edges_and_translucent_backings_leave_contrast_headroom() {
        let p = GlassCalibration::default();
        let mut base = Rgba {
            a: 0.,
            ..rgb(0x19191c)
        };
        let pair = |samples: &[Rgba], base| p.surface_pair(samples, base, 0.75, true, false, false);
        let saturated = [rgb(0xff0000), rgb(0x00ff00)];
        let (ink, alpha) = pair(&saturated, base).unwrap();
        assert_eq!(ink, rgb(0xffffff));
        assert!(alpha > 0.);
        let reversed = [saturated[1], saturated[0]];
        assert_eq!(pair(&saturated, base), pair(&reversed, base));
        base.a = 0.35;
        for active in [false, true] {
            for increased in [false, true] {
                for strength in [0., 0.25, 0.5, 0.75, 1.] {
                    let host = rgb(0xffd84d);
                    let pick = |samples: &[Rgba]| {
                        p.surface_pair(samples, base, strength, true, active, increased)
                    };
                    let result = pick(&[host]).unwrap();
                    assert_eq!(Some(result), pick(&[host, host]));
                    assert!(result.1 >= base.a);
                    assert_eq!(
                        pick(&[
                            host,
                            Rgba {
                                b: f32::NAN,
                                ..host
                            }
                        ]),
                        None
                    );
                }
            }
        }
    }

    #[test]
    fn trigger_responds_to_opening_without_sampling_the_window() {
        use WindowAppearance::{Dark, Light, VibrantDark, VibrantLight};
        let mut p = GlassProfiles::default();
        for (theme, host, closed, open, neutral) in [
            (Light, 0xffffff, 0xececec, 0xd5d5d5, 0xe1e1e4),
            (Dark, 0, 0x131313, 0x2a2a2a, 0x464648),
        ] {
            let hint = Some(rgb(host));
            assert_eq!(
                p.opaque_menu_trigger_colors(theme, hint, false)[0],
                rgb(closed)
            );
            assert_eq!(
                p.opaque_menu_trigger_colors(theme, hint, true)[0],
                rgb(open)
            );
            for invalid in [
                None,
                Some(gpui::rgba(0xff0000fe)),
                Some(Rgba {
                    g: f32::NAN,
                    ..rgb(0)
                }),
            ] {
                assert_eq!(
                    p.opaque_menu_trigger_colors(theme, invalid, false)[0],
                    rgb(neutral)
                );
            }
        }
        let hint = Some(rgb(0x388fa3));
        let dark = p.opaque_menu_trigger_colors(Dark, hint, true);
        let closed = p.opaque_menu_trigger_colors(Light, hint, false);
        let panel = p.opaque_menu_colors(Light, hint);
        p.light.set(MenuOpaqueOpen, 0.).unwrap();
        assert_eq!(
            p.opaque_menu_trigger_colors(VibrantLight, hint, true)[0],
            hint.unwrap()
        );
        assert_eq!(p.opaque_menu_trigger_colors(VibrantDark, hint, true), dark);
        assert_eq!(p.opaque_menu_trigger_colors(Light, hint, false), closed);
        assert_eq!(p.opaque_menu_colors(Light, hint), panel);
        assert_eq!(p.to_string().parse::<GlassProfiles>().unwrap(), p);
    }

    #[test]
    fn solid_trigger_ink_stays_legible_across_the_srgb_cube() {
        let mut p = GlassProfiles::default();
        p.set(MenuOpaqueClosed, 0.).unwrap();
        for theme in [WindowAppearance::Light, WindowAppearance::Dark] {
            for open in [false, true] {
                for index in 0..4096u32 {
                    let host = rgb((index & 15) * 17
                        + (index >> 4 & 15) * 0x1100
                        + (index >> 8) * 0x110000);
                    let [fill, ink] = p.opaque_menu_trigger_colors(theme, Some(host), open);
                    assert_eq!(fill.a, 1.);
                    let a = luminance(fill) + 0.05;
                    let b = luminance(quantize(fill.blend(ink))) + 0.05;
                    assert!(a.max(b) / a.min(b) >= 4.5, "{fill:?} {ink:?}");
                }
            }
        }
    }

    #[test]
    fn inner_rim_follows_the_shared_edge_setting() {
        let mut p = GlassCalibration::default();
        let face = rgb(0xf9fcfe);
        assert_eq!(p.menu_inner_edge(false, face), rgb(0xfdffff));
        assert_eq!(p.menu_inner_edge(true, face), face);
        p.set(MenuOpaqueRim, 0.).unwrap();
        assert_eq!(p.menu_inner_edge(false, face), face);
        assert_eq!(p.value(MenuPanelRadius), 13.);
        assert!(p.set(MenuPanelRadius, f32::NAN).is_err());
        assert!(p.set(MenuPanelRadius, -1.).is_err());
    }

    #[test]
    fn lifted_switch_tracks_both_mac26_track_colors_only_near_clear() {
        let profile = GlassCalibration::default();
        let lens = Lens::Switch { lift: 1. };
        // Metal and SwiftUI interiors on the teal field, first with
        // the pointer held outside and then over the on end of the track.
        for (env, source, target) in [
            (ACTIVE, [41., 103., 117.], [58., 127., 144.]),
            (ACTIVE, [0., 95., 202.], [16., 120., 234.]),
            (DARK, [107., 171., 185.], [101., 169., 185.]),
            (DARK, [56., 146., 251.], [43., 147., 255.]),
        ] {
            let mut optics = profile.resolve(0., lens, env);
            optics.apply_mac26_thumb(0., env.dark, lens);
            let y = 0.2126 * source[0] + 0.7152 * source[1] + 0.0722 * source[2];
            for (channel, expected) in source.into_iter().zip(target) {
                let value = y + (channel - y) * optics.finish.saturation + 255. * optics.brightness;
                assert!((value.clamp(0., 255.) - expected).abs() < 5.);
            }
            for strength in [0.5, 1.] {
                let mut corrected = profile.resolve(strength, lens, env);
                corrected.apply_mac26_thumb(strength, env.dark, lens);
                assert_eq!(corrected, profile.resolve(strength, lens, env));
            }
        }
    }

    #[test]
    fn mac26_thumb_reflection_fades_to_the_configured_regular_finish() {
        for lens in [Lens::Switch { lift: 1. }, Lens::Slider { lift: 1. }] {
            let mut profile = GlassCalibration::default();
            for env in [ACTIVE, DARK] {
                let resolve = |strength: f32| {
                    let mut optics = profile.resolve(strength, lens, env);
                    optics.apply_mac26_thumb(strength, env.dark, lens);
                    optics.finish
                };
                let (clear, mid, regular) = (resolve(0.), resolve(0.25), resolve(0.5));
                assert!(clear.rim_width < mid.rim_width && mid.rim_width < regular.rim_width);
                assert!(clear.highlight < mid.highlight && mid.highlight < regular.highlight);
                assert!(clear.halo < mid.halo && mid.halo < regular.halo);
            }
            profile.set(RimWidthScale, 0.25).unwrap();
            profile.set(HighlightScale, 0.).unwrap();
            profile.set(HaloScale, 0.).unwrap();
            let mut optics = profile.resolve(0., lens, ACTIVE);
            optics.apply_mac26_thumb(0., false, lens);
            assert_eq!(optics.finish.rim_width, 0.25);
            assert_eq!(optics.finish.highlight, 0.);
            assert_eq!(optics.finish.halo, 0.);
        }
    }

    #[test]
    fn button_exposure_tracks_the_measured_neutrals_in_either_appearance() {
        let profile = GlassCalibration::default();
        for dark in [false, true] {
            for (v, expected, rim) in [(0, 19, 40), (128, 88, 123), (255, 253, 255)] {
                let host = rgb(v * 0x010101);
                let exposure = profile.button_exposure(host, dark, false, true).unwrap();
                // The pre-finish interior of the unadjusted Metal button.
                let base = match (dark, v) {
                    (true, 0) => 32.,
                    (true, 128) => 129.,
                    (true, _) => 183.,
                    (false, 0) => 101.,
                    (false, 128) => 176.,
                    (false, _) => 241.,
                };
                assert!((base + exposure.brightness * 255. - expected as f32).abs() <= 2.);
                assert_eq!(exposure.white_ink, v < 255);
                let edge = rgb(expected * 0x010101).blend(exposure.rim);
                assert!((edge.r * 255. - rim as f32).abs() <= 2.);
            }
            for host in [rgb(0x388fa3), rgb(0xa3617a), rgb(0x4261c7)] {
                assert!(profile.button_exposure(host, dark, false, false).is_none());
                let rest = profile.button_exposure(host, dark, false, true).unwrap();
                let held = profile.button_exposure(host, dark, true, true).unwrap();
                assert_eq!(rest.white_ink, dark);
                assert_eq!(held.white_ink, dark);
                let shift = if dark { 13. } else { -20. };
                assert!(((held.brightness - rest.brightness) * 255. - shift).abs() < 0.01);
            }
            for host in [
                Rgba { a: 0.9, ..rgb(0) },
                Rgba {
                    g: f32::NAN,
                    ..rgb(0)
                },
            ] {
                assert!(profile.button_exposure(host, dark, false, true).is_none());
            }
        }
    }

    #[test]
    fn the_continuous_button_edge_respects_profile_edits() {
        let mut profile = GlassCalibration::default();
        let resolve = |profile: &GlassCalibration| {
            profile
                .button_exposure(rgb(0x808080), true, false, true)
                .unwrap()
        };
        let original = resolve(&profile);
        profile.set(HighlightScale, 0.).unwrap();
        let muted = resolve(&profile);
        assert_eq!(muted.rim.a, 0.);
        assert_eq!(muted.brightness, original.brightness);
        profile.set(ButtonDarkStrength, 0.85).unwrap();
        assert!(
            profile
                .button_exposure(rgb(0x808080), true, false, true)
                .is_none()
        );
    }

    #[test]
    fn exposure_preserves_label_contrast_during_press_and_reentry() {
        let mut profile = GlassCalibration::default();
        for lift in [0., 64., -64.] {
            profile.set(Brightness, lift).unwrap();
            for dark in [false, true] {
                for mac26 in [false, true] {
                    for v in 0..=255 {
                        let host = rgb(v * 0x010101);
                        let Some(rest) = profile.button_exposure(host, dark, false, mac26) else {
                            continue;
                        };
                        let held = profile.button_exposure(host, dark, true, mac26).unwrap();
                        assert_eq!(rest.white_ink, held.white_ink);
                        let raw = button_interior([host.r; 3], host.r, 0., dark);
                        for exposure in [rest, held] {
                            let y = luminance(exposure.face(raw, raw[0])) + 0.05;
                            let contrast = if exposure.white_ink {
                                1.05 / y
                            } else {
                                y / 0.05
                            };
                            assert!(contrast >= 4.5, "gray {v} contrast {contrast}");
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn regular_buttons_match_the_mac_face_without_changing_the_ray_or_explicit_strength() {
        // macOS 26.7.3, 1×, standard effects. Use the old unpressed Metal
        // samples as input to the finish, then compare with SwiftUI.
        let profile = GlassCalibration::default();
        for (env, base, pressed, target) in [
            (ACTIVE, 0x66c0d4, false, 0xaad4de),
            (ACTIVE, 0x66c0d4, true, 0x96c0ca),
            (ACTIVE, 0xd995ae, false, 0xdbbdc8),
            (DARK, 0x3392a8, false, 0x31616c),
            (DARK, 0x3392a8, true, 0x416e78),
            (DARK, 0xaf6782, false, 0x6f4958),
        ] {
            let lens = |mac26_regular| Lens::Button {
                pressed,
                adjust_inactive: false,
                mac26_regular,
                exposure: None,
            };
            let strength = profile.button_strength(env.dark);
            let face = profile.resolve(strength, lens(true), env);
            let action = profile.resolve(strength, lens(false), env);
            assert_eq!((face.bend, face.frost), (action.bend, action.frost));
            for (amount, state) in [(strength, INACTIVE), (0., env), (1., env)] {
                assert_eq!(
                    profile.resolve(amount, lens(true), state),
                    profile.resolve(amount, lens(false), state)
                );
            }
            let c = rgb(base);
            let y = 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b;
            let expected = rgb(target);
            for (v, limit) in [(c.r, expected.r), (c.g, expected.g), (c.b, expected.b)] {
                let rendered = y + (v - y) * face.finish.saturation + face.brightness;
                assert!(
                    (rendered - limit).abs() * 255. <= 3.,
                    "{base:x} {pressed} {target:x}"
                );
            }
        }
    }

    #[test]
    fn solid_buttons_track_the_swiftui_fill_and_keep_their_ink_during_press() {
        // macOS 26.7.3, Reduce Transparency, 1×. Sample away from the label.
        for (host, pressed, light, dark) in [
            (0x388fa3, false, 0xe6f5f9, 0x01181e),
            (0x388fa3, true, 0xd2e1e5, 0x152a30),
            (0xa3617a, false, 0xfbf0f4, 0x210f16),
            (0xd59f36, false, 0xfbf2df, 0x211300),
            (0x4261c7, false, 0xedf2ff, 0x0b142f),
            (0x808080, false, 0xf2f2f2, 0x141414),
        ] {
            for (dark, expected) in [(false, light), (true, dark)] {
                let [face, _] = opaque_button(dark, rgb(host), pressed).unwrap();
                // Match the screenshot's 8-bit output after blending.
                let face = quantize(face);
                let reference = rgb(expected);
                for (a, b) in [
                    (face.r, reference.r),
                    (face.g, reference.g),
                    (face.b, reference.b),
                ] {
                    assert!(
                        (a - b).abs() * 255. <= 1.01,
                        "{host:x} {dark} {pressed} {face:?}"
                    );
                }
            }
        }
        for host in [
            Rgba { a: 0.5, ..rgb(0) },
            Rgba {
                b: f32::NAN,
                ..rgb(0)
            },
        ] {
            assert!(opaque_button(false, host, false).is_none());
        }
        for r in [0., 1.] {
            for g in [0., 1.] {
                for b in [0., 1.] {
                    let host = Rgba { r, g, b, a: 1. };
                    for dark in [false, true] {
                        let ink = rgb(if dark { 0xffffff } else { 0 });
                        for pressed in [false, true] {
                            let [fill, rim] = opaque_button(dark, host, pressed).unwrap();
                            assert_eq!((fill.a, rim.a), (1., 1.));
                            let a = luminance(ink) + 0.05;
                            let b = luminance(fill) + 0.05;
                            assert!(a.max(b) / a.min(b) >= 4.5);
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn opaque_panels_are_neutral_without_a_valid_solid_color() {
        let profile = GlassCalibration::default();
        let red = gpui::rgb(0xff0000);
        for (dark, face, edge) in [(false, 0xf2f2f2, 0xfcfcfc), (true, 0x141414, 0x292929)] {
            let neutral = [gpui::rgb(face), gpui::rgb(edge)];
            assert_eq!(profile.opaque_menu(dark, None), neutral);
            for c in [
                gpui::rgb(0),
                gpui::rgb(0xffffff),
                gpui::rgb(0x606060),
                gpui::Rgba { a: 0.8, ..red },
                gpui::Rgba { r: f32::NAN, ..red },
                gpui::Rgba {
                    g: f32::INFINITY,
                    ..red
                },
                gpui::Rgba { b: -0.01, ..red },
            ] {
                assert_eq!(profile.opaque_menu(dark, Some(c)), neutral);
            }
        }
    }

    #[test]
    fn opaque_controls_are_independent_and_leave_live_glass_unchanged() {
        let old: GlassCalibration = format!("{HEADER}\nmenu.light.brightness=10")
            .parse()
            .unwrap();
        assert_eq!(old.value(MenuOpaqueTint), 1.);
        assert_eq!(old.value(MenuOpaqueRim), 1.);
        let profiles: GlassProfiles =
            format!("{PAIRED_HEADER}\nlight.menu.opaque.tint=0\ndark.menu.opaque.rim=0")
                .parse()
                .unwrap();
        let color = Some(gpui::rgb(0xff0000));
        assert_eq!(
            profiles.light.opaque_menu(false, color),
            old.opaque_menu(false, None)
        );
        let [face, rim] = profiles.dark.opaque_menu(true, color);
        assert_eq!(face, gpui::rgb(0x4a0505));
        assert_eq!(face, rim);
        assert_ne!(old.opaque_menu(true, color)[1], rim);
        let hinted = Lens::Menu { backdrop: color };
        for env in [ACTIVE, DARK] {
            for profile in [&profiles.dark, &profiles.light] {
                assert_eq!(
                    profile.resolve(0.5, hinted, env).brightness,
                    old.resolve(0.5, MENU, env).brightness
                );
            }
        }
    }

    #[test]
    fn opaque_menu_faces_preserve_text_contrast_at_color_extremes() {
        let mut profile = GlassCalibration::default();
        for step in 0..=10 {
            profile.set(MenuOpaqueTint, step as f32 / 10.).unwrap();
            for color in 0..8 {
                let host = gpui::rgb(
                    (color & 1) * 255 + (color >> 1 & 1) * 0xff00 + (color >> 2) * 0xff0000,
                );
                for dark in [false, true] {
                    let [face, edge] = profile.opaque_menu(dark, Some(host));
                    assert_eq!((face.a, edge.a), (1., 1.));
                    for (bg, rim) in [(face.r, edge.r), (face.g, edge.g), (face.b, edge.b)] {
                        assert!((0. ..=1.).contains(&bg) && (bg..=1.).contains(&rim));
                        // Bound every channel, including clipped saturated colors.
                        assert!(if dark { bg <= 0.34 } else { bg >= 0.78 });
                    }
                }
            }
        }
    }

    const MENU: Lens = Lens::Menu { backdrop: None };
    const BUTTON: Lens = Lens::Button {
        pressed: true,
        adjust_inactive: true,
        mac26_regular: false,
        exposure: None,
    };

    #[test]
    fn group_finish_composes_with_the_shared_profile_only_for_active_groups() {
        let mut base = GlassCalibration::default();
        base.set(RimWidthScale, 0.5).unwrap();
        base.set(HighlightScale, 1.5).unwrap();
        base.set(FrostScale, 0.75).unwrap();
        base.set(Saturation, 1.25).unwrap();
        base.set(HaloScale, 1.25).unwrap();
        let mut local = base;
        local.set(GroupRimWidthScale, 1.5).unwrap();
        local.set(GroupHighlightScale, 0.5).unwrap();
        local.set(GroupFrostScale, 1.5).unwrap();
        local.set(GroupSaturationScale, 0.5).unwrap();
        local.set(GroupHaloScale, 0.).unwrap();
        for env in [
            ACTIVE,
            DARK,
            Environment {
                refracts: false,
                ..ACTIVE
            },
        ] {
            let mut expected = base.resolve(0.5, Lens::Group, env);
            expected.finish.rim_width = 0.75;
            expected.finish.highlight = 0.75;
            expected.frost = 9.;
            expected.finish.saturation = 0.625;
            expected.finish.halo = 0.;
            assert_eq!(local.resolve(0.5, Lens::Group, env), expected);
            for lens in [
                BUTTON,
                MENU,
                Lens::Surface,
                Lens::Slider { lift: 1. },
                Lens::Switch { lift: 1. },
            ] {
                assert_eq!(local.resolve(0.5, lens, env), base.resolve(0.5, lens, env));
            }
        }
        assert_eq!(
            local.resolve(0.5, Lens::Group, INACTIVE),
            base.resolve(0.5, Lens::Group, INACTIVE)
        );
        local.set(GroupRimWidthScale, 0.25).unwrap();
        local.set(GroupHighlightScale, 2.).unwrap();
        local.set(GroupSaturationScale, 2.).unwrap();
        local.set(GroupHaloScale, 2.).unwrap();
        local.set(GroupFrostScale, 0.).unwrap();
        let group = local.resolve(0.5, Lens::Group, DARK);
        let finish = group.finish;
        assert_eq!((finish.saturation, finish.halo, group.frost), (2., 2., 0.));
        assert_eq!((finish.rim_width, finish.highlight), (0.25, 2.));
        local.set(HighlightScale, 0.).unwrap();
        assert_eq!(local.resolve(0.5, Lens::Group, DARK).finish.highlight, 0.);
    }

    #[test]
    fn group_edge_is_packed_only_for_active_refracting_groups() {
        let original = GlassCalibration::default();
        let mut profile = original;
        profile.set(GroupEdgeFalloff, 0.5).unwrap();
        profile.set(GroupEdgeFilter, 1.).unwrap();
        profile.set(GroupEdgeDiffusion, 0.25).unwrap();
        for env in [
            ACTIVE,
            DARK,
            INACTIVE,
            Environment {
                refracts: false,
                ..ACTIVE
            },
        ] {
            for lens in [
                Lens::Group,
                Lens::Surface,
                MENU,
                BUTTON,
                Lens::Slider { lift: 1. },
                Lens::Switch { lift: 1. },
            ] {
                let base = original.resolve(0.5, lens, env);
                let edited = profile.resolve(0.5, lens, env);
                assert_eq!(base.group_edge.normalized(), [0.; 2]);
                assert_eq!(base.finish, edited.finish);
                assert_eq!(base.frost, edited.frost);
                assert_eq!(base.bend, edited.bend);
                let expected = if matches!(lens, Lens::Group) && env.active && env.refracts {
                    [128. / 255., 1.]
                } else {
                    [0.; 2]
                };
                assert_eq!(edited.group_edge.normalized(), expected);
                let packed = if expected[1] > 0. { 64 } else { 0 };
                assert_eq!(edited.group_edge.diffusion, packed);
            }
        }
        for key in [GroupRefractionScale, RefractionScale, SurfaceRefraction] {
            let mut flat = profile;
            flat.set(key, 0.).unwrap();
            assert_eq!(
                flat.resolve(0.5, Lens::Group, ACTIVE).group_edge,
                gpui::GlassGroupEdge::default()
            );
        }
    }

    #[test]
    fn group_shadow_is_independent_of_bending_and_local_to_active_groups() {
        let mut profile = GlassCalibration::default();
        assert_eq!(
            profile
                .resolve(0.5, Lens::Group, ACTIVE)
                .group_edge
                .shadow_outset(2.),
            0.
        );
        profile.set(GroupShadow, 0.5).unwrap();
        for env in [
            ACTIVE,
            DARK,
            INACTIVE,
            Environment {
                refracts: false,
                ..ACTIVE
            },
        ] {
            for lens in [
                Lens::Group,
                Lens::Surface,
                BUTTON,
                MENU,
                Lens::Slider { lift: 1. },
                Lens::Switch { lift: 1. },
            ] {
                for strength in [0., 0.25, 0.5, 0.75, 1.] {
                    let base = GlassCalibration::default().resolve(strength, lens, env);
                    let edited = profile.resolve(strength, lens, env);
                    let active =
                        matches!(lens, Lens::Group) && env.active && strength > 0. && strength < 1.;
                    assert_eq!(edited.group_edge.shadow, if active { 128 } else { 0 });
                    assert_eq!(
                        edited.group_edge.shadow_outset(1.25),
                        if active { 13. } else { 0. }
                    );
                    assert_eq!(edited.group_edge.normalized(), base.group_edge.normalized());
                    assert_eq!(edited.finish, base.finish);
                    assert_eq!(edited.frost, base.frost);
                    assert_eq!(edited.bend, base.bend);
                }
            }
        }
    }

    #[test]
    fn menu_detail_tracks_the_active_frost_footprint_and_strength() {
        let mut profile = GlassCalibration::default();
        for env in [ACTIVE, DARK] {
            for lens in [
                Lens::Surface,
                Lens::Group,
                BUTTON,
                Lens::Slider { lift: 1. },
                Lens::Switch { lift: 1. },
                Lens::PullSheet { width: 160. },
            ] {
                assert_eq!(profile.resolve(0.5, lens, env).menu_diffusion, 0.);
            }
            for (strength, expected) in [(0.5, 1.), (0.75, 0.5), (1., 0.)] {
                assert_eq!(
                    profile.resolve(strength, MENU, env).menu_diffusion,
                    expected
                );
            }
        }
        assert_eq!(profile.resolve(0.5, MENU, INACTIVE).menu_diffusion, 0.);
        for (scale, expected) in [(0., 0.), (0.5, 0.5), (2., 1.)] {
            profile.set(MenuFrostScale, scale).unwrap();
            assert_eq!(profile.resolve(0.5, MENU, ACTIVE).menu_diffusion, expected);
        }
    }

    #[test]
    fn menu_overrides_scale_the_shared_lens_without_changing_other_roles() {
        let mut base = GlassCalibration::default();
        base.set(RefractionScale, 0.8).unwrap();
        base.set(FrostScale, 0.75).unwrap();
        base.set(Saturation, 1.25).unwrap();
        let mut edited = base;
        edited.set(MenuRefractionScale, 0.25).unwrap();
        edited.set(MenuFrostScale, 1.5).unwrap();
        edited.set(MenuSaturationScale, 0.5).unwrap();
        for env in [
            ACTIVE,
            DARK,
            INACTIVE,
            Environment {
                refracts: false,
                ..ACTIVE
            },
        ] {
            for strength in [0., 0.2, 0.5, 0.8, 1.] {
                let reference = base.resolve(strength, MENU, env);
                let menu = edited.resolve(strength, MENU, env);
                assert_eq!(menu.frost, reference.frost * 1.5);
                assert_eq!(menu.bend, if env.active && env.refracts { 9. } else { 0. });
                assert_eq!(menu.finish.saturation, 0.625);
                assert_eq!(menu.brightness, reference.brightness);
                for other in [
                    Lens::Surface,
                    Lens::Group,
                    BUTTON,
                    Lens::Slider { lift: 1. },
                    Lens::Switch { lift: 1. },
                ] {
                    let a = base.resolve(strength, other, env);
                    let b = edited.resolve(strength, other, env);
                    assert_eq!((a.frost, a.bend, a.finish), (b.frost, b.bend, b.finish));
                }
            }
        }
        edited.set(MenuSaturationScale, 2.).unwrap();
        assert_eq!(edited.resolve(0.5, MENU, ACTIVE).finish.saturation, 2.);
    }

    #[test]
    fn saved_menu_defaults_preserve_legacy_optics_and_shadow() {
        let mut p: GlassProfiles = "glassloom-calibration-v1\nmenu.panel.radius=8\n"
            .parse()
            .unwrap();
        for key in [MenuFrostScale, MenuRefractionScale, MenuSaturationScale] {
            assert_eq!(p.light.value(key), 1.);
            p.light.set(key, 0.).unwrap();
        }
        assert_eq!(p.light.value(MenuShadowOpacity), 41. / 255.);
        p.light.set(MenuShadowOpacity, 0.).unwrap();
        let restored: GlassProfiles = p.to_string().parse().unwrap();
        assert_eq!(restored, p);
        let light = restored.light.resolve(0.5, MENU, ACTIVE);
        assert_eq!(
            (light.frost, light.bend, light.finish.saturation),
            (0., 0., 0.)
        );
        let dark = restored.dark.resolve(0.5, MENU, DARK);
        assert_eq!(
            (dark.frost, dark.bend, dark.finish.saturation),
            (8., 45., 1.)
        );
    }

    #[test]
    fn group_scale_only_changes_refracting_groups() {
        let mut profile = GlassCalibration::default();
        profile.set(RefractionScale, 0.8).unwrap();
        profile.set(SurfaceRefraction, 40.).unwrap();
        let original = profile;
        for factor in [0., 0.75, 2.] {
            profile.set(GroupRefractionScale, factor).unwrap();
            for lens in [
                Lens::Surface,
                MENU,
                BUTTON,
                Lens::Slider { lift: 1. },
                Lens::Switch { lift: 1. },
            ] {
                assert_eq!(
                    profile.resolve(0.5, lens, ACTIVE).bend,
                    original.resolve(0.5, lens, ACTIVE).bend
                );
            }
            for env in [
                ACTIVE,
                DARK,
                INACTIVE,
                Environment {
                    refracts: false,
                    ..ACTIVE
                },
            ] {
                let group = profile.resolve(0.5, Lens::Group, env);
                assert_eq!(
                    group.bend,
                    if env.active && env.refracts {
                        32. * factor
                    } else {
                        0.
                    }
                );
                assert_eq!(group.frost, original.resolve(0.5, Lens::Group, env).frost);
            }
        }
    }

    #[test]
    fn material_curve_retains_all_native_probe_stops() {
        let profile = GlassCalibration::default();
        for step in 0..=100 {
            let x = step as f32 / 100.;
            for (env, [a, b, c]) in [(ACTIVE, [0.45, 8., 30.]), (INACTIVE, [18., 12., 32.])] {
                let expected = if x <= 0.5 {
                    a + (b - a) * (2. * x)
                } else {
                    b + (c - b) * (2. * x - 1.)
                };
                for lens in [
                    Lens::Surface,
                    Lens::Group,
                    BUTTON,
                    MENU,
                    Lens::Slider { lift: 1. },
                    Lens::Switch { lift: 1. },
                ] {
                    let out = profile.resolve(x, lens, env);
                    assert_eq!(out.frost, expected);
                    assert_eq!(out.finish, gpui::GlassFinish::default());
                    assert_eq!(out.button_rim, matches!(lens, Lens::Button { .. }));
                    if !env.active && !matches!(lens, Lens::Surface) {
                        assert_eq!(out.bend, 0.);
                    }
                }
            }
        }
    }

    #[test]
    fn inactive_surfaces_keep_a_tunable_edge_ray_without_reactivating_controls() {
        let mut profile = GlassCalibration::default();
        for (strength, bend) in [(0., 45.), (0.25, 36.), (0.5, 30.), (1., 22.5)] {
            assert_eq!(
                profile.resolve(strength, Lens::Surface, INACTIVE).bend,
                bend
            );
        }
        let small = Environment {
            short_side: 32.,
            ..INACTIVE
        };
        profile.set(RefractionScale, 2.).unwrap();
        assert_eq!(profile.resolve(0., Lens::Surface, small).bend, 20.);
        assert_eq!(profile.resolve(0., Lens::Surface, INACTIVE).bend, 47.5);
        assert_eq!(profile.resolve(0., Lens::Surface, ACTIVE).bend, 90.);
        profile.set(SurfaceRefraction, 36.).unwrap();
        profile.set(RefractionScale, 0.5).unwrap();
        profile.set(InactiveRefractionScale, 1.25).unwrap();
        let flat = Environment {
            refracts: false,
            ..INACTIVE
        };
        for (env, expected) in [(ACTIVE, 18.), (INACTIVE, 15.), (flat, 0.)] {
            assert_eq!(profile.resolve(0.5, Lens::Surface, env).bend, expected);
        }
        for lens in [
            BUTTON,
            MENU,
            Lens::Group,
            Lens::Switch { lift: 1. },
            Lens::Slider { lift: 1. },
        ] {
            assert_eq!(profile.resolve(0., lens, INACTIVE).bend, 0.);
        }
        profile.set(InactiveRefractionScale, 0.).unwrap();
        assert_eq!(profile.resolve(0., Lens::Surface, INACTIVE).bend, 0.);
        assert_eq!(profile.resolve(0., Lens::Surface, ACTIVE).bend, 18.);
    }

    #[test]
    fn controls_share_optics_but_keep_their_own_lens_response() {
        let mut profile = GlassCalibration::default();
        let slider = Lens::Slider { lift: 0.5 };
        let switch = Lens::Switch { lift: 0.5 };
        profile.set(FrostScale, 0.75).unwrap();
        profile.set(RefractionScale, 0.5).unwrap();
        profile.set(Brightness, 3.).unwrap();
        profile.set(RimWidthScale, 0.75).unwrap();
        profile.set(HighlightScale, 1.25).unwrap();
        profile.set(HaloScale, 0.5).unwrap();
        profile.set(Saturation, 0.).unwrap();
        for (lens, bend) in [
            (Lens::Surface, 22.5),
            (BUTTON, 22.5),
            (MENU, 22.5),
            (slider, -0.75),
            (switch, -1.3125),
        ] {
            let out = profile.resolve(0.5, lens, ACTIVE);
            assert_eq!(
                out.finish,
                gpui::GlassFinish {
                    rim_width: 0.75,
                    highlight: 1.25,
                    halo: 0.5,
                    saturation: 0.,
                }
            );
            assert_eq!(out.frost, 6.);
            assert_eq!(out.bend, bend);
            assert_eq!(
                profile
                    .resolve(
                        0.5,
                        lens,
                        Environment {
                            refracts: false,
                            ..ACTIVE
                        }
                    )
                    .bend,
                0.
            );
            assert_eq!(profile.resolve(0.5, lens, INACTIVE).frost, 9.);
        }
        profile.set(SliderRefraction, 8.).unwrap();
        assert_eq!(profile.resolve(0., slider, ACTIVE).bend, -2.);
        assert_eq!(profile.resolve(0., switch, ACTIVE).bend, -1.3125);
        assert_eq!(profile.resolve(0., switch, ACTIVE).brightness, 3. / 255.);
    }

    #[test]
    fn measured_deviations_follow_theme_activity_and_strength() {
        let profile = GlassCalibration::default();
        let slider = Lens::Slider { lift: 1. };
        assert_eq!(profile.button_strength(false), 0.35);
        assert_eq!(profile.button_strength(true), 0.5);
        assert_eq!(profile.brightness(0., BUTTON, ACTIVE), -20. / 255.);
        assert_eq!(profile.brightness(0., BUTTON, DARK), 21. / 255.);
        assert_eq!(
            profile.brightness(0., BUTTON, INACTIVE),
            -20. / 255. + 4. / 255.
        );
        assert_eq!(profile.brightness(0., MENU, ACTIVE), 10. / 255.);
        assert_eq!(profile.brightness(0., MENU, DARK), 2. / 255.);
        assert_eq!(profile.brightness(0., slider, ACTIVE), 16. / 255.);
        assert_eq!(profile.brightness(0.25, slider, ACTIVE), 8. / 255.);
        assert_eq!(profile.brightness(0.5, slider, ACTIVE), 0.);
        assert_eq!(profile.brightness(0., slider, INACTIVE), 0.);
        assert_eq!(profile.brightness(0., slider, DARK), 0.);
    }

    #[test]
    fn thumb_tuning_preserves_rest_and_separates_growth_from_stretch() {
        let mut profile = GlassCalibration::default();
        assert_eq!(profile.slider_size(1., 0., false), (27., 22.));
        assert_eq!(profile.slider_size(1., 0., true), (26., 20.));
        assert_eq!(profile.slider_size(0.5, 0., true), (23., 18.));
        assert_eq!(profile.slider_size(0., 0., true), (20., 16.));
        assert_eq!(profile.switch_size(1., 0., false), (52., 32.));
        assert_eq!(profile.switch_size(1., 0., true), (50., 30.));
        assert_eq!(profile.switch_size(0.5, 0., true), (41., 25.));
        profile.set(ThumbStretch, 0.).unwrap();
        profile.set(SliderGrowth, 2.).unwrap();
        assert_eq!(profile.slider_size(1., 2., false), (34., 28.));
        assert_eq!(profile.switch_size(1., 1., false), (52., 32.));
        assert_eq!(profile.slider_size(0., 0., false), (20., 16.));
        assert_eq!(profile.switch_size(0., 0., false), (32., 20.));
        assert_eq!(profile.switch_size(0., 0., true), (32., 20.));
        profile.set(SwitchGrowth, 0.).unwrap();
        assert_eq!(profile.switch_size(1., 1., true), (32., 20.));
    }
}

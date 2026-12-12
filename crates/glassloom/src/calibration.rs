//! Shared, backend-independent inputs to the glass renderer.
//! Keep state, hit testing and animation clocks in their owning controls.
use gpui::{App, Window, WindowAppearance};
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
    GroupEdgeFalloff: "group.edge.falloff", 0., 0., 1.;
    GroupEdgeFilter: "group.edge.filter", 0., 0., 1.;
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
    ThumbStretch: "thumb.stretch", 1., 0., 2.;
    SliderGrowth: "slider.growth", 1., 0., 2.;
    SwitchGrowth: "switch.growth", 1., 0., 2.;
}

use GlassParameter::*;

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

    fn dark(appearance: WindowAppearance) -> bool {
        matches!(
            appearance,
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        )
    }

    /// Select a profile without changing the appearance of any window.
    pub fn for_appearance(&self, appearance: WindowAppearance) -> &GlassCalibration {
        if Self::dark(appearance) {
            &self.dark
        } else {
            &self.light
        }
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
    Group,
    Button {
        pressed: bool,
        adjust_inactive: bool,
    },
    Menu,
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
}

pub(crate) struct Optics {
    pub frost: f32,
    pub bend: f32,
    pub brightness: f32,
    pub button_rim: bool,
    pub finish: gpui::GlassFinish,
    pub group_edge: gpui::GlassGroupEdge,
}

impl GlassCalibration {
    pub(crate) fn button_strength(&self, dark: bool) -> f32 {
        self.value(if dark {
            ButtonDarkStrength
        } else {
            ButtonLightStrength
        })
    }

    // Only the drawn lens grows or stretches. Hit bounds, value mapping and
    // motion reduction remain independent of the calibration.
    pub(crate) fn slider_size(&self, lift: f32, strain: f32) -> (f32, f32) {
        let growth = lift * self.value(SliderGrowth);
        let strain = strain * self.value(ThumbStretch);
        (20. + 7. * growth + strain, 16. + 6. * growth - 0.4 * strain)
    }

    pub(crate) fn switch_size(&self, lift: f32, stretch: f32) -> (f32, f32) {
        let growth = lift * self.value(SwitchGrowth);
        let stretch = stretch * self.value(ThumbStretch);
        (
            32. + 20. * growth + 1.3 * stretch,
            20. + 12. * growth - 0.75 * stretch,
        )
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

        // Negative displacement selects the minifying shader for raised thumbs.
        let bend = match lens {
            _ if !env.active || !env.refracts => 0.,
            Lens::Slider { lift } => -self.value(SliderRefraction) * lift,
            Lens::Switch { lift } => -self.value(SwitchRefraction) * lift,
            Lens::Group => self.value(SurfaceRefraction) * self.value(GroupRefractionScale),
            _ => self.value(SurfaceRefraction),
        };
        let bend = bend * self.value(RefractionScale);
        let mut group_edge = gpui::GlassGroupEdge::default();
        if matches!(lens, Lens::Group) && env.active {
            if bend > 0. {
                group_edge = gpui::GlassGroupEdge::new(
                    self.value(GroupEdgeFalloff),
                    self.value(GroupEdgeFilter),
                );
            }
            // The shadow lies outside the lens and needs no displacement.
            if strength > 0. && strength < 1. {
                group_edge = group_edge.with_shadow(self.value(GroupShadow));
            }
        }
        Optics {
            frost: frost * self.value(FrostScale),
            bend,
            group_edge,
            brightness: self.brightness(strength, lens, env),
            finish: gpui::GlassFinish {
                rim_width: self.value(RimWidthScale),
                highlight: self.value(HighlightScale),
                halo: self.value(HaloScale),
                saturation: self.value(Saturation),
            },
            button_rim: matches!(lens, Lens::Button { .. }),
        }
    }

    pub(crate) fn brightness(&self, strength: f32, lens: Lens, env: Environment) -> f32 {
        let mut brightness = self.value(Brightness) / 255.;
        match lens {
            Lens::Button {
                pressed,
                adjust_inactive,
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
            Lens::Menu => {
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
    };
    const INACTIVE: Environment = Environment {
        active: false,
        ..ACTIVE
    };
    const DARK: Environment = Environment {
        dark: true,
        ..ACTIVE
    };
    const BUTTON: Lens = Lens::Button {
        pressed: true,
        adjust_inactive: true,
    };

    #[test]
    fn group_edge_is_packed_only_for_active_refracting_groups() {
        let original = GlassCalibration::default();
        let mut profile = original;
        profile.set(GroupEdgeFalloff, 0.5).unwrap();
        profile.set(GroupEdgeFilter, 1.).unwrap();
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
                Lens::Menu,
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
            }
        }
        for key in [GroupRefractionScale, RefractionScale, SurfaceRefraction] {
            let mut flat = profile;
            flat.set(key, 0.).unwrap();
            assert_eq!(
                flat.resolve(0.5, Lens::Group, ACTIVE)
                    .group_edge
                    .normalized(),
                [0.; 2]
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
                Lens::Menu,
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
    fn group_scale_only_changes_refracting_groups() {
        let mut profile = GlassCalibration::default();
        profile.set(RefractionScale, 0.8).unwrap();
        profile.set(SurfaceRefraction, 40.).unwrap();
        let original = profile;
        for factor in [0., 0.75, 2.] {
            profile.set(GroupRefractionScale, factor).unwrap();
            for lens in [
                Lens::Surface,
                Lens::Menu,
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
                    Lens::Menu,
                    Lens::Slider { lift: 1. },
                    Lens::Switch { lift: 1. },
                ] {
                    let out = profile.resolve(x, lens, env);
                    assert_eq!(out.frost, expected);
                    assert_eq!(out.finish, gpui::GlassFinish::default());
                    assert_eq!(out.button_rim, matches!(lens, Lens::Button { .. }));
                    if !env.active {
                        assert_eq!(out.bend, 0.);
                    }
                }
            }
        }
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
            (Lens::Menu, 22.5),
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
        assert_eq!(profile.brightness(0., Lens::Menu, ACTIVE), 10. / 255.);
        assert_eq!(profile.brightness(0., Lens::Menu, DARK), 2. / 255.);
        assert_eq!(profile.brightness(0., slider, ACTIVE), 16. / 255.);
        assert_eq!(profile.brightness(0.25, slider, ACTIVE), 8. / 255.);
        assert_eq!(profile.brightness(0.5, slider, ACTIVE), 0.);
        assert_eq!(profile.brightness(0., slider, INACTIVE), 0.);
        assert_eq!(profile.brightness(0., slider, DARK), 0.);
    }

    #[test]
    fn thumb_tuning_preserves_rest_and_separates_growth_from_stretch() {
        let mut profile = GlassCalibration::default();
        assert_eq!(profile.slider_size(1., 0.), (27., 22.));
        assert_eq!(profile.switch_size(1., 0.), (52., 32.));
        profile.set(ThumbStretch, 0.).unwrap();
        profile.set(SliderGrowth, 2.).unwrap();
        assert_eq!(profile.slider_size(1., 2.), (34., 28.));
        assert_eq!(profile.switch_size(1., 1.), (52., 32.));
        assert_eq!(profile.slider_size(0., 0.), (20., 16.));
        assert_eq!(profile.switch_size(0., 0.), (32., 20.));
    }
}

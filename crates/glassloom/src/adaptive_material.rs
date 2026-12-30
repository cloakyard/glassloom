//! Resolve each control's appearance from app-owned, opaque sRGB samples.

use crate::calibration::{byte_sample, luminance, sample_luminance, solid_host};
use gpui::{App, Rgba};

// Linear relative luminance. Each surface holds its last tone between the
// switching limits. A new surface starts at the midpoint.
// BEGIN shared material defaults
const DARK_LIMIT: f32 = 0.099;
const INITIAL_LIMIT: f32 = 0.101;
const LIGHT_LIMIT: f32 = 0.103;
// END shared material defaults

/// Application policy for surfaces with known backgrounds. Controls without
/// samples keep their usual appearance. The policy never reads the display.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum GlassAdaptiveMaterial {
    /// Keep the window's material and the existing foreground behavior.
    #[default]
    Disabled,
    /// Choose the material appearance and foreground together.
    Enabled,
}

struct Installed(GlassAdaptiveMaterial);
impl gpui::Global for Installed {}

impl GlassAdaptiveMaterial {
    /// Install the application default outside render. Local overrides win.
    pub fn apply(self, cx: &mut App) {
        if self != Self::current(cx) {
            cx.set_global(Installed(self));
            cx.refresh_windows();
        }
    }

    /// Read the policy for this GPUI application.
    pub fn current(cx: &App) -> Self {
        cx.try_global::<Installed>()
            .map_or(Self::default(), |p| p.0)
    }

    pub(crate) fn enabled(local: Option<bool>, cx: &App) -> bool {
        local.unwrap_or_else(|| Self::current(cx) == Self::Enabled)
    }
}

/// Retain one decision per moving surface. Store this in your view and pass
/// it to [crate::GlassSurface::with_material_over_samples] on every render.
/// Buttons and menus maintain their own history under the control's stable ID.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct GlassMaterialHistory {
    dark: Option<bool>,
}

impl GlassMaterialHistory {
    /// The most recent resolved appearance, or `None` when following the window.
    pub fn is_dark(&self) -> Option<bool> {
        self.dark
    }

    pub(crate) fn resolve(&mut self, enabled: bool, samples: &[Rgba]) -> Option<bool> {
        self.dark = if enabled && !samples.is_empty() {
            let count = samples.len() as f64;
            // Two consecutive off-grid samples usually come from a gradient.
            // Stay on the continuous path for that row. Either path is exact
            // even if the remaining channels mix byte and fractional values.
            let total = if matches!(samples, [a, b, ..] if !byte_sample(*a) && !byte_sample(*b)) {
                samples.iter().try_fold(0_f64, |sum, &c| {
                    Some(sum + f64::from(luminance(solid_host(Some(c))?)))
                })
            } else {
                // A partial sum can already select light even when every
                // remaining pixel is black. Always validate the tail.
                let light = f64::from(LIGHT_LIMIT) * count;
                samples.iter().try_fold(0_f64, |sum, &c| {
                    let color = solid_host(Some(c))?;
                    Some(if sum >= light {
                        sum
                    } else {
                        sum + f64::from(sample_luminance(color))
                    })
                })
            };
            total.map(|sum| self.choose((sum / count) as f32))
        } else {
            None
        };
        self.dark
    }

    // Use linear relative luminance. A small change around the midpoint
    // must not flip the surface back and forth while the backdrop scrolls.
    fn choose(&self, y: f32) -> bool {
        match self.dark {
            Some(true) => y < LIGHT_LIMIT,
            Some(false) => y < DARK_LIMIT,
            None => y < INITIAL_LIMIT,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use gpui::rgb;

    #[test]
    fn adaptive_material_holds_gray_until_the_opposite_threshold() {
        let mut dark = GlassMaterialHistory::default();
        let mut light = GlassMaterialHistory::default();
        assert_eq!(
            GlassAdaptiveMaterial::default(),
            GlassAdaptiveMaterial::Disabled
        );
        assert_eq!(dark.resolve(true, &[rgb(0x555555)]), Some(true));
        assert_eq!(light.resolve(true, &[rgb(0x5b5b5b)]), Some(false));
        assert!(!light.choose(0.099));
        assert!(!dark.choose(0.103));
        assert!(!GlassMaterialHistory::default().choose(0.101));
        for _ in 0..32 {
            assert_eq!(dark.resolve(true, &[rgb(0x595959)]), Some(true));
            assert_eq!(light.resolve(true, &[rgb(0x595959)]), Some(false));
        }
        assert_eq!(dark.resolve(true, &[rgb(0x5b5b5b)]), Some(false));
        assert_eq!(light.resolve(true, &[rgb(0x555555)]), Some(true));
        assert_eq!(dark.resolve(false, &[rgb(0)]), None);
        assert_eq!(dark.resolve(true, &[rgb(0x595959)]), Some(true));
        assert_eq!(dark.is_dark(), Some(true));
    }

    #[test]
    fn adjacent_luminances_switch_only_at_the_active_limit() {
        for (previous, threshold) in [(None, 0.101_f32), (Some(false), 0.099), (Some(true), 0.103)]
        {
            let history = GlassMaterialHistory { dark: previous };
            assert!(history.choose(threshold.next_down()));
            assert!(!history.choose(threshold));
            assert!(!history.choose(threshold.next_up()));
        }
    }

    #[test]
    fn near_threshold_gradients_use_the_continuous_mean_in_either_order() {
        for (dark, limit) in [
            (None, INITIAL_LIMIT),
            (Some(false), DARK_LIMIT),
            (Some(true), LIGHT_LIMIT),
        ] {
            // Bracket a true tone change inside a single byte interval.
            let fixed = rgb(0x595959);
            let variable = (64. * limit - luminance(fixed)) / 63.;
            let middle = 1.055 * variable.powf(1. / 2.4) - 0.055;
            let mut seen = [false; 2];
            for delta in [-0.00005, 0.00005] {
                let v = middle + delta;
                let sample = Rgba {
                    r: v,
                    g: v,
                    b: v,
                    a: 1.,
                };
                let mut row = [sample; 64];
                row[0] = fixed;
                for _ in 0..2 {
                    let mut history = GlassMaterialHistory { dark };
                    let sum = row
                        .iter()
                        .map(|&color| f64::from(luminance(color)))
                        .sum::<f64>();
                    let expected = history.choose((sum / row.len() as f64) as f32);
                    seen[usize::from(expected)] = true;
                    assert_eq!(history.resolve(true, &row), Some(expected));
                    row.reverse();
                }
            }
            assert_eq!(seen, [true; 2]);
        }
    }

    #[test]
    fn opposing_plates_retain_independent_tones_through_crossings_and_resets() {
        // Repeat the same six sRGB probes in site/scripts/test-material-history.mjs.
        let mut plates = [GlassMaterialHistory::default(); 2];
        let mut paint = |enabled, colors: [u32; 2], expected: [bool; 2]| {
            for ((plate, color), dark) in plates.iter_mut().zip(colors).zip(expected) {
                let result = plate.resolve(enabled, &[rgb(color); 11]);
                assert_eq!(result, enabled.then_some(dark), "{color:06x}");
                assert_eq!(plate.is_dark(), result);
            }
        };
        let initial = [0x575a5b, 0x565b54];
        let retain = [0x5a5b54, 0x545a58];
        let cross = [0x565c56, 0x555a55];
        paint(true, initial, [true, false]);
        for _ in 0..32 {
            paint(true, retain, [true, false]);
            paint(true, cross, [false, true]);
            paint(true, initial, [false, true]);
            paint(true, [cross[1], cross[0]], [true, false]);
        }
        paint(false, initial, [false, false]);
        paint(true, [initial[1], initial[0]], [false, true]);
    }

    #[test]
    fn a_partial_point_clears_only_its_own_plate_and_restarts_at_the_midpoint() {
        // Replay the same sequences in site/scripts/test-material-samples.mjs.
        let mut plate = GlassMaterialHistory::default();
        let mut neighbor = GlassMaterialHistory::default();
        for dark in [true, false] {
            let start = rgb(if dark { 0 } else { 0xffffff });
            let recover = rgb(if dark { 0x565b54 } else { 0x595959 });
            for alpha in [0, 128, 254] {
                for index in 0..11 {
                    let mut samples = [start; 11];
                    assert_eq!(plate.resolve(true, &samples), Some(dark));
                    assert_eq!(neighbor.resolve(true, &[rgb(0xffffff); 11]), Some(false));
                    samples[index] = Rgba {
                        a: alpha as f32 / 255.,
                        ..rgb(0xff0000)
                    };
                    for host in [!dark, dark] {
                        assert_eq!(plate.resolve(true, &samples).unwrap_or(host), host);
                        assert_eq!(plate.is_dark(), None);
                        assert_eq!(neighbor.resolve(true, &[rgb(0x595959); 11]), Some(false));
                    }
                    assert_eq!(plate.resolve(true, &[recover; 11]), Some(!dark));
                }
            }
        }
    }

    #[test]
    fn adaptive_material_uses_linear_mean_and_rejects_the_whole_invalid_set() {
        let mut history = GlassMaterialHistory::default();
        let white = rgb(0xffffff);
        let black = rgb(0);
        // Encoded gray averaging would incorrectly darken a 25% white field.
        assert_eq!(
            history.resolve(true, &[white, black, black, black]),
            Some(false)
        );
        assert_eq!(history.resolve(true, &[rgb(0x0000ff)]), Some(true));
        for bad in [
            Rgba {
                r: f32::NAN,
                ..black
            },
            Rgba { g: -0.1, ..white },
            Rgba {
                b: f32::INFINITY,
                ..white
            },
            Rgba { a: 0.99, ..white },
            Rgba {
                a: f32::NAN,
                ..white
            },
            Rgba { a: 1.01, ..black },
            Rgba { r: 1.01, ..black },
        ] {
            assert_eq!(history.resolve(true, &[white]), Some(false));
            assert_eq!(history.resolve(true, &[white, bad]), None);
            assert_eq!(history.is_dark(), None);
        }
        assert_eq!(history.resolve(true, &[]), None);
    }
}

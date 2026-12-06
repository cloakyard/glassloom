//! Visual feedback for a horizontal slider. Its host owns the value and hit target.
use super::GlassSurface;
use gpui::{Bounds, Hsla, Pixels, Point, Window, fill, point, px, size};
use std::time::Instant;

/// A pointer-driven thumb calibrated against the standard macOS slider in the interaction fixture.
/// Keep one instance per control. Forward pointer down, move and up (or cancellation).
#[derive(Clone, Copy, Default)]
pub struct GlassSliderThumb {
    pointer: Option<(Pixels, Instant)>,
    stretch: f32,
}

impl GlassSliderThumb {
    pub fn press(&mut self, x: Pixels) {
        self.pointer = Some((x, Instant::now()));
        self.stretch = 0.;
    }

    pub fn move_to(&mut self, x: Pixels) {
        let Some((previous, time)) = self.pointer else {
            return;
        };
        if x == previous {
            return;
        }
        let now = Instant::now();
        let speed = f32::from((x - previous).abs()) / (now - time).as_secs_f32().max(0.001);
        self.stretch = (speed / 460.).min(1.);
        self.pointer = Some((x, now));
    }

    pub fn release(&mut self) {
        *self = Self::default();
    }

    pub fn is_pressed(&self) -> bool {
        self.pointer.is_some()
    }

    /// Paint after the track. Reduced motion preserves the held glass size and removes velocity-driven stretch.
    pub fn paint(
        &self,
        center: Point<Pixels>,
        resting_color: Hsla,
        glass: GlassSurface,
        reduce_motion: bool,
        window: &mut Window,
    ) {
        let (width, height, animating) = self.geometry(Instant::now(), reduce_motion);
        if animating {
            window.request_animation_frame();
        }
        let dimensions = size(px(width), px(height));
        let bounds = Bounds::new(
            center - point(dimensions.width, dimensions.height) * 0.5,
            dimensions,
        );
        if self.is_pressed() {
            // A lifted thumb compresses the track under the lens. The large
            // backdrop displacement used for panels duplicates its end cap.
            // The Clear Aqua thumb is about 16/255 lighter than the switch
            // lens on the reference track. Fade this correction by Regular.
            let lift = if !glass.opaque
                && !crate::reduced_transparency(window)
                && window.is_window_active()
                && matches!(
                    window.appearance(),
                    gpui::WindowAppearance::Light | gpui::WindowAppearance::VibrantLight
                ) {
                (1. - 2. * glass.strength).max(0.) * (16. / 255.)
            } else {
                0.
            };
            if glass.paint_lens(bounds, lift, -3., window) {
                return;
            }
            window.paint_quad(
                fill(bounds, gpui::transparent_black())
                    .corner_radii(px(height * 0.5))
                    .border_widths(px(0.75))
                    .border_color(gpui::rgba(0x14283860)),
            );
        } else {
            window.paint_quad(fill(bounds, resting_color).corner_radii(px(height * 0.5)));
        }
    }

    fn geometry(&self, now: Instant, reduce_motion: bool) -> (f32, f32, bool) {
        let Some((_, last_move)) = self.pointer else {
            return (20., 16., false);
        };
        let decay =
            (1. - now.saturating_duration_since(last_move).as_secs_f32() / 0.12).clamp(0., 1.);
        let strain = if reduce_motion {
            0.
        } else {
            self.stretch * decay
        };
        (26. + 6. * strain, 22. - 2. * strain, strain > 0.)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    #[test]
    fn thumb_settles_on_hold_and_skips_elasticity_in_reduced_motion() {
        let now = Instant::now();
        let mut thumb = GlassSliderThumb {
            pointer: Some((px(10.), now)),
            stretch: 1.,
        };
        assert_eq!(thumb.geometry(now, false), (32., 20., true));
        assert_eq!(thumb.geometry(now, true), (26., 22., false));
        assert_eq!(
            thumb.geometry(now + Duration::from_millis(200), false),
            (26., 22., false)
        );
        thumb.release();
        thumb.move_to(px(90.));
        assert_eq!(thumb.geometry(now, false), (20., 16., false));
    }
}

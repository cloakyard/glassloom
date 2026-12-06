//! Visual feedback for a horizontal slider. Its host owns the value and hit target.
use super::GlassSurface;
use gpui::{Bounds, Hsla, Pixels, Point, Window, fill, point, px, size};
use std::time::Instant;

/// A pointer-driven thumb calibrated against the standard macOS slider in the interaction fixture.
/// Keep one instance per control. Forward pointer down, move and up (or cancellation).
#[derive(Clone, Copy, Default)]
pub struct GlassSliderThumb {
    pointer: Option<(Pixels, Instant)>,
    lift: Option<(Instant, Shape)>,
    // Recent signed travel controls stretch. Distance controls recoil even
    // when a quick reversal cancels the signed travel.
    travel: f32,
    distance: f32,
    previous: f32,
}

#[derive(Clone, Copy, Debug, PartialEq)]
struct Shape {
    lift: f32,
    strain: f32,
}

impl Shape {
    const REST: Self = Self {
        lift: 0.,
        strain: 0.,
    };
    const HELD: Self = Self {
        lift: 1.,
        strain: 0.,
    };

    fn size(self) -> (f32, f32) {
        (
            20. + 7. * self.lift + self.strain,
            16. + 6. * self.lift - 0.4 * self.strain,
        )
    }
}

impl GlassSliderThumb {
    pub fn press(&mut self, x: Pixels) {
        self.press_at(x, Instant::now());
    }

    fn press_at(&mut self, x: Pixels, now: Instant) {
        let (shape, _) = self.geometry(now, false);
        *self = Self {
            pointer: Some((x, now)),
            lift: Some((now, shape)),
            ..Self::default()
        };
    }

    pub fn move_to(&mut self, x: Pixels) {
        self.move_at(x, Instant::now());
    }

    fn move_at(&mut self, x: Pixels, now: Instant) {
        let Some((previous, time)) = self.pointer else {
            return;
        };
        if x == previous {
            return;
        }
        let age = now.saturating_duration_since(time).as_secs_f32();
        self.previous = self.strain(age);
        let memory = (-age / 0.095).exp();
        let delta = f32::from(x - previous);
        self.travel = (self.travel * memory + delta).clamp(-70., 70.);
        self.distance = (self.distance * memory + delta.abs()).min(70.);
        self.pointer = Some((x, now));
    }

    fn strain(&self, age: f32) -> f32 {
        // At 2× the SwiftUI silhouette peaks about 2.5 pt wider, crosses
        // its held width near 100 ms and recovers by 400 ms after a stop.
        let stretch = (self.travel.abs() * 0.060).min(2.7);
        let recoil = (self.distance * 0.041).min(2.4);
        let ease = |t: f32| {
            let u = t.clamp(0., 1.);
            u * u * (3. - 2. * u)
        };
        let moving = self.previous + (stretch - self.previous) * (1. - (-age / 0.044).exp());
        moving * (1. - ease((age - 0.008) / 0.068))
            - recoil * ease((age - 0.060) / 0.095) * (1. - ease((age - 0.171) / 0.190))
    }

    pub fn release(&mut self) {
        self.release_at(Instant::now());
    }

    fn release_at(&mut self, now: Instant) {
        if self.is_pressed() {
            let (shape, _) = self.geometry(now, false);
            *self = Self {
                lift: Some((now, shape)),
                ..Self::default()
            };
        }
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
        let (shape, animating) = self.geometry(Instant::now(), reduce_motion);
        let (width, height) = shape.size();
        if animating {
            window.request_animation_frame();
        }
        let dimensions = size(px(width), px(height));
        let bounds = Bounds::new(
            center - point(dimensions.width, dimensions.height) * 0.5,
            dimensions,
        );
        if shape.lift > 0. {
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
            if !glass.paint_lens(bounds, lift, -3. * shape.lift, window) {
                window.paint_quad(
                    fill(bounds, gpui::transparent_black())
                        .corner_radii(px(height * 0.5))
                        .border_widths(px(0.75))
                        .border_color(gpui::rgba(0x14283860)),
                );
            }
        }
        if shape.lift < 1. {
            let mut color = resting_color;
            color.a *= 1. - shape.lift;
            window.paint_quad(fill(bounds, color).corner_radii(px(height * 0.5)));
        }
    }

    fn geometry(&self, now: Instant, reduce_motion: bool) -> (Shape, bool) {
        let held = self.is_pressed();
        let target = if held { Shape::HELD } else { Shape::REST };
        let Some((start, from)) = self.lift else {
            return (target, false);
        };
        if reduce_motion {
            return (target, false);
        }
        let elapsed = now.saturating_duration_since(start).as_secs_f32();
        let u = (elapsed / 0.125).min(1.);
        let progress = if held {
            u * u * (3. - 2. * u) + u * (1. - u) * (1. - u)
        } else {
            u * u * (3. - 2. * u)
        };
        let mut shape = Shape {
            lift: from.lift + (target.lift - from.lift) * progress,
            strain: from.strain * (1. - progress),
        };
        let mut moving = u < 1.;
        if let Some((_, last_move)) = self.pointer {
            let age = now.saturating_duration_since(last_move).as_secs_f32();
            if self.distance > 0. && age < 0.361 {
                shape.strain += self.strain(age) * progress;
                moving = true;
            }
        }
        (shape, moving)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    #[test]
    fn lift_and_drop_retarget_without_jumping_or_changing_input_state() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let mut thumb = GlassSliderThumb::default();
        thumb.press_at(px(0.), now);
        assert_eq!(thumb.geometry(now, false), (Shape::REST, true));
        let partial = thumb.geometry(at(42), false).0;
        assert!(0. < partial.lift && partial.lift < 1.);
        thumb.release_at(at(42));
        assert!(!thumb.is_pressed());
        assert_eq!(thumb.geometry(at(42), false).0, partial);
        thumb.move_at(px(90.), at(50));
        let falling = thumb.geometry(at(88), false).0;
        assert!(falling.lift < partial.lift);
        thumb.press_at(px(7.), at(88));
        assert_eq!(thumb.geometry(at(88), false).0, falling);
        assert_eq!(thumb.geometry(at(250), false), (Shape::HELD, false));
        thumb.release_at(at(250));
        thumb.release_at(at(360));
        assert_eq!(thumb.geometry(at(380), false), (Shape::REST, false));
    }

    #[test]
    fn fast_drag_recoils_then_sleeps_and_reduced_motion_skips_travel() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let mut thumb = GlassSliderThumb::default();
        thumb.press_at(px(0.), now);
        assert_eq!(thumb.geometry(now, true), (Shape::HELD, false));
        for i in 0..12 {
            thumb.move_at(px(10. * (i + 1) as f32), at(250 + i * 16));
        }
        let peak = thumb.geometry(at(426), false).0;
        assert!(peak.strain > 2. && peak.strain <= 2.7);
        let mut reversed = thumb;
        for i in 1..=4 {
            reversed.move_at(px(120. - 10. * i as f32), at(426 + i * 16));
        }
        assert!(reversed.geometry(at(490), false).0.strain < peak.strain);
        assert!(thumb.geometry(at(610), false).0.strain < -2.);
        assert_eq!(thumb.geometry(at(610), true), (Shape::HELD, false));
        assert_eq!(thumb.geometry(at(810), false), (Shape::HELD, false));
        thumb.release_at(at(810));
        assert_eq!(thumb.geometry(at(810), true), (Shape::REST, false));
    }
}

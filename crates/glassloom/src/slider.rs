//! Visual feedback for a horizontal slider. Its host owns the value and hit target.
use super::{GlassCalibration, GlassSurface, Lens};
use gpui::{Bounds, Hsla, Pixels, Point, Size, Window, fill, point, px, size};
use std::time::Instant;

/// A pointer-driven thumb calibrated against the standard macOS slider in the interaction fixture.
/// Keep one instance per control. Forward pointer down, move and up (or cancellation).
#[derive(Clone, Copy, Default)]
pub struct GlassSliderThumb {
    pointer: Option<(Pixels, Instant)>,
    lift: Option<(Instant, GlassSliderThumbFrame)>,
    lift_speed: f32,
    // Recent signed travel controls stretch. Distance controls recoil even
    // when a quick reversal cancels the signed travel.
    travel: f32,
    distance: f32,
    previous: f32,
}

/// The thumb's motion at one instant. A frame can be repainted with different
/// profiles without advancing the animation or requesting another draw.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassSliderThumbFrame {
    lift: f32,
    strain: f32,
}

impl GlassSliderThumbFrame {
    const REST: Self = Self {
        lift: 0.,
        strain: 0.,
    };
    const HELD: Self = Self {
        lift: 1.,
        strain: 0.,
    };

    /// Logical bounding size before clipping or device pixel rounding.
    pub fn size(self, calibration: &GlassCalibration) -> Size<Pixels> {
        let (width, height) = calibration.slider_size(self.lift, self.strain);
        size(px(width), px(height))
    }

    /// Paint this sample after the track, using the same lens as a live slider.
    pub fn paint(
        self,
        center: Point<Pixels>,
        resting_color: Hsla,
        glass: GlassSurface,
        window: &mut Window,
        calibration: &GlassCalibration,
    ) {
        let dimensions = self.size(calibration);
        let bounds = Bounds::new(
            center - point(dimensions.width, dimensions.height) * 0.5,
            dimensions,
        );
        if self.lift > 0.
            && !glass.paint_lens(
                bounds,
                Lens::Slider { lift: self.lift },
                window,
                calibration,
            )
        {
            window.paint_quad(
                fill(bounds, gpui::transparent_black())
                    .corner_radii(dimensions.height * 0.5)
                    .border_widths(px(0.75))
                    .border_color(gpui::rgba(0x14283860)),
            );
        }
        if self.lift < 1. {
            let mut color = resting_color;
            color.a *= 1. - self.lift;
            window.paint_quad(fill(bounds, color).corner_radii(dimensions.height * 0.5));
        }
    }
}

impl GlassSliderThumb {
    const LIFT: f32 = 0.125;

    fn lift_at(&self, now: Instant, target: f32) -> (f32, f32) {
        let Some((start, from)) = self.lift else {
            return (target, 0.);
        };
        crate::spring::lift(
            from.lift,
            target,
            self.lift_speed,
            now.saturating_duration_since(start).as_secs_f32(),
            Self::LIFT,
        )
    }

    pub fn press(&mut self, x: Pixels) {
        self.press_at(x, Instant::now());
    }

    /// Start a press at an explicit timestamp. Supply events in time order
    /// on the same clock as [sample_at](Self::sample_at).
    pub fn press_at(&mut self, x: Pixels, now: Instant) {
        let (shape, _) = self.geometry(now, false);
        *self = Self {
            pointer: Some((x, now)),
            lift: Some((now, shape)),
            lift_speed: if shape.lift == 0. {
                1. / Self::LIFT
            } else {
                self.lift_at(now, if self.is_pressed() { 1. } else { 0. }).1
            },
            ..Self::default()
        };
    }

    pub fn move_to(&mut self, x: Pixels) {
        self.move_at(x, Instant::now());
    }

    /// Track pointer travel at the supplied timestamp while pressed.
    pub fn move_at(&mut self, x: Pixels, now: Instant) {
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

    /// Release or cancel at the supplied timestamp, preserving the current shape.
    pub fn release_at(&mut self, now: Instant) {
        if self.is_pressed() {
            let (shape, _) = self.geometry(now, false);
            *self = Self {
                lift: Some((now, shape)),
                lift_speed: self.lift_at(now, 1.).1,
                ..Self::default()
            };
        }
    }

    /// Discard pending lift and recoil without cancelling a captured drag.
    pub fn settle_motion(&mut self) {
        *self = Self {
            pointer: self.pointer,
            ..Self::default()
        };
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
        self.paint_with_calibration(
            center,
            resting_color,
            glass,
            reduce_motion,
            window,
            &GlassCalibration::default(),
        );
    }

    /// Paint a custom thumb with the app profile from `GlassCalibration::for_window(window, cx)`
    /// or with a local profile. The simpler `paint` uses the built-in profile.
    pub fn paint_with_calibration(
        &self,
        center: Point<Pixels>,
        resting_color: Hsla,
        glass: GlassSurface,
        reduce_motion: bool,
        window: &mut Window,
        calibration: &GlassCalibration,
    ) {
        let (shape, animating) = self.geometry(Instant::now(), reduce_motion);
        if animating {
            window.request_animation_frame();
        }
        shape.paint(center, resting_color, glass, window, calibration);
    }

    /// Sample the current animation without changing it. To seek backwards
    /// across input events, restore the thumb state at or before `now` first.
    pub fn sample_at(&self, now: Instant, reduce_motion: bool) -> GlassSliderThumbFrame {
        self.geometry(now, reduce_motion).0
    }

    pub(super) fn geometry(
        &self,
        now: Instant,
        reduce_motion: bool,
    ) -> (GlassSliderThumbFrame, bool) {
        let held = self.is_pressed();
        let target = if held {
            GlassSliderThumbFrame::HELD
        } else {
            GlassSliderThumbFrame::REST
        };
        if reduce_motion {
            return (target, false);
        }
        // After motion resumes only new travel can deform the held thumb.
        let (u, from) = match self.lift {
            Some((start, from)) => {
                let elapsed = now.saturating_duration_since(start).as_secs_f32();
                ((elapsed / Self::LIFT).min(1.), from)
            }
            None => (1., target),
        };
        let progress = if held {
            u * u * (3. - 2. * u) + u * (1. - u) * (1. - u)
        } else {
            u * u * (3. - 2. * u)
        };
        let mut shape = GlassSliderThumbFrame {
            lift: self.lift_at(now, target.lift).0,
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
    fn a_sample_has_no_clock_and_can_be_repainted_with_another_profile() {
        use crate::GlassParameter;
        let start = Instant::now();
        let mut thumb = GlassSliderThumb::default();
        thumb.press_at(px(20.), start);
        let now = start + Duration::from_millis(50);
        let frame = thumb.sample_at(now, false);
        let mut profile = GlassCalibration::default();
        let size_before = frame.size(&profile);
        assert!(size_before.width > px(20.) && size_before.width < px(27.));
        assert_eq!(
            thumb.sample_at(now, true).size(&profile),
            size(px(27.), px(22.))
        );
        thumb.release_at(now);
        assert_eq!(thumb.sample_at(now, false), frame);
        assert_eq!(
            thumb.sample_at(now, true).size(&profile),
            size(px(20.), px(16.))
        );
        profile.set(GlassParameter::SliderGrowth, 0.).unwrap();
        assert_eq!(frame.size(&profile), size(px(20.), px(16.)));
        assert_eq!(frame.size(&GlassCalibration::default()), size_before);
    }

    #[test]
    fn lift_and_drop_retarget_without_jumping_or_changing_input_state() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let mut thumb = GlassSliderThumb::default();
        thumb.press_at(px(0.), now);
        assert_eq!(
            thumb.geometry(now, false),
            (GlassSliderThumbFrame::REST, true)
        );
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
        assert_eq!(
            thumb.geometry(at(250), false),
            (GlassSliderThumbFrame::HELD, false)
        );
        thumb.release_at(at(250));
        thumb.release_at(at(360));
        assert_eq!(
            thumb.geometry(at(380), false),
            (GlassSliderThumbFrame::REST, false)
        );
    }

    #[test]
    fn quick_release_and_repress_carry_the_presented_lift_velocity() {
        let start = Instant::now();
        let mut thumb = GlassSliderThumb::default();
        thumb.press_at(px(10.), start);
        for (ms, pressed) in [(42, false), (90, true)] {
            let now = start + Duration::from_millis(ms);
            let step = Duration::from_micros(50);
            let before = thumb.sample_at(now - step, false).lift;
            let at = thumb.sample_at(now, false).lift;
            if pressed {
                thumb.press_at(px(10.), now);
            } else {
                thumb.release_at(now);
            }
            let after = thumb.sample_at(now + step, false).lift;
            assert_eq!(thumb.sample_at(now, false).lift, at);
            assert!((at - before).abs() > 1e-4);
            assert!(((at - before) - (after - at)).abs() < 4e-6);
        }
    }

    #[test]
    fn fast_drag_recoils_then_sleeps_and_reduced_motion_skips_travel() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let mut thumb = GlassSliderThumb::default();
        thumb.press_at(px(0.), now);
        assert_eq!(
            thumb.geometry(now, true),
            (GlassSliderThumbFrame::HELD, false)
        );
        for i in 0..12 {
            thumb.move_at(px(10. * (i + 1) as f32), at(250 + i * 16));
        }
        let peak = thumb.geometry(at(426), false).0;
        assert!(peak.strain > 2. && peak.strain <= 2.7);
        let mut resumed = thumb;
        resumed.settle_motion();
        assert_eq!(
            resumed.geometry(at(430), false),
            (GlassSliderThumbFrame::HELD, false)
        );
        resumed.move_at(px(175.), at(440));
        assert!(resumed.geometry(at(460), false).0.strain > 0.);
        resumed.release_at(at(460));
        resumed.settle_motion();
        assert_eq!(
            resumed.geometry(at(470), false),
            (GlassSliderThumbFrame::REST, false)
        );
        let mut reversed = thumb;
        for i in 1..=4 {
            reversed.move_at(px(120. - 10. * i as f32), at(426 + i * 16));
        }
        assert!(reversed.geometry(at(490), false).0.strain < peak.strain);
        assert!(thumb.geometry(at(610), false).0.strain < -2.);
        assert_eq!(
            thumb.geometry(at(610), true),
            (GlassSliderThumbFrame::HELD, false)
        );
        assert_eq!(
            thumb.geometry(at(810), false),
            (GlassSliderThumbFrame::HELD, false)
        );
        thumb.release_at(at(810));
        assert_eq!(
            thumb.geometry(at(810), true),
            (GlassSliderThumbFrame::REST, false)
        );
    }
}

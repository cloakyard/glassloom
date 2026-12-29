//! Visual feedback for a horizontal slider. Its host owns the value and hit target.
use super::{GlassCalibration, GlassSurface, Lens};
use gpui::{Bounds, Hsla, Pixels, Point, Size, Window, fill, point, px, size};
use std::time::Instant;

/// A pointer-driven thumb calibrated against the standard macOS slider in the interaction fixture.
/// Keep one instance per control. Forward pointer down, move and up (or cancellation).
#[derive(Clone, Copy, Default)]
pub struct GlassSliderThumb {
    pointer: Option<(Pixels, Instant)>,
    // Touch lift precedes axis ownership. It must not start an edit.
    preview: bool,
    lift: Option<(Instant, GlassSliderThumbFrame)>,
    lift_speed: f32,
    handoff_rate: f32,
    // Recent signed travel controls stretch. Distance controls recoil even
    // when a quick reversal cancels the signed travel.
    travel: f32,
    distance: f32,
    previous: f32,
    strain_rate: f32,
}

/// The thumb's motion at one instant. A frame can be repainted with different
/// profiles without advancing the animation or requesting another draw.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassSliderThumbFrame {
    lift: f32,
    strain: f32,
}

impl GlassSliderThumbFrame {
    pub(super) const REST: Self = Self {
        lift: 0.,
        strain: 0.,
    };
    const HELD: Self = Self {
        lift: 1.,
        strain: 0.,
    };

    /// Logical bounding size before clipping or device pixel rounding.
    pub fn size(self, calibration: &GlassCalibration) -> Size<Pixels> {
        let (width, height) =
            calibration.slider_size(self.lift, self.strain, crate::control_style::macos_26());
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
        if self.lift > 0. {
            let opacity = crate::thumb_lens_opacity(self.lift, resting_color.a);
            window.with_glass_opacity(opacity, |window| {
                if !glass.paint_lens(
                    bounds,
                    Lens::Slider { lift: self.lift },
                    window,
                    calibration,
                ) {
                    window.paint_quad(
                        fill(bounds, gpui::transparent_black())
                            .corner_radii(dimensions.height * 0.5)
                            .border_widths(px(0.75))
                            .border_color(gpui::rgba(0x14283860)),
                    );
                }
            });
        }
        if self.lift < 1. {
            let mut color = resting_color;
            color.a *= 1. - self.lift;
            crate::paint_thumb_cap(window, bounds, color);
        }
    }
}

impl GlassSliderThumb {
    const LIFT: f32 = 0.125;
    const BRAKE: f32 = 0.040;
    const SETTLED: f32 = 0.380;

    pub fn press(&mut self, x: Pixels) {
        self.press_at(x, Instant::now());
    }

    /// Start a press at an explicit timestamp. Supply events in time order
    /// on the same clock as [sample_at](Self::sample_at).
    pub fn press_at(&mut self, x: Pixels, now: Instant) {
        if self.preview {
            // A stationary contact and the subsequent drag are one lift.
            // Start measuring travel here without restarting its clock.
            self.pointer = Some((x, now));
            self.preview = false;
            return;
        }
        self.start_lift(Some(x), now);
    }

    pub(super) fn previewing_touch(&self) -> bool {
        self.preview
    }

    pub(super) fn claim_drag(&mut self, origin: Pixels, down: Instant, x: Pixels, now: Instant) {
        // The first directional sample already includes the travel that
        // won the gesture. A repeated move at x adds no further strain.
        self.press_at(origin, down);
        self.move_at(x, now);
    }

    pub(super) fn preview_touch(&mut self, held: bool, now: Instant) {
        if self.is_pressed() || self.preview == held {
            return;
        }
        if held {
            self.start_lift(None, now);
        } else {
            self.release_at(now);
        }
    }

    fn start_lift(&mut self, x: Option<Pixels>, now: Instant) {
        let (shape, lift_speed, handoff_rate, _) = self.motion(now, false);
        *self = Self {
            pointer: x.map(|x| (x, now)),
            preview: x.is_none(),
            lift: Some((now, shape)),
            handoff_rate,
            lift_speed: if shape.lift == 0. {
                1. / Self::LIFT
            } else {
                lift_speed
            },
            ..Self::default()
        };
    }

    pub(super) fn pointer_at(&self, x: Pixels) -> bool {
        self.pointer.is_some_and(|(previous, _)| previous == x)
    }

    // A sub-step drag can stretch a held thumb without changing the value.
    // Keep the grip current under Reduce Motion without storing latent strain.
    pub(super) fn track_drag(&mut self, x: Pixels, reduced: bool) -> bool {
        if self.pointer.is_none() || self.pointer_at(x) {
            return false;
        }
        if reduced {
            self.pointer = Some((x, Instant::now()));
            return false;
        }
        self.move_to(x);
        true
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
        (self.previous, self.strain_rate) = self.strain(age);
        // Integrate uniform travel over the event interval instead of
        // applying it all at the last instant. Cap the discount at 20%
        // because a long pause before the first sample is mostly dwell.
        let elapsed = age / 0.095;
        let lost = -(-elapsed).exp_m1();
        let memory = 1. - lost;
        let weight = if elapsed > 0. {
            (lost / elapsed).max(0.8)
        } else {
            1.
        };
        let delta = f32::from(x - previous) * weight;
        self.travel = (self.travel * memory + delta).clamp(-70., 70.);
        self.distance = (self.distance * memory + delta.abs()).min(70.);
        self.pointer = Some((x, now));
    }

    // Extra width in points and its derivative. Retarget the moving spring
    // from the visible shape, even when a new drag interrupts the recoil.
    fn strain(&self, age: f32) -> (f32, f32) {
        if self.distance == 0. || age >= Self::SETTLED {
            return (0., 0.);
        }
        let ramp = |start: f32, end: f32| {
            let u = ((age - start) / (end - start)).clamp(0., 1.);
            (u * u * (3. - 2. * u), 6. * u * (1. - u) / (end - start))
        };
        // Both arcs use the same gain. A reversal cancels signed stretch
        // while the total distance still contributes to the recoil. The
        // measured 2× Mac thumb stays narrow near 200 ms after the stop.
        let amplitude = |travel: f32| (travel * 0.060).min(2.7);
        let recoil = amplitude(self.distance);
        if age >= 0.210 {
            let (restore, speed) = ramp(0.210, Self::SETTLED);
            return (recoil * (restore - 1.), recoil * speed);
        }
        if age >= 0.080 {
            let (compress, speed) = ramp(0.060, 0.170);
            return (-recoil * compress, -recoil * speed);
        }
        let target = amplitude(self.travel.abs());
        let moving = crate::GlassSpring::smooth(std::time::Duration::from_millis(120)).at_seconds(
            self.previous.into(),
            target.into(),
            self.strain_rate.into(),
            age.into(),
        );
        // While input arrives at 30 Hz or faster, only the spring is
        // active. After a stop, crossfade into the measured recoil.
        if age <= 0.034 {
            return (moving.value as f32, moving.velocity as f32);
        }
        let (compress, speed) = ramp(0.060, 0.170);
        let (fade, slope) = ramp(0.034, 0.080);
        (
            moving.value as f32 * (1. - fade) - recoil * compress,
            moving.velocity as f32 * (1. - fade) - moving.value as f32 * slope - recoil * speed,
        )
    }

    pub fn release(&mut self) {
        self.release_at(Instant::now());
    }

    /// Release or cancel at the supplied timestamp, preserving the current shape.
    pub fn release_at(&mut self, now: Instant) {
        if self.is_pressed() || self.preview {
            let (shape, lift_speed, handoff_rate, _) = self.motion(now, false);
            *self = Self {
                lift: Some((now, shape)),
                lift_speed,
                handoff_rate,
                ..Self::default()
            };
        }
    }

    /// Discard pending lift and recoil without cancelling a captured drag.
    pub fn settle_motion(&mut self) {
        *self = Self {
            pointer: self.pointer,
            preview: self.preview,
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
        let (shape, _, _, moving) = self.motion(now, reduce_motion);
        (shape, moving)
    }

    // Sample both derivatives at the same instant. An interrupted drag,
    // release or re-press must keep the velocity of the visible silhouette.
    fn motion(&self, now: Instant, reduce_motion: bool) -> (GlassSliderThumbFrame, f32, f32, bool) {
        let held = self.is_pressed() || self.preview;
        let target = if held {
            GlassSliderThumbFrame::HELD
        } else {
            GlassSliderThumbFrame::REST
        };
        if reduce_motion {
            return (target, 0., 0., false);
        }
        // Until the first move only the lift has a running clock.
        let age = match self.pointer {
            Some((_, last)) if self.distance > 0. => {
                now.saturating_duration_since(last).as_secs_f32()
            }
            _ => Self::SETTLED,
        };
        let (strain, rate) = self.strain(age);
        let (t, from) = self.lift.map_or((Self::LIFT, target), |(start, from)| {
            (now.saturating_duration_since(start).as_secs_f32(), from)
        });
        // A stretched lens has further to travel on release. Return the
        // extra width at the nominal lift rate, keeping the clock fixed
        // from the captured shape even if another contact interrupts it.
        let duration = if held {
            Self::LIFT
        } else {
            Self::LIFT * (1. + from.strain.max(0.) / GlassCalibration::SLIDER_GROWTH)
        };
        if t >= duration {
            let moving = self.distance > 0. && age < Self::SETTLED;
            return (GlassSliderThumbFrame { strain, ..target }, 0., rate, moving);
        }
        // A catch starts the same lift as a fresh press. Limit its launch
        // to the fastest monotone cubic over the remaining distance, then
        // brake the incoming motion alongside the outgoing stretch.
        let launch = (3. * (1. - from.lift)).min(1.) / duration;
        let (lift, lift_speed) = if held && from.lift > 0. && self.lift_speed < launch {
            let (base, speed) = crate::spring::lift(from.lift, 1., launch, t, duration);
            let deficit = launch - self.lift_speed;
            // The braking term peaks at 4/27 of deficit × window. Shorten
            // it near rest so the lift stays positive without clipping.
            let window = Self::BRAKE.min(3. * from.lift / deficit);
            let brake = (1. - t / window).max(0.);
            (
                base - deficit * t * brake * brake,
                speed - deficit * brake * (3. * brake - 2.),
            )
        } else {
            crate::spring::lift(from.lift, target.lift, self.lift_speed, t, duration)
        };
        // A stationary tap has no width to blend. A reversal can have
        // zero signed travel but still carry recoil or a nonzero rate.
        if self.distance == 0. && from.strain == 0. && self.handoff_rate == 0. {
            return (
                GlassSliderThumbFrame { lift, strain: 0. },
                lift_speed,
                0.,
                true,
            );
        }
        let u = t / duration;
        let v = 1. - u;
        let fade = u * u * (3. - 2. * u);
        let slope = 6. * u * v / duration;
        // A new press follows the measured lift. The outgoing stretch
        // brakes over a shorter window to avoid a second pulse at release.
        let blend = fade + u * v * v;
        let blend_rate = slope + v * (1. - 3. * u) / duration;
        let brake = (1. - t / Self::BRAKE).max(0.);
        let carry = self.handoff_rate * brake;
        let width = from.strain * (1. - fade) + strain * blend + carry * t * brake;
        let width_rate =
            rate * blend + strain * blend_rate - from.strain * slope + carry * (3. * brake - 2.);
        (
            GlassSliderThumbFrame {
                lift,
                strain: width,
            },
            lift_speed,
            width_rate,
            true,
        )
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
            if crate::control_style::macos_26() {
                size(px(26.), px(20.))
            } else {
                size(px(27.), px(22.))
            }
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
    fn repeated_moves_do_not_restart_strain_or_request_more_paints() {
        let mut thumb = GlassSliderThumb::default();
        assert!(!thumb.track_drag(px(84.), false));
        thumb.press(px(80.));
        let down = thumb.pointer.unwrap().1;
        for _ in 0..120 {
            assert!(!thumb.track_drag(px(80.), false));
        }
        assert_eq!(thumb.pointer, Some((px(80.), down)));
        // A small movement in the same stepped stop must still stretch.
        assert!(thumb.track_drag(px(82.), false));
        let moving = thumb;
        let moved = moving.pointer.unwrap().1;
        for offset in 0..=480 {
            assert!(!thumb.track_drag(px(82.), false));
            let sample = moved + Duration::from_millis(offset);
            assert_eq!(
                thumb.geometry(sample, false),
                moving.geometry(sample, false)
            );
        }
        assert_eq!(thumb.pointer, moving.pointer);
        assert!(thumb.track_drag(px(80.), false));
        thumb.release();
        assert!(!thumb.track_drag(px(100.), false));
    }

    #[test]
    fn reduced_motion_keeps_the_latest_grip_without_storing_hidden_travel() {
        let mut thumb = GlassSliderThumb::default();
        thumb.press(px(30.));
        thumb.settle_motion();
        for x in [40., 40., 120., 110., 90., 90.] {
            assert!(!thumb.track_drag(px(x), true));
            assert!(thumb.pointer_at(px(x)));
            assert_eq!(
                thumb.geometry(Instant::now(), false),
                (GlassSliderThumbFrame::HELD, false)
            );
        }
        // Restoring motion tracks from the new grip, not the original press.
        assert!(!thumb.track_drag(px(90.), false));
        assert!(thumb.track_drag(px(91.), false));
        assert!(thumb.travel > 0. && thumb.travel <= 1.);
    }

    #[test]
    fn stationary_touch_lifts_without_editing_and_hands_off_at_the_visible_shape() {
        let now = Instant::now();
        let at = |ms| now + Duration::from_millis(ms);
        let mut thumb = GlassSliderThumb::default();
        thumb.preview_touch(true, now);
        assert!(!thumb.is_pressed());
        let partial = thumb.sample_at(at(50), false);
        assert!(0. < partial.lift && partial.lift < 1.);
        for handoff in [0, 12, 50, 92, 124, 190] {
            let mut drag = thumb;
            drag.press_at(px(44.), at(handoff));
            drag.preview_touch(false, at(handoff));
            assert!(drag.is_pressed());
            for ms in handoff..=200 {
                // The value, velocity and final animation request must
                // match a continuous hold throughout the handoff.
                assert_eq!(drag.motion(at(ms), false), thumb.motion(at(ms), false));
            }
            let mut pointer = GlassSliderThumb::default();
            pointer.press_at(px(44.), now);
            pointer.move_at(px(75.), at(handoff));
            for mut touch in [thumb, GlassSliderThumb::default()] {
                touch.claim_drag(px(44.), now, px(75.), at(handoff));
                touch.move_at(px(75.), at(handoff + 1));
                let peak = touch.sample_at(at(handoff + 35), false);
                assert!(peak.strain > 0.);
                assert_eq!(peak.lift, thumb.sample_at(at(handoff + 35), false).lift);
                for dt in [0, 1, 35, 95, 180, 380] {
                    let t = at(handoff + dt);
                    assert_eq!(touch.motion(t, false), pointer.motion(t, false));
                    assert_eq!(touch.sample_at(t, true), GlassSliderThumbFrame::HELD);
                }
            }
        }
        thumb.preview_touch(false, at(50));
        assert_eq!(thumb.sample_at(at(50), false), partial);
        assert_eq!(thumb.sample_at(at(220), false), GlassSliderThumbFrame::REST);
        thumb.preview_touch(true, at(230));
        thumb.settle_motion();
        assert_eq!(thumb.sample_at(at(231), true), GlassSliderThumbFrame::HELD);
        thumb.preview_touch(false, at(232));
        assert_eq!(thumb.sample_at(at(233), true), GlassSliderThumbFrame::REST);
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
    fn a_catch_recovers_the_press_response_without_skipping_the_incoming_velocity() {
        let start = Instant::now();
        let drop = start + Duration::from_millis(250);
        let mut returning = GlassSliderThumb::default();
        returning.press_at(px(10.), start);
        returning.release_at(drop);
        for gap in [1, 18, 44, 80, 110, 120, 124] {
            let catch = drop + Duration::from_millis(gap);
            let (from, incoming, _, _) = returning.motion(catch, false);
            assert!(incoming < 0.);
            let mut thumb = returning;
            thumb.press_at(px(10.), catch);
            let mut preview = returning;
            preview.preview_touch(true, catch);
            let (frame, speed, _, _) = thumb.motion(catch, false);
            assert_eq!(frame, from);
            assert!((speed - incoming).abs() < 1e-5);
            for ms in 0..=125 {
                let t = catch + Duration::from_millis(ms);
                let (sample, velocity, _, _) = thumb.motion(t, false);
                assert!((0.0..=1.0).contains(&sample.lift) && velocity.is_finite());
                assert_eq!(preview.sample_at(t, false), sample);
                assert_eq!(thumb.sample_at(t, true), GlassSliderThumbFrame::HELD);
                if ms >= 40 {
                    assert!(velocity >= 0. && sample.lift >= from.lift);
                }
            }
            // At 80 ms into release, restarting the old slow cubic would
            // leave the thumb below half lift for the next 40 ms.
            if gap == 80 {
                assert!(
                    thumb
                        .sample_at(catch + Duration::from_millis(40), false)
                        .lift
                        > 0.55
                );
            }
            assert_eq!(
                thumb.geometry(catch + Duration::from_millis(125), false),
                (GlassSliderThumbFrame::HELD, false)
            );
        }
    }

    #[test]
    fn only_positive_stretch_extends_return_and_a_late_catch_keeps_both_rates() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        for distance in [-80., 80.] {
            let mut drag = GlassSliderThumb::default();
            drag.press_at(px(0.), start);
            drag.move_at(px(distance), at(200));
            for ms in [235, 370, 600] {
                let mut thumb = drag;
                let drop = at(ms);
                let shape = thumb.sample_at(drop, false);
                thumb.release_at(drop);
                assert_eq!(thumb.sample_at(drop, false), shape);
                assert_eq!(
                    thumb.geometry(drop, true),
                    (GlassSliderThumbFrame::REST, false)
                );
                let catch = at(ms + 125);
                let (frame, speed, rate, moving) = thumb.motion(catch, false);
                if ms != 235 {
                    assert!(shape.strain <= 0.);
                    assert_eq!((frame, moving), (GlassSliderThumbFrame::REST, false));
                    continue;
                }
                assert!(shape.strain > 1. && moving && frame.lift > 0.);
                assert!(speed < 0. && rate < 0.);
                assert_eq!(
                    thumb.geometry(at(ms + 180), false),
                    (GlassSliderThumbFrame::REST, false)
                );
                for touch in [false, true] {
                    let mut held = thumb;
                    if touch {
                        held.preview_touch(true, catch);
                    }
                    held.press_at(px(distance), catch);
                    let (visible, lift_speed, width_rate, active) = held.motion(catch, false);
                    assert_eq!((visible, active), (frame, true));
                    assert!((lift_speed - speed).abs() < 1e-5);
                    assert!((width_rate - rate).abs() < 1e-5);
                    assert_eq!(
                        held.geometry(at(ms + 250), false),
                        (GlassSliderThumbFrame::HELD, false)
                    );
                }
            }
        }
    }

    #[test]
    fn drag_width_and_recoil_follow_speed_across_input_rates() {
        let now = Instant::now();
        let trace = |hz: usize, speed: f32| {
            let mut thumb = GlassSliderThumb::default();
            thumb.press_at(px(0.), now);
            std::array::from_fn::<_, 216, _>(|i| {
                let time = Duration::from_secs_f64((i + 1) as f64 / 240.);
                let at = now + time;
                if i < 120 && (i + 1) % (240 / hz) == 0 {
                    thumb.move_at(px(speed * time.as_secs_f32()), at);
                }
                thumb.sample_at(at, false).strain
            })
        };
        for speed in [120., -300., 600.] {
            let reference = trace(60, speed);
            for (hz, tolerance) in [(30, 0.25), (120, 0.12), (240, 0.17)] {
                let result = trace(hz, speed);
                let worst = reference
                    .iter()
                    .zip(result)
                    .map(|(x, y)| (x - y).abs())
                    .fold(0., f32::max);
                assert!(
                    worst < tolerance,
                    "{speed} pt/s at {hz} Hz varied by {worst} pt"
                );
                assert!(result[119] > 0. && result[163] < 0.);
                assert_eq!(result[215], 0.);
            }
        }
    }

    #[test]
    fn recoil_is_bounded_in_both_directions_and_returns_smoothly() {
        let start = Instant::now();
        let moved = start + Duration::from_millis(240);
        let at = |ms| moved + Duration::from_millis(ms);
        for distance in [-100., -40., 40., 100.] {
            let mut thumb = GlassSliderThumb::default();
            thumb.press_at(px(0.), start);
            thumb.move_at(px(distance), moved);
            // After a long hold the first sample retains 80% of its travel.
            let depth = if distance.abs() == 40. { 1.92 } else { 2.7 };
            for ms in [170, 190, 210] {
                let (frame, _, speed, moving) = thumb.motion(at(ms), false);
                assert!(moving && (frame.strain + depth).abs() < 1e-5);
                assert_eq!(speed, 0.);
            }
            let (middle, _, speed, moving) = thumb.motion(at(295), false);
            assert!(moving && speed > 0. && (middle.strain + depth * 0.5).abs() < 1e-5);
            assert_eq!(thumb.strain(0.380), (0., 0.));
            assert_eq!(
                thumb.geometry(at(380), false),
                (GlassSliderThumbFrame::HELD, false)
            );
        }
    }

    #[test]
    fn width_keeps_independent_rate_and_recoil_even_at_zero_travel() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let mut thumb = GlassSliderThumb::default();
        thumb.press_at(px(0.), start);
        for ms in [0, 1, 62, 124, 125] {
            let (frame, _, rate, _) = thumb.motion(at(ms), false);
            assert_eq!((frame.strain.to_bits(), rate.to_bits()), (0, 0));
        }
        // Opposite packets can cancel signed travel before a single paint.
        thumb.move_at(px(40.), start);
        thumb.move_at(px(0.), start);
        assert_eq!(thumb.travel, 0.);
        assert!(thumb.motion(at(180), false).0.strain < 0.);

        // A catch exactly at the zero crossing still inherits a derivative.
        let caught = GlassSliderThumb {
            lift: Some((start, GlassSliderThumbFrame::HELD)),
            handoff_rate: -12.,
            ..Default::default()
        };
        assert_eq!(caught.motion(start, false).2, -12.);
        assert!(caught.motion(at(10), false).0.strain < 0.);
        assert_eq!(caught.motion(at(40), false).0.strain, 0.);
    }

    #[test]
    fn turning_dropping_and_regripping_preserve_the_visible_strain_rate() {
        let start = Instant::now();
        let mut thumb = GlassSliderThumb::default();
        thumb.press_at(px(0.), start);
        thumb.move_at(px(80.), start + Duration::from_millis(200));
        let step = Duration::from_micros(50);
        for ms in [228, 284, 292] {
            let now = start + Duration::from_millis(ms);
            let before = thumb.sample_at(now - step, false).strain;
            let at = thumb.sample_at(now, false);
            match ms {
                228 => thumb.move_at(px(40.), now),
                284 => thumb.release_at(now),
                _ => thumb.press_at(px(40.), now),
            }
            let after = thumb.sample_at(now + step, false).strain;
            assert_eq!(at, thumb.sample_at(now, false));
            assert!((at.strain - before).abs() > 0.0001);
            assert!(((after - at.strain) - (at.strain - before)).abs() < 0.00004);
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

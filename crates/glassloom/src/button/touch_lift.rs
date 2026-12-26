//! Paint motion for a direct contact on a standalone glass label.
use super::{ButtonState, GlassButton, GlassButtonStyle, Tracking};
use crate::{GlassSpring, GlassSpringSample, pair_motion::reduced_motion, touch};
use gpui::{App, Bounds, Entity, Hitbox, MouseDownEvent, Pixels, Point, Window, size};
use std::time::{Duration, Instant};

impl GlassButton {
    pub(super) fn lifts_on_touch(&self) -> bool {
        self.style == GlassButtonStyle::Glass
            && !self.disabled
            && !self.opaque
            && !self.sheet_opener
            && !self.toolbar_highlight
            && self.shared_size.is_none()
            && self.content.is_none()
            && self.toggle.is_none()
            && self.link.is_none()
    }
}

pub(super) fn geometry(
    face: Bounds<Pixels>,
    radius: Pixels,
    lift: f32,
) -> (Bounds<Pixels>, Pixels) {
    if lift == 0. {
        return (face, radius);
    }
    // Across three SwiftUI .glass widths on iOS and iPadOS 27.3 the
    // longer dimension gains about 16 pt. Bound scaling on tiny labels.
    let length = f32::from(face.size.width.max(face.size.height)).max(44.);
    let scale = 1. + 16. * lift / length;
    let scaled = size(face.size.width * scale, face.size.height * scale);
    (Bounds::centered_at(face.center(), scaled), radius * scale)
}

const REST: GlassSpringSample = GlassSpringSample {
    value: 0.,
    velocity: 0.,
};

pub(super) struct Lift {
    start: Instant,
    from: GlassSpringSample,
    release: Option<Release>,
}

struct Release {
    start: Instant,
    from: GlassSpringSample,
    landing: f64,
}

impl Lift {
    // Match the direct-contact curves in ports/web/button.mjs. Sampling
    // never advances the spring, including when the display skips a turn.
    fn press(previous: Option<&Self>, start: Instant) -> Self {
        Self {
            start,
            from: previous.map_or(REST, |lift| lift.sample(start)),
            release: None,
        }
    }

    fn return_curve() -> GlassSpring {
        GlassSpring::new(Duration::from_millis(380), 0.48).unwrap()
    }

    fn release(&mut self, now: Instant, tapped: bool) {
        if self.release.is_some() {
            return;
        }
        // A very short tap can activate with almost no change of width.
        // Never keep growing after lift just to produce a visible pulse.
        let from = self.sample(now);
        self.release = Some(Release {
            start: now,
            from,
            landing: Self::return_curve().landing_seconds(from, tapped),
        });
    }

    fn sample(&self, now: Instant) -> GlassSpringSample {
        if let Some(release) = &self.release
            && now >= release.start
        {
            let elapsed = now - release.start;
            if elapsed.as_secs_f64() >= release.landing {
                return REST;
            }
            return Self::return_curve().sample(
                release.from.value,
                0.,
                release.from.velocity,
                elapsed,
            );
        }
        // Same continuous load as buttonLift in ports/web/spring.mjs.
        // A raised face responds sooner to a second grip. Decay its
        // inherited velocity separately so both position and speed agree
        // at the turn, even when the plate is compressed below rest.
        let t = now.saturating_duration_since(self.start).as_secs_f64();
        if t == 0. {
            return self.from;
        }
        let GlassSpringSample { value, velocity } = self.from;
        let load = (t * (1. + 2. * value.max(0.).sqrt()) / 0.150).powi(6);
        let age = t / 0.025;
        let tail = (-age).exp();
        GlassSpringSample {
            value: value - (1. - value) * (-load).exp_m1() + velocity * t * tail,
            velocity: (1. - value) * 6. * load * (-load).exp() / t + velocity * (1. - age) * tail,
        }
    }

    fn frame(&mut self, now: Instant, held: bool) -> (f32, bool) {
        if !held {
            self.release(now, false);
        }
        let p = self.sample(now);
        if self.release.is_some() {
            (p.value as f32, p != REST)
        } else if p.velocity.hypot(40. * (p.value - 1.)) <= 4e-9 {
            (1., false)
        } else {
            (p.value as f32, true)
        }
    }
}

pub(super) fn observe(
    window: &mut Window,
    state: &Entity<ButtonState>,
    hitbox: Hitbox,
    admits: impl Fn(Point<Pixels>) -> bool + 'static,
) {
    let owner = state.entity_id();
    let down = state.clone();
    let target = hitbox.bounds;
    touch::on_stationary_contact(window, hitbox, move |at, w, cx| {
        if admits(at) {
            touch::preview_press(w, owner, 0, cx);
            if let Some(start) = w.touch_preview_started_at(owner)
                && !reduced_motion(cx)
            {
                down.update(cx, |s, _| {
                    s.touch_lift = Some(Box::new(Lift::press(s.touch_lift.as_deref(), start)));
                });
            }
        }
    });
    // Observe the resolved tap before a padded target can consume it.
    // Only the preview winner has a lift. Leave all event routing intact.
    let tap = state.clone();
    window.on_mouse_event(move |event: &MouseDownEvent, phase, w, cx| {
        if phase.capture()
            && w.is_touch_tap()
            && target.contains(&event.position)
            && tap.read(cx).touch_lift.is_some()
        {
            tap.update(cx, |s, _| {
                if let Some(lift) = &mut s.touch_lift {
                    lift.release(Instant::now(), true);
                }
            });
        }
    });
}

pub(super) fn frame(
    state: &Entity<ButtonState>,
    enabled: bool,
    held: bool,
    window: &mut Window,
    cx: &mut App,
) -> f32 {
    if state.read(cx).touch_lift.is_none() {
        return 0.;
    }
    let (value, moving) = state.update(cx, |s, cx| {
        let direct = window.is_window_active()
            && window.last_input_was_touch()
            && s.tracking == Tracking::Idle;
        advance(
            &mut s.touch_lift,
            Instant::now(),
            held,
            enabled && direct,
            reduced_motion(cx),
        )
    });
    if moving {
        window.request_animation_frame();
    }
    value
}

fn advance(
    slot: &mut Option<Box<Lift>>,
    now: Instant,
    held: bool,
    enabled: bool,
    reduced: bool,
) -> (f32, bool) {
    if enabled
        && !reduced
        && let Some(lift) = slot
    {
        let frame = lift.frame(now, held);
        if held || frame.1 {
            return frame;
        }
    }
    *slot = None;
    (0., false)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::button::HitTarget;
    use gpui::{point, px};

    #[test]
    fn scale_uses_the_unraised_face_and_preserves_the_hit_area() {
        for width in [28., 63.333, 122., 221.] {
            let face = Bounds::new(point(px(10.), px(40.)), size(px(width), px(28.)));
            let hit = HitTarget::Face(face, px(14.));
            let (paint, radius) = geometry(face, px(14.), 1.);
            let gain = 16. * width / width.max(44.);
            assert!((f32::from(paint.size.width) - width - gain).abs() < 0.0001);
            assert_eq!(paint.center(), face.center());
            assert_eq!(radius * 2., paint.size.height);
            let outside = point(face.right() + px(2.), face.center().y);
            assert!(paint.contains(&outside));
            assert!(!hit.admits(outside) && !hit.tracks(outside));
            assert_eq!(geometry(face, px(14.), 0.), (face, px(14.)));
        }
    }

    #[test]
    fn timing_matches_the_web_spring_even_across_skipped_frames() {
        let t = Instant::now();
        let at = |us| t + Duration::from_micros(us);
        for skip in [false, true] {
            let mut lift = Lift::press(None, t);
            if !skip {
                for ms in 1..78 {
                    lift.frame(at(ms * 1_000), true);
                }
            }
            assert!((lift.frame(at(78_310), true).0 - 0.020043).abs() < 1e-6);
            assert!((lift.frame(at(137_000), true).0 - 0.440362).abs() < 1e-6);
            lift.release(at(600_000), true);
            if !skip {
                for ms in 601..812 {
                    lift.frame(at(ms * 1_000), false);
                }
            }
            assert!((lift.frame(at(812_350), false).0 + 0.145530).abs() < 1e-6);
            assert_eq!(lift.frame(at(980_000), false), (0., false));
        }
    }

    #[test]
    fn a_regrip_inherits_motion_even_during_compression() {
        let t = Instant::now();
        let mut lift = Lift::press(None, t);
        let up = t + Duration::from_millis(600);
        let before = lift.sample(up);
        lift.release(up, true);
        assert_eq!(lift.sample(up), before);
        for ms in [55, 212, 310] {
            let turn = up + Duration::from_millis(ms);
            let incoming = lift.sample(turn);
            assert_eq!(incoming.value < 0., ms > 55);
            assert!(incoming.velocity.abs() > 0.1);
            let caught = Lift::press(Some(&lift), turn);
            assert_eq!(caught.sample(turn), incoming);
            let next = caught.sample(turn + Duration::from_micros(1));
            let slope = (next.value - incoming.value) * 1e6;
            assert!((slope - incoming.velocity).abs() < 0.001);
        }
    }

    #[test]
    fn releasing_a_rising_plate_preserves_speed_without_a_minimum_pulse() {
        let t = Instant::now();
        let mut lift = Lift::press(None, t);
        let up = t + Duration::from_millis(137);
        let caught = lift.sample(up);
        lift.release(up, true);
        assert_eq!(lift.sample(up), caught);
        let peak = lift.sample(up + Duration::from_millis(55));
        assert!((peak.value - 0.752892).abs() < 1e-6);
        let mut tap = Lift::press(None, t);
        tap.release(t + Duration::from_millis(50), true);
        for ms in 50..=500 {
            let width_gain = 16. * tap.frame(t + Duration::from_millis(ms), false).0;
            assert!(width_gain.abs() < 1.);
        }
    }

    #[test]
    fn instantaneous_taps_and_cancelled_contacts_stop_at_rest() {
        let t = Instant::now();
        let mut tap = Lift::press(None, t);
        tap.release(t, true);
        assert_eq!(tap.frame(t, false), (0., false));
        let mut cancelled = Lift::press(None, t);
        assert_eq!(cancelled.frame(t, false), (0., false));
        let mut held = Lift::press(None, t);
        let end = t + Duration::from_secs(2);
        assert_eq!(held.frame(end, true), (1., false));
        assert!(held.frame(end, false).1);
        assert!(held.frame(end + Duration::from_millis(80), false).0 > 0.);
        assert_eq!(
            held.frame(end + Duration::from_millis(200), false),
            (0., false)
        );
    }

    #[test]
    fn reduced_motion_and_disabling_retire_an_active_lift() {
        let t = Instant::now();
        for (enabled, reduced) in [(false, false), (true, true)] {
            let mut lift = Some(Box::new(Lift::press(None, t)));
            let now = t + Duration::from_millis(100);
            assert!(advance(&mut lift, now, true, true, false).0 > 0.);
            assert_eq!(advance(&mut lift, now, true, enabled, reduced), (0., false));
            assert!(lift.is_none());
            assert_eq!(advance(&mut lift, now, true, true, false), (0., false));
        }
    }

    #[test]
    fn only_standalone_glass_labels_use_direct_lift() {
        let button = || GlassButton::new("action", "Reset", |_, _| {});
        assert!(button().lifts_on_touch());
        assert!(!button().disabled(true).lifts_on_touch());
        assert!(!button().opaque(true).lifts_on_touch());
        assert!(!button().presenting_sheet(None).lifts_on_touch());
        assert!(!button().content("custom").lifts_on_touch());
        assert!(!button().on_shared_circle(px(44.)).lifts_on_touch());
        assert!(!GlassButton::toggle("toggle", "On", true, |_, _, _| {}).lifts_on_touch());
        for style in [
            GlassButtonStyle::GlassProminent,
            GlassButtonStyle::Bordered,
            GlassButtonStyle::Plain,
        ] {
            assert!(!button().style(style).lifts_on_touch());
        }
    }
}

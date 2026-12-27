//! Direct touch feedback for custom navigation controls.
use crate::{GlassSpring, GlassSpringSample, pair_motion::reduced_motion, spring::SpringRelease};
use gpui::{App, Pixels, Size, Window};
use std::time::{Duration, Instant};

/// Optical feedback from [GlassNavigationPressure]. Keep hit testing in
/// the original layout, even while the plate is larger than its bounds.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassNavigationPressureFrame {
    /// Uniform scale about the center. A normal release can dip below 1.
    pub scale: f32,
    /// Fraction of the pressed tint, clamped to 0..=1.
    pub tint: f32,
    /// Request another frame even if there is no new input.
    pub active: bool,
}

/// Optional direct-touch response for a navigation button. Store one per
/// face and notify the view on contact changes. The host owns the pointer,
/// hit testing and activation. A release never delays the button action.
///
/// Apply the scale once to a resting button, or pass it to
/// [crate::GlassTabSearchFrame::pressed_field_plate] for Search and
/// [crate::GlassTabSearchFrame::pressed_rail_plate] for Back during a
/// compact transition. Keep sampling through release and re-grip.
///
/// ```
/// use glassloom::{GlassNavigationPressure, gpui::{px, size}};
/// use std::time::{Duration, Instant};
///
/// let start = Instant::now();
/// let mut back = GlassNavigationPressure::default();
/// assert!(back.press(size(px(48.), px(48.)), start));
/// let up = start + Duration::from_millis(100);
/// back.release(up);
/// let frame = back.sample(up, false);
/// assert!((24. * frame.scale - 31.23).abs() < 0.01);
/// ```
#[derive(Default)]
pub struct GlassNavigationPressure {
    last: Option<Instant>,
    held: bool,
    face: Option<Face>,
}

impl GlassNavigationPressure {
    fn time(&mut self, now: Instant) -> Instant {
        let t = self.last.map_or(now, |previous| previous.max(now));
        self.last = Some(t);
        t
    }

    /// Begin a touch using the unscaled size in logical points. Ignore a
    /// second contact or invalid size. Keep the gain fixed until lift.
    pub fn press(&mut self, size: Size<Pixels>, now: Instant) -> bool {
        let (w, h) = (f32::from(size.width), f32::from(size.height));
        if self.held || !w.is_finite() || !h.is_finite() || w <= 0. || h <= 0. {
            return false;
        }
        let now = self.time(now);
        let previous = self.face.as_ref();
        self.face = Some(Face {
            gain: 16. / w.max(h).max(44.),
            shape: Track::press(previous.map(|f| &f.shape), now, Load::Shape),
            tint: Track::press(previous.map(|f| &f.tint), now, Load::Tint),
        });
        self.held = true;
        true
    }

    /// Complete a touch. The plate can compress past rest once.
    pub fn release(&mut self, now: Instant) {
        self.finish(now, false);
    }

    /// Interrupt on capture loss, scroll takeover, or a rejected touch.
    /// Begin returning immediately without starting a new compression.
    pub fn cancel(&mut self, now: Instant) {
        self.finish(now, true);
    }

    fn finish(&mut self, now: Instant, cancelled: bool) {
        if !std::mem::take(&mut self.held) {
            return;
        }
        let now = self.time(now);
        if let Some(face) = &mut self.face {
            face.shape.release(now, cancelled, Duration::ZERO);
            face.tint.release(now, cancelled, Duration::from_millis(72));
        }
    }

    /// Honor system Reduce Motion and request frames only during motion.
    pub fn frame(&mut self, window: &Window, cx: &App) -> GlassNavigationPressureFrame {
        let frame = self.sample(Instant::now(), self.face.is_some() && reduced_motion(cx));
        if frame.active {
            window.request_animation_frame();
        }
        frame
    }

    /// Sample from monotonic input timestamps. Late samples cannot rewind
    /// a visible spring. Reduce Motion keeps immediate tint and discards
    /// travel until a new press.
    pub fn sample(&mut self, now: Instant, reduce_motion: bool) -> GlassNavigationPressureFrame {
        let now = self.time(now);
        if reduce_motion {
            self.face = None;
        }
        let Some(face) = &self.face else {
            return GlassNavigationPressureFrame {
                scale: 1.,
                tint: u8::from(self.held) as f32,
                active: false,
            };
        };
        let (shape, growing) = face.shape.sample(now);
        let (tint, changing) = face.tint.sample(now);
        let active = growing || changing;
        let scale = (1. + face.gain * shape).max(0.01);
        if !active && !self.held && face.shape.landed(now) && face.tint.landed(now) {
            self.face = None;
        }
        GlassNavigationPressureFrame {
            scale,
            tint: tint.clamp(0., 1.),
            active,
        }
    }
}

struct Face {
    gain: f32,
    shape: Track,
    tint: Track,
}

// Same two tracks as the Web navigation button. The plate starts rising
// at contact, independently of the tint pulse.
#[derive(Clone, Copy)]
enum Load {
    Shape,
    Tint,
}

impl Load {
    fn response(self) -> (u64, f64) {
        match self {
            Self::Shape => (260, 0.38),
            Self::Tint => (450, 0.22),
        }
    }
}

const RETURN: (u64, f64) = (380, 0.48);

struct Track {
    start: Instant,
    spring: GlassSpring,
    load: Load,
    from: GlassSpringSample,
    release: Option<SpringRelease>,
    signed: bool,
}

fn spring((ms, bounce): (u64, f64)) -> GlassSpring {
    GlassSpring::new(Duration::from_millis(ms), bounce).unwrap()
}

impl Track {
    fn press(previous: Option<&Self>, start: Instant, load: Load) -> Self {
        Self {
            start,
            spring: spring(load.response()),
            load,
            from: previous.map_or(
                GlassSpringSample {
                    value: 0.,
                    velocity: 0.,
                },
                |p| p.point(start).0,
            ),
            release: None,
            signed: previous.is_some_and(|p| p.signed),
        }
    }

    fn release(&mut self, now: Instant, cancelled: bool, minimum: Duration) {
        let up = if cancelled {
            now
        } else {
            now.max(self.start + minimum)
        };
        let from = self.point(up).0;
        self.signed = !cancelled || (self.signed && from.value < 0.);
        self.release = Some(SpringRelease::new(up, from, spring(RETURN), self.signed));
    }

    fn landed(&self, now: Instant) -> bool {
        self.release.is_some_and(|r| r.landed(now))
    }

    // A re-grip inherits the analytical position and velocity, even when
    // the previous paint rounded to rest or the up preceded the first paint.
    fn point(&self, now: Instant) -> (GlassSpringSample, bool) {
        if let Some(point) = self.release.as_ref().and_then(|r| r.sample(now)) {
            return (point, true);
        }
        let elapsed = now.saturating_duration_since(self.start);
        let mut point = self
            .spring
            .sample(self.from.value, 1., self.from.velocity, elapsed);
        // Match navigationLift in ports/web/spring.mjs. A touch loads
        // the remaining distance early. Both the extra displacement and
        // its derivative vanish at the boundaries of this pulse.
        const SPAN: Duration = Duration::from_millis(80);
        if matches!(self.load, Load::Shape) && !elapsed.is_zero() && elapsed < SPAN {
            let t = elapsed.as_secs_f64() / SPAN.as_secs_f64();
            let u = t * (1. - t);
            let gain = 0.75 * (1. - self.from.value);
            point.value += gain * u * u;
            point.velocity += gain * u * (1. - 2. * t) * (2. / SPAN.as_secs_f64());
        }
        (point, false)
    }

    fn sample(&self, now: Instant) -> (f32, bool) {
        let (p, returning) = self.point(now);
        let (target, period) = if returning {
            (0., RETURN.0)
        } else {
            (1., self.load.response().0)
        };
        // The combined displacement and speed bound every later excursion.
        // A tint still waiting to turn must continue to schedule frames.
        let omega = std::f64::consts::TAU * 1000. / period as f64;
        let delta = p.value - target;
        let active = (!returning && self.release.is_some())
            || delta.abs() > 0.001
            || delta.hypot(p.velocity / omega) > 0.001;
        let value = if active { p.value } else { target };
        (
            if self.signed { value } else { value.max(0.) } as f32,
            active,
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{GlassTabSearch, GlassTabSearchStage};
    use gpui::{Bounds, px, size};

    fn circle(d: f32) -> Size<Pixels> {
        size(px(d), px(d))
    }

    fn check(p: &mut GlassNavigationPressure, now: Instant, radius: f32, tint: f32, active: bool) {
        let frame = p.sample(now, false);
        assert!((24. * frame.scale - radius).abs() < 0.00001, "{frame:?}");
        assert!((frame.tint - tint).abs() < 0.00001, "{frame:?}");
        assert_eq!(frame.active, active);
    }

    #[test]
    fn navigation_press_matches_web_geometry_and_separate_tint() {
        let t = Instant::now();
        let mut p = GlassNavigationPressure::default();
        check(&mut p, t, 24., 0., false);
        assert!(p.press(circle(48.), t));
        // The two pressure tracks from ports/web/button.mjs, sampled
        // at the same elapsed times. The radius includes optical overshoot.
        for (ms, radius, tint) in [
            (0, 24., 0.),
            (20, 24.969289, 0.033683),
            (40, 26.797872, 0.116162),
            (60, 28.509117, 0.225026),
            (80, 29.966052, 0.344119),
            (83, 30.183963, 0.362123),
            (100, 31.232559, 0.462350),
            (160, 32.661582, 0.754926),
            (220, 32.353146, 0.924767),
            (300, 31.965584, 1.),
        ] {
            check(&mut p, t + Duration::from_millis(ms), radius, tint, true);
        }
        check(&mut p, t + Duration::from_secs(1), 32., 1., false);
    }

    #[test]
    fn a_turn_during_initial_lift_inherits_the_visible_speed() {
        let start = Instant::now();
        for ms in [1, 20, 40, 60, 79, 80, 81] {
            let mut plate = Track::press(None, start, Load::Shape);
            let turn = start + Duration::from_millis(ms);
            let h = Duration::from_micros(1);
            let left = plate.point(turn - h).0;
            let point = plate.point(turn).0;
            plate.release(turn, false, Duration::ZERO);
            assert_eq!(plate.point(turn).0, point);
            let right = plate.point(turn + h).0;
            let speed = (right.value - left.value) / (2. * h.as_secs_f64());
            assert!((speed - point.velocity).abs() < 0.001, "{ms} ms");
        }
    }

    #[test]
    fn a_short_tap_keeps_only_the_tint_minimum_and_cancel_skips_compression() {
        let t = Instant::now();
        let at = |ms| t + Duration::from_millis(ms);
        for cancelled in [false, true] {
            let mut p = GlassNavigationPressure::default();
            p.press(circle(48.), t);
            if cancelled {
                p.cancel(at(20));
                p.release(at(21));
                check(&mut p, at(60), 26.999014, 0.111802, true);
                check(&mut p, at(255), 24., 0., false);
            } else {
                p.release(at(20));
                p.cancel(at(21));
                check(&mut p, at(60), 26.999014, 0.225026, true);
                check(&mut p, at(255), 23.724416, 0.014164, true);
                check(&mut p, at(310), 23.524151, 0., true);
            }
            check(&mut p, at(600), 24., 0., false);
        }
    }

    #[test]
    fn a_regrip_inherits_velocity_inside_compression_even_without_paints() {
        let t = Instant::now();
        let at = |ms| t + Duration::from_millis(ms);
        for paint in [false, true] {
            let mut p = GlassNavigationPressure::default();
            p.press(circle(48.), t);
            p.release(at(160));
            if paint {
                check(&mut p, at(260), 26.853697, 0.356375, true);
                check(&mut p, at(337), 23.196712, 0., true);
            }
            let turn = p.face.as_ref().unwrap().shape.point(at(380)).0;
            assert!(turn.value < 0. && turn.velocity != 0.);
            assert!(p.press(circle(48.), at(380)));
            assert_eq!(p.face.as_ref().unwrap().shape.from, turn);
            check(&mut p, at(380), 22.722588, 0., true);
            check(&mut p, at(414), 25.289344, 0., true);
            check(&mut p, at(501), 32.097498, 0.513542, true);
            p.cancel(at(525));
            check(&mut p, at(643), 25.923747, 0.246850, true);
            check(&mut p, at(850), 24., 0., false);
        }
    }

    #[test]
    fn an_unpaintably_small_return_still_carries_into_a_regrip() {
        let t = Instant::now();
        let up = t + Duration::from_micros(10);
        let mut p = GlassNavigationPressure::default();
        p.press(circle(48.), t);
        p.cancel(up);
        check(&mut p, up, 24., 0., false);
        p.press(circle(48.), up);
        assert!(p.face.as_ref().unwrap().shape.from.velocity > 0.);
    }

    #[test]
    fn reduce_motion_discards_travel_and_late_events_cannot_rewind() {
        let t = Instant::now();
        let now = t + Duration::from_millis(100);
        let mut p = GlassNavigationPressure::default();
        for d in [0., -1., f32::NAN, f32::INFINITY] {
            assert!(!p.press(circle(d), t));
        }
        assert!(p.press(circle(48.), t));
        assert!(!p.press(circle(62.), now));
        let moving = p.sample(now, false);
        assert_eq!(p.sample(t, false), moving);
        let snapped = p.sample(now, true);
        assert_eq!(
            (snapped.scale, snapped.tint, snapped.active),
            (1., 1., false)
        );
        assert_eq!(p.sample(now, false), snapped);
        p.release(now);
        check(&mut p, now, 24., 0., false);
        assert!(p.press(circle(48.), now));
        check(&mut p, now, 24., 0., true);
        p.cancel(now);
        check(&mut p, now, 24., 0., false);
    }

    #[test]
    fn apply_scale_to_the_resting_face_without_expanding_the_target() {
        let t = Instant::now();
        let held = t + Duration::from_secs(1);
        let mut dock = GlassTabSearch::default();
        let pane = Bounds::new(Default::default(), size(px(402.), px(874.)));
        let frame = dock
            .sample(GlassTabSearchStage::Tabs, pane, t, false)
            .unwrap();
        let mut search = GlassNavigationPressure::default();
        assert!(search.press(frame.field.size, t));
        let plate = frame.pressed_field_plate(search.sample(held, false).scale);
        assert!((f32::from(plate.size.width) - 78.).abs() < 0.00001);
        assert_eq!(frame.field.size.width, px(62.));
        for (width, height, long) in [(140., 44., 140.), (30., 40., 44.), (44., 70., 70.)] {
            let mut p = GlassNavigationPressure::default();
            p.press(size(px(width), px(height)), t);
            assert_eq!(p.sample(held, false).scale, 1. + 16. / long);
        }
    }
}

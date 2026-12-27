//! Input-time springs for the moving outline and its backing plate.
use super::*;
use crate::{GlassSpring, GlassSpringSample};
use gpui::{Bounds, point};
use std::time::{Duration, Instant};

/// Drag feedback for both layouts of [`GlassTabView`]. Values are independent
/// of tab padding, label length and the size of the touch targets.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassTabElasticity {
    /// Period of the critically damped touch follower, normally 215 ms,
    /// capped by [`GlassTabLens::duration`]. Zero removes its lag.
    pub follow_duration: Duration,
    /// Width and pull spring period, capped by [`GlassTabLens::duration`].
    /// Zero fits the width immediately and removes the pull response.
    pub duration: Duration,
    /// Maximum touch travel beyond an outer tab center. Zero also prevents
    /// loading the plate. Mouse drags retain desktop pointer resistance.
    pub edge_travel: Pixels,
    /// Maximum rise in backing height on touch and change in width under
    /// a pull. Zero fixes the plate without changing lens motion.
    pub plate_travel: Pixels,
    /// Peak fractional width gain during a touch sweep in either direction
    /// (0 to 0.25). Zero keeps only the one-point shoulder pull.
    pub sweep: f32,
}

impl Default for GlassTabElasticity {
    fn default() -> Self {
        Self {
            follow_duration: Duration::from_millis(215),
            duration: Duration::from_millis(300),
            edge_travel: px(2.75),
            plate_travel: px(3.),
            sweep: 0.10,
        }
    }
}

impl GlassTabElasticity {
    pub(super) fn resolved(self) -> Self {
        let default = Self::default();
        let travel = |v: Pixels, fallback| {
            if f32::from(v).is_finite() {
                v.max(px(0.))
            } else {
                fallback
            }
        };
        Self {
            follow_duration: self.follow_duration,
            duration: self.duration,
            edge_travel: travel(self.edge_travel, default.edge_travel),
            plate_travel: travel(self.plate_travel, default.plate_travel),
            sweep: if self.sweep.is_finite() {
                self.sweep.clamp(0., 0.25)
            } else {
                default.sweep
            },
        }
    }
}

/// Keep direction until a reversal has passed through zero. Only the
/// painted stretch uses the magnitude of the filtered sweep.
/// Integrate its 12 ms response to a decaying 65 ms impulse exactly. An
/// interruption starts at the visible shape, even between two paints.
#[derive(Clone, Copy)]
pub(super) struct Sweep {
    start: Instant,
    from: f32,
    drive: f32,
}

impl Sweep {
    pub fn retarget(from: f32, now: Instant, velocity: f64) -> Self {
        Self::impulse(from, now, (velocity as f32 / 560.).clamp(-1., 1.))
    }

    // Preserve the current value on interruption. Both a sweep and
    // an outward release use the same 12 ms rise and 65 ms decay.
    pub fn impulse(from: f32, now: Instant, drive: f32) -> Self {
        Self {
            start: now,
            from,
            drive,
        }
    }

    pub fn sample(self, now: Instant) -> f32 {
        let t = now.saturating_duration_since(self.start).as_secs_f32();
        let fast = (-t / 0.012).exp();
        let slow = (-t / 0.065).exp();
        self.from * fast + self.drive * (slow - fast) * (65. / 53.)
    }

    pub fn settled(self, now: Instant) -> bool {
        now.saturating_duration_since(self.start) >= Duration::from_millis(320)
    }
}

#[derive(Clone, Copy, PartialEq)]
pub(super) enum Axis {
    Center,
    Width,
    Pull,
}

#[derive(Clone, Copy)]
pub(super) struct Response {
    axis: Axis,
    start: Instant,
    from: GlassSpringSample,
    target: f64,
    period: Duration,
    settle: Duration,
    wave: GlassSpring,
}

// At lift, some of the remaining travel belongs to the moving follower.
// Keep that part on its original clock. The slot still owns all resizing.
#[derive(Clone, Copy)]
pub(super) struct Carry {
    wave: GlassSpring,
    lag: f64,
    velocity: f64,
}

impl Carry {
    pub fn shift(self, distance: f64, progress: f32, elapsed: Duration) -> Pixels {
        if distance * self.lag <= 0. || distance.abs() < 0.02 {
            return px(0.);
        }
        let lag = self.lag.abs().min(distance.abs()).copysign(distance);
        let speed = self.wave.launch(lag, self.velocity, 0.);
        let followed = self.wave.sample(0., lag, speed, elapsed).value;
        px((followed - lag * f64::from(progress)) as f32)
    }
}

impl Response {
    pub fn new(axis: Axis, value: f64, now: Instant) -> Self {
        Self {
            axis,
            start: now,
            from: GlassSpringSample {
                value,
                velocity: 0.,
            },
            target: value,
            period: Duration::ZERO,
            settle: Duration::ZERO,
            wave: GlassSpring::smooth(Duration::ZERO),
        }
    }

    fn sample(self, now: Instant) -> GlassSpringSample {
        let elapsed = now.saturating_duration_since(self.start);
        let rest = GlassSpringSample {
            value: self.target,
            velocity: 0.,
        };
        if self.from == rest || elapsed >= self.settle {
            return rest;
        }
        let p = self
            .wave
            .sample(self.from.value, self.target, self.from.velocity, elapsed);
        // A label fits at the first crossing. Only the backing plate rebounds.
        if (self.axis == Axis::Width
            && (p.value - self.target) * (self.from.value - self.target) <= 0.)
            || (self.axis == Axis::Center
                && (p.value - self.target).abs() < 0.01
                && p.velocity.abs() < 0.5)
        {
            rest
        } else {
            p
        }
    }

    pub fn retarget(&mut self, target: f64, now: Instant, period: Duration) {
        if self.target == target && self.period == period {
            return;
        }
        let mut from = self.sample(now);
        if self.axis == Axis::Width && !period.is_zero() {
            let limit = (from.value - target).abs() * std::f64::consts::TAU / period.as_secs_f64();
            from.velocity = from.velocity.clamp(-limit, limit);
        }
        // A drag often changes target on every packet, but the response
        // and the rounded settling time depend only on axis and period.
        // Sample the incoming trajectory before changing either clock.
        if self.period != period {
            self.period = period;
            self.settle = period.mul_f64(if self.axis == Axis::Width { 1. } else { 1.9 });
            self.wave = match self.axis {
                Axis::Center => GlassSpring::smooth(period),
                _ => GlassSpring::new(period, 0.25).unwrap(),
            };
        }
        self.start = now;
        self.from = from;
        self.target = target;
    }

    // Use the velocity at the input timestamp. Both 27.3 touch bars
    // can trail a fast sweep by about 40 pt, but an isolated jump from
    // rest should still leave the lens within 12 pt of the grip.
    pub fn follow(
        &mut self,
        target: Pixels,
        width: Pixels,
        limits: (Pixels, Pixels),
        finger_speed: impl FnOnce(bool, f64) -> f64,
        now: Instant,
        period: Duration,
    ) {
        let x = f64::from(f32::from(target));
        if self.target == x && self.period == period {
            return;
        }
        let previous = self.target;
        self.retarget(x, now, period);
        if period.is_zero() {
            return;
        }
        let omega = std::f64::consts::TAU / period.as_secs_f64();
        // Retarget already sampled the old trajectory at this input time.
        // Use that same point to decide whether the finger is restarting.
        let finger_speed = if x != previous {
            let moving = self.from.value != previous || self.from.velocity != 0.;
            finger_speed(moving, omega)
        } else {
            0.
        };
        let span = f64::from(f32::from(width));
        let step = (span * 0.15).min(12.);
        let speed = self.from.velocity.abs().max(finger_speed);
        let gap = (3. * speed / omega).min(44.).min(span * 0.6).max(step);
        // The velocity must respect the same limits as the displacement.
        // Otherwise a fast flick can coast through an unloaded end.
        let low = (x - gap).max(f64::from(f32::from(limits.0))).min(x);
        let high = (x + gap).min(f64::from(f32::from(limits.1))).max(x);
        self.from.value = self.from.value.clamp(low, high);
        let at = self.from.value;
        self.from.velocity = self
            .from
            .velocity
            .clamp((low - at) * omega, (high - at) * omega);
    }

    pub fn carry(self, now: Instant) -> Option<Carry> {
        let point = self.sample(now);
        let gap = self.target - point.value;
        if self.period.is_zero() || gap * point.velocity <= 0. {
            return None;
        }
        // A critical spring trails steady travel by 2v/omega. Fade the
        // contribution as the follower slows, even before its gap closes.
        let steady = point.velocity.abs() * self.period.as_secs_f64() / std::f64::consts::PI;
        let lag = gap.abs().min(steady);
        (lag >= 0.02).then(|| Carry {
            wave: GlassSpring::smooth(self.period),
            lag: lag.copysign(gap),
            velocity: point.velocity,
        })
    }

    pub fn pixels(self, now: Instant) -> Pixels {
        px(self.sample(now).value as f32)
    }

    pub fn target(self) -> f64 {
        self.target
    }

    pub fn moving(self, now: Instant) -> bool {
        let p = self.sample(now);
        p.value != self.target || p.velocity != 0.
    }

    pub fn plate(self, now: Instant, mut rect: Bounds<Pixels>, travel: Pixels) -> Bounds<Pixels> {
        let p = self.sample(now);
        let tension = p.value.clamp(-1., 1.);
        let rate = p.velocity * self.period.as_secs_f64() / std::f64::consts::TAU;
        // Same signed change in spring energy as the Web dock. The far
        // shoulder anchors the plate while the pulled shoulder yields.
        let flex = (0.15 * tension.abs() + 3.5 * tension * rate).clamp(-1., 1.) as f32;
        let dx = travel
            .min(rect.size.height * 0.1)
            .min(rect.size.width * 0.1)
            * flex;
        let shift = dx * (2. * tension).clamp(-1., 1.) as f32 * 0.5;
        rect.origin += point(shift - dx * 0.5, dx * 0.25);
        rect.size.width += dx;
        rect.size.height -= dx * 0.5;
        rect
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn changing_period_keeps_the_incoming_curve_and_the_new_rounded_deadline() {
        let start = Instant::now();
        let turn = start + Duration::from_millis(41);
        let tick = Duration::from_nanos(1);
        for axis in [Axis::Center, Axis::Width, Axis::Pull] {
            let mut response = Response::new(axis, 0., start);
            response.retarget(1., start, Duration::from_millis(215));
            let previous = response.sample(turn);
            let period = Duration::from_nanos(155_000_005);
            response.retarget(1_000., turn, period);
            assert_eq!(response.sample(turn), previous);
            let (spring, end) = match axis {
                Axis::Width => (GlassSpring::new(period, 0.25).unwrap(), period),
                Axis::Pull => (GlassSpring::new(period, 0.25).unwrap(), period.mul_f64(1.9)),
                Axis::Center => (GlassSpring::smooth(period), period.mul_f64(1.9)),
            };
            assert!(!response.moving(turn + end));
            // Query an earlier time after checking the deadline. Width
            // stops at its first crossing, before a full period.
            for dt in [
                period / 4,
                if axis == Axis::Width {
                    period / 2
                } else {
                    end - tick
                },
            ] {
                assert_eq!(
                    response.sample(turn + dt),
                    spring.sample(previous.value, 1_000., previous.velocity, dt)
                );
            }
            response.retarget(-1., turn + tick, Duration::ZERO);
            assert_eq!(response.pixels(turn + tick), px(-1.));
            assert!(!response.moving(turn + tick));
        }
    }

    #[test]
    fn turns_observe_the_incoming_center_before_changing_the_target() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let period = Duration::from_millis(215);
        let mut center = Response::new(Axis::Center, 100., start);
        let width = px(96.);
        let limits = (px(0.), px(280.));
        for (time, target, expected) in [
            (10, 110., false),
            (32, 104., true),
            (32, 106., true),
            (500, 112., false),
        ] {
            let now = at(time);
            let prior = center.sample(now);
            let mut observed = None;
            center.follow(
                px(target),
                width,
                limits,
                |moving, omega| {
                    observed = Some(moving);
                    assert_eq!(omega, std::f64::consts::TAU / period.as_secs_f64());
                    0.
                },
                now,
                period,
            );
            assert_eq!(observed, Some(expected));
            assert_eq!(center.from, prior);
        }
        let untouched = |_, _| panic!("Duplicate or immediate placement restarted the grip");
        center.follow(px(112.), width, limits, untouched, at(505), period);
        center.follow(px(135.), width, limits, untouched, at(510), Duration::ZERO);
        assert_eq!(center.pixels(at(510)), px(135.));
        assert!(!center.moving(at(510)));
    }
}

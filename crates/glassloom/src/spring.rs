//! Continuous-time response shared by the switch, slider and toolbar. See also
//! `ports/web/spring.mjs` and the SwiftUI reference in SpringSamples.swift.
use std::time::{Duration, Instant};

/// One position and its instantaneous velocity in units per second.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassSpringSample {
    pub value: f64,
    pub velocity: f64,
}

// Unlike horizontal travel, material lift also drives opacity. Keep the
// measured finite press/release durations and never overshoot 0...1. A turn
// retains the incoming derivative, dissipating it in the first half of the
// new transition. Both value and derivative meet the base curve there.
pub(crate) fn lift(from: f32, to: f32, velocity: f32, t: f32, duration: f32) -> (f32, f32) {
    if t >= duration || from == to {
        return (to, 0.);
    }
    let delta = to - from;
    let u = t / duration;
    let travel = u * u * (3. - 2. * u);
    let speed = 6. * delta * u * (1. - u) / duration;
    // From rest there is no incoming pulse to brake. Keep the original
    // expression at the precise handoff, including the sign of zero.
    if velocity == 0. && t > 0. {
        return ((from + delta * travel).clamp(0., 1.), speed);
    }
    // Only the boundary in the direction of travel can limit speed.
    // The incoming pulse peaks at 4/27 of speed × window.
    let margin = if velocity > 0. { 1. - from } else { from };
    let limit = 3. * margin;
    let (window, v) = if velocity * delta < 0. {
        // When turning away, shorten the braking clock near a stop.
        // A negative launch rate cannot need the fast monotone curve.
        let window = (duration * 0.5).min(limit / velocity.abs());
        if t >= window {
            return ((from + delta * travel).clamp(0., 1.), speed);
        }
        (window, 1. - t / window)
    } else {
        // For an ordinary launch use the same clock as the base cubic.
        // Only divide to find the rate when its magnitude can exceed one.
        let distance = velocity * duration;
        let span = 3. * delta;
        if distance.abs() > span.abs() {
            // A fast catch uses a rescaled clock. The signed check also
            // handles opposite signs when velocity × delta rounds to -0.
            let rate = distance / span;
            if rate > 1. {
                let scale = 1. + (rate - 1.) * u;
                let remaining = (1. - u) / scale;
                return (
                    from + delta * (1. - remaining.powi(3)),
                    velocity * (remaining / scale).powi(2),
                );
            }
        }
        (duration, 1. - u)
    };
    // Preserve the signed zero at handoff and guard against rounding at
    // the limit, including on the shortened braking clock.
    let velocity = velocity.abs().min(limit / window).copysign(velocity);
    (
        (from + delta * travel + velocity * t * v * v).clamp(0., 1.),
        speed + velocity * v * (3. * v - 2.),
    )
}

/// A scalar spring with the duration and nonnegative bounce of SwiftUI's Spring.
/// Evaluate from the original input timestamp at any refresh rate. To retarget,
/// pass the current sample's value and velocity as the new initial conditions.
#[derive(Clone, Copy, Debug)]
pub struct GlassSpring {
    decay: f64,
    frequency: f64,
}

impl GlassSpring {
    // SwiftUI smooth layout response. The toolbar gap and a projected
    // slider release share the curve, each with its own launch velocity.
    pub(crate) const SMOOTH_RESPONSE: Duration = Duration::from_millis(350);

    /// A critically damped response. Zero duration gives immediate placement.
    pub fn smooth(duration: Duration) -> Self {
        let decay = if duration.is_zero() {
            0.
        } else {
            std::f64::consts::TAU / duration.as_secs_f64()
        };
        Self {
            decay,
            frequency: 0.,
        }
    }

    /// The duration is the response period. Settling may take longer.
    /// Returns `None` unless bounce is finite and in `0..1`.
    pub fn new(duration: Duration, bounce: f64) -> Option<Self> {
        if !(0.0..1.0).contains(&bounce) {
            return None;
        }
        let omega = Self::smooth(duration).decay;
        Some(Self {
            decay: omega * (1. - bounce),
            frequency: omega * (bounce * (2. - bounce)).sqrt(),
        })
    }

    // Measured desktop switch travel, in radians per second. Keep the
    // original fitted constants without rounding them through Duration.
    pub(crate) const SWITCH: Self = Self {
        decay: 8.4,
        frequency: 9.2,
    };

    /// Limit a new smooth layout step to the fastest launch that cannot
    /// cross its target. Only deliberate turns get the return impulse.
    pub(crate) fn launch(self, distance: f64, velocity: f64, reversal: f64) -> f64 {
        let limit = self.decay * distance;
        if distance * velocity < 0. {
            limit * reversal
        } else {
            velocity.abs().min(limit.abs()).copysign(distance)
        }
    }

    /// Sample without advancing or allocating any animation state.
    pub fn sample(self, from: f64, to: f64, velocity: f64, elapsed: Duration) -> GlassSpringSample {
        self.at_seconds(from, to, velocity, elapsed.as_secs_f64())
    }

    // Time to rest for a released face. A compressible face follows the
    // first negative arc back to zero, even if no frame saw that arc.
    pub(crate) fn landing_seconds(self, from: GlassSpringSample, compress: bool) -> f64 {
        if self.decay == 0. || (from.value == 0. && from.velocity <= 0.) {
            return 0.;
        }
        let b = from.velocity + self.decay * from.value;
        if self.frequency == 0. {
            return if b * from.value < 0. {
                -from.value / b
            } else {
                f64::INFINITY
            };
        }
        let phase = (from.value * self.frequency).atan2(-b);
        let arc = if compress || phase < 0. {
            std::f64::consts::PI
        } else {
            0.
        };
        (phase + arc) / self.frequency
    }

    pub(crate) fn at_seconds(self, from: f64, to: f64, velocity: f64, t: f64) -> GlassSpringSample {
        let d = self.decay;
        let w = self.frequency;
        if d == 0. {
            return GlassSpringSample {
                value: to,
                velocity: 0.,
            };
        }
        if t == 0. {
            return GlassSpringSample {
                value: from,
                velocity,
            };
        }
        let (s, c) = if w == 0. {
            (t, 1.)
        } else {
            let (sin, cos) = (w * t).sin_cos();
            (sin / w, cos)
        };
        let envelope = (-d * t).exp();
        let a = from - to;
        GlassSpringSample {
            value: to + envelope * (a * c + (velocity + d * a) * s),
            velocity: envelope * (velocity * c - ((d * d + w * w) * a + d * velocity) * s),
        }
    }
}

/// A button plate or tab layer returning to rest. Fix the crossing on
/// release so paint and input can both skip frames without missing a turn.
/// The start may be in the future when a short tap has a minimum lift.
#[derive(Clone, Copy)]
pub(crate) struct SpringRelease {
    start: Instant,
    from: GlassSpringSample,
    response: GlassSpring,
    landing: f64,
}

impl SpringRelease {
    pub(crate) fn new(
        start: Instant,
        from: GlassSpringSample,
        response: GlassSpring,
        compress: bool,
    ) -> Self {
        Self {
            start,
            from,
            response,
            landing: response.landing_seconds(from, compress),
        }
    }

    pub(crate) fn landed(&self, now: Instant) -> bool {
        now.checked_duration_since(self.start)
            .is_some_and(|elapsed| elapsed.as_secs_f64() >= self.landing)
    }

    /// Before the turn the caller still owns the incoming press curve.
    pub(crate) fn sample(&self, now: Instant) -> Option<GlassSpringSample> {
        let t = now.checked_duration_since(self.start)?.as_secs_f64();
        Some(if t >= self.landing {
            GlassSpringSample {
                value: 0.,
                velocity: 0.,
            }
        } else {
            self.response
                .at_seconds(self.from.value, 0., self.from.velocity, t)
        })
    }
}

// On Windows, a strictly earlier Instant within one performance-counter
// tick can still report zero elapsed time. Find a distinct incoming sample.
#[cfg(test)]
pub(crate) fn before_turn(turn: Instant) -> Instant {
    [1, 100, 1_000, 10_000]
        .into_iter()
        .map(|ns| turn - Duration::from_nanos(ns))
        .find(|prior| prior.checked_duration_since(turn).is_none())
        .expect("a distinct instant within ten microseconds of the turn")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn release_matches_the_analytical_curve_even_across_unpainted_turns() {
        let start = Instant::now() + Duration::from_millis(72);
        let before = before_turn(start);
        let adjacent = start - Duration::from_nanos(1);
        for bounce in [0., 0.25, 0.48, 0.90] {
            for period in [0, 245, 380] {
                let spring = GlassSpring::new(Duration::from_millis(period), bounce).unwrap();
                for (value, velocity) in [(0., 0.), (0., 5.), (0.7, -12.), (1., 3.), (-0.1, 1.)] {
                    for compress in [false, true] {
                        let from = GlassSpringSample { value, velocity };
                        let release = SpringRelease::new(start, from, spring, compress);
                        assert_eq!(release.sample(before), None);
                        assert!(!release.landed(before));
                        // If the host considers the adjacent timestamp simultaneous,
                        // an immediate landing and a moving release both use t = 0.
                        if adjacent.checked_duration_since(start) == Some(Duration::ZERO) {
                            assert_eq!(release.sample(adjacent), release.sample(start));
                            assert_eq!(release.landed(adjacent), release.landed(start));
                        }
                        let crossing = spring.landing_seconds(from, compress);
                        // Read a late frame first. A re-grip can arrive with an
                        // earlier timestamp, including between two display ticks.
                        for ms in [3000, 0, 8, 17, 70, 93, 147, 250, 750] {
                            let dt = Duration::from_millis(ms);
                            let done = dt.as_secs_f64() >= crossing;
                            let expected = if done {
                                GlassSpringSample {
                                    value: 0.,
                                    velocity: 0.,
                                }
                            } else {
                                spring.sample(value, 0., velocity, dt)
                            };
                            assert_eq!(release.landed(start + dt), done);
                            assert_eq!(release.sample(start + dt), Some(expected));
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn landing_selects_a_zero_crossing_without_sampling_the_arc() {
        let spring = GlassSpring::new(Duration::from_millis(380), 0.48).unwrap();
        for (value, velocity) in [(1., 0.), (0.25, 4.), (0.5, -4.), (-0.1, -1.)] {
            let start = GlassSpringSample { value, velocity };
            for compress in [false, true] {
                let end = spring.landing_seconds(start, compress);
                let at = spring.at_seconds(value, 0., velocity, end);
                assert!(at.value.abs() < 1e-14);
                assert_eq!(at.velocity > 0., compress || value < 0.);
            }
        }
        let smooth = GlassSpring::smooth(Duration::from_millis(350));
        let mut start = GlassSpringSample {
            value: 1.,
            velocity: 0.,
        };
        assert!(smooth.landing_seconds(start, false).is_infinite());
        start.velocity = -30.;
        let end = smooth.landing_seconds(start, false);
        assert!(smooth.at_seconds(1., 0., start.velocity, end).value.abs() < 1e-14);
        assert_eq!(
            GlassSpring::smooth(Duration::ZERO).landing_seconds(start, false),
            0.
        );
    }

    #[test]
    fn sampled_velocity_restarts_the_same_curve_between_refreshes() {
        for bounce in [0., 1e-12, 0.15, 0.30, 0.8] {
            let spring = GlassSpring::new(Duration::from_millis(350), bounce).unwrap();
            for hz in [60, 120] {
                let step = Duration::from_secs_f64(1. / f64::from(hz));
                let mut state = GlassSpringSample {
                    value: 32.,
                    velocity: 90.,
                };
                for n in 1..=hz {
                    state = spring.sample(state.value, 4., state.velocity, step);
                    let direct = spring.sample(32., 4., 90., step * n);
                    assert!((state.value - direct.value).abs() < 1e-9);
                    assert!((state.velocity - direct.velocity).abs() < 1e-8);
                }
            }
        }
        assert!(GlassSpring::new(Duration::ZERO, f64::NAN).is_none());
        assert!(GlassSpring::new(Duration::ZERO, 1.).is_none());
        let stopped = GlassSpring::smooth(Duration::ZERO).sample(32., 4., 9., Duration::ZERO);
        assert_eq!((stopped.value, stopped.velocity), (4., 0.));
    }

    #[test]
    fn a_press_keeps_its_measured_curve_and_a_turn_brakes_before_the_stop() {
        // Switch, slider and paired toolbar button at their original timings.
        for (rise, drop, slope) in [(0.205, 0.205, 0.), (0.125, 0.125, 1.), (0.09, 0.125, 3.)] {
            for n in 1..100 {
                let u = n as f32 / 100.;
                let (from, v) = lift(0., 1., slope / rise, u * rise, rise);
                let expected = match slope {
                    0. => u * u * (3. - 2. * u),
                    1. => u * (1. + u - u * u),
                    _ => 1. - (1. - u).powi(3),
                };
                assert!((from - expected).abs() < 1e-6);
                let turn = lift(from, 0., v, 0., drop);
                assert_eq!(turn.0, from);
                assert!((turn.1 - v).abs() < 1e-5);
                for i in 0..=100 {
                    let (value, speed) = lift(from, 0., v, drop * (i as f32 / 100.), drop);
                    assert!((0.0..=1.0).contains(&value) && speed.is_finite());
                }
                assert_eq!(lift(from, 0., v, drop, drop), (0., 0.));
            }
        }
    }

    #[test]
    fn lift_joins_the_base_cubic_at_the_end_of_braking() {
        let duration = 0.205;
        assert_eq!(lift(1., 0., 0., 0., duration).1.to_bits(), 0);
        for (from, to, incoming) in [(0.4, 1., -2.), (0.6, 0., 2.), (0.99, 0., 5.)] {
            for fraction in [0.5, 0.6, 0.95, 1.] {
                let t = duration * fraction;
                let continued = lift(from, to, incoming, t, duration);
                let direct = lift(from, to, 0., t, duration);
                assert_eq!(continued.0.to_bits(), direct.0.to_bits());
                assert_eq!(continued.1.to_bits(), direct.1.to_bits());
            }
        }
    }

    #[test]
    fn a_launch_near_the_speed_limit_preserves_its_sign_and_initial_rate() {
        for (from, to) in [(0.125_f32, 1.), (0.875, 0.), (0.4, 1.), (0.6, 0.)] {
            for duration in [0.09, 0.125, 0.205] {
                let limit = 3. * (to - from) / duration;
                for speed in [limit.next_down(), limit, limit.next_up()] {
                    let turn = lift(from, to, speed, 0., duration);
                    let rate = speed * duration / (3. * (to - from));
                    let expected = if rate > 1. {
                        speed
                    } else {
                        speed.clamp(-3. * from / duration, 3. * (1. - from) / duration)
                    };
                    assert_eq!(turn, (from, expected));
                    assert_eq!(lift(from, to, speed, duration, duration), (to, 0.));
                }
            }
        }
    }

    #[test]
    fn catching_a_release_before_it_turns_keeps_the_incoming_speed() {
        // Switch, slider and paired toolbar button. The second press arrives
        // during braking, when the lift is still travelling toward full height.
        for (rise, drop, slope, up) in [
            (0.205, 0.205, 0., 0.151),
            (0.125, 0.125, 1., 0.087),
            (0.090, 0.125, 3., 0.028),
        ] {
            let (x, v) = lift(0., 1., slope / rise, up, rise);
            for gap in [0., 0.001, 0.004] {
                let (height, speed) = lift(x, 0., v, gap, drop);
                assert!(speed > 3. * (1. - height) / rise);
                // The same constraint applies when catching a falling face.
                for (from, to, incoming) in [(height, 1., speed), (1. - height, 0., -speed)] {
                    let sample = |t| lift(from, to, incoming, t, rise);
                    assert_eq!(sample(0.), (from, incoming));
                    let mut last = from;
                    for n in 1..100 {
                        let t = rise * (n as f32 / 100.);
                        let (value, velocity) = sample(t);
                        assert!((0.0..=1.0).contains(&value));
                        assert!((value - last) * incoming >= 0.);
                        assert!((0.0..=1.0).contains(&(velocity / incoming)));
                        let dt = 0.0001;
                        let derivative = (sample(t + dt).0 - sample(t - dt).0) / (2. * dt);
                        assert!((velocity - derivative).abs() < 0.002);
                        last = value;
                    }
                    assert_eq!(sample(rise), (to, 0.));
                }
            }
        }
    }
}

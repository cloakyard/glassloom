//! Continuous touch sliders. Use delivered contacts for velocity and the
//! actual binding for distance, independently of the lens and display clock.

use crate::GlassSpring;
use std::time::Duration;

// The browser's delivered profile shares the projection, launch and
// commit clock. Web callers can still set a custom response.
// BEGIN shared slider defaults
const PROJECTION_MS: u64 = 99;
const MIN_SPEED: f64 = 100.;
const MAX_TRAVEL: f64 = 48.;
const LAST_WEIGHT: f64 = 0.2;
const LIFT_WINDOW_MS: u64 = 1;
const LAUNCH: f64 = 0.25;
const RETURN_LAUNCH: f64 = 0.9;
const COMMIT_MS: u64 = 450;
const MIN_EXCURSION: f64 = 0.01;
// END shared slider defaults

#[derive(Clone, Copy, Debug)]
pub(super) struct Tracker {
    x: f64,
    fraction: f64,
    last_seen: Duration,
    last_move: Option<Duration>,
    rate: f64,
    speed: f64,
    advance: f64,
}

impl Tracker {
    pub(super) fn new(x: f64, fraction: f64) -> Self {
        Self {
            x,
            fraction,
            last_seen: Duration::ZERO,
            last_move: None,
            rate: 0.,
            speed: 0.,
            advance: 0.,
        }
    }

    /// Record once per delivered move, after processing any coalesced
    /// positions for pickup. A hold preserves the last moving interval.
    pub(super) fn record(&mut self, x: f64, fraction: f64, at: Duration) {
        // GPUI can lack a timestamp or wrap its counter. Do not span a
        // clock discontinuity, even during a stationary hold. Two fresh
        // moving observations are required to establish velocity again.
        if at.is_zero() || at < self.last_seen {
            *self = Self {
                last_seen: at,
                ..Self::new(x, fraction)
            };
            return;
        }
        self.last_seen = at;
        let delta = x - self.x;
        if delta == 0. {
            return;
        }
        if let Some(previous) = self.last_move {
            let dt = (at - previous).as_secs_f64();
            let rate = if dt > 0. { delta / dt } else { 0. };
            // Weight the two most recent raw intervals. A reversal or an
            // unresolved interval discards velocity in the old direction.
            self.speed = if rate * self.rate > 0. {
                self.rate + (rate - self.rate) * LAST_WEIGHT
            } else {
                rate
            };
            self.rate = rate;
            self.advance = (fraction - self.fraction).abs();
        }
        self.x = x;
        self.fraction = fraction;
        self.last_move = Some(at);
    }

    pub(super) fn release(
        mut self,
        x: f64,
        fraction: f64,
        rail: f64,
        at: Duration,
    ) -> Option<Flight> {
        if !(x.is_finite() && rail.is_finite() && rail > 0. && 0. < fraction && fraction < 1.) {
            return None;
        }
        if at < self.last_seen {
            return None;
        }
        let gap = at - self.last_move?;
        if x != self.x {
            // An up can deliver a new position. Only the preceding moves
            // can have already contributed to the projected throw.
            self.record(x, fraction, at);
            self.advance = 0.;
        }
        let speed = self.speed;
        if !speed.is_finite() || speed == 0. {
            return None;
        }

        // The Web delivered-contact profile projects 99 ms, capped at
        // 48 points. At a simultaneous move and lift SwiftUI projects
        // from the prior binding. Never rewind a move already shown.
        let room = if speed > 0. { 1. - fraction } else { fraction } * rail;
        let limit = room.min(MAX_TRAVEL);
        let (travel, bound, launch, response) = if speed.abs() >= MIN_SPEED {
            let covered = if gap <= Duration::from_millis(LIFT_WINDOW_MS) {
                self.advance * rail
            } else {
                0.
            };
            let distance = (speed.abs() * Duration::from_millis(PROJECTION_MS).as_secs_f64()
                - covered)
                .clamp(0., limit);
            (
                distance,
                distance,
                speed * LAUNCH,
                GlassSpring::SMOOTH_RESPONSE,
            )
        } else {
            // At low speed the binding moves briefly and returns to lift.
            // Full finger speed overshoots recorded binding writes. Attenuate
            // the excursion without changing the threshold or edit deadline.
            (0., limit, speed * RETURN_LAUNCH, Flight::DURATION)
        };
        let curve = GlassSpring::smooth(response);
        let velocity = curve.launch(bound.copysign(speed), launch, 0.);
        if travel == 0.
            && velocity.abs() * response.as_secs_f64() < MIN_EXCURSION * std::f64::consts::TAU
        {
            return None;
        }
        Some(Flight {
            from: fraction,
            rail,
            travel: travel.copysign(speed),
            velocity,
            curve,
        })
    }
}

#[derive(Clone, Copy, Debug)]
pub(super) struct Flight {
    from: f64,
    rail: f64,
    travel: f64,
    velocity: f64,
    curve: GlassSpring,
}

impl Flight {
    pub(super) const DURATION: Duration = Duration::from_millis(COMMIT_MS);

    pub(super) fn target(self) -> f64 {
        // Preserve exact endpoints when dividing the physical travel
        // back into a fraction would leave a rounding residue.
        if self.travel <= -self.from * self.rail {
            0.
        } else if self.travel >= (1. - self.from) * self.rail {
            1.
        } else {
            self.from + self.travel / self.rail
        }
    }

    /// Return the binding fraction and whether the edit has settled.
    pub(super) fn sample(self, elapsed: Duration) -> (f64, bool) {
        if elapsed >= Self::DURATION {
            return (self.target(), true);
        }
        let offset = self
            .curve
            .sample(0., self.travel, self.velocity, elapsed)
            .value;
        ((self.from + offset / self.rail).clamp(0., 1.), false)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use Duration as D;

    const RAIL: f64 = 252.;

    fn close(actual: f64, expected: f64) {
        assert!((actual - expected).abs() < 1e-6, "{actual} != {expected}");
    }

    fn stroke(dx: f64) -> Tracker {
        let mut t = Tracker::new(0., 0.25);
        t.record(10., 0.4, D::from_millis(10));
        t.record(10. + dx, 0.5, D::from_millis(30));
        t
    }

    #[test]
    fn delivered_intervals_predict_iphone_repeat_landing() {
        // iOS 27.3, iPhone 17 simulator, repeat/light/11-slider-repeat-forward.
        // An immediate binding has already advanced the final point when
        // the move and up share a timestamp. SwiftUI publishes it later.
        let mut t = Tracker::new(0., 0.25);
        for (x, ns) in [
            (56., 666_666_667),
            (61., 683_333_333),
            (65., 700_000_000),
            (66., 716_666_667),
        ] {
            t.record(x, (63. + x - 10.) / RAIL, D::from_nanos(ns));
        }
        let from = 119. / RAIL;
        let f = t
            .release(66., from, RAIL, D::from_nanos(716_666_667))
            .unwrap();
        // Last two rates are 240 and 60 pt/s. The older rate has expired.
        close(f.target() * RAIL, 138.196);
        assert_eq!(f.sample(D::ZERO), (from, false));
        let early = f.sample(D::from_millis(100));
        assert!(from < early.0 && early.0 < f.target() && !early.1);
        assert!(!f.sample(Flight::DURATION - D::from_nanos(1)).1);
        assert_eq!(f.sample(Flight::DURATION), (f.target(), true));
        assert_eq!(f.sample(D::MAX), (f.target(), true));
        assert_eq!(f.sample(D::from_millis(100)), early);
    }

    #[test]
    fn simultaneous_delivery_subtracts_only_the_applied_binding_change() {
        let mut t = Tracker::new(0., 0.25);
        t.record(15., 0.5, D::from_millis(10));
        let from = 0.5 - 7.5 / RAIL;
        let moved = D::from_millis(60);
        t.record(5., from, moved);
        let at = |gap| t.release(5., from, RAIL, moved + gap).unwrap().target();
        close((from - at(D::from_micros(235))) * RAIL, 19.8 - 7.5);
        close((from - at(D::from_millis(1))) * RAIL, 19.8 - 7.5);
        close((from - at(D::from_nanos(1_000_001))) * RAIL, 19.8);
        // Never rewind when the move consumed the whole projection.
        assert!(
            stroke(2.)
                .release(12., 0.5, RAIL, D::from_millis(30))
                .is_none()
        );
    }

    #[test]
    fn a_hold_keeps_velocity_but_a_moving_up_can_reverse_it() {
        let mut t = stroke(4.);
        t.record(14., 0.5, D::from_millis(800));
        let held = t.release(14., 0.5, RAIL, D::from_secs(1)).unwrap();
        close((held.target() - 0.5) * RAIL, 19.8);
        let turn = stroke(4.)
            .release(11., 0.49, RAIL, D::from_millis(50))
            .unwrap();
        close((0.49 - turn.target()) * RAIL, 14.85);
    }

    #[test]
    fn a_slow_release_returns_to_lift_and_fast_travel_is_bounded() {
        let release = |dx, from| {
            stroke(dx)
                .release(10. + dx, from, RAIL, D::from_millis(60))
                .unwrap()
        };
        let slow = release(-1.99, 0.5);
        // Retain 90% of either sign until the raw speed reaches 100 pt/s.
        close(slow.velocity, -89.55);
        close(release(1.99, 0.5).velocity, 89.55);
        assert!(slow.sample(D::from_millis(70)).0 < 0.5);
        assert_eq!(slow.sample(Flight::DURATION), (0.5, true));
        close((release(2., 0.5).target() - 0.5) * RAIL, 9.9);
        close((0.5 - release(-100., 0.5).target()) * RAIL, 48.);
        for (dx, from, end) in [(-500., 0.01, 0.), (500., 0.99, 1.)] {
            let f = release(dx, from);
            assert_eq!(f.target(), end);
            let mut last = from;
            for ms in 0..=450 {
                let value = f.sample(D::from_millis(ms)).0;
                assert!((value - last) * dx >= 0. && (end - value) * dx >= 0.);
                last = value;
            }
        }
    }

    #[test]
    fn clock_discontinuities_require_a_fresh_interval() {
        let mut t = Tracker::new(0., 0.3);
        t.record(3., 0.4, D::ZERO);
        t.record(5., 0.5, D::from_millis(5));
        assert!(t.release(5., 0.5, RAIL, D::from_millis(10)).is_none());
        for time in [D::ZERO, D::from_millis(2)] {
            let mut t = stroke(4.);
            assert!(t.release(14., 0.5, RAIL, time).is_none());
            t.record(14., 0.5, time);
            t.record(17., 0.6, D::from_millis(40));
            assert!(t.release(17., 0.6, RAIL, D::from_millis(50)).is_none());
            t.record(19., 0.7, D::from_millis(50));
            assert!(t.release(19., 0.7, RAIL, D::from_millis(60)).is_some());
        }
        let mut t = stroke(4.);
        t.record(16., 0.6, D::from_millis(30));
        assert!(t.release(16., 0.6, RAIL, D::from_millis(50)).is_none());
    }

    #[test]
    fn stationary_samples_advance_the_input_clock_but_not_the_velocity_clock() {
        let mut t = stroke(4.);
        let held = D::from_millis(800);
        t.record(14., 0.5, held);
        // A stationary delivery at lift must not cause the original
        // 30 ms movement to count against the projection again.
        let valid = t.release(14., 0.5, RAIL, held).unwrap();
        close((valid.target() - 0.5) * RAIL, 19.8);
        let stale = D::from_millis(50);
        assert!(t.release(14., 0.5, RAIL, stale).is_none());
        assert!(t.release(15., 0.51, RAIL, stale).is_none());

        for x in [14., 15.] {
            let mut reset = t;
            reset.record(x, 0.5, stale);
            reset.record(17., 0.6, D::from_millis(60));
            assert!(reset.release(17., 0.6, RAIL, D::from_millis(65)).is_none());
            reset.record(19., 0.7, D::from_millis(70));
            let valid = reset.release(19., 0.7, RAIL, D::from_millis(80)).unwrap();
            close((valid.target() - 0.7) * RAIL, 19.8);
        }
    }

    #[test]
    fn invalid_geometry_and_endpoints_cannot_launch() {
        for bad in [0., -1., f64::INFINITY, f64::NAN] {
            assert!(
                stroke(4.)
                    .release(14., 0.5, bad, D::from_millis(50))
                    .is_none()
            );
            assert!(
                stroke(4.)
                    .release(14., bad, RAIL, D::from_millis(50))
                    .is_none()
            );
        }
        assert!(
            stroke(4.)
                .release(14., 1., RAIL, D::from_millis(50))
                .is_none()
        );
    }
}

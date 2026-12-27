//! Finger-relative scrubbing from a thumb grip on a continuous range.
//! Use only independent move deliveries. No display-rate or frame clock.
use std::time::Duration;

// The same compact pickup and tablet crossing limits as the Web slider.
// The wider layout can absorb one more nearby outward sample. A long
// interval can already include that sample, so do not swallow another.
const COMPACT: f64 = 10.;
const WIDE: f64 = 12.;
const MAX_CROSSING: f64 = 21.;
const NEXT_MOVE: Duration = Duration::from_millis(25);

// Same viewport rule as the Web editor. Lock the layout at drag start.
pub(super) fn wide_layout(width: f64, height: f64) -> bool {
    width >= 700. && height > 560.
}

#[derive(Debug)]
enum Crossing {
    Waiting,
    Outward(f64, Duration),
    Done,
}

#[derive(Debug)]
pub(super) struct Pickup {
    down: f64,
    start: f64,
    left: f64,
    rail: f64,
    threshold: f64,
    crossing: Crossing,
    engaged: bool,
}

impl Pickup {
    pub(super) fn new(down: f64, start: f64, left: f64, rail: f64, wide: bool) -> Self {
        Self {
            down,
            start,
            left,
            rail,
            threshold: (if wide { WIDE } else { COMPACT }).min(rail / 2.),
            crossing: if wide {
                Crossing::Waiting
            } else {
                Crossing::Done
            },
            engaged: false,
        }
    }

    /// Short adjustments can publish a value without launching a throw.
    pub(super) fn engaged(&self) -> bool {
        self.engaged
    }

    fn observe_crossing(&mut self, dx: f64, room: f64, at: Duration) {
        let distance = dx.abs();
        match self.crossing {
            Crossing::Waiting if distance >= COMPACT => {
                if distance <= MAX_CROSSING && distance < room / 2. {
                    self.threshold = distance;
                    self.crossing = Crossing::Outward(dx, at);
                } else {
                    self.crossing = Crossing::Done;
                }
            }
            Crossing::Outward(previous, when) => {
                // GPUI offers Start and Move for the same sample.
                if dx == previous && when == at {
                    return;
                }
                let step = (dx - previous) * previous.signum();
                if step > 0.
                    && step <= COMPACT
                    && distance < room / 2.
                    && !when.is_zero()
                    && at
                        .checked_sub(when)
                        .is_some_and(|dt| !dt.is_zero() && dt <= NEXT_MOVE)
                {
                    self.threshold = distance;
                }
                self.crossing = Crossing::Done;
            }
            _ => {}
        }
    }

    /// Map an independent move onto the rail. A stationary up must use
    /// the same position. A new position on up cannot extend pickup.
    pub(super) fn position(&mut self, x: f64, at: Duration) -> f64 {
        self.map(x, Some(at))
    }

    pub(super) fn lift(&mut self, x: f64) -> f64 {
        self.map(x, None)
    }

    fn map(&mut self, x: f64, at: Option<Duration>) -> f64 {
        let dx = x - self.down;
        let distance = dx.abs();
        let room = if dx > 0. {
            self.left + self.rail - self.down
        } else {
            self.down - self.left
        };
        if let Some(at) = at {
            self.observe_crossing(dx, room, at);
        }
        if dx == 0. {
            return self.start;
        }
        // Do this before clamping. A single move past the end also engages
        // scrubbing, so its return through the original grip stays smooth.
        self.engaged |= distance >= 2. * self.threshold;
        // A grip close to an end must still be able to reach that end.
        if distance >= room {
            return if dx > 0. { 1. } else { 0. };
        }
        let threshold = self.threshold.min(room / 2.);
        // Once engaged, ease back continuously through the starting
        // position. The two branches have the same slope at 2 * pickup.
        let travel = if self.engaged && distance < 2. * threshold {
            distance * distance / (4. * threshold)
        } else {
            (distance - threshold).max(0.)
        };
        if travel == 0. {
            return self.start;
        }
        let end = if dx > 0. { 1. } else { 0. };
        let remaining = ((end - self.start).abs() * self.rail - travel).max(0.);
        // Close any remaining distance over the last cap, without
        // changing the mapping through the interior of the rail.
        let cap = COMPACT.min(room - threshold);
        let gap = remaining * ((room - distance) / cap).min(1.);
        end - (gap / self.rail).copysign(dx)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn close(value: f64, expected: f64) {
        assert!((value - expected).abs() < 1e-9, "{value} != {expected}");
    }

    fn at(ms: u64) -> Duration {
        Duration::from_millis(ms)
    }

    #[test]
    fn compact_pickup_is_relative_even_for_an_off_center_grip() {
        let mut p = Pickup::new(184., 0.5, 54., 252., false);
        for x in [184., 193., 194.] {
            assert_eq!(p.position(x, at(100)), 0.5);
        }
        close((p.position(197., at(120)) - 0.5) * 252., 3.);
        assert!(!p.engaged());
        close((p.position(227., at(150)) - 0.5) * 252., 33.);
        assert!(p.engaged());
        close((p.lift(227.) - 0.5) * 252., 33.);
    }

    #[test]
    fn wide_pickup_follows_one_nearby_sample_after_the_crossing() {
        assert!(wide_layout(700., 561.));
        assert!(!wide_layout(699., 600.));
        assert!(!wide_layout(700., 560.));
        for dir in [-1., 1.] {
            let mut p = Pickup::new(0., 0.5, -126., 252., true);
            for (x, t) in [(9., 33), (14.5, 50), (14.5, 50), (20.5, 67)] {
                assert_eq!(p.position(x * dir, at(t)), 0.5);
            }
            close((p.position(26.5 * dir, at(84)) - 0.5) * 252., 6. * dir);
            close((p.lift(66. * dir) - 0.5) * 252., 45.5 * dir);
        }
    }

    #[test]
    fn a_late_move_jump_reversal_or_up_cannot_extend_the_crossing() {
        let grip = |t| {
            let mut p = Pickup::new(0., 0.5, -126., 252., true);
            assert_eq!(p.position(12.5, at(t)), 0.5);
            p
        };
        for (first, next) in [(100, 133), (100, 99), (100, 100), (0, 16)] {
            close((grip(first).position(17., at(next)) - 0.5) * 252., 4.5);
        }
        close((grip(100).position(24., at(116)) - 0.5) * 252., 11.5);
        close((grip(100).lift(16.) - 0.5) * 252., 3.5);
        let mut p = grip(100);
        assert_eq!(p.position(11., at(108)), 0.5);
        close((p.position(18., at(116)) - 0.5) * 252., 5.5);
    }

    #[test]
    fn returning_from_overshoot_crosses_the_grip_without_a_second_dead_zone() {
        let mut p = Pickup::new(50., 0.5, 0., 100., false);
        assert_eq!(p.position(140., at(33)), 1.);
        assert!(p.engaged());
        for (delta, movement) in [
            (20., 10.),
            (10., 2.5),
            (2., 0.1),
            (0., 0.),
            (-2., -0.1),
            (-20., -10.),
        ] {
            close((p.position(50. + delta, at(90)) - 0.5) * 100., movement);
        }
        assert_eq!(p.lift(50.), 0.5);
    }

    #[test]
    fn short_tracks_and_rim_grips_reach_both_limits_monotonically() {
        for length in [1., 16., 32., 252.] {
            for wide in [false, true] {
                for start in [0., 0.01, 0.5, 0.99, 1.] {
                    for dir in [-1., 1.] {
                        let down = length * start;
                        let mut p = Pickup::new(down, start, 0., length, wide);
                        let mut value = start;
                        for i in 1..=128 {
                            let next =
                                p.position(down + dir * length * i as f64 / 128., at(i * 16));
                            assert!((0.0..=1.0).contains(&next));
                            assert!((next - value) * dir >= -1e-12);
                            value = next;
                        }
                        assert_eq!(value, if dir > 0. { 1. } else { 0. });
                    }
                }
            }
        }
    }
}

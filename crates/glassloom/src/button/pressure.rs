//! The standalone plate's motion between direct contact events.
//! Kept independent of the host window for scripts/check-springs.
use crate::{GlassSpring, GlassSpringSample, spring::SpringRelease};
use std::time::{Duration, Instant};

const REST: GlassSpringSample = GlassSpringSample {
    value: 0.,
    velocity: 0.,
};

pub(super) struct Lift {
    start: Instant,
    from: GlassSpringSample,
    response: Response,
}

// The press coefficients and the release spring are never active together.
enum Response {
    Press(Load),
    Release(SpringRelease),
}

#[derive(Clone, Copy)]
struct Load {
    factor: f64,
    grip: f64,
}

impl Load {
    fn new(from: GlassSpringSample) -> Self {
        if from == REST {
            return Self {
                factor: 1.,
                grip: 0.,
            };
        }
        // A quick re-grip can find pressure left in the plate. Discount
        // 20 ms of travel in either direction so a fast return can still
        // compress. Both coefficients stay fixed until the next contact.
        Self {
            factor: 1. + Lift::gain(from.value),
            grip: Lift::gain(from.value - from.velocity.abs() / 50.).min(1.),
        }
    }
}

impl Lift {
    // Match the direct-contact curves in ports/web/spring.mjs. Sampling
    // never advances the spring, including when the display skips a turn.
    pub(super) fn press(previous: Option<&Self>, start: Instant) -> Self {
        Self::from_sample(previous.map_or(REST, |lift| lift.sample(start)), start)
    }

    fn from_sample(from: GlassSpringSample, start: Instant) -> Self {
        Self {
            start,
            from,
            response: Response::Press(Load::new(from)),
        }
    }

    fn gain(height: f64) -> f64 {
        2. * height.max(0.).sqrt()
    }

    fn return_frequency(from: GlassSpringSample) -> f64 {
        let base = std::f64::consts::TAU / 0.380;
        let gain = Self::gain(from.value);
        let speed = from.velocity.max(0.);
        // A brief touch can end with speed but very little lift. Compare
        // the two without dividing by a near-zero height. This fitted
        // brake adds at most one base frequency, with zero slope at onset.
        let excess = (speed - 4. * base * from.value.max(0.)).max(0.);
        let z = 40. * (gain * excess);
        let brake = -(-z.powi(2)).exp_m1();
        base + gain * speed + base * brake
    }

    fn return_curve(from: GlassSpringSample) -> GlassSpring {
        // Freeze the return at lift and preserve its incoming velocity.
        let omega = Self::return_frequency(from);
        GlassSpring::new(Duration::from_secs_f64(std::f64::consts::TAU / omega), 0.48).unwrap()
    }

    pub(super) fn release(&mut self, now: Instant, tapped: bool) {
        if matches!(self.response, Response::Release(_)) {
            return;
        }
        // A very short tap can activate with almost no change of width.
        // Never keep growing after lift just to produce a visible pulse.
        let from = self.sample(now);
        let curve = Self::return_curve(from);
        self.response = Response::Release(SpringRelease::new(now, from, curve, tapped));
    }

    pub(super) fn sample(&self, now: Instant) -> GlassSpringSample {
        if let Response::Release(ref release) = self.response
            && let Some(sample) = release.sample(now)
        {
            return sample;
        }
        self.loading::<false>(now).0
    }

    #[inline]
    fn load(t: f64, factor: f64) -> f64 {
        (t * factor / 0.150).powi(6)
    }

    fn loading<const PAINT_ONLY: bool>(&self, now: Instant) -> (GlassSpringSample, bool) {
        // Same continuous load as buttonLift in ports/web/spring.mjs.
        // A raised face responds sooner to a second grip. Decay its
        // inherited velocity separately so both position and speed agree
        // at the turn, even when the plate is compressed below rest.
        let t = now.saturating_duration_since(self.start).as_secs_f64();
        let GlassSpringSample { value, velocity } = self.from;
        let stationary = value == 1. && velocity == 0.;
        if t == 0. || stationary {
            return (self.from, !stationary);
        }
        let Load { factor, grip } = match self.response {
            Response::Press(load) => load,
            // A historical sample before the release still belongs to the press.
            Response::Release(_) => Load::new(self.from),
        };
        let load = Self::load(t, factor);
        let remaining = (-load).exp();
        // At load 40 the residual is below 2^-57. Both the base rise
        // and the rise with a bounded catch round to 1 in f64. Paint
        // still needs the carry and settling envelope. Only an event
        // needs the derivative, so it always takes the full path.
        let (rise, speed) = if PAINT_ONLY && load >= 40. {
            (1., 0.)
        } else {
            let (catch, catch_speed) = if grip == 0. {
                (0., 0.)
            } else {
                let u = t / 0.0125;
                let decay = (-u).exp();
                (grip * (1. - (1. + u) * decay), grip * u * decay / 0.0125)
            };
            let rise = -(-load).exp_m1() + remaining * catch;
            let speed = remaining * (6. * load / t * (1. - catch) + catch_speed);
            (rise, speed)
        };
        let age = t / 0.025;
        let tail = if velocity == 0. { 0. } else { (-age).exp() };
        let carry = velocity * t * tail;
        let sample = GlassSpringSample {
            value: value + (1. - value) * rise + carry,
            velocity: (1. - value) * speed + velocity * (1. - age) * tail,
        };
        // After the carry peaks at age 1 both terms bound all future
        // departures from full lift (catch is in 0..=1). Half the smaller
        // f32 spacing around 1 is EPSILON / 4. Stop requesting paints only
        // when the entire envelope fits, keeping the f64 state for release.
        let envelope = (1. - value).abs() * remaining + carry.abs();
        let moving = age < 1. || envelope as f32 >= f32::EPSILON / 4.;
        (sample, moving)
    }

    pub(super) fn frame(&mut self, now: Instant, held: bool) -> (f32, bool) {
        if !held {
            self.release(now, false);
        }
        if matches!(self.response, Response::Release(_)) {
            let p = self.sample(now);
            (p.value as f32, p != REST)
        } else if self.from == REST {
            // With no inherited velocity or residual pressure the face rises
            // monotonically. Only the drawn f32 matters until another input
            // samples the exact f64 position and velocity at the turn.
            let t = now.saturating_duration_since(self.start).as_secs_f64();
            let visible = -(-Self::load(t, 1.)).exp_m1() as f32;
            (visible, visible < 1.)
        } else {
            let (p, moving) = self.loading::<true>(now);
            (p.value as f32, moving)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_unloaded_press_paints_the_exact_curve_until_it_stays_at_full_width() {
        let start = Instant::now();
        let mut plate = Lift::press(None, start);
        let mut sleeping = false;
        for tick in 0..=5000 {
            let now = start + Duration::from_micros(tick * 100);
            let (expected, active) = plate.loading::<false>(now);
            let (visible, moving) = plate.frame(now, true);
            assert_eq!(visible.to_bits(), (expected.value as f32).to_bits());
            assert_eq!(moving, active);
            if sleeping {
                assert!(!moving);
                assert_eq!(visible, 1.);
            }
            sleeping |= !moving;
        }
        assert!(sleeping);
    }

    #[test]
    fn a_settled_paint_keeps_the_unrounded_release_state() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let mut plate = Lift::press(None, start);
        for (down, stop) in [(0, 245), (301, 801)] {
            if down != 0 {
                plate = Lift::press(Some(&plate), at(down));
                assert!(plate.sample(at(down)).velocity < 0.);
            }
            assert_eq!(plate.frame(at(stop), true), (1., false));
            let next = at(stop + 1);
            let turn = plate.sample(next);
            assert_ne!(turn.velocity, 0.);
            for ms in stop..=stop + 500 {
                assert_eq!(plate.sample(at(ms)).value as f32, 1.);
            }
            plate.release(next, true);
            assert_eq!(plate.sample(next), turn);
            assert!(plate.frame(at(stop + 5), false).1);
        }
    }

    #[test]
    fn a_regrip_passing_through_full_height_still_needs_frames() {
        let start = Instant::now();
        // The first millisecond still rounds to 1 but the velocity
        // contribution continues to grow until 25 ms.
        let mut plate = Lift::from_sample(
            GlassSpringSample {
                value: 1.,
                velocity: -4e-6,
            },
            start,
        );
        assert_eq!(
            plate.frame(start + Duration::from_millis(1), true),
            (1., true)
        );
        assert!(plate.frame(start + Duration::from_millis(25), true).0 < 1.);
        assert_eq!(
            plate.frame(start + Duration::from_secs(1), true),
            (1., false)
        );
    }

    #[test]
    fn a_regrip_keeps_its_turn_and_earlier_samples_after_full_rise() {
        let start = Instant::now();
        for velocity in [0., -2., 1.] {
            let mut plate = Lift::from_sample(
                GlassSpringSample {
                    value: 0.25,
                    velocity,
                },
                start,
            );
            let early = start + Duration::from_millis(32);
            let before = plate.sample(early);
            // The rise crosses load 40 around 139 ms. The carry can
            // still move the plate beyond that point.
            for tenth in 1300..=1600 {
                let now = start + Duration::from_micros(tenth * 100);
                let (expected, active) = plate.loading::<false>(now);
                assert_eq!(plate.frame(now, true), (expected.value as f32, active));
            }
            let lift = start + Duration::from_millis(160);
            let turn = plate.sample(lift);
            assert_ne!(turn.velocity, 0.);
            plate.release(lift, true);
            assert_eq!(plate.sample(lift), turn);
            assert_eq!(plate.sample(early), before);
        }
    }

    #[test]
    fn weak_releases_stay_small_even_between_paints() {
        // iPadOS 27.3, tablet-light dwell 13 and tablet-dark transition 8.
        // The first stayed flat. The second grew after the finger lifted.
        let start = Instant::now();
        for (us, visible) in [(85_370, false), (88_306, true)] {
            let up = start + Duration::from_micros(us);
            let mut plate = Lift::press(None, start);
            let incoming = plate.sample(up);
            plate.release(up, true);
            assert_eq!(plate.sample(up), incoming);
            let peak = (0..=4000)
                .map(|i| 16. * plate.sample(up + Duration::from_micros(i * 100)).value)
                .fold(0., f64::max);
            assert_eq!(peak > 1., visible);
        }
    }

    #[test]
    fn extra_braking_is_bounded_and_keeps_settled_or_reversing_returns() {
        let base = std::f64::consts::TAU / 0.380;
        for value in [-0.3, 0., f64::MIN_POSITIVE, 1e-12, 0.02, 0.7, 1.] {
            for velocity in [-24., 0., 1e-12, 1., 2., 24.] {
                let from = GlassSpringSample { value, velocity };
                let original = base + Lift::gain(value) * velocity.max(0.);
                let omega = Lift::return_frequency(from);
                assert!((original..=original + base).contains(&omega));
                if value <= 0. || velocity <= 4. * base * value {
                    assert_eq!(omega, original);
                }
                let curve = Lift::return_curve(from);
                let mut speed = velocity.hypot(omega * value);
                for ms in 1..=400 {
                    let point = curve.sample(value, 0., velocity, Duration::from_millis(ms));
                    let next = point.velocity.hypot(omega * point.value);
                    assert!(next <= speed + 1e-9);
                    speed = next;
                }
            }
        }
    }
}

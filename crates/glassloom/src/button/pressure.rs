//! The standalone plate's motion between direct contact events.
//! Kept independent of the host window for scripts/check-springs.
use crate::{GlassSpring, GlassSpringSample};
use std::time::{Duration, Instant};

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
    curve: GlassSpring,
    landing: f64,
}

impl Lift {
    // Match the direct-contact curves in ports/web/spring.mjs. Sampling
    // never advances the spring, including when the display skips a turn.
    pub(super) fn press(previous: Option<&Self>, start: Instant) -> Self {
        Self {
            start,
            from: previous.map_or(REST, |lift| lift.sample(start)),
            release: None,
        }
    }

    fn gain(height: f64) -> f64 {
        2. * height.max(0.).sqrt()
    }

    fn return_curve(from: GlassSpringSample) -> GlassSpring {
        // Arrest a rising plate sooner without discarding its velocity.
        // Use the same gain as a re-grip, frozen at the lift timestamp.
        // A settled or already falling plate keeps the 380 ms period.
        let omega = std::f64::consts::TAU / 0.380 + Self::gain(from.value) * from.velocity.max(0.);
        GlassSpring::new(Duration::from_secs_f64(std::f64::consts::TAU / omega), 0.48).unwrap()
    }

    pub(super) fn release(&mut self, now: Instant, tapped: bool) {
        if self.release.is_some() {
            return;
        }
        // A very short tap can activate with almost no change of width.
        // Never keep growing after lift just to produce a visible pulse.
        let from = self.sample(now);
        let curve = Self::return_curve(from);
        self.release = Some(Release {
            start: now,
            from,
            curve,
            landing: curve.landing_seconds(from, tapped),
        });
    }

    pub(super) fn sample(&self, now: Instant) -> GlassSpringSample {
        if let Some(release) = &self.release
            && now >= release.start
        {
            let elapsed = now - release.start;
            if elapsed.as_secs_f64() >= release.landing {
                return REST;
            }
            return release
                .curve
                .sample(release.from.value, 0., release.from.velocity, elapsed);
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
        let load = (t * (1. + Self::gain(value)) / 0.150).powi(6);
        let remaining = (-load).exp();
        // A quick re-grip can find pressure left in the plate. Discount
        // 20 ms of travel in either direction so a fast return can still
        // compress. The extra response starts at zero with zero slope and
        // acts only on the fraction the ordinary press has yet to raise.
        let gain = Self::gain(value - velocity.abs() / 50.).min(1.);
        let u = t / 0.0125;
        let decay = (-u).exp();
        let catch = gain * (1. - (1. + u) * decay);
        let catch_speed = gain * u * decay / 0.0125;
        let rise = -(-load).exp_m1() + remaining * catch;
        let speed = remaining * (6. * load / t * (1. - catch) + catch_speed);
        let age = t / 0.025;
        let tail = (-age).exp();
        GlassSpringSample {
            value: value + (1. - value) * rise + velocity * t * tail,
            velocity: (1. - value) * speed + velocity * (1. - age) * tail,
        }
    }

    pub(super) fn frame(&mut self, now: Instant, held: bool) -> (f32, bool) {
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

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

    fn return_curve() -> GlassSpring {
        GlassSpring::new(Duration::from_millis(380), 0.48).unwrap()
    }

    pub(super) fn release(&mut self, now: Instant, tapped: bool) {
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

    pub(super) fn sample(&self, now: Instant) -> GlassSpringSample {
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

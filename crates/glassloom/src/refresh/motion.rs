//! Refresh travel uses logical viewport units and a monotonic clock.
//! This module can be replayed without a window or a renderer.

use crate::GlassSpring;
use std::time::{Duration, Instant};

// BEGIN shared refresh defaults
const PICKUP: f64 = 10.;
const TABLET_PICKUP: f64 = 15.;
const PICKUP_CEILING: f64 = 24.;
const TRIGGER_TRAVEL: f64 = 86.5;
const DIRECT_TRAVEL: f64 = 60.;
const RESISTANCE: f64 = 0.55;
const RETURN_MS: u64 = 575;
const RETURN_RATE: f64 = 10.65;
const REST: f64 = 0.25;
// END shared refresh defaults

#[derive(Default)]
pub(super) struct Motion {
    distance: f64,
    phase: Phase,
}

#[derive(Default)]
enum Phase {
    #[default]
    Rest,
    Drag(Stroke),
    Return {
        from: f64,
        velocity: f64,
        spring: GlassSpring,
        start: Option<Instant>,
    },
}

struct Stroke {
    threshold: f64,
    pickup: f64,
    measuring: bool,
    crossed: bool,
    fired: bool,
    height: f64,
    carry: f64,
    last: Option<f64>,
    origin: f64,
    start: Option<Instant>,
    travel: f64,
    elapsed: Duration,
}

impl Motion {
    pub(super) fn distance(&self) -> f32 {
        self.distance as f32
    }

    pub(super) fn returning(&self) -> bool {
        matches!(self.phase, Phase::Return { .. })
    }

    pub(super) fn begin(
        &mut self,
        height: f64,
        spacious: bool,
        pickup: Option<f64>,
        threshold: Option<f64>,
    ) {
        let height = height.max(1.);
        let measuring = spacious && pickup.is_none() && threshold.is_none();
        let pickup = pickup.unwrap_or(if spacious { TABLET_PICKUP } else { PICKUP });
        let threshold = threshold.unwrap_or(pickup + TRIGGER_TRAVEL);
        // Invert the resistance curve at the last painted position. Carry
        // only the visual displacement, never progress toward another load.
        if !self.returning() {
            self.distance = 0.;
        }
        let carry = if self.distance <= DIRECT_TRAVEL {
            self.distance
        } else {
            let extra = (self.distance - DIRECT_TRAVEL).min(height - 0.01);
            DIRECT_TRAVEL + extra / (RESISTANCE * (1. - extra / height))
        };
        self.phase = Phase::Drag(Stroke {
            threshold,
            pickup: pickup.min(threshold / 2.),
            measuring,
            crossed: false,
            fired: false,
            height,
            carry,
            last: None,
            origin: 0.,
            start: None,
            travel: 0.,
            elapsed: Duration::ZERO,
        });
    }

    /// Return the progress fraction and a one-shot request to refresh.
    pub(super) fn update(&mut self, dy: f64, now: Instant) -> (f32, bool) {
        let Phase::Drag(s) = &mut self.phase else {
            return (0., false);
        };
        // A wide touch layout begins tracking on the second delivered
        // position in the recognition band. A skipped band keeps its default.
        if s.measuring && dy >= PICKUP {
            if dy > PICKUP_CEILING {
                s.measuring = false;
            } else {
                s.pickup = dy;
                if s.crossed {
                    s.measuring = false;
                    s.threshold = dy + TRIGGER_TRAVEL;
                }
                s.crossed = true;
            }
        }
        let travel = (dy - s.pickup).max(0.);
        if s.last != Some(travel) {
            if s.last.is_none_or(|last| (travel - last) * s.travel < 0.) {
                s.origin = travel;
                s.start = Some(now);
            }
            s.last = Some(travel);
            s.travel = travel - s.origin;
            s.elapsed = now.saturating_duration_since(s.start.unwrap_or(now));
        }
        let pull = s.carry + travel;
        self.distance = if pull <= DIRECT_TRAVEL {
            pull
        } else {
            let extra = (pull - DIRECT_TRAVEL) * RESISTANCE;
            DIRECT_TRAVEL + extra / (1. + extra / s.height)
        };
        let fire = !s.fired && dy >= s.threshold;
        s.fired |= fire;
        ((dy / s.threshold).clamp(0., 1.) as f32, fire)
    }

    pub(super) fn release(&mut self) {
        let Phase::Drag(s) = &self.phase else { return };
        if self.distance == 0. {
            self.phase = Phase::Rest;
            return;
        }
        let speed = if s.elapsed.is_zero() {
            0.
        } else {
            s.travel / s.elapsed.as_secs_f64()
        };
        let spring = GlassSpring::smooth(Duration::from_millis(RETURN_MS));
        let velocity = spring.launch(-self.distance, speed - RETURN_RATE * self.distance, 0.);
        self.phase = Phase::Return {
            from: self.distance,
            velocity,
            spring,
            start: None,
        };
    }

    /// Only the first redraw starts the return clock. Never
    /// accumulate one integration step per redraw or keep drawing at rest.
    pub(super) fn frame(&mut self, now: Instant, reduced: bool) -> bool {
        let Phase::Return {
            from,
            velocity,
            spring,
            start,
        } = &mut self.phase
        else {
            return false;
        };
        if !reduced {
            let elapsed = now.saturating_duration_since(*start.get_or_insert(now));
            let next = spring.sample(*from, 0., *velocity, elapsed).value;
            if next >= REST {
                self.distance = next;
                return true;
            }
        }
        *self = Self::default();
        false
    }
}

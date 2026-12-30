//! Release velocity and displacement for direct, axis-locked pans. Keep time
//! explicit so the same motions can be replayed without a platform event loop.
use std::{
    collections::VecDeque,
    time::{Duration, Instant},
};

// Match the pinned Linux GPUI recognizer's sampling horizon, pause threshold,
// velocity limits and exponential scroll physics, in logical pixels and seconds.
const HISTORY: Duration = Duration::from_millis(100);
const PAUSE: Duration = Duration::from_millis(40);
const MIN_SPEED: f32 = 50.;
const MAX_SPEED: f32 = 8000.;
const STOP_SPEED: f32 = 10.;
const DECAY_PER_MS: f32 = 0.998;

#[derive(Default)]
pub(super) struct Tracker {
    samples: VecDeque<(Duration, f32)>,
    axis: usize,
    forward: bool,
}

impl Tracker {
    pub(super) fn begin(&mut self, now: Duration) {
        self.samples.clear();
        self.samples.push_back((now, 0.));
    }

    pub(super) fn advance(&mut self, now: Duration, delta: [f32; 2]) {
        let Some(&(last, position)) = self.samples.back() else {
            return;
        };
        let axis = usize::from(delta[0] == 0.);
        let step = delta[axis];
        // A backward timestamp (including Win32 tick rollover) breaks the
        // sample run. Never infer speed from time spent processing the UI.
        if !step.is_finite() || step == 0. || now < last || now - last > PAUSE {
            self.begin(now);
            return;
        }
        // Keep only the final run in one direction. A short reversal should
        // never coast in the direction the finger was moving before the turn.
        if self.samples.len() > 1 && (axis != self.axis || (step > 0.) != self.forward) {
            self.samples.clear();
            self.samples.push_back((last, position));
        }
        self.axis = axis;
        self.forward = step > 0.;
        self.samples.push_back((now, position + step));
        while self
            .samples
            .front()
            .is_some_and(|&(t, _)| now - t > HISTORY)
        {
            self.samples.pop_front();
        }
    }

    pub(super) fn release(&mut self, sample_time: Duration, now: Instant) -> Option<Fling> {
        let &(start, first) = self.samples.front()?;
        let &(last, end) = self.samples.back()?;
        self.samples.clear();
        let duration = last - start;
        // A coalesced down/move/up with a single device timestamp supplies no
        // reliable velocity. Its actual movement has already been delivered.
        if sample_time.checked_sub(last)? > PAUSE || duration < Duration::from_millis(4) {
            return None;
        }
        let velocity = ((end - first) / duration.as_secs_f32()).clamp(-MAX_SPEED, MAX_SPEED);
        if !velocity.is_finite() || velocity.abs() < MIN_SPEED {
            return None;
        }
        let rate = 1000. * DECAY_PER_MS.ln();
        Some(Fling {
            axis: self.axis,
            start: now,
            previous: now,
            velocity,
            rate,
            duration: (STOP_SPEED / velocity.abs()).ln() / rate,
            emitted: 0.,
        })
    }
}

pub(super) struct Fling {
    axis: usize,
    start: Instant,
    previous: Instant,
    velocity: f32,
    rate: f32,
    duration: f32,
    emitted: f32,
}

impl Fling {
    pub(super) fn step(&mut self, now: Instant) -> ([f32; 2], bool) {
        // Don't jump over content after the window was suspended or stalled.
        let gap = now.duration_since(self.previous);
        if gap > Duration::from_millis(150) {
            #[cfg(debug_assertions)]
            if std::env::var_os("GLASS_TRACE_TOUCH_SCROLL").is_some() {
                eprintln!("pan suspended {} ns", gap.as_nanos());
            }
            return ([0.; 2], true);
        }
        self.previous = now;
        // Integrate from release, not per frame. Include the final fraction
        // of a frame exactly once regardless of the display's refresh rate.
        let t = now
            .duration_since(self.start)
            .as_secs_f32()
            .min(self.duration);
        let distance = self.velocity * (self.rate * t).exp_m1() / self.rate;
        let mut delta = [0.; 2];
        delta[self.axis] = distance - self.emitted;
        self.emitted = distance;
        (delta, t >= self.duration)
    }
}

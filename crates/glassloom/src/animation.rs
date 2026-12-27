//! Monotonic playback and independently sampleable animation tracks.
use crate::pair_motion::reduced_motion;
use gpui::{App, Task, Window};
use std::time::{Duration, Instant};

impl crate::GlassTabSearch {
    /// Sample once per GPUI render for both layout and hit testing. A moving
    /// dock requests another display frame unless system Reduce Motion is
    /// enabled. For a headless replay or an explicit clock use [Self::sample].
    pub fn frame(
        &mut self,
        stage: crate::GlassTabSearchStage,
        viewport: gpui::Bounds<gpui::Pixels>,
        window: &Window,
        cx: &App,
    ) -> Option<crate::GlassTabSearchFrame> {
        let now = Instant::now();
        let frame = self.sample(stage, viewport, now, false)?;
        if frame.active {
            if reduced_motion(cx) {
                return self.sample(stage, viewport, now, true);
            }
            window.request_animation_frame();
        }
        Some(frame)
    }
}

impl crate::GlassMorph {
    /// Sample the outline during a GPUI render. Use the returned size and
    /// radius together. Sleep at rest and respect system Reduce Motion.
    pub fn frame(
        &mut self,
        width: f64,
        height: f64,
        radius: f64,
        window: &Window,
        cx: &App,
    ) -> Option<crate::GlassMorphFrame> {
        let mut frame = self.sample(width, height, radius, Instant::now(), false)?;
        if frame.active {
            if reduced_motion(cx) {
                frame = self.sample(width, height, radius, Instant::now(), true)?;
            } else {
                window.request_animation_frame();
            }
        }
        Some(frame)
    }
}

/// One sample shared by every track in a view. Pauses, seeks and the final
/// frame always use the exact requested time, including between periodic ticks.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct GlassTimelineFrame {
    pub elapsed: Duration,
    pub playing: bool,
    pub finished: bool,
    pub next_tick: Option<Duration>,
}

/// A finite, initially paused timeline. Store it in view state and call
/// [Self::tick] once per render. Notify the view after transport changes.
/// The default cadence follows the display. Periodic playback sleeps
/// between boundaries and skips missed frames instead of replaying them.
pub struct GlassTimelineView {
    duration: Duration,
    offset: Duration,
    started: Option<Instant>,
    interval: Option<Duration>,
    pending: Option<(Instant, Task<()>)>,
}

impl GlassTimelineView {
    pub fn new(duration: Duration) -> Self {
        Self {
            duration,
            offset: Duration::ZERO,
            started: None,
            interval: None,
            pending: None,
        }
    }

    /// None or zero selects the display cadence.
    pub fn set_interval(&mut self, interval: Option<Duration>) {
        self.interval = interval.filter(|v| !v.is_zero());
        self.pending = None;
    }

    fn position(&self, now: Instant) -> Duration {
        let running = self
            .started
            .map_or(Duration::ZERO, |t| now.saturating_duration_since(t));
        self.offset.saturating_add(running).min(self.duration)
    }

    /// Resume at the paused position, or restart after completion.
    pub fn play(&mut self, now: Instant) {
        if self.position(now) == self.duration {
            self.offset = Duration::ZERO;
            self.started = None;
        }
        self.started.get_or_insert(now);
    }

    pub fn pause(&mut self, now: Instant) {
        self.offset = self.position(now);
        self.started = None;
        self.pending = None;
    }

    /// Seeking during playback starts a fresh cadence at the chosen time.
    pub fn seek(&mut self, elapsed: Duration, now: Instant) {
        self.offset = elapsed.min(self.duration);
        self.started = self
            .started
            .filter(|_| self.offset < self.duration)
            .map(|_| now);
        self.pending = None;
    }

    pub fn frame_at(&self, now: Instant) -> GlassTimelineFrame {
        let elapsed = self.position(now);
        let finished = elapsed == self.duration;
        let playing = self.started.is_some() && !finished;
        let next_tick = self.interval.filter(|_| playing).map(|interval| {
            let nanos = (elapsed - self.offset).as_nanos() % interval.as_nanos();
            let remainder = Duration::new(
                (nanos / 1_000_000_000) as u64,
                (nanos % 1_000_000_000) as u32,
            );
            (interval - remainder).min(self.duration - elapsed)
        });
        GlassTimelineFrame {
            elapsed,
            playing,
            finished,
            next_tick,
        }
    }

    /// Automatic movement settles at the end under Reduce Motion. Explicit
    /// paused seeks still work. Pass true to reduce motion within this view.
    pub fn tick(&mut self, reduce: bool, w: &mut Window, cx: &mut App) -> GlassTimelineFrame {
        let now = Instant::now();
        if self.started.is_some() && (reduce || reduced_motion(cx)) {
            self.seek(self.duration, now);
        }
        let frame = self.frame_at(now);
        if !frame.playing {
            self.pause(now);
        } else if let Some(delay) = frame.next_tick {
            // Bound long sleeps to a representable Instant.
            let deadline = now + delay.min(Duration::from_secs(86400));
            crate::progress_timer::sleep_until(&mut self.pending, deadline, w, cx);
        } else {
            w.request_animation_frame();
        }
        frame
    }
}

/// Nonempty sequence of timed phases. At an exact boundary the next phase
/// owns the frame. After completion the last phase remains selected.
pub struct GlassPhaseAnimator<T> {
    phases: Vec<(Duration, T)>,
}

impl<T> GlassPhaseAnimator<T> {
    pub fn new(value: T, duration: Duration) -> Self {
        Self {
            phases: vec![(duration, value)],
        }
    }

    pub fn then(mut self, value: T, duration: Duration) -> Self {
        self.phases
            .push((self.duration().saturating_add(duration), value));
        self
    }

    pub fn duration(&self) -> Duration {
        self.phases.last().unwrap().0
    }

    /// Returns the current phase and the fraction spent in it. Zero-length
    /// phases are instantaneous, including a final resting phase.
    pub fn sample(&self, elapsed: Duration) -> (&T, f32) {
        let i = self.phases.partition_point(|(end, _)| *end <= elapsed);
        if i == self.phases.len() {
            return (&self.phases.last().unwrap().1, 1.);
        }
        let start = if i == 0 {
            Duration::ZERO
        } else {
            self.phases[i - 1].0
        };
        let (end, value) = &self.phases[i];
        (value, (elapsed - start).div_duration_f32(*end - start))
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum GlassInterpolation {
    /// Keep the previous value up to the segment boundary.
    Hold,
    Linear,
    /// Cubic easing with zero velocity at both ends.
    Smooth,
}

/// One or more synchronized scalar values. Separate tracks may have different
/// key times and share a single timeline sample. Values are never extrapolated.
#[derive(Clone)]
pub struct GlassKeyframeAnimator<const N: usize> {
    initial: [f32; N],
    keys: Vec<(Duration, [f32; N], GlassInterpolation)>,
}

impl<const N: usize> GlassKeyframeAnimator<N> {
    pub fn new(initial: [f32; N]) -> Self {
        Self {
            initial,
            keys: vec![],
        }
    }

    pub fn then(mut self, value: [f32; N], duration: Duration, curve: GlassInterpolation) -> Self {
        self.keys
            .push((self.duration().saturating_add(duration), value, curve));
        self
    }

    pub fn duration(&self) -> Duration {
        self.keys.last().map_or(Duration::ZERO, |key| key.0)
    }

    pub fn sample(&self, elapsed: Duration) -> [f32; N] {
        let i = self.keys.partition_point(|key| key.0 <= elapsed);
        let (start, from) = if i == 0 {
            (Duration::ZERO, self.initial)
        } else {
            (self.keys[i - 1].0, self.keys[i - 1].1)
        };
        let Some(&(end, to, curve)) = self.keys.get(i) else {
            return from;
        };
        let t = (elapsed - start).div_duration_f64(end - start);
        let t = match curve {
            GlassInterpolation::Hold => return from,
            GlassInterpolation::Linear => t,
            GlassInterpolation::Smooth => t * t * (3. - 2. * t),
        };
        std::array::from_fn(|j| ((1. - t) * from[j] as f64 + t * to[j] as f64) as f32)
    }

    /// Interrupt this track without a positional jump. Sample the returned
    /// track from time zero, for example after restarting its timeline.
    pub fn retarget(
        &self,
        elapsed: Duration,
        to: [f32; N],
        duration: Duration,
        curve: GlassInterpolation,
    ) -> Self {
        Self::new(self.sample(elapsed)).then(to, duration, curve)
    }
}

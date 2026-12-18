//! Timer progress is anchored to the host's interval, never to a render count.
use gpui::{App, Task, Window};
use std::time::{Duration, Instant};

#[derive(Clone, Copy)]
pub(crate) struct Timer {
    pub start: Instant,
    pub end: Instant,
    pub down: bool,
    pub reduced: bool,
}

#[derive(Debug, PartialEq, Clone, Copy)]
pub(crate) enum Wake {
    SleepUntil(Instant),
    Frame,
    Done,
}

impl Timer {
    pub fn sample(self, now: Instant, reduced: bool) -> (f64, Wake) {
        let value = |fraction: f64| if self.down { 1. - fraction } else { fraction };
        if now < self.start {
            return (value(0.), Wake::SleepUntil(self.start));
        }
        let duration = self.end.duration_since(self.start).as_secs_f64();
        if duration == 0. {
            return (value(1.), Wake::Done);
        }
        let elapsed = now.duration_since(self.start).as_secs_f64();
        // The native bar samples twice per second and eases to each sample.
        // Use equal shorter steps when the interval ends between ticks.
        let ticks = (duration * 2.).ceil();
        let step = duration / ticks;
        let position = elapsed / step;
        let whole = position.floor();
        if self.reduced || reduced {
            if now >= self.end {
                return (value(1.), Wake::Done);
            }
            let next = self.start + Duration::from_secs_f64((whole + 1.) * step);
            return (value(whole / ticks), Wake::SleepUntil(next.min(self.end)));
        }
        if position >= ticks + 1. {
            return (value(1.), Wake::Done);
        }
        if whole == 0. {
            return (
                value(0.),
                Wake::SleepUntil(self.start + Duration::from_secs_f64(step)),
            );
        }
        let t = position.fract();
        let eased = t * t * (3. - 2. * t);
        let fraction = (whole - 1. + eased) / ticks;
        // Slow timers should not render at display rate for hours.
        let wake = if duration > 60. {
            Wake::SleepUntil(now + Duration::from_secs_f64((duration / 3000.).min(0.25)))
        } else {
            Wake::Frame
        };
        (value(fraction), wake)
    }
}

impl Wake {
    pub fn schedule(self, w: &mut Window, cx: &mut App) {
        let Self::SleepUntil(at) = self else {
            if self == Self::Frame {
                w.request_animation_frame();
            }
            return;
        };
        // Repainting the same interval keeps the existing wake. Replacing the
        // control drops the task. No callback owns or changes a progress value.
        let pending = w.use_keyed_state("progress-wake", cx, |_, _| None::<(Instant, Task<()>)>);
        pending.update(cx, |state, cx| sleep_until(state, at, w, cx));
    }
}

pub(crate) fn sleep_until(
    pending: &mut Option<(Instant, Task<()>)>,
    at: Instant,
    w: &mut Window,
    cx: &mut App,
) {
    if pending
        .as_ref()
        .is_some_and(|(deadline, _)| *deadline <= at && *deadline > Instant::now())
    {
        return;
    }
    let view = w.current_view();
    let task = w.spawn(cx, async move |cx| {
        // A platform timer can wake just before the monotonic deadline.
        // An early repaint would keep this same (already completed) task
        // and leave a stepped, otherwise idle indicator asleep forever.
        while let Some(remaining) = at.checked_duration_since(Instant::now()) {
            cx.background_executor()
                .timer(remaining.max(Duration::from_millis(1)))
                .await;
        }
        let _ = cx.update(|_, cx| cx.notify(view));
    });
    *pending = Some((at, task));
}

#[cfg(test)]
mod tests {
    use super::*;
    fn timer() -> Timer {
        let start = Instant::now() + Duration::from_secs(1);
        Timer {
            start,
            end: start + Duration::from_secs(2),
            down: false,
            reduced: false,
        }
    }

    #[test]
    fn native_ticks_mirror_and_finish_without_more_frames() {
        let timer = timer();
        let down = Timer {
            down: true,
            ..timer
        };
        assert_eq!(
            timer.sample(Instant::now(), false),
            (0., Wake::SleepUntil(timer.start))
        );
        for (ms, amount) in [
            (0, 0.),
            (500, 0.),
            (750, 0.125),
            (1000, 0.25),
            (1500, 0.5),
            (2000, 0.75),
            (2500, 1.),
            (9000, 1.),
        ] {
            let at = timer.start + Duration::from_millis(ms);
            assert_eq!(timer.sample(at, false).0, amount);
            assert_eq!(down.sample(at, false).0, 1. - amount);
            assert_eq!(timer.sample(at, false).1 == Wake::Done, ms >= 2500);
        }
    }

    #[test]
    fn reduced_and_future_timers_sleep_and_skip_missed_ticks() {
        let t = timer();
        let sample = t.start + Duration::from_millis(1777);
        assert_eq!(t.sample(sample, true), (0.75, Wake::SleepUntil(t.end)));
        assert_eq!(
            Timer { reduced: true, ..t }.sample(sample, false),
            t.sample(sample, true)
        );
        assert_eq!(t.sample(t.end, true), (1., Wake::Done));
        let zero = Timer { end: t.start, ..t };
        assert_eq!(zero.sample(t.start, false), (1., Wake::Done));
        let long = Timer {
            end: t.start + Duration::from_secs(3600),
            ..t
        };
        assert!(matches!(long.sample(sample, false).1, Wake::SleepUntil(_)));
    }
}

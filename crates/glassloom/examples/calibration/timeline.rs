//! Match the two capture clocks at each input command. Only time is interpolated.
//! The recorded pictures are held until the next actual presentation.
use glassloom::{GlassSliderThumb, GlassSliderThumbFrame, gpui::px};
use serde::Deserialize;
use std::{
    fs,
    path::Path,
    time::{Duration, Instant},
};

#[derive(Deserialize)]
struct Event {
    name: String,
    from: f32,
    to: f32,
    times: Vec<f64>,
    end: f64,
}

#[derive(Deserialize)]
struct Timeline {
    dark: bool,
    scale: u32,
    key: bool,
    #[serde(rename = "reduceMotion")]
    reduced: bool,
    #[serde(rename = "reduceTransparency")]
    opaque: bool,
    #[serde(rename = "increaseContrast")]
    contrast: bool,
    os: String,
    frames_ms: Vec<f64>,
    events: Vec<Event>,
}

// From reference/interaction/SliderReplay.swift. Positions are logical window
// coordinates. The 200 pt capture is centered on x = 180.
const PHASES: [(&str, &str, f32, usize); 10] = [
    ("rest", "Rest", 180., 1),
    ("lift", "Lift", 180., 1),
    ("slow", "Slow drag", 240., 12),
    ("fast", "Fast drag", 120., 12),
    ("out", "Outward", 216., 8),
    ("back", "Reversal", 144., 6),
    ("release", "Release", 144., 1),
    ("relift", "Lift again", 144., 1),
    ("return", "Return", 180., 6),
    ("drop", "Drop", 180., 1),
];

impl Timeline {
    fn read(dir: &Path, dark: bool) -> Result<Self, String> {
        let path = dir.join("timeline.json");
        let bytes = fs::read(&path).map_err(|e| format!("{}: {e}", path.display()))?;
        let timeline: Self = serde_json::from_slice(&bytes).map_err(|e| e.to_string())?;
        timeline.validate(dark)?;
        Ok(timeline)
    }

    fn validate(&self, dark: bool) -> Result<(), String> {
        if self.dark != dark
            || self.scale != 2
            || !self.key
            || self.reduced
            || self.opaque
            || self.contrast
        {
            return Err("Expected an active standard 2× slider capture in this appearance".into());
        }
        if self.events.len() != PHASES.len()
            || self.frames_ms.first().is_none_or(|&t| t > 0.)
            || self.frames_ms.windows(2).any(|pair| pair[0] >= pair[1])
        {
            return Err("Missing phases or invalid presentation order".into());
        }
        let (mut end, mut x) = (0., 180.);
        for (e, (name, _, to, count)) in self.events.iter().zip(PHASES) {
            if e.name != name
                || e.from != x
                || e.to != to
                || e.times.len() != count
                || e.times[0] < end
                || e.times.windows(2).any(|p| p[0] >= p[1])
                || e.times[count - 1] >= e.end
                || e.end > 60_000.
            {
                return Err(format!("Invalid slider event sequence at {name}"));
            }
            end = e.end;
            x = to;
        }
        Ok(())
    }

    fn index(&self, ms: f64) -> usize {
        self.frames_ms
            .partition_point(|&t| t <= ms)
            .saturating_sub(1)
    }

    fn phase(&self, ms: f64) -> usize {
        self.events
            .partition_point(|e| e.times[0] <= ms)
            .saturating_sub(1)
    }

    fn duration(&self) -> f64 {
        self.events.last().unwrap().end
    }

    fn aligned(&self, target: &Self, ms: f64) -> f64 {
        // Both runs have completed when the transport reaches the end.
        // Their final settled holds differ slightly in length.
        if ms >= self.duration() {
            return target.duration();
        }
        let phase = self.phase(ms);
        let a = &self.events[phase].times;
        let b = &target.events[phase].times;
        let i = a.partition_point(|&t| t <= ms).saturating_sub(1);
        if i + 1 < a.len() {
            let fraction = (ms - a[i]) / (a[i + 1] - a[i]);
            b[i] + fraction * (b[i + 1] - b[i])
        } else {
            // Preserve real milliseconds during lift, recoil and release. A
            // shorter hold in the other run must never show the next input.
            let limit = target
                .events
                .get(phase + 1)
                .map_or_else(|| target.duration(), |event| event.times[0].next_down());
            (b[i] + (ms - a[i]).max(0.)).min(limit)
        }
    }
}

struct Command {
    ms: f64,
    offset: f32,
    thumb: GlassSliderThumb,
}

pub(super) struct Replay {
    native: Timeline,
    recorded: Timeline,
    origin: Instant,
    commands: Vec<Command>,
}

pub(super) struct Sample {
    pub native: usize,
    pub recorded: usize,
    pub phase: &'static str,
    pub offset: f32,
    pub frame: GlassSliderThumbFrame,
}

fn duration(ms: f64) -> Duration {
    Duration::from_secs_f64(ms / 1000.)
}

impl Replay {
    pub fn load(root: &Path, dark: bool) -> Result<Self, String> {
        let native = Timeline::read(&root.join("swiftui"), dark)?;
        let recorded = Timeline::read(&root.join("gpui"), dark)?;
        if native.os != recorded.os {
            return Err("Mismatched macOS recordings".into());
        }
        // Checkpoint the real input state after each event. Sampling is a
        // binary search and a pure geometry calculation, even on reverse seeks.
        let origin = Instant::now();
        let mut thumb = GlassSliderThumb::default();
        let mut commands = vec![];
        for e in &native.events {
            for (step, &ms) in e.times.iter().enumerate() {
                let at = origin + duration(ms);
                let x = e.from + (e.to - e.from) * (step + 1) as f32 / e.times.len() as f32;
                match e.name.as_str() {
                    "rest" => (),
                    "lift" | "relift" => thumb.press_at(px(x), at),
                    "release" | "drop" => thumb.release_at(at),
                    _ => thumb.move_at(px(x), at),
                }
                commands.push(Command {
                    ms,
                    offset: x - 180.,
                    thumb,
                });
            }
        }
        Ok(Self {
            native,
            recorded,
            origin,
            commands,
        })
    }

    pub fn counts(&self) -> (usize, usize) {
        (self.native.frames_ms.len(), self.recorded.frames_ms.len())
    }

    pub fn duration(&self) -> f64 {
        self.native.duration()
    }

    pub fn phases(&self) -> impl Iterator<Item = (&'static str, f64)> + '_ {
        PHASES
            .into_iter()
            .zip(&self.native.events)
            .map(|((_, label, _, _), e)| (label, e.times[0]))
    }

    pub fn adjacent(&self, ms: f64, forward: bool) -> f64 {
        let times = &self.native.frames_ms;
        if forward {
            times
                .get(times.partition_point(|&t| t <= ms))
                .copied()
                .unwrap_or_else(|| self.duration())
        } else {
            times[times.partition_point(|&t| t < ms).saturating_sub(1)].max(0.)
        }
    }

    pub fn sample(&self, ms: f64) -> Sample {
        let ms = ms.clamp(0., self.duration());
        let i = self
            .commands
            .partition_point(|c| c.ms <= ms)
            .saturating_sub(1);
        let command = &self.commands[i];
        Sample {
            native: self.native.index(ms),
            recorded: self.recorded.index(self.native.aligned(&self.recorded, ms)),
            phase: PHASES[self.native.phase(ms)].1,
            offset: command.offset,
            frame: command.thumb.sample_at(self.origin + duration(ms), false),
        }
    }
}

#[derive(Default)]
pub(super) struct Clock {
    pub ms: f64,
    pub speed: usize,
    last: Option<Instant>,
}

impl Clock {
    pub fn playing(&self) -> bool {
        self.last.is_some()
    }

    pub fn seek(&mut self, ms: f64) {
        self.ms = ms;
        self.last = None;
    }

    pub fn toggle(&mut self, now: Instant, end: f64) {
        if self.playing() {
            self.tick(now, end);
            self.last = None;
        } else {
            if self.ms >= end {
                self.ms = 0.;
            }
            self.last = Some(now);
        }
    }

    pub fn tick(&mut self, now: Instant, end: f64) {
        if let Some(last) = self.last {
            let elapsed = now.saturating_duration_since(last).as_secs_f64();
            self.ms = (self.ms + elapsed * [250., 500., 1000.][self.speed]).min(end);
            self.last = (self.ms < end).then_some(now);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ROOT;
    use glassloom::GlassCalibration;

    fn replay(dark: bool) -> Replay {
        let path = Path::new(ROOT)
            .join("evidence/interaction/slider/motion")
            .join(if dark { "dark" } else { "light" });
        Replay::load(&path, dark).unwrap()
    }

    #[test]
    fn each_command_matches_the_other_clock_without_looking_ahead() {
        for dark in [false, true] {
            let replay = replay(dark);
            let (a, b) = (&replay.native, &replay.recorded);
            assert_ne!(a.frames_ms.len(), b.frames_ms.len());
            for (left, right) in a.events.iter().zip(&b.events) {
                for (&start, &matched) in left.times.iter().zip(&right.times) {
                    assert_eq!(a.aligned(b, start), matched);
                    let pair = replay.sample(start);
                    assert_eq!(pair.native, a.index(start));
                    assert_eq!(pair.recorded, b.index(matched));
                }
                assert_eq!(
                    a.phase(left.end.next_down()),
                    b.phase(a.aligned(b, left.end.next_down()))
                );
            }
            let mut previous = (0, 0);
            for ms in 0..=replay.duration().floor() as u32 {
                let ms = ms as f64;
                let pair = replay.sample(ms);
                assert!(pair.native >= previous.0 && pair.recorded >= previous.1);
                for (timeline, i, time) in
                    [(a, pair.native, ms), (b, pair.recorded, a.aligned(b, ms))]
                {
                    assert!(timeline.frames_ms[i] <= time);
                    assert!(timeline.frames_ms.get(i + 1).is_none_or(|&t| t > time));
                }
                previous = (pair.native, pair.recorded);
            }
            let end = replay.sample(replay.duration());
            assert_eq!((end.native + 1, end.recorded + 1), replay.counts());
        }
    }

    #[test]
    fn seeking_back_over_a_release_restores_the_same_input_history() {
        for dark in [false, true] {
            let replay = replay(dark);
            let profile = GlassCalibration::default();
            let phase = |name| replay.phases().find(|(label, _)| *label == name).unwrap().1;
            let turn = phase("Reversal");
            let fast = phase("Fast drag") + 160.;
            let first = replay.sample(fast);
            assert!(first.frame.size(&profile).width > px(27.));
            assert_eq!(replay.sample(turn - 1.).offset, 36.);
            assert_eq!(replay.sample(turn).offset, 24.);
            assert_eq!(
                replay
                    .sample(phase("Release") + 200.)
                    .frame
                    .size(&profile)
                    .width,
                px(20.)
            );
            assert_eq!(
                replay
                    .sample(phase("Lift again") + 200.)
                    .frame
                    .size(&profile)
                    .width,
                px(27.)
            );
            assert_eq!(replay.sample(replay.duration()).offset, 0.);
            let second = replay.sample(fast);
            assert_eq!(first.frame, second.frame);
            assert_eq!(first.offset, second.offset);
            let next = replay.adjacent(fast, true);
            assert_eq!(replay.sample(next).native, first.native + 1);
            assert_eq!(
                replay.sample(replay.adjacent(next, false)).native,
                first.native
            );
            assert_eq!(replay.adjacent(0., false), 0.);
            assert_eq!(replay.adjacent(replay.duration(), true), replay.duration());
        }
    }

    #[test]
    fn invalid_tracks_are_rejected_before_indexing() {
        let mut track = replay(false).native;
        assert!(track.validate(true).is_err());
        track.frames_ms[1] = track.frames_ms[0];
        assert!(track.validate(false).is_err());
        let mut track = replay(false).recorded;
        track.events[3].times.clear();
        assert!(track.validate(false).is_err());
    }

    #[test]
    fn clock_uses_elapsed_time_and_restarts_only_on_request() {
        let at = Instant::now();
        let mut clock = Clock::default();
        clock.toggle(at, 500.);
        clock.tick(at + duration(400.), 500.);
        assert_eq!(clock.ms, 100.);
        clock.speed = 1;
        clock.toggle(at + duration(500.), 500.);
        assert_eq!(clock.ms, 150.);
        clock.tick(at + duration(900.), 500.);
        assert_eq!(clock.ms, 150.);
        clock.toggle(at + duration(1000.), 500.);
        clock.tick(at + duration(1800.), 500.);
        assert_eq!(clock.ms, 500.);
        assert!(!clock.playing());
        clock.toggle(at + duration(2000.), 500.);
        assert_eq!(clock.ms, 0.);
        assert!(clock.playing());
        clock.seek(240.);
        assert!(!clock.playing());
    }
}

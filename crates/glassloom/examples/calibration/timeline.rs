//! Match the two capture clocks at each input command. Only time is interpolated.
//! The recorded pictures are held until the next actual presentation.
use super::tracks::{self, Commands, Frame, Phase, Track, duration};
use super::{atlas::Atlas, stripes};
use serde::Deserialize;
use std::{fs, path::Path, time::Instant};

#[derive(Deserialize)]
struct Capture<E> {
    dark: bool,
    scale: u32,
    key: bool,
    #[serde(rename = "reduceMotion")]
    reduced: bool,
    #[serde(rename = "appReducedMotion", default)]
    app_reduced: bool,
    #[serde(rename = "reduceTransparency")]
    opaque: bool,
    #[serde(rename = "increaseContrast")]
    contrast: bool,
    os: String,
    frames_ms: Vec<f64>,
    events: Vec<E>,
}

struct Timeline {
    os: String,
    frames_ms: Vec<f64>,
    events: Vec<Phase>,
}

impl Timeline {
    fn read(
        dir: &Path,
        dark: bool,
        track: Track,
        origin: Instant,
    ) -> Result<(Self, Commands), String> {
        let path = dir.join("timeline.json");
        let bytes = fs::read(&path).map_err(|e| format!("{}: {e}", path.display()))?;
        Self::decode(&bytes, dark, track, origin).map_err(|e| format!("{}: {e}", path.display()))
    }

    fn decode(
        bytes: &[u8],
        dark: bool,
        track: Track,
        origin: Instant,
    ) -> Result<(Self, Commands), String> {
        let reduced = track == Track::ReducedSwitch;
        match track {
            Track::Stripes => Self::parse(bytes, dark, false, stripes::commands),
            Track::Slider => Self::parse(bytes, dark, reduced, |events, _| {
                tracks::slider(events, origin)
            }),
            Track::Switch | Track::ReducedSwitch => {
                Self::parse(bytes, dark, reduced, |events, _| {
                    tracks::switch(events, origin, reduced)
                })
            }
        }
    }

    fn parse<E: serde::de::DeserializeOwned>(
        bytes: &[u8],
        dark: bool,
        reduced: bool,
        build: impl FnOnce(Vec<E>, &[f64]) -> Result<(Vec<Phase>, Commands), String>,
    ) -> Result<(Self, Commands), String> {
        let capture: Capture<E> = serde_json::from_slice(bytes).map_err(|e| e.to_string())?;
        if capture.dark != dark
            || capture.scale != 2
            || !capture.key
            || capture.reduced != reduced
            || capture.app_reduced
            || capture.opaque
            || capture.contrast
        {
            return Err(
                "Expected an active 2× capture in the selected appearance and motion mode".into(),
            );
        }
        let (events, commands) = build(capture.events, &capture.frames_ms)?;
        let timeline = Self {
            os: capture.os,
            frames_ms: capture.frames_ms,
            events,
        };
        if timeline.frames_ms.first().is_none_or(|&t| t > 0.)
            || timeline.frames_ms.windows(2).any(|pair| pair[0] >= pair[1])
            || timeline
                .frames_ms
                .last()
                .is_some_and(|&t| t > timeline.duration())
        {
            return Err("Invalid presentation order or duration".into());
        }
        Ok((timeline, commands))
    }

    // For optics, synchronize by the *visible* position. Do not pair inputs
    // across the two windows when one of them is still showing a prior frame.
    fn register(&mut self, atlas: &Atlas) -> Result<(), String> {
        let mut times = stripes::presentations(
            atlas,
            &self.frames_ms,
            self.events
                .iter()
                .flat_map(|phase| phase.times.iter().copied()),
        )?
        .into_iter();
        for phase in &mut self.events {
            for time in &mut phase.times {
                *time = times.next().ok_or("Missing stripe presentation")?;
            }
        }
        for i in 1..self.events.len() {
            self.events[i - 1].end = self.events[i].times[0];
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

    fn hold_limit(&self, phase: usize) -> f64 {
        self.events
            .get(phase + 1)
            .map_or_else(|| self.duration(), |event| event.times[0].next_down())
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
            // Rounding at the end of a hold must not advance one window early.
            (b[i] + fraction * (b[i + 1] - b[i])).min(b[i + 1].next_down())
        } else {
            // Preserve real milliseconds during lift, recoil and release. A
            // shorter hold in the other run must never show the next input.
            (b[i] + (ms - a[i]).max(0.)).min(target.hold_limit(phase))
        }
    }
}

// Switch recordings have one input per phase. Save the time since that input
// when changing motion preferences, even while new pictures are loading.
pub(super) struct SwitchPosition {
    phase: usize,
    elapsed: f64,
    finished: bool,
}

pub(super) struct Replay {
    native: Timeline,
    recorded: Timeline,
    origin: Instant,
    commands: Commands,
}

pub(super) struct Sample {
    pub native: usize,
    pub recorded: usize,
    pub phase: &'static str,
    pub frame: Frame,
}

impl Replay {
    pub fn load(root: &Path, dark: bool, track: Track) -> Result<Self, String> {
        let origin = Instant::now();
        let (native, commands) = Timeline::read(&root.join("swiftui"), dark, track, origin)?;
        let (recorded, _) = Timeline::read(&root.join("gpui"), dark, track, origin)?;
        if native.os != recorded.os {
            return Err("Mismatched macOS recordings".into());
        }
        Ok(Self {
            native,
            recorded,
            origin,
            commands,
        })
    }

    pub fn register_stripes(&mut self, native: &Atlas, recorded: &Atlas) -> Result<(), String> {
        self.native.register(native)?;
        self.recorded.register(recorded)?;
        for ((ms, _), visible) in self
            .commands
            .iter_mut()
            .zip(self.native.events.iter().flat_map(|e| &e.times))
        {
            *ms = *visible;
        }
        Ok(())
    }

    pub fn switch_position(&self, ms: f64) -> SwitchPosition {
        let phase = self.native.phase(ms);
        SwitchPosition {
            phase,
            elapsed: ms - self.native.events[phase].times[0],
            finished: ms >= self.duration(),
        }
    }

    pub fn switch_time(&self, position: &SwitchPosition) -> f64 {
        if position.finished {
            return self.duration();
        }
        if position.elapsed < 0. {
            return 0.;
        }
        (self.native.events[position.phase].times[0] + position.elapsed)
            .min(self.native.hold_limit(position.phase))
    }

    pub fn counts(&self) -> (usize, usize) {
        (self.native.frames_ms.len(), self.recorded.frames_ms.len())
    }

    pub fn duration(&self) -> f64 {
        self.native.duration()
    }

    pub fn phases(&self) -> impl Iterator<Item = (&'static str, f64)> + '_ {
        self.native.events.iter().map(|e| (e.label, e.times[0]))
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
            .partition_point(|(time, _)| *time <= ms)
            .saturating_sub(1);
        let (_, command) = &self.commands[i];
        Sample {
            native: self.native.index(ms),
            recorded: self.recorded.index(self.native.aligned(&self.recorded, ms)),
            phase: self.native.events[self.native.phase(ms)].label,
            frame: command.sample(self.origin + duration(ms)),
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
    use glassloom::{GlassCalibration, GlassSliderThumbFrame, gpui::px};

    fn replay(dark: bool, track: Track) -> Replay {
        Replay::load(&track.root(dark), dark, track).unwrap()
    }

    fn slider(sample: Sample) -> (GlassSliderThumbFrame, f32) {
        let Frame::Slider(frame, offset) = sample.frame else {
            panic!()
        };
        (frame, offset)
    }

    #[test]
    fn each_command_matches_the_other_clock_without_looking_ahead() {
        for dark in [false, true] {
            for track in [Track::Slider, Track::Switch, Track::ReducedSwitch] {
                let replay = replay(dark, track);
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
    }

    #[test]
    fn seeking_back_over_a_release_restores_the_same_input_history() {
        for dark in [false, true] {
            let replay = replay(dark, Track::Slider);
            let profile = GlassCalibration::default();
            let phase = |name| replay.phases().find(|(label, _)| *label == name).unwrap().1;
            let turn = phase("Reversal");
            let fast = phase("Fast drag") + 160.;
            let first = replay.sample(fast);
            let width = |ms| slider(replay.sample(ms)).0.size(&profile).width;
            assert!(width(fast) > px(27.));
            assert_eq!(slider(replay.sample(turn - 1.)).1, 36.);
            assert_eq!(slider(replay.sample(turn)).1, 24.);
            assert_eq!(width(phase("Release") + 200.), px(20.));
            assert_eq!(width(phase("Lift again") + 200.), px(27.));
            assert_eq!(slider(replay.sample(replay.duration())).1, 0.);
            assert_eq!(first.frame, replay.sample(fast).frame);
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
    fn switch_turns_keep_the_host_value_until_release() {
        for dark in [false, true] {
            for track in [Track::Switch, Track::ReducedSwitch] {
                let replay = replay(dark, track);
                let at = |ms| {
                    let Frame::Switch(thumb, value) = replay.sample(ms).frame else {
                        panic!()
                    };
                    (
                        thumb.offset(),
                        thumb.size(&GlassCalibration::default()).width,
                        value,
                    )
                };
                let phase = |name| replay.phases().find(|(label, _)| *label == name).unwrap().1;
                for label in ["Turn · 90 ms", "Turn · 150 ms", "Turn · 230 ms"] {
                    let ms = phase(label);
                    let turn = at(ms);
                    assert!(!turn.2 && turn.0 > px(-9.));
                    assert_eq!(turn.1 == px(32.), track == Track::ReducedSwitch);
                    assert_eq!(at(ms + 700.).0, px(-9.));
                    assert_eq!(turn, at(ms));
                }
                let on = phase("Release on");
                assert!(!at(on - 1.).2);
                assert!(at(on).2 && at(on).0 < px(9.));
                assert_eq!(at(on + 650.), (px(9.), px(32.), true));
                let off = phase("Release off");
                assert!(at(off - 1.).2);
                assert!(!at(off).2 && at(off).0 > px(-9.));
                assert_eq!(at(replay.duration()), (px(-9.), px(32.), false));
            }
        }
    }

    #[test]
    fn preference_changes_preserve_elapsed_time_and_never_skip_a_turn() {
        let a = replay(false, Track::Switch);
        let b = replay(false, Track::ReducedSwitch);
        for (from, to) in [(&a, &b), (&b, &a)] {
            for (i, e) in from.native.events.iter().enumerate() {
                let time = |ms| to.switch_time(&from.switch_position(ms));
                assert_eq!(time(e.times[0] + 45.), to.native.events[i].times[0] + 45.);
                assert_eq!(to.native.phase(time(e.end.next_down())), i);
            }
            assert_eq!(
                to.switch_time(&from.switch_position(from.duration())),
                to.duration()
            );
        }
    }

    #[test]
    fn invalid_tracks_are_rejected_before_indexing() {
        use serde_json::{Value, json};
        for track in [Track::Slider, Track::Switch] {
            let bytes = fs::read(track.root(false).join("swiftui/timeline.json")).unwrap();
            let mut raw: Value = serde_json::from_slice(&bytes).unwrap();
            let invalid = |raw: &Value| {
                Timeline::decode(
                    &serde_json::to_vec(raw).unwrap(),
                    false,
                    track,
                    Instant::now(),
                )
                .is_err()
            };
            assert!(Timeline::decode(&bytes, true, track, Instant::now()).is_err());
            assert!(!invalid(&raw));
            let mut bad = raw.clone();
            bad["frames_ms"][1] = bad["frames_ms"][0].clone();
            assert!(invalid(&bad));
            bad = raw.clone();
            bad["reduceMotion"] = json!(true);
            assert!(invalid(&bad));
            match track {
                Track::Slider => raw["events"][3]["times"] = json!([]),
                _ => raw["events"][3]["value"] = json!(1),
            }
            assert!(invalid(&raw));
        }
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

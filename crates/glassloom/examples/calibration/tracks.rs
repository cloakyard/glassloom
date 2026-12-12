//! Translate the Mac fixture formats into timestamped input checkpoints.
//! Playback and frame selection only depend on the phase labels and times.
use glassloom::{
    GlassSliderThumb, GlassSliderThumbFrame, GlassSwitchFrame, GlassSwitchMotion, GlassSwitchThumb,
    gpui::px,
};
use serde::Deserialize;
use std::{
    path::PathBuf,
    time::{Duration, Instant},
};

#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) enum Track {
    Slider,
    Switch,
    ReducedSwitch,
    Stripes,
}

impl Track {
    pub fn is_switch(self) -> bool {
        matches!(self, Self::Switch | Self::ReducedSwitch)
    }

    pub fn root(self, dark: bool) -> PathBuf {
        let folder = match self {
            Self::Slider => "slider/motion",
            Self::Stripes => "refraction/scroll-repeat",
            Self::Switch => "switch/interruptions/standard",
            Self::ReducedSwitch => "switch/interruptions/reduced",
        };
        PathBuf::from(super::ROOT)
            .join("evidence/interaction")
            .join(folder)
            .join(if dark { "dark" } else { "light" })
    }
}

pub(super) struct Phase {
    pub label: &'static str,
    pub times: Vec<f64>,
    pub end: f64,
}

pub(super) enum Checkpoint {
    Slider(GlassSliderThumb, f32),
    Switch(GlassSwitchThumb, bool),
    Stripes(usize),
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) enum Frame {
    Slider(GlassSliderThumbFrame, f32),
    Switch(GlassSwitchFrame, bool),
    Stripes(usize),
}

impl Checkpoint {
    pub fn sample(&self, now: Instant) -> Frame {
        match self {
            Self::Slider(thumb, x) => Frame::Slider(thumb.sample_at(now, false), *x),
            Self::Switch(thumb, checked) => Frame::Switch(thumb.sample_at(now), *checked),
            Self::Stripes(step) => Frame::Stripes(*step),
        }
    }
}

#[derive(Deserialize)]
pub(super) struct SliderEvent {
    name: String,
    from: f32,
    to: f32,
    times: Vec<f64>,
    end: f64,
}

#[derive(Deserialize)]
pub(super) struct SwitchEvent {
    name: String,
    ms: f64,
    end: f64,
    changes: u8,
    value: u8,
}

// From SliderReplay.swift. Positions are logical window coordinates.
const SLIDER: [(&str, &str, f32, usize); 10] = [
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

// SwitchReplay.swift records the host value at the end of each phase. Only
// the final two releases change it. Never infer the drag side from this value.
#[derive(Clone, Copy)]
enum Input {
    Rest,
    Press,
    Drag(bool),
    Release(bool),
}

const SWITCH: [(&str, &str, Input); 15] = {
    use Input::*;
    [
        ("off", "Off", Rest),
        ("lift", "Lift", Press),
        ("out-90", "Out · 90 ms", Drag(true)),
        ("back-90", "Turn · 90 ms", Drag(false)),
        ("out-150", "Out · 150 ms", Drag(true)),
        ("back-150", "Turn · 150 ms", Drag(false)),
        ("out-230", "Out · 230 ms", Drag(true)),
        ("back-230", "Turn · 230 ms", Drag(false)),
        ("cancel", "Cancel", Release(false)),
        ("lift-again", "Lift again", Press),
        ("start-on", "Drag on", Drag(true)),
        ("release-on", "Release on", Release(true)),
        ("lift-on", "Lift on", Press),
        ("start-off", "Drag off", Drag(false)),
        ("release-off", "Release off", Release(false)),
    ]
};

pub(super) type Commands = Vec<(f64, Checkpoint)>;

pub(super) fn duration(ms: f64) -> Duration {
    Duration::from_secs_f64(ms / 1000.)
}

fn validate_times(times: &[f64], previous: f64, end: f64) -> bool {
    times.first().is_some_and(|&ms| ms >= previous)
        && times.windows(2).all(|p| p[0] < p[1])
        && times.last().is_some_and(|&ms| ms < end)
        && end <= 60_000.
}

pub(super) fn slider(
    events: Vec<SliderEvent>,
    origin: Instant,
) -> Result<(Vec<Phase>, Commands), String> {
    if events.len() != SLIDER.len() {
        return Err("Missing slider phases".into());
    }
    let mut thumb = GlassSliderThumb::default();
    let (mut previous, mut x) = (0., 180.);
    let mut phases = vec![];
    let mut commands = vec![];
    for (e, (name, label, to, count)) in events.into_iter().zip(SLIDER) {
        if e.name != name
            || e.from != x
            || e.to != to
            || e.times.len() != count
            || !validate_times(&e.times, previous, e.end)
        {
            return Err(format!("Invalid slider event sequence at {name}"));
        }
        for (i, &ms) in e.times.iter().enumerate() {
            let at = origin + duration(ms);
            let pos = x + (to - x) * (i + 1) as f32 / count as f32;
            match name {
                "rest" => (),
                "lift" | "relift" => thumb.press_at(px(pos), at),
                "release" | "drop" => thumb.release_at(at),
                _ => thumb.move_at(px(pos), at),
            }
            commands.push((ms, Checkpoint::Slider(thumb, pos - 180.)));
        }
        phases.push(Phase {
            label,
            times: e.times,
            end: e.end,
        });
        previous = e.end;
        x = to;
    }
    Ok((phases, commands))
}

pub(super) fn switch(
    events: Vec<SwitchEvent>,
    origin: Instant,
    reduced: bool,
) -> Result<(Vec<Phase>, Commands), String> {
    if events.len() != SWITCH.len() {
        return Err("Missing switch phases".into());
    }
    let mut thumb = GlassSwitchThumb::new(false, origin);
    let mode = if reduced {
        GlassSwitchMotion::Slide
    } else {
        GlassSwitchMotion::Glass
    };
    let (mut checked, mut changes, mut previous) = (false, 0, 0.);
    let mut phases = vec![];
    let mut commands = vec![];
    for (e, (name, label, input)) in events.into_iter().zip(SWITCH) {
        if e.name != name || !validate_times(&[e.ms], previous, e.end) {
            return Err(format!("Invalid switch event sequence at {name}"));
        }
        let at = origin + duration(e.ms);
        match input {
            Input::Rest => (),
            Input::Press => thumb.press_at(checked, at, mode),
            Input::Drag(right) => thumb.drag_at(right, at, mode),
            Input::Release(value) => {
                thumb.release_at(value, at, mode);
                changes += u8::from(checked != value);
                checked = value;
            }
        }
        if e.value != u8::from(checked) || e.changes != changes {
            return Err(format!("Unexpected switch host value at {name}"));
        }
        phases.push(Phase {
            label,
            times: vec![e.ms],
            end: e.end,
        });
        commands.push((e.ms, Checkpoint::Switch(thumb, checked)));
        previous = e.end;
    }
    Ok((phases, commands))
}

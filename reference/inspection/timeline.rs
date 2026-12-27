//! Controlled slider with a 252 pt thumb travel. Contact time is synthetic.
//! The frame queue and the release spring still use the native display clock.
use super::{Action, Contact, Control, Input, Viewer, viewer};
use glassloom::{
    GlassSlider,
    gpui::{self, App, Window, div, prelude::*, px},
};
use serde_json::json;
use std::time::Instant;

pub(super) struct Timeline {
    precise: bool,
    stepped: bool,
    reduced: bool,
    edits: Vec<bool>,
    pub(super) rail_pt: u16,
    lifted: Option<Instant>,
    settled_at_glide: bool,
    glide_ms: Option<f64>,
}

impl Timeline {
    pub(super) fn new(scenario: &str) -> Self {
        Self {
            precise: scenario == "precise",
            stepped: scenario == "stepped",
            reduced: scenario == "reduced",
            edits: Vec::new(),
            rail_pt: 252,
            lifted: None,
            settled_at_glide: false,
            glide_ms: None,
        }
    }

    pub(super) fn render(
        &self,
        value: f64,
        host: gpui::WeakEntity<Viewer>,
        change: impl Fn(Control, &mut App) + 'static,
    ) -> gpui::Div {
        let mut slider =
            GlassSlider::new("timeline", "Timeline", 0.0..=1.0, value, move |v, _, cx| {
                change(Control::Timeline(v), cx)
            })
            .touch_momentum(!self.precise)
            .reduce_motion(self.reduced)
            .on_editing_change(move |active, _, cx| {
                let _ = host.update(cx, |s, _| s.timeline.edits.push(active));
            });
        if self.stepped {
            slider = slider.step(0.1);
        }
        // Keep thumb travel constant across hosts with different cap insets.
        let inset = GlassSlider::thumb_center(Default::default(), 0.);
        div()
            .w(px(f32::from(self.rail_pt)) + inset * 2.)
            .child(slider)
    }
}

fn contact(id: u32, phase: Contact, x: u16, ms: u64, expect: &'static [&'static str]) -> Input {
    Input::Contact {
        id,
        phase,
        x,
        y: 100,
        timestamp_ms: Some(1000 + ms),
        expect,
    }
}

fn step(stage: &'static str, input: Input, value: f64, changes: usize) -> Action {
    Action {
        stage,
        input,
        expected: Control::Timeline(value),
        changes,
    }
}

pub(super) fn actions(scenario: &str) -> Vec<Action> {
    use Contact::*;
    use Input::{ArrowRight, Deactivate, Escape, Initial, Reactivate, SetPercent, WaitMs};
    let origin = if scenario == "rail" { 130 } else { 180 };
    let left = scenario.ends_with("-left");
    let slow = scenario.starts_with("slow-");
    let stepped = scenario == "stepped";
    let (x, end) = if left { (147, 137) } else { (213, 223) };
    let fraction = |x: u16| f64::from(f32::from(x - 54) / 252.);
    let mid = if stepped { 0.6 } else { fraction(x) };
    let lift = if stepped { 0.7 } else { fraction(end) };
    let at = if slow { 665 } else { 533 };
    let claim: &'static [&'static str] = &["drag-started", "drag-moved"];
    let mut steps = vec![
        step("initial", Initial, 0.5, 0),
        step("press", contact(1, Down, origin, 0, &["begin"]), 0.5, 0),
        step("drag", contact(1, Move, x, 500, claim), mid, 1),
        step("move", contact(1, Move, end, at, &["drag-moved"]), lift, 2),
    ];
    let mut last = lift;
    let mut changes = 2;
    if scenario == "cancel" {
        steps.push(step(
            "cancel",
            contact(1, Cancel, end, at, &["drag-cancelled"]),
            0.5,
            3,
        ));
        last = 0.5;
        changes = 3;
    } else if scenario == "return" {
        steps.extend([
            step(
                "reverse",
                contact(1, Move, 180, at + 33, &["drag-moved"]),
                0.5,
                3,
            ),
            step(
                "lift",
                contact(1, Up, 180, at + 33, &["drag-ended"]),
                0.5,
                3,
            ),
        ]);
        last = 0.5;
        changes = 3;
    } else {
        steps.push(step(
            "lift",
            contact(1, Up, end, at, &["drag-ended"]),
            lift,
            2,
        ));
        match scenario {
            "fast-right" | "fast-left" | "slow-right" | "slow-left" => {
                if !unsafe { crate::gpg_reduce_motion() } {
                    steps.push(step("glide", WaitMs(100), lift, 3));
                    // 10 pt in 33 ms projects 30 pt. Simultaneous lift
                    // subtracts the final 10 pt already applied on move.
                    if !slow {
                        last = if left { 0.25 } else { 0.75 };
                    }
                    changes = 4;
                }
            }
            "regrip" => {
                steps.extend([
                    step("regrip", contact(2, Down, end, 600, &["begin"]), lift, 2),
                    step("drag-again", contact(2, Move, 180, 690, claim), 0.5, 3),
                    step(
                        "abort",
                        contact(2, Cancel, 180, 700, &["drag-cancelled"]),
                        lift,
                        4,
                    ),
                ]);
                changes = 4;
            }
            "keyboard" => {
                last = lift + 0.01;
                changes = 3;
                steps.push(step("key", ArrowRight, last, changes));
            }
            "escape" => {
                if !unsafe { crate::gpg_reduce_motion() } {
                    last = 0.5;
                    changes = 3;
                }
                steps.push(step("escape", Escape, last, changes));
            }
            "correction" => {
                last = 0.25;
                steps.push(step("correct", SetPercent(25), last, changes));
            }
            "deactivate" => steps.extend([
                step("deactivate", Deactivate, lift, 2),
                step("reactivate", Reactivate, lift, 2),
            ]),
            "resize" => steps.push(step("resize", Input::Resize(180), lift, changes)),
            "precise" | "stepped" | "reduced" | "rail" => {}
            _ => panic!("unknown timeline scenario {scenario}"),
        }
    }
    steps.push(step("final", WaitMs(500), last, changes));
    steps
}

pub(super) fn advance(action: &Action, window: &mut Window, cx: &mut App) {
    if action.stage == "lift" {
        viewer(window).update(cx, |host, _| host.timeline.lifted = Some(Instant::now()));
    }
    if matches!(
        action.input,
        Input::WaitMs(_) | Input::SetPercent(_) | Input::Resize(_)
    ) {
        viewer(window).update(cx, |host, _| {
            let state = &mut host.timeline;
            if action.stage == "glide" {
                state.glide_ms = state.lifted.map(crate::millis);
            } else if state.glide_ms.is_some() {
                state.settled_at_glide = state.edits.len() == 2;
            }
        });
        // A host reset and the pending animation callback can arrive in the
        // same turn. The first paint must validate ownership and geometry.
        window.inspect_advance(cx);
    }
}

pub(super) fn verify(action: &Action, host: &Viewer, scenario: &str, frame: &mut crate::Frame) {
    let (Control::Timeline(expected), Control::Timeline(value)) = (action.expected, host.value)
    else {
        unreachable!()
    };
    let state = &host.timeline;
    let active = !(state.precise
        || state.stepped
        || state.reduced
        || frame.settings["reducedMotion"] == true
        || matches!(scenario, "return" | "rail"));
    let glide = action.stage == "glide";
    let elapsed = state.glide_ms.unwrap_or_default();
    // The clock is sampled before paint. At the duration boundary the paint
    // may land on either side, so use the callback pair to select the checks.
    let settled = if glide {
        let after_paint = crate::millis(state.lifted.unwrap());
        frame.state["glideObservedMs"] = json!(after_paint);
        elapsed >= 450. || (after_paint >= 449. && state.edits.len() == 2)
    } else {
        state.settled_at_glide
    };
    let slow = scenario.starts_with("slow-");
    let mut changes = action.changes;
    let mut edit_count = match action.stage {
        "initial" | "press" => 0,
        "drag" | "move" | "reverse" | "glide" => 1,
        "lift" if active => 1,
        "drag-again" => 3,
        "abort" | "final" if scenario == "regrip" => 4,
        _ => 2,
    };
    frame.state["railPt"] = json!(state.rail_pt);
    frame.state["changes"] = json!(host.changes);
    frame.state["edits"] = json!(state.edits);
    frame.state["value"] = json!(value);
    if glide {
        frame.state["glideMs"] = json!(state.glide_ms);
        let direction = if scenario.ends_with("-left") { -1. } else { 1. };
        let travel = direction * (value - expected) * 252.;
        let bound = if slow { 5. } else { 20.001 };
        frame.check(
            "travelPt",
            json!(true),
            json!(travel >= 0. && travel <= bound),
        );
        let moved = if settled {
            (travel - if slow { 0. } else { 20. }).abs() < 0.001
        } else {
            travel > 0. && travel < bound
        };
        frame.check("glideSample", json!(true), json!(moved));
    } else {
        // Fraction conversion on the rail uses f32. The projection uses f64.
        let rounded = |v: f64| (v * 1e6).round() / 1e6;
        frame.check("value", json!(rounded(expected)), json!(rounded(value)));
    }
    // A busy simulator host can miss the whole 450 ms glide. No duplicate
    // publication should occur if the first sample is already at rest.
    if settled {
        edit_count = 2;
        changes = if slow { 2 } else { 3 };
    }
    let edits: Vec<_> = (0..edit_count).map(|i| i % 2 == 0).collect();
    frame.check("edits", json!(edits), json!(state.edits));
    frame.check("changes", json!(changes), json!(host.changes));
}

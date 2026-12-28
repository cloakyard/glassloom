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
    pickup: bool,
    pub(super) disabled: bool,
    pub(super) reduced: bool,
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
            pickup: scenario.starts_with("pickup"),
            disabled: false,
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
            .touch_pickup(self.pickup)
            .disabled(self.disabled)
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
        focus_next: false,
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
    let takeover = scenario.strip_prefix("glide-");
    let left = scenario.ends_with("-left");
    let slow = scenario.starts_with("slow-");
    let stepped = scenario == "stepped";
    // Only the down coordinate differs. The resting cap spans [170, 190).
    // Lifting it must not change which contact owns the thumb.
    let (origin, x, end) = match scenario {
        "pickup-inside" => (189, 222, 232),
        "pickup-edge" => (190, 222, 232),
        "pickup" | "pickup-return" => (184, 217, 227),
        "rail" => (130, 213, 223),
        _ if left => (180, 147, 137),
        _ => (180, 213, 223),
    };
    let fraction = |x: u16| {
        if matches!(scenario, "pickup" | "pickup-return" | "pickup-inside") {
            0.5 + f64::from(x - origin - 10) / 252.
        } else {
            f64::from(f32::from(x - 54) / 252.)
        }
    };
    let mid = if stepped { 0.6 } else { fraction(x) };
    let lift = if stepped { 0.7 } else { fraction(end) };
    let at = if slow { 665 } else { 533 };
    let claim: &'static [&'static str] = &["drag-started", "drag-moved"];
    if scenario.ends_with("-disable-retry") {
        let drag = scenario == "touch-drag-disable-retry";
        let mut steps = vec![
            step("initial", Initial, 0.5, 0),
            step("press", contact(1, Down, 180, 0, &["begin"]), 0.5, 0),
            step("hold", WaitMs(215), 0.5, 0),
        ];
        if drag {
            steps.push(step("drag", contact(1, Move, 243, 300, claim), 0.75, 1));
        }
        let committed = if drag { 0.75 } else { 0.5 };
        let n = usize::from(drag);
        let late = if drag {
            contact(1, Up, 117, 350, &["drag-moved", "drag-ended"])
        } else {
            contact(1, Up, 180, 350, &["tap"])
        };
        let grip = if drag { 243 } else { 180 };
        steps.extend([
            step("disabled", Input::Disable, committed, n),
            step("restored", Input::Enable, committed, n),
            step("late-up", late, committed, n),
            step(
                "retry",
                contact(2, Down, grip, 500, &["begin"]),
                committed,
                n,
            ),
            step("drag-again", contact(2, Move, 117, 720, claim), 0.25, n + 1),
            step(
                "cancel",
                contact(2, Cancel, 117, 730, &["drag-cancelled"]),
                committed,
                n + 2,
            ),
            step("final", WaitMs(500), committed, n + 2),
        ]);
        return steps;
    }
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
    } else if matches!(scenario, "return" | "pickup-return") {
        steps.extend([
            step(
                "reverse",
                contact(1, Move, origin, at + 33, &["drag-moved"]),
                0.5,
                3,
            ),
            step(
                "lift",
                contact(1, Up, origin, at + 33, &["drag-ended"]),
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
        let motion = !unsafe { crate::gpg_reduce_motion() };
        let coasts = matches!(
            scenario,
            "fast-right" | "fast-left" | "slow-right" | "slow-left" | "pickup" | "pickup-inside"
        );
        if motion && (coasts || takeover.is_some()) {
            changes += 1;
            steps.push(step("glide", WaitMs(100), lift, changes));
        }
        let first_interrupt = steps.len();
        match takeover.unwrap_or(scenario) {
            _ if coasts => {
                if motion {
                    // 10 pt in 33 ms projects 30 pt. Simultaneous lift
                    // subtracts the final 10 pt already applied on move.
                    if !slow {
                        last = lift + (if left { -20. } else { 20. }) / 252.;
                    }
                    changes += 1;
                }
            }
            "regrip" => {
                let down = if takeover.is_some() { 700 } else { 600 };
                steps.extend([
                    step(
                        "regrip",
                        contact(2, Down, end, down, &["begin"]),
                        lift,
                        changes,
                    ),
                    step(
                        "drag-again",
                        contact(2, Move, 180, down + 90, claim),
                        0.5,
                        changes + 1,
                    ),
                    step(
                        "abort",
                        contact(2, Cancel, 180, down + 100, &["drag-cancelled"]),
                        lift,
                        changes + 2,
                    ),
                ]);
                changes += 2;
            }
            "keyboard" => {
                last = lift + 0.01;
                changes += 1;
                steps.push(step("key", ArrowRight, last, changes));
            }
            "escape" => {
                if motion {
                    last = 0.5;
                    changes += 1;
                }
                steps.push(step("escape", Escape, last, changes));
            }
            "correction" => {
                last = 0.25;
                steps.push(step("correct", SetPercent(25), last, changes));
            }
            "deactivate" => steps.extend([
                step("deactivate", Deactivate, lift, changes),
                step("reactivate", Reactivate, lift, changes),
            ]),
            "resize" => steps.push(step("resize", Input::Resize(180), lift, changes)),
            "disable" => steps.push(step("disable", Input::Disable, lift, changes)),
            "reduced" if takeover.is_some() => {
                steps.push(step("reduce", Input::ReduceMotion, lift, changes))
            }
            "precise" | "stepped" | "reduced" | "rail" | "pickup-edge" => {}
            _ => panic!("unknown timeline scenario {scenario}"),
        }
        if takeover.is_some() {
            // Give the outstanding callback another display opportunity
            // before continuing the new gesture or reactivating the window.
            let first = &steps[first_interrupt];
            let handoff = Action {
                stage: "handoff",
                input: WaitMs(16),
                expected: first.expected,
                changes: first.changes,
            };
            steps.insert(first_interrupt + 1, handoff);
        }
    }
    steps.push(step("final", WaitMs(500), last, changes));
    steps
}

impl Action {
    /// Resolve subsequent contacts and expected bindings from the displayed
    /// sample before dispatch. Later changes cannot move this reference point.
    pub fn follow_glide(&mut self, scenario: &str, prior: &[crate::Frame]) {
        let Some(kind) = scenario.strip_prefix("glide-") else {
            return;
        };
        let Some(sample) = prior.iter().find(|f| f.stage == "glide") else {
            return;
        };
        let value = sample.state["value"].as_f64().unwrap();
        if let Input::Contact {
            x,
            id: 2,
            phase: Contact::Down,
            ..
        } = &mut self.input
        {
            *x = (54. + 252. * value).round() as u16;
        }
        self.expected = match kind {
            "keyboard" => Control::Timeline(value + 0.01),
            "escape" | "correction" => self.expected,
            "regrip" if self.stage == "drag-again" => self.expected,
            _ => Control::Timeline(value),
        };
    }
}

pub(super) fn advance(action: &Action, window: &mut Window, cx: &mut App) {
    if action.stage == "lift" {
        viewer(window).update(cx, |host, _| host.timeline.lifted = Some(Instant::now()));
    }
    if matches!(
        action.input,
        Input::WaitMs(_)
            | Input::SetPercent(_)
            | Input::Resize(_)
            | Input::Disable
            | Input::ReduceMotion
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
        || matches!(
            scenario,
            "return" | "pickup-return" | "rail" | "pickup-edge"
        ));
    let takeover = scenario.starts_with("glide-");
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
        "abort" | "final" if matches!(scenario, "regrip" | "glide-regrip") => 4,
        _ => 2,
    };
    if scenario.ends_with("-disable-retry") {
        let completed = if scenario == "touch-drag-disable-retry" {
            2
        } else {
            0
        };
        edit_count = match action.stage {
            "initial" | "press" | "hold" => 0,
            "drag" => 1,
            "drag-again" => completed + 1,
            "cancel" | "final" => completed + 2,
            _ => completed,
        };
        frame.state["disabled"] = json!(state.disabled);
        frame.check(
            "disabled",
            json!(action.stage == "disabled"),
            json!(state.disabled),
        );
        if action.stage == "hold" && frame.settings["reducedTransparency"] == false {
            frame.check(
                "lifted",
                json!(1),
                json!(frame.state["lenses"].as_array().unwrap().len()),
            );
        }
    }
    frame.state["railPt"] = json!(state.rail_pt);
    frame.state["changes"] = json!(host.changes);
    frame.state["edits"] = json!(state.edits);
    frame.state["value"] = json!(value);
    if takeover {
        frame.state["disabled"] = json!(state.disabled);
        frame.state["reduceMotion"] = json!(state.reduced);
    }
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
        if takeover {
            frame.check("activeGlide", json!(true), json!(!settled && travel < 20.));
        }
    } else if takeover && state.glide_ms.is_some() {
        // An interrupted edit must keep the exact published binding.
        // An invisible rounding change can affect the next adjustment.
        frame.check("value", json!(expected), json!(value));
    } else {
        // Fraction conversion on the rail uses f32. The projection uses f64.
        let rounded = |v: f64| (v * 1e6).round() / 1e6;
        frame.check("value", json!(rounded(expected)), json!(rounded(value)));
    }
    // A busy simulator host can miss the whole 450 ms glide. No duplicate
    // publication should occur if the first sample is already at rest.
    if settled && !takeover {
        edit_count = 2;
        changes = if slow { 2 } else { 3 };
    }
    let edits: Vec<_> = (0..edit_count).map(|i| i % 2 == 0).collect();
    frame.check("edits", json!(edits), json!(state.edits));
    frame.check("changes", json!(changes), json!(host.changes));
}

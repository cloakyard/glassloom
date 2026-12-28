//! Repeat-enabled stepper beside a second tab stop. A lift after a focus
//! transfer must never edit the first control or steal the second's action.
use super::{Action, Contact, Control, Input, sample};
use glassloom::{
    GlassButton, GlassStepper,
    gpui::{App, div, prelude::*, px, rgb, size},
};

pub(super) fn controls(
    value: usize,
    change: impl Fn(Control, &mut App) + Clone + 'static,
) -> impl IntoElement {
    let edit = change.clone();
    div()
        .size_full()
        .flex()
        .items_center()
        .justify_center()
        .child(
            div()
                .absolute()
                .left(px(76.))
                .top(px(89.))
                .text_color(rgb(0xffffff))
                .child(format!("Copies  {value}")),
        )
        .child(
            GlassStepper::new(
                "copies",
                "Copies",
                0.0..=10.0,
                value as f64,
                move |n, _, cx| edit(Control::Copies(n as usize), cx),
            )
            .strength(0.5)
            .touch_repeat(true)
            .in_touch_target(size(px(44.), px(88.))),
        )
        .child(
            div()
                .absolute()
                .left(px(226.))
                .top(px(85.))
                .child(GlassButton::new("reset", "Reset", move |_, cx| {
                    change(Control::Copies(1), cx)
                })),
        )
}

pub(super) fn actions(scenario: &str) -> Vec<Action> {
    use self::Contact::{Cancel, Down, Move, Up};
    use Input::*;
    let step = |stage, input, n, changes| Action {
        stage,
        input,
        expected: Control::Copies(n),
        changes,
    };
    let contact = |phase, y, expected| sample(1, phase, 180, y, expected);
    let mut steps = vec![
        step("initial", Initial, 5, 0),
        step("focus", FocusNext, 5, 0),
    ];
    if scenario.ends_with("-relocate") {
        // Move the whole control 32 pt after the first paint. Restore its
        // exact location and pass a repeat deadline before the old lift.
        let touch = scenario.starts_with("touch-");
        let down = scenario == "mouse-down-relocate";
        let drag = scenario == "touch-drag-relocate";
        let repeats = scenario == "touch-repeat-relocate";
        let (amount, count) = if touch && !repeats {
            (5, 0)
        } else if down {
            (4, 1)
        } else {
            (6, 1)
        };
        let lift = if touch {
            steps.push(step("press", contact(Down, 76, &["begin"]), 5, 0));
            if drag {
                steps.push(step(
                    "cross",
                    contact(Move, 124, &["drag-started", "drag-moved"]),
                    5,
                    0,
                ));
                contact(Up, 124, &["drag-ended"])
            } else if repeats {
                steps.push(step("repeat", RunLoopMs(680), 6, 1));
                contact(Up, 76, &["hold-ended"])
            } else {
                contact(Up, 76, &["tap"])
            }
        } else {
            let y = if down { 106 } else { 94 };
            steps.push(step(
                if down { "pending" } else { "press" },
                Press(180, y),
                amount,
                count,
            ));
            Release(180, y)
        };
        steps.push(step("relocated", Relocate(true), amount, count));
        steps.push(step("restored", Relocate(false), amount, count));
        if !touch {
            steps.push(step(
                "reentry",
                Drag(180, if down { 106 } else { 94 }),
                amount,
                count,
            ));
        }
        steps.push(step("cancelled", RunLoopMs(720), amount, count));
        steps.push(step("late-up", lift, amount, count));
        if touch {
            steps.push(step(
                "retry",
                sample(2, Down, 180, 76, &["begin"]),
                amount,
                count,
            ));
            steps.push(step(
                "final",
                sample(2, Up, 180, 76, &["tap"]),
                amount + 1,
                count + 1,
            ));
        } else {
            steps.push(step("retry", Press(180, 94), amount + 1, count + 1));
            steps.push(step("final", Release(180, 94), amount + 1, count + 1));
        }
        return steps;
    }
    if scenario.starts_with("touch-") {
        let drag = scenario.starts_with("touch-drag-") || scenario == "touch-reverse";
        steps.push(step("press", contact(Down, 76, &["begin"]), 5, 0));
        if scenario.starts_with("touch-repeat-") {
            // Let GPUI itself promote the down, then let the stepper publish
            // one repeat. Wait through the next deadline after interruption.
            steps.push(step("repeat", RunLoopMs(680), 6, 1));
            let mut value = 6;
            let mut changes = 1;
            let mut up = contact(Up, 76, &["hold-ended"]);
            match scenario {
                "touch-repeat-key" => {
                    value = 5;
                    changes = 2;
                    steps.push(step("key", ArrowDown, value, changes));
                }
                "touch-repeat-blur" => steps.push(step("transfer", FocusNext, 6, 1)),
                "touch-repeat-deactivate" => {
                    steps.push(step("deactivate", Deactivate, 6, 1));
                    steps.push(step("reactivate", Reactivate, 6, 1));
                }
                "touch-repeat-cancel" => up = contact(Cancel, 76, &["hold-cancelled"]),
                "touch-repeat-escape" => steps.push(step("escape", Escape, 6, 1)),
                _ => unreachable!(),
            }
            if scenario == "touch-repeat-cancel" {
                steps.push(step("cancel", up, value, changes));
                steps.push(step("final", RunLoopMs(570), value, changes));
            } else {
                steps.push(step("cancelled", RunLoopMs(570), value, changes));
                steps.push(step("late-up", up, value, changes));
                steps.push(if scenario == "touch-repeat-blur" {
                    step("final", Space, 1, 2)
                } else {
                    step("final", WaitMs(16), value, changes)
                });
            }
            return steps;
        }
        if drag {
            steps.push(step(
                "cross",
                contact(Move, 124, &["drag-started", "drag-moved"]),
                5,
                0,
            ));
        }
        match scenario {
            "touch-blur-burst" | "touch-drag-blur-burst" => {
                let lift = super::transfer_lift(180, if drag { 124 } else { 76 }, drag);
                steps.push(step("transfer", lift, 5, 0));
                steps.push(step("final", Space, 1, 1));
                return steps;
            }
            "touch-reverse" => {
                steps.push(step("reverse", contact(Move, 76, &["drag-moved"]), 5, 0));
                steps.push(step("final", contact(Up, 76, &["drag-ended"]), 6, 1));
                return steps;
            }
            "touch-drag-stray-up" => {
                steps.push(step("retarget", Release(330, 100), 5, 0));
                steps.push(step("final", contact(Up, 124, &["drag-ended"]), 4, 1));
                return steps;
            }
            "touch-drag-cancel" => {
                steps.push(step(
                    "final",
                    contact(Cancel, 124, &["drag-cancelled"]),
                    5,
                    0,
                ));
                return steps;
            }
            _ => {}
        }
        let key = scenario.ends_with("-key");
        let blur = scenario.ends_with("-blur");
        let (n, count) = if key { (4, 1) } else { (5, 0) };
        if key {
            steps.push(step("key", ArrowDown, n, count));
        } else if blur {
            steps.push(step("transfer", FocusNext, n, count));
        } else if scenario.ends_with("-deactivate") {
            steps.push(step("deactivate", Deactivate, n, count));
            steps.push(step("reactivate", Reactivate, n, count));
        } else {
            steps.push(step("escape", Escape, n, count));
        }
        steps.push(step("cancelled", WaitMs(16), n, count));
        let lift = if drag {
            contact(Up, 124, &["drag-ended"])
        } else {
            contact(Up, 76, &["tap"])
        };
        steps.push(step("late-up", lift, n, count));
        if blur {
            steps.push(step("final", Space, 1, count + 1));
        } else {
            steps.push(step(
                "retry",
                sample(2, Down, 180, 76, &["begin"]),
                n,
                count,
            ));
            steps.push(step(
                "final",
                sample(2, Up, 180, 76, &["tap"]),
                n + 1,
                count + 1,
            ));
        }
    } else {
        let takeover = scenario == "mouse-takeover";
        let x = if scenario == "mouse-away" { 320 } else { 180 };
        let competing = sample(1, Down, x, 124, &["begin"]);
        if takeover {
            steps.push(step("pending", competing, 5, 0));
        }
        steps.push(step("press", Press(180, 94), 6, 1));
        match scenario {
            "mouse-away" | "mouse-owner" | "mouse-takeover" => {
                steps.push(step("hold", WaitMs(16), 6, 1));
                if !takeover {
                    steps.push(step("intruder", competing, 6, 1));
                }
                let lift = sample(
                    1,
                    Up,
                    x,
                    124,
                    if scenario == "mouse-owner" {
                        &["drag-ended"]
                    } else {
                        &["tap"]
                    },
                );
                steps.push(step("intruder-up", lift, 6, 1));
                steps.push(step("retarget", Drag(180, 106), 6, 1));
                steps.push(step("final", Release(180, 106), 6, 1));
            }
            "restart-outside" => {
                steps.push(step("lost", Press(330, 100), 6, 1));
                steps.push(step("late-drag", Drag(180, 106), 6, 1));
                steps.push(step("final", Release(180, 106), 6, 1));
            }
            "mouse-blur" => {
                steps.push(step("transfer", FocusNext, 6, 1));
                steps.push(step("late-up", Release(180, 94), 6, 1));
                steps.push(step("final", Space, 1, 2));
            }
            "mouse-escape" | "mouse-key" | "lost-button" => {
                let (input, n, count) = match scenario {
                    "mouse-escape" => (Escape, 6, 1),
                    "mouse-key" => (ArrowDown, 5, 2),
                    _ => (Hover(180, 106), 6, 1),
                };
                steps.push(step("cancelled", input, n, count));
                steps.push(step("late-drag", Drag(180, 106), n, count));
                steps.push(step("final", Release(180, 106), n, count));
            }
            _ => unreachable!(),
        }
    }
    steps
}

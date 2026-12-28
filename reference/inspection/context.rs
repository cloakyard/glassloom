//! Inspect a retained point popup from right click to focus restoration.
use super::{Action, Contact, Control, Input, Viewer, sample, transfer_lift, viewer};
use glassloom::{
    GlassMenu,
    gpui::{App, Div, MouseButton, WeakEntity, Window, div, prelude::*, px, rgb},
};
use serde_json::json;
use std::rc::Rc;

pub(super) fn control(
    host: &Viewer,
    view: WeakEntity<Viewer>,
    change: impl Fn(Control, &mut App) + 'static,
) -> Div {
    let change = Rc::new(change);
    let map = change.clone();
    let menu = GlassMenu::new("layers", "Layers")
        .item("Map", move |_, cx| map(Control::PointMenu(1), cx))
        .item("Notes", move |_, cx| change(Control::PointMenu(2), cx));
    div()
        .size_full()
        .track_focus(&host.root)
        .bg(rgb(0x98cdea))
        .relative()
        .text_color(rgb(0x172e44))
        .child(div().absolute().left(px(25.)).top(px(14.)).child("Atlas"))
        .on_mouse_down(MouseButton::Right, move |e, w, cx| {
            w.prevent_default();
            let popup = menu.clone().open_at(e.position, w, cx);
            let _ = view.update(cx, |host, cx| {
                host.popup = Some(popup);
                cx.notify();
            });
        })
        .children(host.popup.clone())
}

pub(super) fn actions(scenario: &str) -> Vec<Action> {
    use self::Contact::{Cancel, Down, Up};
    use Input::*;
    let step = |stage, input, expected| Action {
        stage,
        input,
        expected: Control::PointMenu(expected),
        changes: usize::from(expected != 0),
    };
    let touch = scenario.starts_with("touch-");
    let down = |id| {
        if touch {
            sample(id, Down, 61, 84, &["begin"])
        } else {
            Press(61, 84)
        }
    };
    let up = |id| {
        if touch {
            sample(id, Up, 61, 84, &["drag-ended"])
        } else {
            Release(61, 84)
        }
    };
    let mut steps = vec![
        step("initial", Initial, 0),
        step("opening", RightClick(27, 43), 0),
    ];
    if scenario.ends_with("-hidden") && !unsafe { crate::gpg_reduce_motion() } {
        steps.push(step("hidden-press", down(2), 0));
        steps.push(step("hidden-release", up(2), 0));
    }
    steps.push(step("revealed", WaitMs(420), 0));
    steps.push(step("row-press", down(1), 0));
    let value = match scenario {
        "mouse-select" | "touch-select" | "mouse-held-release" | "mouse-drag-return"
        | "touch-hidden" | "mouse-hidden" => {
            if scenario == "mouse-held-release" {
                steps.push(step("holding", WaitMs(280), 0));
            }
            if scenario == "mouse-drag-return" {
                steps.push(step("outside", Drag(200, 100), 0));
                steps.push(step("reenter", Drag(61, 84), 0));
            }
            steps.push(step("choose", up(1), 2));
            2
        }
        "mouse-drag-select" => {
            steps.push(step("over-map", Drag(61, 60), 0));
            steps.push(step("choose", Release(61, 60), 1));
            1
        }
        "mouse-transfer"
        | "touch-transfer"
        | "mouse-transfer-burst"
        | "touch-drag-transfer-burst" => {
            match scenario {
                "mouse-transfer-burst" => {
                    steps.push(step("transfer", Burst(&[FocusNext, Release(61, 84)]), 0))
                }
                "touch-drag-transfer-burst" => {
                    steps.push(step("transfer", transfer_lift(61, 84, true), 0))
                }
                _ => {
                    steps.push(step("transfer", FocusNext, 0));
                    steps.push(step("late-up", up(1), 0));
                }
            }
            steps.push(step("activate", Space, 0));
            0
        }
        "mouse-key-takeover" | "touch-key-takeover" | "mouse-key-before-paint" => {
            if scenario == "mouse-key-before-paint" {
                steps.push(step("late-up", Burst(&[Home, Release(61, 84)]), 0));
            } else {
                steps.push(step("keyboard", Home, 0));
                steps.push(step("late-up", up(1), 0));
            }
            steps.push(step("choose", Burst(&[Space]), 1));
            1
        }
        "mouse-lost-row" | "mouse-lost-outside" | "mouse-gap-restart" | "touch-cancel-row" => {
            if touch {
                steps.push(step(
                    "cancel",
                    sample(1, Cancel, 61, 84, &["drag-cancelled"]),
                    0,
                ));
            } else {
                let interruption = match scenario {
                    "mouse-lost-row" => Hover(61, 84),
                    "mouse-gap-restart" => Press(30, 75),
                    _ => Hover(200, 100),
                };
                steps.push(step("lost", interruption, 0));
                steps.push(step("late-up", up(1), 0));
            }
            steps.push(step("retry", down(2), 0));
            steps.push(step("choose", up(2), 2));
            2
        }
        "mouse-escape-row" | "touch-escape-row" => {
            steps.push(step("dismiss", Escape, 0));
            steps.push(step("late-up", up(1), 0));
            0
        }
        "mouse-deactivate-row" | "touch-deactivate-row" => {
            steps.push(step("deactivate", Deactivate, 0));
            steps.push(step("reactivate", Reactivate, 0));
            steps.push(step("late-up", up(1), 0));
            0
        }
        _ => unreachable!(),
    };
    steps.push(step("final", WaitMs(34), value));
    steps
}

pub(crate) fn verify(frame: &mut crate::Frame, scenario: &str, w: &Window, cx: &App) {
    let stage = frame.stage;
    let open = matches!(
        stage,
        "opening"
            | "hidden-press"
            | "hidden-release"
            | "holding"
            | "outside"
            | "reenter"
            | "revealed"
            | "row-press"
            | "over-map"
            | "lost"
            | "retry"
            | "cancel"
            | "keyboard"
    ) || (stage == "late-up"
        && (scenario.contains("-key-")
            || scenario.contains("-lost-")
            || scenario == "mouse-gap-restart"));
    let source = viewer(w);
    let host = source.read(cx);
    let popup = host
        .popup
        .as_ref()
        .is_some_and(|menu| menu.is_popup_open(cx));
    let focused = host.root.is_focused(w);
    frame.state["popupOpen"] = json!(popup);
    frame.state["sourceFocused"] = json!(focused);
    frame.check("popupOpen", json!(open), json!(popup));
    if !scenario.contains("deactivate") {
        frame.check(
            "sourceFocused",
            json!(stage == "initial" || (!open && !scenario.contains("transfer"))),
            json!(focused),
        );
    }
    let count = usize::from(open && frame.settings["reducedTransparency"] == false);
    frame.check(
        "menuLenses",
        json!(count),
        json!(frame.state["lenses"].as_array().unwrap().len()),
    );
}

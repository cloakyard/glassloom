//! Exercise real menu hit testing while the list is still invisible.
use super::{Action, Contact, Control, Input, sample};
use glassloom::{
    GlassMenu, GlassMenuSurface,
    gpui::{App, Div, div, prelude::*, px, rgb},
};
use serde_json::json;
use std::{rc::Rc, time::Duration};

#[derive(Clone, Copy)]
pub(super) struct Menu {
    branch: bool,
    disabled: bool,
    pub(super) alternate: bool,
    duration: Option<Duration>,
}

impl Menu {
    pub(super) fn new(scenario: &str) -> Self {
        let duration = match scenario {
            "touch-instant" => Some(Duration::ZERO),
            "mouse-reveal"
            | "mouse-reveal-hold"
            | "mouse-drag-hidden"
            | "mouse-drag-shown"
            | "keyboard"
            | "mouse-opening-escape" => Some(Duration::from_millis(400)),
            _ => None,
        };
        Self {
            branch: scenario.ends_with("-branch"),
            disabled: scenario.ends_with("-disabled") || scenario.ends_with("-reenable"),
            alternate: scenario.ends_with("-disabled"),
            duration,
        }
    }

    pub(super) fn control(self, change: impl Fn(Control, &mut App) + 'static) -> Div {
        let change = Rc::new(change);
        let first = change.clone();
        let map = move |_: &mut _, cx: &mut App| first(Control::Menu(1), cx);
        let second = if self.alternate { 3 } else { 2 };
        let notes = move |_: &mut _, cx: &mut App| change(Control::Menu(second), cx);
        let mut menu = GlassMenu::new("layers", "Layers");
        if let Some(duration) = self.duration {
            menu = menu.surface(GlassMenuSurface::default().reveal_duration(duration));
        }
        let menu = if self.branch {
            // Replacing the parent preserves the label and position of Notes.
            menu.submenu(if self.alternate { "Kit" } else { "Set" }, |set| {
                set.item("Map", map).item("Notes", notes)
            })
        } else if self.alternate && self.disabled {
            menu.item("Map", map).disabled_item("Notes")
        } else {
            menu.item("Map", map)
                .item(if self.alternate { "Tides" } else { "Notes" }, notes)
        };
        div()
            .size_full()
            .bg(rgb(0x98cdea))
            .relative()
            .child(div().absolute().left(px(32.)).top(px(16.)).child(menu))
    }
}

fn target(scenario: &str) -> (u16, u16) {
    let x = if scenario.ends_with("-branch") {
        143
    } else {
        61
    };
    let y = if scenario.starts_with("touch-") {
        114
    } else {
        84
    };
    (x, y)
}

pub(super) fn actions(scenario: &str) -> Vec<Action> {
    use self::Contact::{Down, Up};
    use Input::*;
    let step = |stage, input, expected| Action {
        stage,
        input,
        expected: Control::Menu(expected),
        changes: usize::from(expected != 0),
    };
    let touch = scenario.starts_with("touch-");
    let down = |id, x, y| {
        if touch {
            sample(id, Down, x, y, &["begin"])
        } else {
            Press(x, y)
        }
    };
    let up = |id, x, y| {
        if touch {
            sample(
                id,
                Up,
                x,
                y,
                if id == 1 { &["tap"] } else { &["drag-ended"] },
            )
        } else {
            Release(x, y)
        }
    };
    let (x, y) = target(scenario);
    let instant = scenario.ends_with("-instant") || unsafe { crate::gpg_reduce_motion() };
    let mut steps = vec![
        step("initial", Initial, 0),
        step("trigger", down(1, 61, 27), 0),
    ];
    if scenario.contains("-row-") || scenario.contains("-incidental-") {
        steps.extend([
            step("opening", up(1, 61, 27), 0),
            step("revealed", WaitMs(420), 0),
            step(
                "held",
                down(2, x, if scenario == "mouse-row-cross" { 60 } else { y }),
                0,
            ),
        ]);
        if scenario == "mouse-row-cross" {
            steps.extend([step("drag", Drag(x, y), 0), step("release", up(2, x, y), 2)]);
        } else if scenario.ends_with("-navigate") {
            steps.extend([
                step("takeover", Home, 0),
                step("late-up", up(2, x, y), 0),
                step("choose", Burst(&[ArrowDown, Space]), 2),
            ]);
        } else if scenario.starts_with("touch-incidental-") {
            let (mx, my) = match scenario {
                "touch-incidental-outside" => (300, 60),
                "touch-incidental-same" => (x, y),
                _ => (61, 70),
            };
            steps.push(step("mouse", Press(mx, my), 0));
            if scenario == "touch-incidental-cancel" {
                steps.extend([
                    step("mouse-up", Release(mx, my), 0),
                    step(
                        "cancel",
                        sample(2, self::Contact::Cancel, x, y, &["drag-cancelled"]),
                        0,
                    ),
                    step("retry-press", Press(x, y), 0),
                    step("release", Release(x, y), 2),
                ]);
            } else {
                steps.extend([
                    step("mouse-up", Release(mx, my), 0),
                    step("release", up(2, x, y), 2),
                ]);
            }
        } else if scenario.starts_with("mouse-incidental-") {
            let tx = if scenario.ends_with("-tap") { 61 } else { 300 };
            steps.extend([
                step("finger", sample(3, Down, tx, 60, &["begin"]), 0),
                step("finger-up", sample(3, Up, tx, 60, &["drag-ended"]), 0),
                step("release", up(2, x, y), 2),
            ]);
        } else {
            if !scenario.ends_with("-disabled") {
                steps.push(step("replace", SwapCommand(true), 0));
            }
            if !scenario.ends_with("-replace") {
                steps.push(step("restore", SwapCommand(false), 0));
            }
            steps.push(step("late-up", up(2, x, y), 0));
            if scenario.ends_with("-replace") {
                steps.push(step("restore", SwapCommand(false), 0));
            }
            steps.extend([
                step("row-press", down(4, x, y), 0),
                step("row-release", up(4, x, y), 2),
            ]);
        }
    } else if scenario.starts_with("touch-trigger-")
        || scenario.ends_with("-opening-escape")
        || scenario == "touch-deactivate"
    {
        if scenario.ends_with("-opening-escape") {
            steps.push(step("opening", up(1, 61, 27), 0));
            steps.push(step("dismiss", Escape, 0));
        } else {
            match scenario {
                "touch-trigger-relocate" => {
                    steps.push(step("move", Relocate(true), 0));
                    steps.push(step("return", Relocate(false), 0));
                }
                "touch-deactivate" => {
                    steps.push(step("deactivate", Deactivate, 0));
                    steps.push(step("reactivate", Reactivate, 0));
                }
                "touch-trigger-key" => steps.push(step("interrupt", Home, 0)),
                _ => steps.push(step("interrupt", Escape, 0)),
            }
            steps.push(step("stale-trigger", up(1, 61, 27), 0));
        }
        steps.extend([
            step("interrupted", WaitMs(420), 0),
            step("retry", down(1, 61, 27), 0),
            step("reopen", up(1, 61, 27), 0),
            step("revealed", WaitMs(420), 0),
            step("row-press", down(4, x, y), 0),
            step("row-release", up(4, x, y), 2),
        ]);
    } else if scenario.ends_with("-replace-branch") || scenario.ends_with("-restore-branch") {
        steps.extend([
            step("opening", up(1, 61, 27), 0),
            step("parent", WaitMs(420), 0),
            step("branch-open", Burst(&[ArrowDown, ArrowRight]), 0),
            step("revealed", WaitMs(420), 0),
            step("held", down(2, x, y), 0),
            step("replace", SwapCommand(true), 0),
        ]);
        let restore_first = scenario.ends_with("-restore-branch");
        if restore_first {
            steps.push(step("restore", SwapCommand(false), 0));
        }
        steps.push(step("late-up", up(2, x, y), 0));
        if !restore_first {
            steps.push(step("restore", SwapCommand(false), 0));
        }
        steps.extend([
            step("row-press", down(4, x, y), 0),
            step("row-release", up(4, x, y), 2),
        ]);
    } else if scenario.ends_with("-reverse-branch") {
        steps.extend([
            step("opening", up(1, 61, 27), 0),
            step("parent", WaitMs(420), 0),
            step("branch-open", Burst(&[ArrowDown, ArrowRight]), 0),
            step("back", Escape, 0),
            step("again", ArrowRight, 0),
            step("revealed", WaitMs(420), 0),
            step("choose", Burst(&[ArrowDown, Space]), 2),
        ]);
    } else if scenario == "touch-during-reveal" {
        steps.push(step("opening", up(1, 61, 27), 0));
        // The standard reveal is still settling at 240 ms. Accept a new
        // contact as soon as the command is painted.
        steps.push(step("revealed", WaitMs(240), 0));
        steps.push(step("row-press", down(2, x, y), 0));
        steps.push(step("row-release", up(2, x, y), 2));
    } else if scenario == "mouse-drag-shown" && !instant {
        // The drag began on a visible trigger. It can still land on a
        // command if the user waits to see it before releasing.
        steps.push(step("early-press", Drag(x, y), 0));
        steps.push(step("revealed", WaitMs(420), 0));
        steps.push(step("row-release", Release(x, y), 2));
    } else if scenario == "mouse-drag" || (scenario.starts_with("mouse-drag-") && instant) {
        steps.push(step("over-row", Drag(x, y), 0));
        steps.push(step("row-release", Release(x, y), 2));
    } else if scenario == "keyboard" {
        steps.push(step("opening", Release(61, 27), 0));
        steps.push(step("choose", Burst(&[ArrowDown, ArrowDown, Space]), 2));
    } else {
        if scenario == "mouse-drag-hidden" {
            steps.push(step("early-press", Drag(x, y), 0));
        } else {
            steps.push(step("opening", up(1, 61, 27), 0));
            if scenario.ends_with("-branch") {
                if touch {
                    steps.push(step("parent", WaitMs(420), 0));
                    steps.push(step("branch-press", down(2, 61, 70), 0));
                    steps.push(step("branch-open", up(2, 61, 70), 0));
                } else {
                    steps.push(step("branch-open", Burst(&[ArrowDown, ArrowRight]), 0));
                }
            }
            if !instant {
                steps.push(step("early-press", down(3, x, y), 0));
            }
        }
        if !instant {
            let hold = scenario.ends_with("-hold");
            if hold {
                steps.push(step("revealed", WaitMs(420), 0));
            }
            steps.push(step("early-release", up(3, x, y), 0));
            if !hold {
                steps.push(step("revealed", WaitMs(420), 0));
            }
        }
        steps.push(step("row-press", down(4, x, y), 0));
        steps.push(step("row-release", up(4, x, y), 2));
    }
    steps.push(step("final", WaitMs(34), 2));
    steps
}

// Find the glyph edges in the second row against the uniform fixture.
// A shadow or an expanding glass rim cannot supply five light/dark edges
// across the same scan line in the middle of the label.
pub(crate) fn verify(frame: &mut crate::Frame, scenario: &str) {
    let touch = scenario.starts_with("touch-");
    let open = !matches!(
        frame.stage,
        "initial"
            | "row-release"
            | "release"
            | "choose"
            | "final"
            | "move"
            | "return"
            | "deactivate"
            | "reactivate"
            | "interrupt"
            | "stale-trigger"
            | "dismiss"
            | "interrupted"
    ) && !(touch && matches!(frame.stage, "trigger" | "retry"));
    let child = scenario.ends_with("-branch")
        && matches!(
            frame.stage,
            "branch-open"
                | "again"
                | "early-press"
                | "early-release"
                | "revealed"
                | "row-press"
                | "held"
                | "replace"
                | "restore"
                | "late-up"
        );
    let count = if !open || frame.settings["reducedTransparency"] == true {
        0
    } else {
        1 + usize::from(child)
    };
    frame.check(
        "menuLenses",
        json!(count),
        json!(frame.state["lenses"].as_array().unwrap().len()),
    );
    let expected = match frame.stage {
        "early-press" | "interrupted" | "final" => false,
        "revealed" if scenario.ends_with("-disabled") => return,
        "revealed" | "row-press" | "over-row" => true,
        _ => return,
    };
    let (x, y) = target(scenario);
    let scale = frame.width as usize / 360;
    let glyphs = ((y - 7) as usize * scale..(y + 7) as usize * scale).any(|row| {
        let start = (row * frame.width as usize + (x - 16) as usize * scale) * 4;
        let line = &frame.rgba[start..start + 32 * scale * 4];
        line.chunks_exact(4)
            .zip(line[scale * 4..].chunks_exact(4))
            .filter(|(a, b)| a[0].abs_diff(b[0]) > 52)
            .count()
            >= 5
    });
    frame.state["notesVisible"] = json!(glyphs);
    frame.check("notesVisible", json!(expected), json!(glyphs));
}

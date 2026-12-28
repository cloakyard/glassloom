//! Read the rule independently from the size that the host has accepted.
use super::{Action, Contact, Control, Input, sample};
use glassloom::{
    GlassLayoutDirection, GlassSplitView,
    gpui::{App, Window, WindowAppearance, div, prelude::*, px, rgb},
};
use serde_json::json;

#[derive(Clone, Copy)]
pub(super) enum Layout {
    Horizontal,
    Vertical,
    Mirrored,
}

impl Layout {
    pub(super) fn for_scenario(name: &str) -> Self {
        if name.contains("-vertical-") {
            Self::Vertical
        } else if name.contains("-rtl-") {
            Self::Mirrored
        } else {
            Self::Horizontal
        }
    }

    pub(super) fn size(self) -> u16 {
        if matches!(self, Self::Vertical) {
            100
        } else {
            180
        }
    }

    fn point(self, delta: u16) -> (u16, u16) {
        match self {
            Self::Horizontal => (180 + delta, 100),
            Self::Vertical => (180, 100 + delta),
            Self::Mirrored => (179 - delta, 100),
        }
    }

    pub(super) fn control(
        self,
        value: u16,
        window: &Window,
        change: impl Fn(Control, &mut App) + 'static,
    ) -> GlassSplitView {
        let (leading, trailing, ink) = match window.appearance() {
            WindowAppearance::Dark | WindowAppearance::VibrantDark => {
                (0x226577, 0x172e44, 0xffffff)
            }
            _ => (0xbfe8ef, 0xe8eef4, 0x172e44),
        };
        let pane = |color, title| {
            div()
                .size_full()
                .flex()
                .items_center()
                .justify_center()
                .bg(rgb(color))
                .text_color(rgb(ink))
                .child(title)
        };
        let first = pane(leading, "Library");
        let second = pane(trailing, "Preview");
        match self {
            Self::Vertical => GlassSplitView::vertical("split", first, second),
            Self::Horizontal => GlassSplitView::horizontal("split", first, second),
            Self::Mirrored => GlassSplitView::horizontal("split", first, second)
                .layout_direction(GlassLayoutDirection::RightToLeft),
        }
        .minimums(px(28.), px(28.))
        .controlled_size(px(value.into()))
        .on_resize(move |size, _, cx| change(Control::Split(f32::from(size).round() as u16), cx))
    }
}

pub(super) fn actions(scenario: &str) -> Vec<Action> {
    use self::Contact::{Cancel, Down, Move, Up};
    use Input::*;
    let layout = Layout::for_scenario(scenario);
    let step = |stage, input, change| Action {
        stage,
        input,
        expected: Control::Split(layout.size() + change),
        changes: usize::from(change != 0),
    };
    let (x, y) = layout.point(0);
    let (mid, row) = layout.point(48);
    let (end, bottom) = layout.point(64);
    let touch = scenario.starts_with("touch-");
    let claiming = scenario == "touch-claim-transfer-burst";
    let jitter = scenario.starts_with("touch-jitter");
    let drag = !scenario.starts_with("touch-transfer") && !claiming && !jitter;
    let [press, movement, release] = if touch {
        [
            sample(1, Down, x, y, &["begin"]),
            sample(1, Move, mid, row, &["drag-started", "drag-moved"]),
            // Coalesce the last 16 pt of travel into the lift.
            sample(1, Up, end, bottom, &["drag-moved", "drag-ended"]),
        ]
    } else {
        [Press(x, y), Drag(mid, row), Release(end, bottom)]
    };
    let mut steps = vec![step("initial", Initial, 0)];
    if !scenario.ends_with("-resize") {
        steps.push(step("focus", FocusNext, 0));
    }
    steps.push(step("press", press, 0));
    if drag {
        steps.push(step("cross", movement, 0));
    }
    let committed = if jitter {
        // The platform still calls this a tap. The few points between
        // down and lift should never become a committed divider drag.
        if scenario.ends_with("-escape") {
            steps.push(step("cancelled", Escape, 0));
        }
        steps.push(step("release", sample(1, Up, x + 2, y, &["tap"]), 0));
        0
    } else if scenario.contains("transfer") {
        let transfer = |mut event| {
            let Input::Contact { focus_next, .. } = &mut event else {
                unreachable!()
            };
            *focus_next = true;
            event
        };
        let late = if drag {
            release
        } else {
            sample(1, Up, x, y, &["tap"])
        };
        if claiming {
            steps.extend([
                step("transfer", transfer(movement), 0),
                step("late-up", release, 0),
            ]);
        } else if scenario.ends_with("-burst") {
            let input = if touch {
                transfer(late)
            } else if matches!(layout, Layout::Mirrored) {
                Burst(&[FocusNext, Release(115, 100)])
            } else {
                Burst(&[FocusNext, Release(244, 100)])
            };
            steps.push(step("transfer", input, 0));
        } else {
            steps.extend([step("transfer", FocusNext, 0), step("late-up", late, 0)]);
        }
        steps.push(step("activate", Space, 0));
        0
    } else if scenario.starts_with("mouse-hold-") {
        // GPUI sends a tap as a synthetic mouse pair, even outside the
        // divider. The original mouse drag must survive both events.
        let at = if scenario == "mouse-hold-tap" {
            mid
        } else {
            40
        };
        steps.extend([
            step("intruder", sample(1, Down, at, row, &["begin"]), 0),
            step("intruder-up", sample(1, Up, at, row, &["tap"]), 0),
            step("release", release, 64),
        ]);
        64
    } else if scenario.ends_with("-resize") {
        steps.push(step("release", release, 64));
        64
    } else if scenario == "touch-cancel" {
        steps.push(step(
            "cancelled",
            sample(1, Cancel, mid, row, &["drag-cancelled"]),
            0,
        ));
        0
    } else if scenario == "mouse-lost-release" {
        steps.push(step("lost", Burst(&[Press(40, 40), Release(244, 100)]), 0));
        0
    } else {
        let change = if scenario == "touch-drag-key" {
            steps.push(step("key", ArrowRight, 8));
            8
        } else {
            assert_eq!(scenario, "touch-drag-escape");
            steps.push(step("cancelled", Escape, 0));
            0
        };
        steps.push(step("late-up", release, change));
        change
    };
    steps.push(step("final", WaitMs(16), committed));
    steps
}

pub(crate) fn verify(frame: &mut crate::Frame, scenario: &str) {
    let layout = Layout::for_scenario(scenario);
    let vertical = matches!(layout, Layout::Vertical);
    let scale = frame.width / 360;
    // Measure the midpoint of the one-point rule or its seven-point
    // keyboard ring. Stay clear of the pin and both pane labels.
    let length = if vertical { frame.height } else { frame.width };
    let sample = |offset: u32| {
        let (x, y) = if vertical {
            (14 * scale, offset)
        } else {
            (offset, 14 * scale)
        };
        let i = ((y * frame.width + x) * 4) as usize;
        &frame.rgba[i..i + 4]
    };
    let left = (0..length).find(|&i| sample(i) != sample(0));
    let right = (0..length).rev().find(|&i| sample(i) != sample(length - 1));
    let measured = left.zip(right).and_then(|(first, last)| {
        if last < first || last - first + 1 > 8 * scale {
            return None;
        }
        let center = f64::from(first + last + 1) / (2. * f64::from(scale));
        let size = if matches!(layout, Layout::Mirrored) {
            360. - center
        } else {
            center
        };
        Some(size - 0.5)
    });
    let preview = matches!(frame.stage, "cross" | "intruder" | "intruder-up");
    let expected = if preview {
        json!(layout.size() + 48)
    } else {
        frame.state["value"].clone()
    };
    frame.state["dividerPt"] = json!(measured);
    frame.check(
        "paneSize",
        expected,
        json!(measured.map(|v| v.round() as u16)),
    );
}

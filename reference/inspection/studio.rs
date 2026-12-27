// Inspect the actual app, including its private lens geometry and drag state.
// This module exists only in the disposable inspector workspace.
#![allow(dead_code)]
include!("../glass_studio.rs");

use super::{Action, Control, Input};
use serde_json::{Value, json};

pub(super) fn open(cx: &mut App) -> gpui::AnyWindowHandle {
    open_studio(cx, false).into()
}

pub(super) fn focus_reset(w: &mut Window, cx: &App) {
    let host = w.root::<Studio>().flatten().expect("Glass Studio host");
    w.focus(&host.read(cx).opener);
}

pub(super) fn actions(scenario: &str) -> Vec<Action> {
    use Input::*;
    let step = |stage, input, x, y, held| Action {
        stage,
        input,
        expected: Control::Studio([x, y], held),
        changes: 0,
    };
    let mut steps = vec![step("initial", Initial, 314., 259.42, false)];
    if scenario == "drag-reverse" {
        steps.push(step("focus", FocusReset, 314., 259.42, false));
    }
    // Inside the original bounding box but outside the rounded cap, a down
    // must reach the photograph rather than retain a lens grab offset.
    if scenario == "corner-clamp" {
        steps.push(step("press", Press(193, 208), 193., 208., true));
    } else {
        steps.push(step("press", Press(175, 140), 175., 140., true));
    }
    match scenario {
        "drag-reverse" => steps.extend([
            step("hold", WaitMs(500), 175., 140., true),
            step("outward", Drag(500, 450), 500., 450., true),
            step("reverse", Drag(190, 425), 190., 425., true),
            step("release", Release(200, 390), 200., 390., false),
        ]),
        "off-center" => steps.extend([
            step("panel", Drag(780, 250), 780., 250., true),
            // The first grip is still painted. Accept a fresh
            // grab inside the lens and keep its 55 x 10 pt offset on each axis.
            step(
                "regrip",
                Burst(&[
                    Release(780, 250),
                    Press(725, 240),
                    Drag(510, 200),
                    Drag(315, 395),
                ]),
                370.,
                405.,
                true,
            ),
            step("release", Release(200, 305), 255., 315., false),
        ]),
        "corner-clamp" => steps.extend([
            step("bottom-right", Drag(973, 638), 849.5, 579.5, true),
            step("top-left", Drag(3, 4), 130.5, 60.5, true),
            step("release", Release(1, 0), 130.5, 60.5, false),
        ]),
        "lost-button" => steps.extend([
            step("travel", Drag(510, 450), 510., 450., true),
            step("lost", Hover(360, 150), 510., 450., false),
            step("release", Release(173, 245), 510., 450., false),
            // No paint between down, a buttonless move and a late up.
            step(
                "early-loss",
                Burst(&[Press(175, 140), Hover(550, 226), Release(710, 304)]),
                175.,
                140.,
                false,
            ),
            step(
                "moving-loss",
                Burst(&[
                    Press(525, 395),
                    Drag(570, 490),
                    Hover(310, 240),
                    Release(160, 290),
                ]),
                570.,
                490.,
                false,
            ),
        ]),
        "over-controls" => steps.extend([
            step("strength", Drag(698, 262), 698., 262., true),
            step("switch", Drag(905, 374), 849.5, 374., true),
            step("grid", Drag(660, 427), 660., 427., true),
            step("buttons", Drag(834, 574), 834., 574., true),
            step("release", Release(880, 574), 849.5, 574., false),
        ]),
        _ => panic!("unknown Glass Studio scenario {scenario}"),
    }
    steps.push(Action {
        stage: "final",
        input: WaitMs(600),
        expected: steps.last().unwrap().expected,
        changes: 0,
    });
    steps
}

pub(super) fn observe(action: &Action, window: &Window, cx: &App) -> Value {
    let host = window
        .root::<Studio>()
        .flatten()
        .expect("Glass Studio host");
    let app = host.read(cx);
    let settings = &app.settings;
    let center = Lens::layout(window.viewport_size(), settings)
        .frame
        .center();
    let round = |v| (f64::from(f32::from(v)) * 100.).round() / 100.;
    let Control::Studio(expected, held) = action.expected else {
        unreachable!()
    };
    json!({
        "input": action.input, "checked": 0, "changes": 0,
        "value": [round(center.x), round(center.y)], "expectedCenter": expected,
        "held": app.grab.is_some(), "expectedHeld": held,
        "rootFocused": app.focus.is_focused(window),
        "resetFocused": app.opener.is_focused(window),
        "inspector": {
            "photo":settings.photo, "shape":settings.shape, "size":settings.size,
            "strength":settings.strength, "zoom":settings.zoom, "refraction":settings.refraction,
            "grid":settings.grid, "caption":app.caption.read(cx).text(), "sheet":app.sheet.is_some()
        }
    })
}

impl crate::Frame {
    pub(crate) fn studio(&mut self, prior: &[Self]) {
        self.check(
            "center",
            self.state["expectedCenter"].clone(),
            self.state["value"].clone(),
        );
        self.check(
            "held",
            self.state["expectedHeld"].clone(),
            self.state["held"].clone(),
        );
        if self.stage == "focus" {
            self.check(
                "resetFocus",
                json!(true),
                self.state["resetFocused"].clone(),
            );
        }
        if prior.last().is_some_and(|p| p.stage == "focus") {
            self.check("rootFocus", json!(true), self.state["rootFocused"].clone());
        }
        let [x, y]: [f64; 2] =
            serde_json::from_value(self.state["expectedCenter"].clone()).unwrap();
        if self.settings["reducedTransparency"] == false {
            let faces: Vec<_> = self.state["lenses"]
                .as_array()
                .unwrap()
                .iter()
                .filter(|lens| {
                    (243.0..=264.0).contains(&lens["width"].as_f64().unwrap())
                        && (103.0..=124.0).contains(&lens["height"].as_f64().unwrap())
                })
                .collect();
            let center = faces.first().map(|lens| {
                [
                    lens["x"].as_f64().unwrap() + lens["width"].as_f64().unwrap() / 2.,
                    lens["y"].as_f64().unwrap() + lens["height"].as_f64().unwrap() / 2.,
                ]
            });
            let size = faces.first().map(|lens| {
                [
                    lens["width"].as_f64().unwrap(),
                    lens["height"].as_f64().unwrap(),
                ]
            });
            let located = faces.len() == 1
                && center.is_some_and(|[a, b]| (x - a).abs() <= 1. && (y - b).abs() <= 1.);
            self.state["paintedCenter"] = json!(center);
            self.state["paintedSize"] = json!(size);
            self.check("paintedCenter", json!(true), json!(located));
            // During pickup and return the spring advances on the host clock.
            // Constrain the full footprint only after it has had time to settle.
            if matches!(self.stage, "initial" | "hold" | "final") {
                let [width, height] = if self.stage == "hold" {
                    [261., 121.]
                } else {
                    [245., 105.]
                };
                self.state["expectedSize"] = json!([width, height]);
                self.check(
                    "paintedSize",
                    json!(true),
                    json!(
                        size.is_some_and(
                            |[w, h]| (width - w).abs() <= 1. && (height - h).abs() <= 1.
                        )
                    ),
                );
            }
        }
        let Some(initial) = prior.first() else { return };
        let previous = prior.last().unwrap();
        self.state["changes"] = json!(
            previous.state["changes"].as_u64().unwrap()
                + u64::from(self.state["value"] != previous.state["value"])
        );
        self.check(
            "inspector",
            initial.state["inspector"].clone(),
            self.state["inspector"].clone(),
        );
        if self.stage == "focus" {
            return;
        }
        self.check(
            "panelTitle",
            json!(false),
            json!(self.changed_in(initial, [652, 60, 807, 82])),
        );
        // Both ends of the glass must cover the expected location. A single
        // changed pixel from a label, hover or focus ring cannot satisfy it.
        for (name, at) in [("left", x - 96.), ("right", x + 96.)] {
            let (x, y) = (at.round() as u32, y.round() as u32);
            let rect = [x - 8, y - 8, x + 8, y + 8];
            let coverage = self.studio_coverage(initial, rect);
            self.state["regions"][name] = json!({"bounds":rect, "coverage":coverage});
            self.check(name, json!(true), json!(coverage >= 0.25));
        }
    }

    // Fraction of a 16 pt sample whose RGB value changed by more than four
    // code levels, measured against the initial photograph and controls.
    fn studio_coverage(&self, initial: &Self, [left, top, right, bottom]: [u32; 4]) -> f64 {
        if self.width != initial.width || self.height != initial.height {
            return 0.;
        }
        let x = left * self.width / 980..right * self.width / 980;
        let y = top * self.height / 640..bottom * self.height / 640;
        let total = x.len() * y.len();
        let mut changed = 0;
        for row in y {
            for col in x.clone() {
                let offset = ((row * self.width + col) * 4) as usize;
                if (offset..offset + 3).any(|i| self.rgba[i].abs_diff(initial.rgba[i]) > 4) {
                    changed += 1;
                }
            }
        }
        changed as f64 / total as f64
    }
}

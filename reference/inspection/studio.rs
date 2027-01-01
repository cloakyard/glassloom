// Inspect the actual app, including its private lens geometry and drag state.
// This module exists only in the disposable inspector workspace.
#![allow(dead_code)]
include!("../glass_studio.rs");

use super::{Action, Control, Input};
use serde_json::{Value, json};

// Exercise the same motion with identical bounds but two different silhouettes.
fn river_shape(scenario: &str) -> Option<usize> {
    match scenario {
        "river-circle" => Some(1),
        "river-tile" => Some(2),
        _ => None,
    }
}

pub(super) fn open(cx: &mut App, scenario: &str) -> gpui::AnyWindowHandle {
    let options = studio_options(cx);
    let window = cx
        .open_window_sync(options, studio_window)
        .expect("open hidden Glass Studio");
    if let Some(shape) = river_shape(scenario) {
        // Park over the inspector to leave a clean photographic reference
        // for every point in the two drags. All later input goes through GPUI.
        window
            .update(cx, |studio, _, cx| {
                // The preset is the initial scene. Discard the launch-time
                // capsule sampled by the first draw before any injected input.
                studio.morph = Default::default();
                studio.settings = Settings {
                    photo: 1,
                    shape,
                    strength: 0.,
                    size: 6.,
                    position: Placement::Free(point(1., 1.)),
                    ..Settings::default()
                };
                cx.notify();
            })
            .expect("prepare River delta");
    }
    window.into()
}

pub(super) fn focus_reset(w: &mut Window, cx: &mut App) {
    let host = w.root::<Studio>().flatten().expect("Glass Studio host");
    w.focus(&host.read(cx).opener.clone(), cx);
}

pub(super) fn actions(scenario: &str) -> Vec<Action> {
    use Input::*;
    let step = |stage, input, x, y, held| Action {
        stage,
        input,
        expected: Control::Studio([x, y], held),
        changes: 0,
    };
    if river_shape(scenario).is_some() {
        let switch = Burst(&[Press(905, 374), Release(905, 374)]);
        return vec![
            step("initial", Initial, 872., 532., false),
            step("press", Press(248, 213), 248., 213., true),
            step("hold", WaitMs(500), 248., 213., true),
            step("ridge", Drag(479, 137), 479., 137., true),
            step("channel", Drag(350, 321), 350., 321., true),
            step("west", Drag(133, 246), 133., 246., true),
            step("release", Release(371, 235), 371., 235., false),
            step("rest", WaitMs(600), 371., 235., false),
            step("regrip", Press(371, 235), 371., 235., true),
            step("delta", Drag(486, 407), 486., 407., true),
            step("return", Drag(165, 313), 165., 313., true),
            step("home", Release(248, 213), 248., 213., false),
            step("settled", WaitMs(600), 248., 213., false),
            step("off", switch, 248., 213., false),
            step("flat", WaitMs(600), 248., 213., false),
            step("on", switch, 248., 213., false),
            step("final", WaitMs(600), 248., 213., false),
        ];
    }
    let mut steps = vec![step("initial", Initial, 314., 259.42, false)];
    if scenario == "resize-grip" {
        // Capture an unobscured reference at each size. The off-center grip
        // is 55 pt left and 10 pt above center. Only the resting placement
        // is proportional to the viewport.
        steps.extend([
            step(
                "compact-reference",
                StudioResize(830, 590),
                239.,
                237.42,
                false,
            ),
            step("restore", StudioResize(980, 640), 314., 259.42, false),
            step("press", Press(555, 420), 555., 420., true),
            step("land", Release(555, 420), 555., 420., false),
            step("regrip", Press(500, 410), 555., 420., true),
            step("hold", WaitMs(500), 555., 420., true),
            step("compact", StudioResize(830, 590), 555., 420., true),
            step("nudge", Drag(502, 412), 557., 422., true),
            step("clamp", Drag(760, 575), 699.5, 529.5, true),
            step("expand", StudioResize(980, 640), 815., 579.5, true),
            step("release", Release(435, 310), 490., 320., false),
            step(
                "released-compact",
                StudioResize(830, 590),
                415.,
                295.,
                false,
            ),
            step("restored", StudioResize(980, 640), 490., 320., false),
            step("final", WaitMs(600), 490., 320., false),
        ]);
        return steps;
    }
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
        "morph-grip" => steps.extend([
            step("center", Release(490, 320), 490., 320., false),
            step("rest", WaitMs(600), 490., 320., false),
            // Select Circle then press the last visible capsule before
            // the next paint. The contact is 44 pt outside the new circle.
            step(
                "pickup",
                Burst(&[Press(788, 169), Release(788, 169), Press(604, 320)]),
                490.,
                320.,
                true,
            ),
            step("hold", WaitMs(500), 490., 320., true),
            step("travel", Drag(534, 438), 420., 438., true),
            step("release", Release(604, 320), 490., 320., false),
        ]),
        "regrip-rim" => steps.extend([
            step("travel", Drag(500, 420), 500., 420., true),
            step("hold", WaitMs(500), 500., 420., true),
            // The up has a new coordinate, but the user still sees the
            // expanded face at 500,420. Grab just its outer 8 pt of glass.
            step(
                "regrip",
                Burst(&[Release(340, 195), Press(372, 420)]),
                500.,
                420.,
                true,
            ),
            step("stationary", Drag(372, 420), 500., 420., true),
            step("reverse", Drag(307, 400), 435., 400., true),
            step("release", Release(285, 380), 413., 380., false),
        ]),
        "escape" => steps.extend([
            step("land", Release(210, 400), 210., 400., false),
            step("regrip", Press(225, 390), 210., 400., true),
            step("travel", Drag(490, 395), 475., 405., true),
            step("escape", Escape, 210., 400., false),
            step(
                "late-up",
                Burst(&[Drag(340, 390), Release(365, 377)]),
                210.,
                400.,
                false,
            ),
            step(
                "burst",
                Burst(&[Press(455, 400), Drag(490, 320), Escape, Release(466, 245)]),
                210.,
                400.,
                false,
            ),
            step("retry", Press(225, 390), 210., 400., true),
            step("release", Release(410, 407), 395., 417., false),
        ]),
        "deactivate" => steps.extend([
            step("travel", Drag(500, 420), 500., 420., true),
            step(
                "interrupt",
                Burst(&[Deactivate, Reactivate, Drag(220, 380), Release(185, 435)]),
                500.,
                420.,
                false,
            ),
            step("regrip", Press(445, 410), 500., 420., true),
            // A different control can gain focus before the old pointer
            // releases. Its target must not move under the user's hand.
            step(
                "transfer",
                Burst(&[FocusReset, Drag(490, 303), Release(355, 287)]),
                500.,
                420.,
                false,
            ),
            step("retry", Press(445, 410), 500., 420., true),
            step("focus", FocusReset, 500., 420., false),
            step("fresh", Press(445, 410), 500., 420., true),
            step("retry-release", Release(275, 412), 330., 422., false),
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
    let viewport = window.viewport_size();
    let lens = match &app.grab {
        Some(grip) => Lens::with_dimensions(viewport, settings, grip.dimensions),
        None => Lens::layout(viewport, settings),
    };
    let center = lens.frame.center();
    let round = |v| (f64::from(f32::from(v)) * 100.).round() / 100.;
    let Control::Studio(expected, held) = action.expected else {
        unreachable!()
    };
    json!({
        "input": action.input, "checked": 0, "changes": 0,
        "viewport":{"width":f32::from(viewport.width) as u32, "height":f32::from(viewport.height) as u32},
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
    pub(crate) fn studio(&mut self, prior: &[Self], scenario: &str) {
        let shape = river_shape(scenario);
        let changing = scenario == "morph-grip";
        let circle = changing
            && (self.stage == "final"
                || (self.stage == "release" && self.settings["reducedMotion"] == true));
        let resting = if circle {
            [140., 140.]
        } else if shape.is_some() {
            [200., 200.]
        } else {
            [245., 105.]
        };
        if let Some(shape) = shape {
            self.check(
                "inspector",
                json!({
                    "photo":1, "shape":shape, "strength":0., "size":6., "zoom":100.,
                    "refraction":!matches!(self.stage, "off" | "flat"),
                    "grid":false, "caption":"", "sheet":false,
                }),
                self.state["inspector"].clone(),
            );
        }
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
        if matches!(self.stage, "focus" | "transfer") {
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
                    ["width", "height"]
                        .into_iter()
                        .zip(resting)
                        .all(|(key, base)| {
                            let expansion = lens[key].as_f64().unwrap() - base;
                            (-2.0..=19.0).contains(&expansion)
                        })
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
            if matches!(
                self.stage,
                "initial" | "hold" | "rest" | "settled" | "flat" | "final"
            ) {
                let lift = if self.stage == "hold" { 16. } else { 0. };
                let [width, height] = resting.map(|d| d + lift);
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
        if shape.is_none() {
            let mut expected = initial.state["inspector"].clone();
            if changing
                && matches!(
                    self.stage,
                    "pickup" | "hold" | "travel" | "release" | "final"
                )
            {
                expected["shape"] = json!(1);
            }
            self.check("inspector", expected, self.state["inspector"].clone());
        }
        if matches!(self.stage, "focus" | "compact-reference") {
            return;
        }
        // A resize changes both the photo crop and the panel placement.
        // Never count those changes as motion of the glass.
        let initial = prior
            .iter()
            .find(|f| f.state["viewport"] == self.state["viewport"])
            .expect("a reference at this window size");
        if self.stage == "restore" {
            self.check(
                "restoredPixels",
                json!(true),
                json!(self.rgba == initial.rgba),
            );
            return;
        }
        let left = self.state["viewport"]["width"].as_u64().unwrap() as u32 - 328;
        self.check(
            "panelTitle",
            json!(false),
            json!(self.changed_in(initial, [left, 60, left + 155, 82])),
        );
        // Both ends of the glass must cover the expected location. A single
        // changed pixel from a label, hover or focus ring cannot satisfy it.
        let mut probes = vec![("left", x - 96., y), ("right", x + 96., y)];
        if circle {
            probes = vec![("left", x - 57., y), ("right", x + 57., y)];
        } else if shape.is_some() {
            probes = vec![
                ("left", x - 84., y),
                ("right", x + 84., y),
                ("top", x, y - 84.),
                ("bottom", x, y + 84.),
            ];
        }
        for (name, x, y) in probes {
            let (x, y) = (x.round() as u32, y.round() as u32);
            let rect = [x - 8, y - 8, x + 8, y + 8];
            let coverage = self.studio_coverage(initial, rect);
            self.state["regions"][name] = json!({"bounds":rect, "coverage":coverage});
            self.check(name, json!(true), json!(coverage >= 0.25));
        }
        if let Some(shape) = shape {
            // All four patches lie outside the circle but inside the tile.
            // The lift, controls and shadow can move, so check at rest only.
            if matches!(self.stage, "rest" | "settled" | "final") {
                for (name, dx, dy) in [
                    ("nw", -82., -82.),
                    ("ne", 82., -82.),
                    ("sw", -82., 82.),
                    ("se", 82., 82.),
                ] {
                    let (cx, cy) = ((x + dx) as u32, (y + dy) as u32);
                    let rect = [cx - 4, cy - 4, cx + 4, cy + 4];
                    let coverage = self.studio_coverage(initial, rect);
                    self.state["regions"][name] = json!({"bounds":rect, "coverage":coverage});
                    self.check(name, json!(shape == 2), json!(coverage >= 0.25));
                }
            }
            if matches!(self.stage, "flat" | "final")
                && self.settings["reducedTransparency"] == false
            {
                let settled = prior.iter().find(|f| f.stage == "settled").unwrap();
                // A tile refracts little in its flat interior. Probe both
                // axes close to the rim, where the river and ridge cross it.
                for (name, rect) in [
                    ("ridgeBend", [242, 117, 254, 129]),
                    ("riverBend", [332, 207, 344, 219]),
                ] {
                    let coverage = self.studio_coverage(settled, rect);
                    self.state["regions"][name] = json!({"bounds":rect, "coverage":coverage});
                    self.check(
                        name,
                        json!(true),
                        json!(if self.stage == "flat" {
                            coverage >= 0.5
                        } else {
                            coverage == 0.
                        }),
                    );
                }
                if self.stage == "final" {
                    self.check(
                        "restoredFace",
                        json!(false),
                        json!(self.changed_in(settled, [148, 113, 348, 313])),
                    );
                }
            }
        }
    }

    // Fraction of a sample whose RGB value changed by more than four
    // code levels, measured against the initial photograph and controls.
    fn studio_coverage(&self, initial: &Self, [left, top, right, bottom]: [u32; 4]) -> f64 {
        if self.width != initial.width || self.height != initial.height {
            return 0.;
        }
        let width = self.state["viewport"]["width"].as_u64().unwrap() as u32;
        let height = self.state["viewport"]["height"].as_u64().unwrap() as u32;
        let x = left * self.width / width..right * self.width / width;
        let y = top * self.height / height..bottom * self.height / height;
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

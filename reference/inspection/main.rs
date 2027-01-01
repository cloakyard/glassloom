//! Installed only in the inspector's disposable Cargo workspace.
mod scenes;
mod scroll;

// The inspector stages the same contact ownership code as the desktop adapters.
#[allow(dead_code)]
mod touch;

use gpui::{App, Window};
use serde_json::{Value, json};
use std::{env, fs, time::Instant};

unsafe extern "C" {
    // Same live setting used by the native slider and switch.
    fn gpg_reduce_motion() -> bool;
}

fn millis(since: Instant) -> f64 {
    since.elapsed().as_secs_f64() * 1000.
}

struct Frame {
    stage: &'static str,
    width: u32,
    height: u32,
    rgba: Vec<u8>,
    state: Value,
    settings: Value,
    failures: Vec<Value>,
}

impl Frame {
    fn check(&mut self, name: &str, expected: Value, actual: Value) {
        self.state["checked"] = json!(self.state["checked"].as_u64().unwrap() + 1);
        if expected != actual {
            self.failures.push(json!({
                "check":format!("{}.{name}", self.stage), "expected":expected, "actual":actual
            }));
        }
    }

    fn compare(&mut self, prior: &[Frame], scene: &str, scenario: &str) {
        if scene == "native/range" && scenario.contains("-shared-") {
            self.picker_capsule(prior, scenario);
        } else if let Some(initial) = prior.first() {
            self.surface(initial, scene, scenario);
        }
        if scene == "native/timeline"
            && (scenario.starts_with("glide-") || scenario.starts_with("pickup"))
        {
            self.timeline_cap();
        }
        let initial = prior.first().unwrap_or(self);
        let changed = initial.rgba != self.rgba;
        let mut settings = initial.settings.clone();
        if scene == "native/studio" && scenario == "resize-grip" {
            settings["viewport"] = self.state["viewport"].clone();
        }
        self.state["differentFromInitial"] = json!(changed);
        self.check("settings", settings, self.settings.clone());
        if scene == "native/studio" {
            self.studio(prior, scenario);
            return;
        }
        let stationary_hold = scene == "native/views"
            && self.stage == "hold"
            && self.settings["reducedMotion"] == true;
        if !stationary_hold
            && matches!(
                self.stage,
                "hold" | "preview" | "stretch" | "focus" | "regrip" | "retry-preview"
            )
        {
            self.check("pixelsChanged", json!(true), json!(changed));
        }
        if scene == "native/scroll" && scenario == "wheel-return" {
            let previous = prior.last().unwrap_or(self);
            match self.stage {
                "covered-press" | "covered-release" => self.check(
                    "coveredPixelsStable",
                    json!(true),
                    json!(self.rgba == previous.rgba),
                ),
                "press" => self.check(
                    "exposedPressVisible",
                    json!(true),
                    json!(self.changed_in(previous, [134, 88, 226, 116])),
                ),
                _ => {}
            }
        }
        if scene == "native/scroll"
            && self.stage == "travel"
            && self.settings["reducedTransparency"] == false
        {
            let pan = prior.iter().find(|f| f.stage == "pan").unwrap();
            self.check(
                "secondScroll",
                json!(true),
                json!(self.changed_in(pan, [112, 28, 248, 68])),
            );
        }
        // A host can commit the right value with a stuck preview. Require
        // travel at the checkpoints before release, including on reversal.
        let previous = match self.stage {
            "preview" => Some("hold"),
            "retry-preview" => Some("regrip"),
            "return"
                if matches!(
                    scenario,
                    "drag-reverse" | "touch-reverse" | "touch-rim-reverse" | "touch-short-return"
                ) =>
            {
                Some("preview")
            }
            "final" if scenario == "step-right" => Some("focus"),
            _ => None,
        };
        if let Some(stage) = previous {
            let reference = prior.iter().find(|f| f.stage == stage).unwrap();
            self.check("travel", json!(true), json!(reference.rgba != self.rgba));
        }
        if self.stage == "rollback" {
            self.check("restoredPixels", json!(true), json!(!changed));
        }
        if self.stage == "final" && scenario.contains("-rapid-") {
            let expected: &[bool] = match scenario {
                "mouse-rapid-stay" | "mouse-rapid-away" => &[true],
                "mouse-rapid-far-click" if scene != "native/soundings" => &[true],
                "mouse-rapid-reject" | "key-rapid-reject" => &[true, true],
                "mouse-rapid-triple" => &[true, false, true],
                _ => &[true, false],
            };
            self.check(
                "toggleRequests",
                json!(expected),
                self.state["toggleRequests"].clone(),
            );
            if scene == "native/toggle" {
                // The body inside the button excludes its keyboard focus ring.
                self.check(
                    "settledToggle",
                    json!(*expected.last().unwrap()),
                    json!(self.changed_in(&prior[0], [166, 96, 194, 104])),
                );
            }
            if scene == "native/soundings" {
                // Sample across both thumb centers inside the focus ring.
                self.check(
                    "settledSwitch",
                    json!(*expected.last().unwrap()),
                    json!(self.changed_in(&prior[0], [168, 96, 192, 104])),
                );
            }
            return;
        }
        if self.stage == "final" && matches!(scene, "native/strength" | "native/soundings") {
            let commits = scenario.ends_with("-relocate")
                || scenario.ends_with("-disable")
                || scenario.ends_with("-finish-disabled")
                || matches!(
                    scenario,
                    "step-right"
                        | "drag-on"
                        | "touch-on"
                        | "touch-tap"
                        | "touch-escape"
                        | "touch-deactivate"
                        | "touch-key"
                        | "touch-drag-key"
                        | "touch-drag-deactivate"
                        | "touch-drag-escape"
                        | "touch-short"
                        | "touch-short-left"
                        | "touch-short-tie"
                        | "touch-short-tie-left"
                        | "touch-far"
                        | "touch-retry"
                        | "restart-inside"
                        | "mouse-owner"
                        | "mouse-away"
                        | "mouse-takeover"
                );
            let changed = if scenario.contains("transfer") {
                self.changed_in(&prior[0], [130, 72, 230, 128])
            } else {
                changed
            };
            self.check("finalPixelsChanged", json!(commits), json!(changed));
        }
    }

    // Inspect the cap above the rail. Stay inside the keyboard ring even
    // after a resize. Measure both edges so a stale thumb that overlaps
    // the new value by only a few pixels cannot pass a small key step.
    fn timeline_cap(&mut self) {
        let scale = f64::from(self.width) / 360.;
        let start = (94 * self.height / 200 * self.width * 4) as usize;
        let row = &self.rgba[start..start + self.width as usize * 4];
        let ink = |x: &usize| {
            let index = *x * 4;
            (0..3).any(|c| row[index + c].abs_diff(row[c]) >= 18)
        };
        let span = (98. * scale) as usize..(262. * scale) as usize;
        let center = span
            .clone()
            .find(ink)
            .zip(span.rev().find(ink))
            .map(|(left, right)| (left + right + 1) as f64 / (2. * scale));
        let value = self.state["value"].as_f64().unwrap();
        let expected = 180. + self.state["railPt"].as_f64().unwrap() * (value - 0.5);
        self.state["capCenterPt"] = json!(center);
        self.check(
            "capPosition",
            json!(true),
            json!(center.is_some_and(|x| (x - expected).abs() <= 0.75)),
        );
    }

    fn picker_capsule(&mut self, prior: &[Frame], scenario: &str) {
        // Sample below the text. Use the resting plate and selected fill
        // as endpoints so both light and dark ink work at either scale.
        let initial = prior.first().unwrap_or(self);
        let scale = self.width as f64 / 360.;
        let row = (118. * scale) as usize * self.width as usize;
        let pixel =
            |f: &Frame, x: usize, channel: usize| f64::from(f.rgba[(row + x) * 4 + channel]);
        let sample = |x: f64, channel| pixel(initial, (x * scale) as usize, channel);
        let channel = (0..3)
            .max_by_key(|&c| (sample(180., c) - sample(95., c)).abs() as u8)
            .unwrap();
        let base = sample(95., channel);
        let range = sample(180., channel) - base;
        let mut selected = ((56. * scale) as usize..(304. * scale) as usize)
            .filter(|&x| (pixel(self, x, channel) - base) / range > 0.5);
        let center = selected.next().map(|first| {
            let last = selected.next_back().unwrap_or(first);
            (first + last + 1) as f64 / (2. * scale)
        });
        let left = scenario.ends_with("-left");
        if scenario.contains("-shared-catch-") {
            let sign = if left { -1. } else { 1. };
            let progress = center.map(|x| (x - 180.) * sign);
            let reduced = self.settings["reducedMotion"] == true;
            let returning = prior
                .iter()
                .find(|f| f.stage == "returning")
                .and_then(|f| f.state["capsuleCenterPt"].as_f64())
                .map(|x| (x - 180.) * sign);
            // Derive the next position from the last measured paint. A
            // fixed time prediction would depend on the speed of the host.
            let valid = progress.is_some_and(|p| match self.stage {
                "initial" | "press" | "lift" | "returning" if reduced => p.abs() <= 1.,
                "initial" | "press" => p.abs() <= 1.,
                "outward" | "lift" => (p - 38.).abs() <= 1.,
                "returning" => (10.0..38.0).contains(&p),
                "catch" => returning.is_some_and(|x| (p - x).abs() <= 1.),
                "resume" | "reverse" => returning.is_some_and(|x| {
                    let anchor = if reduced && scenario.contains("-outer-") {
                        85.
                    } else {
                        x
                    };
                    let delta = if self.stage == "resume" { 15. } else { 0. };
                    (p - (anchor + delta).min(85.)).abs() <= 1.
                }),
                "edge" | "release" => p > 42. && p <= 86.,
                "final" => (p - 85.).abs() <= 1.,
                _ => false,
            });
            self.state["capsuleCenterPt"] = json!(center);
            self.check(
                "capsuleCenterPt",
                json!(true),
                json!(range.abs() >= 12. && valid),
            );
            return;
        }
        let unselected = scenario.ends_with("-unselected");
        let expected = match self.stage {
            "initial" | "press" => 180.,
            "across" if unselected => 180.,
            "across" if left => 95.,
            "across" => 265.,
            "pickup" if !unselected => 180.,
            _ if left => 265.,
            _ => 95.,
        };
        self.state["capsuleCenterPt"] = json!(center);
        self.check(
            "capsuleCenterPt",
            json!(true),
            json!(range.abs() >= 12. && center.is_some_and(|x| (x - expected).abs() <= 1.)),
        );
    }

    // Compare bounded regions, so movement of a label or another control
    // cannot stand in for the glass or a destination changing.
    fn changed_in(&self, reference: &Frame, rect: [u32; 4]) -> bool {
        self.changed_at_offset(reference, rect, 0)
    }

    fn changed_at_offset(
        &self,
        reference: &Frame,
        [x, y, right, bottom]: [u32; 4],
        dy: u32,
    ) -> bool {
        if (self.width, self.height) != (reference.width, reference.height) {
            return true;
        }
        let width = self.settings["viewport"]["width"].as_u64().unwrap() as u32;
        let height = self.settings["viewport"]["height"].as_u64().unwrap() as u32;
        let x = (x * self.width / width) as usize * 4;
        let end = (right * self.width / width) as usize * 4;
        let stride = self.width as usize * 4;
        let shift = (dy * self.height / height) as usize * stride;
        (y * self.height / height..bottom * self.height / height).any(|row| {
            let offset = row as usize * stride;
            self.rgba[shift + offset + x..shift + offset + end]
                != reference.rgba[offset + x..offset + end]
        })
    }

    fn surface(&mut self, initial: &Frame, scene: &str, scenario: &str) {
        let stage = self.stage;
        let transparent = self.settings["reducedTransparency"] == false;
        let standard = transparent && self.settings["reducedMotion"] == false;
        let value = self.state["value"].as_u64().unwrap_or_default();
        let lenses = self.state["lenses"].as_array().unwrap();
        let widths: Vec<_> = lenses.iter().filter_map(|l| l["width"].as_f64()).collect();
        let centers: Vec<_> = lenses
            .iter()
            .filter(|l| l["width"].as_f64().unwrap() < 200.)
            .map(|l| l["x"].as_f64().unwrap() + l["width"].as_f64().unwrap() / 2.)
            .collect();
        let region = |f: &mut Self, name: &str, rect, expected: bool| {
            let changed = f.changed_in(initial, rect);
            f.state["regions"][name] = json!({"bounds":rect, "changed":changed});
            f.check(name, json!(expected), json!(changed));
        };
        // Check the occluder at the actual release position. A missing
        // panel would otherwise look like a failure of the control.
        if scenario.ends_with("-covered") && matches!(stage, "cover" | "covered-up" | "uncover") {
            let (x, y) = if scene == "native/tabs" {
                (251, u32::from(scenes::FLAT_ROW))
            } else {
                (296, 178)
            };
            let offset = ((y * self.height / 200 * self.width + x * self.width / 360) * 4) as usize;
            let covered = self.rgba[offset..offset + 4] == [23, 46, 68, 255];
            self.state["covered"] = json!(covered);
            self.check("covered", json!(stage != "uncover"), json!(covered));
        }
        // A missed press would also leave the selection unchanged. Check the
        // moving lens independently of the dock's permanent glass backdrop.
        if standard && matches!(scene, "native/tabs" | "native/views") {
            if stage == "press" && matches!(scenario, "lost-button" | "edge-click" | "gap-click") {
                self.check(
                    "selectionLenses",
                    json!(usize::from(scenario != "gap-click")),
                    json!(centers.len()),
                );
            }
            if scenario.contains("-rim-") && matches!(stage, "hold" | "preview" | "return")
                || scenario == "mouse-queued-next" && stage == "regrip"
            {
                self.check("selectionLenses", json!(1), json!(centers.len()));
                if scene == "native/tabs" {
                    let expected = if matches!(stage, "preview" | "regrip") {
                        251.
                    } else {
                        109.
                    };
                    let row = f64::from(scenes::FLAT_ROW) + 0.5;
                    let centered = self.state["lenses"].get(0).is_some_and(|lens| {
                        let x = lens["x"].as_f64().unwrap() + lens["width"].as_f64().unwrap() / 2.;
                        let y = lens["y"].as_f64().unwrap() + lens["height"].as_f64().unwrap() / 2.;
                        (x - expected).abs() <= 14. && (y - row).abs() <= 0.5
                    });
                    self.state["expectedCenterPt"] = json!([expected, row]);
                    self.check("selectionCenter", json!(true), json!(centered));
                }
            }
            if matches!(stage, "rest" | "final") {
                self.check("selectionLenses", json!(0), json!(centers.len()));
            }
        }
        if scenario.contains("transfer") && matches!(stage, "activate" | "final") {
            let y = if matches!(scene, "native/views" | "native/split") {
                27
            } else {
                165
            };
            region(self, "pin", [262, y, 273, y + 12], true);
        }
        if stage == "relocated" {
            // Require the first displaced frame to show the resting face.
            // The fixture has a uniform backdrop and moves exactly 32 pt.
            let face = match scene {
                "native/check" => Some([120, 92, 136, 108]),
                "native/stepper" => Some([173, 91, 187, 109]),
                "native/command" => Some([125, 64, 235, 101]),
                "native/range" => Some([84, 88, 276, 112]),
                _ => None,
            };
            if let Some(rect) = face {
                let [x, y, right, bottom] = rect;
                region(self, "vacated", rect, true);
                region(self, "relocated", [x, y + 32, right, bottom + 32], true);
                let restored = !self.changed_at_offset(initial, rect, 32);
                self.state["restingFace"] = json!(restored);
                self.check("restingFace", json!(true), json!(restored));
            } else {
                let y = if scene == "native/strength" { 90 } else { 100 };
                region(self, "vacated", [168, y - 4, 192, y + 4], true);
                region(self, "relocated", [168, y + 28, 192, y + 36], true);
            }
            return;
        }
        match scene {
            "native/context"
                if stage != "opening" && stage != "hidden-press" && stage != "hidden-release" =>
            {
                region(
                    self,
                    "panel",
                    [34, 52, 86, 93],
                    self.state["popupOpen"] == true,
                );
            }
            "native/timeline" if stage == "final" => {
                // Six points above the rail, clear of the fill and keyboard ring.
                let travel = self.state["railPt"].as_f64().unwrap();
                let x =
                    (180. + travel * (self.state["value"].as_f64().unwrap() - 0.5)).round() as u32;
                region(self, "originCap", [177, 94, 183, 96], x != 180);
                if x != 180 {
                    region(self, "settledCap", [x - 3, 94, x + 3, 96], true);
                }
            }
            "native/timeline" if matches!(stage, "lift" | "glide") => {
                // The spring can retire before capture. While present it must
                // be centered on the binding published by this same frame.
                let x = 54. + 252. * self.state["value"].as_f64().unwrap();
                self.check(
                    "thumbCenter",
                    json!(true),
                    json!(
                        centers.is_empty() || (centers.len() == 1 && (x - centers[0]).abs() < 0.5)
                    ),
                );
            }
            "native/strength"
                if scenario.starts_with("touch-")
                    || scenario.starts_with("restart-")
                    || scenario.starts_with("mouse-") =>
            {
                // Above the rail, away from ticks and labels. Exactly one of
                // these stops may contain a cap, including in opaque mode.
                let stop = self.state["strengthAtRender"].as_f64().unwrap();
                if scenario.ends_with("-relocate")
                    && matches!(stage, "hold" | "restored" | "late-up")
                {
                    region(self, "rail", [85, 89, 98, 91], stage == "hold");
                }
                if scenario.contains("transfer") {
                    // The active fill is independent of thumb recoil and stops
                    // as soon as Pin takes focus. Sample a filled unticked strip.
                    region(
                        self,
                        "rail",
                        [85, 89, 98, 91],
                        matches!(stage, "press" | "hold" | "mid"),
                    );
                }
                for (name, x, level) in [
                    ("quarter", 115, 25.),
                    ("threeQuarters", 245, 75.),
                    ("maximum", 310, 100.),
                ] {
                    // A one-step key movement from 75 to 80 leaves
                    // overlapping caps. Sample their two outer edges.
                    let bounds = if scenario == "touch-drag-key" && level == 75. {
                        [239, 82, 243, 84]
                    } else {
                        [x - 6, 82, x + 6, 86]
                    };
                    region(self, name, bounds, stop == level);
                }
                if scenario == "touch-drag-key" {
                    region(self, "fourFifths", [260, 82, 264, 86], stop == 80.);
                }
            }
            "native/scroll" => {
                let moved = self.state["value"].as_f64().unwrap_or_default() > 0.;
                region(self, "backdrop", [12, 28, 68, 68], moved);
                if transparent {
                    let panel = self.state["lenses"]
                        .as_array()
                        .unwrap()
                        .iter()
                        .find(|l| l["width"] == 192.0)
                        .map(|l| json!([l["x"], l["y"], l["height"]]));
                    self.check("fixedPanel", json!([84., 20., 56.]), json!(panel));
                }
                region(
                    self,
                    "refractedBackdrop",
                    [112, 28, 248, 68],
                    transparent && moved,
                );
                if stage == "final" && scenario == "wheel-return" {
                    self.check(
                        "restoredPixels",
                        json!(true),
                        json!(self.rgba == initial.rgba),
                    );
                }
            }
            "native/check" => {
                let selected = self.state["value"] == true;
                let changed = self.state["changes"].as_u64().unwrap() != 0;
                region(
                    self,
                    "box",
                    [123, 95, 133, 105],
                    selected
                        || matches!(
                            stage,
                            "pending"
                                | "press"
                                | "hold"
                                | "retry"
                                | "intruder"
                                | "intruder-up"
                                | "maintain"
                        ),
                );
                region(self, "counter", [120, 128, 248, 155], changed);
                region(self, "label", [145, 90, 215, 110], false);
            }
            "native/command" => {
                region(self, "counter", [120, 107, 240, 140], value > 0);
                // Once claimed, a direct contact keeps the plate lifted
                // even outside its target. The action still depends on up.
                let sliding = (scenario.starts_with("touch-slide")
                    || scenario.starts_with("touch-drag-"))
                    && matches!(
                        stage,
                        "slide" | "travel" | "outside" | "away" | "back" | "return"
                    );
                let depressed = sliding
                    || matches!(
                        stage,
                        "press" | "hold" | "return" | "intruder" | "intruder-up" | "maintain"
                    );
                if scenario.ends_with("-relocate") && matches!(stage, "restored" | "late-up")
                    || stage == "transfer" && scenario.starts_with("mouse-")
                    || stage == "final" && matches!(scenario, "mouse-key-burst" | "touch-drag-key")
                {
                    // A keyboard ring may remain around the released face.
                    region(self, "face", [144, 73, 216, 89], false);
                } else if scenario != "key-press"
                    && (depressed || matches!(stage, "exit" | "rest" | "final" | "lost"))
                {
                    region(self, "face", [113, 51, 247, 105], depressed);
                }
                if transparent {
                    self.check("buttonLens", json!(true), json!(widths.len() == 1));
                    if sliding
                        || stage == "rebound"
                        || stage == "hold" && scenario.starts_with("touch-")
                    {
                        let rest = initial.state["lenses"][0]["width"]
                            .as_f64()
                            .unwrap_or_default();
                        let growth = widths.first().copied().unwrap_or_default() - rest;
                        self.state["growthPt"] = json!(growth);
                        if stage == "rebound" {
                            // An outside lift still compresses. Interruptions
                            // and reduced motion must stop at the rest size.
                            let compress = standard
                                && !matches!(
                                    scenario,
                                    "touch-slide-cancel" | "touch-slide-interrupt"
                                );
                            self.check(
                                "compression",
                                json!(true),
                                json!(if compress {
                                    growth < -0.5
                                } else {
                                    growth.abs() < 0.5
                                }),
                            );
                            region(self, "face", [113, 51, 247, 105], compress);
                        } else {
                            self.check(
                                "touchLift",
                                json!(true),
                                json!(if standard {
                                    (growth - 16.).abs() <= 1.
                                } else {
                                    growth.abs() < 0.5
                                }),
                            );
                        }
                    }
                }
            }
            "native/tabs" => {
                let top = u32::from(scenes::FLAT_TOP);
                region(self, "panel", [16, top + 54, 344, 176], value != 0);
                if stage == "final" {
                    // The mouse may still hover another tab after cancellation.
                    // Sample the shadows below the buttons, clear of the hover fill.
                    for (index, (name, x)) in [
                        ("firstShadow", 109),
                        ("secondShadow", 180),
                        ("thirdShadow", 251),
                    ]
                    .into_iter()
                    .enumerate()
                    {
                        let changed = value != 0 && (index == 0 || index == value as usize);
                        region(self, name, [x - 9, top + 24, x + 9, top + 27], changed);
                    }
                    if value != 0 {
                        region(self, "bar", [70, top + 2, 290, top + 22], true);
                    }
                }
            }
            "native/views" => {
                if scenario.contains("-rim-") || scenario.contains("-queued-") {
                    let focused = self.state["changes"] != 0
                        || scenario == "mouse-rim-owner"
                        || scenario == "touch-rim-reverse"
                            && matches!(stage, "release" | "landing" | "final");
                    self.check(
                        "tabFocused",
                        json!(focused),
                        self.state["tabFocused"].clone(),
                    );
                }
                // Leave Pin out of the destination comparison.
                let right = if scenario.contains("transfer") {
                    240
                } else {
                    336
                };
                region(self, "panel", [24, 16, right, 114], value != 0);
                if matches!(stage, "rest" | "final") {
                    // Sample inside each face, clear of the text and focus ring.
                    for (index, (name, x)) in [("today", 30), ("map", 144), ("notes", 269)]
                        .into_iter()
                        .enumerate()
                    {
                        // Losing the button leaves the pointer hovering Map.
                        // Its hover fill returns when the floating lens retires.
                        let hovered = scenario == "lost-button" && index == 1
                            || stage == "rest" && scenario == "mouse-drag-transfer" && index == 2;
                        let changed = value != 0 && (index == 0 || index == value as usize);
                        region(self, name, [x, 172, x + 7, 185], hovered || changed);
                    }
                }
                if standard && matches!(stage, "hold" | "preview" | "return" | "regrip") {
                    let target = if matches!(stage, "preview" | "regrip") {
                        297.
                    } else {
                        63.
                    };
                    let center = centers.first().copied();
                    self.state["expectedCenter"] = json!(target);
                    self.check(
                        "selectionCenter",
                        json!(true),
                        json!(center.is_some_and(|x| (x - target).abs() <= 14.)),
                    );
                }
            }
            // An inactive window tints both arrows. Compare only active
            // frames, including the first paint after a focus transfer.
            "native/stepper" if stage != "deactivate" => {
                // Measure the two faces independently, inside the keyboard ring
                // and away from the central divider and value readout.
                let upper = matches!(
                    stage,
                    "press" | "hold" | "intruder" | "intruder-up" | "repeat" | "reverse" | "retry"
                );
                let lower = matches!(stage, "pending" | "cross" | "retarget");
                region(self, "upper", [173, 91, 187, 98], upper);
                region(self, "lower", [173, 102, 187, 109], lower);
            }
            "native/range" => {
                if scenario.contains("-queued-") {
                    // The newly committed Mid and the following press on Far
                    // must both be visible in the first paint after the burst.
                    let held = stage == "queued"
                        && matches!(
                            scenario,
                            "mouse-queued-cancel"
                                | "mouse-queued-drag"
                                | "mouse-queued-next"
                                | "key-queued-mouse"
                        );
                    for (i, name) in ["near", "middle", "far"].into_iter().enumerate() {
                        let left = 84 + 64 * i as u32;
                        let changed =
                            value != 0 && (i == 0 || i == value as usize) || held && i == 2;
                        region(self, name, [left + 6, 93, left + 12, 107], changed);
                    }
                    return;
                }
                if scenario.contains("-choice-") && stage != "final" {
                    // Sample the tint clear of the updated text and focus ring.
                    // The replaced glyphs alone must not count as feedback.
                    let key = scenario.starts_with("key-");
                    let other = scenario.ends_with("-other");
                    let drag =
                        other || scenario.ends_with("-origin") || scenario.ends_with("-target");
                    let active = match stage {
                        "press" if drag => Some(0),
                        "press" | "cross" | "retry" if !key => Some(2),
                        "replace" if other && !key => Some(2),
                        _ => None,
                    };
                    for (i, name) in ["near", "middle", "far"].into_iter().enumerate() {
                        let left = 84 + 64 * i as u32;
                        let changed = if value == 0 {
                            active == Some(i)
                        } else {
                            i == 0 || i == value as usize
                        };
                        region(self, name, [left + 6, 93, left + 12, 107], changed);
                        if stage == "replace" && self.state["replacedChoice"] == i {
                            region(self, "label", [left + 17, 93, left + 47, 107], true);
                        }
                    }
                    return;
                }
                let pressed = match stage {
                    "press" | "hold" if scenario.ends_with("-relocate") => {
                        Some(if scenario.contains("-drag-") { 0 } else { 2 })
                    }
                    "press" | "hold" if scenario.starts_with("touch-drag-transfer") => Some(0),
                    "press" | "hold" if scenario.starts_with("touch-transfer") => Some(2),
                    "press" if matches!(scenario, "lost-button" | "escape-burst") => Some(0),
                    "press" if scenario == "restart-outside" => Some(2),
                    "press" | "hold" | "intruder" | "intruder-up" | "maintain"
                        if scenario.starts_with("mouse-")
                            || matches!(
                                scenario,
                                "touch-tap" | "touch-escape" | "touch-deactivate" | "touch-key"
                            ) =>
                    {
                        Some(2)
                    }
                    "hold" | "return" => Some(0),
                    "mid" => Some(1),
                    "cross" | "far" | "preview" => Some(2),
                    _ => None,
                };
                if pressed.is_some()
                    || matches!(scenario, "touch-drag-space" | "mouse-space-burst")
                        && matches!(stage, "key" | "late-up")
                    || scenario.ends_with("-relocate") && matches!(stage, "restored" | "late-up")
                    || scenario.contains("transfer") && matches!(stage, "transfer" | "late-up")
                    || stage == "final"
                    || stage == "lost" && scenario == "restart-outside"
                {
                    for (i, name) in ["near", "middle", "far"].into_iter().enumerate() {
                        let left = 84 + 64 * i as u32;
                        // Exclude the keyboard ring and antialiased dividers.
                        let expected = pressed
                            .map_or(value != 0 && (i == 0 || i == value as usize), |n| i == n);
                        region(self, name, [left + 6, 93, left + 58, 107], expected);
                    }
                }
            }
            _ => return,
        }
    }

    fn geometry(&mut self, slider: bool, lenses: &[[f32; 6]], scenario: &str) {
        if self.settings["reducedTransparency"] == true {
            self.check("opaque", json!(0), json!(lenses.len()));
            return;
        }
        if slider {
            let panel = lenses.iter().find(|l| l[2] > 200.);
            self.check(
                "previewStrength",
                self.state["strengthAtRender"].clone(),
                json!(panel.map(|l| (l[4] * 100.).round())),
            );
        }
        if !slider && self.settings["reducedMotion"] == true {
            return;
        }
        let thumb = lenses.iter().find(|l| l[2] < 100.);
        let center = thumb.map(|l| l[0] + l[2] / 2.);
        let stage = self.stage;
        let expected = match (slider, stage) {
            (
                _,
                "initial" | "final" | "rollback" | "abandoned" | "cancelled" | "relocated"
                | "restored" | "disabled",
            ) => {
                self.check("restingThumb", json!(null), json!(center));
                return;
            }
            (true, "hold" | "return" | "regrip" | "maintain") => 180.,
            (true, "mid") => 245.,
            (true, "stretch" | "preview") => 310.,
            (true, "retry-preview" | "second-hold") => 115.,
            (false, "hold") if matches!(scenario, "touch-short-left" | "touch-short-tie-left") => {
                189.
            }
            (false, "preview")
                if matches!(scenario, "touch-short-left" | "touch-short-tie-left") =>
            {
                171.
            }
            (false, "hold" | "return" | "regrip" | "maintain") => 171.,
            (false, "preview" | "retry-preview") => 189.,
            _ => return,
        };
        // The switch is still settling at 160 ms. Check which end it
        // reached without fitting exact intermediate widths to wall time.
        let tolerance = if slider || scenario.starts_with("touch-short") {
            1.
        } else {
            5.
        };
        self.check(
            "thumbCenter",
            json!(true),
            json!(center.is_some_and(|x| (x - expected).abs() <= tolerance)),
        );
        self.state["expectedCenter"] = json!(expected);
        self.state["centerTolerance"] = json!(tolerance);
    }
}

fn capture(
    scene: &str,
    scenario: &str,
    contacts: &touch::DirectInput,
    started: Instant,
    action: &scenes::Action,
    w: &mut Window,
    cx: &mut App,
) -> Frame {
    let actions = action.apply(w, cx, contacts, started.elapsed());
    let viewport = if scene == "native/studio" && scenario == "resize-grip" {
        let size = w.viewport_size();
        (f32::from(size.width) as u32, f32::from(size.height) as u32)
    } else if scene == "native/studio" {
        (980, 640)
    } else {
        (360, 200)
    };
    // A blur notification after drawing can roll the preview back.
    // Compare painted strength against the binding supplied to this paint,
    // and keep testing the value after any cancellation independently.
    let strength = (scene == "native/strength").then(|| scenes::strength(w, cx));
    let (mut frame, lenses) = read_frame(action.stage, viewport, w, cx, |w, cx| {
        action.observe(w, cx, actions)
    });
    let stage = action.stage;
    if let Some(strength) = strength {
        frame.state["strengthAtRender"] = json!(strength);
        let expected = if scenario == "touch-drag-transfer" && stage == "transfer" {
            json!(75.)
        } else {
            frame.state["value"].clone()
        };
        frame.check("strengthAtRender", expected, json!(strength));
    }
    if matches!(scene, "native/strength" | "native/soundings") {
        frame.geometry(scene == "native/strength", &lenses, scenario);
    } else if scene == "native/timeline" {
        if matches!(
            stage,
            "initial" | "final" | "disabled" | "restored" | "late-up"
        ) || w.reduced_transparency()
        {
            frame.check("restingThumb", json!(0), json!(lenses.len()));
        }
    } else if scene == "native/context" {
        scenes::context::verify(&mut frame, scenario, w, cx);
    } else if scene == "native/menu" {
        scenes::menu::verify(&mut frame, scenario);
    } else if scene == "native/split" {
        scenes::split::verify(&mut frame, scenario);
    } else if scene == "native/toggle" {
        // The selected button paints an accent face in place of the lens.
        let lens = !w.reduced_transparency() && frame.state["value"] == false;
        frame.check(
            "toggleLenses",
            json!(usize::from(lens)),
            json!(lenses.len()),
        );
    } else if scene == "native/check" {
        frame.check("flatFace", json!(0), json!(lenses.len()));
        // The checkbox and counter always have text. Layout can succeed even
        // when the platform supplies zero raster bounds for every glyph.
        let glyphs = frame.state["maskSprites"].as_u64().unwrap();
        frame.check("paintedText", json!(true), json!(glyphs > 0));
    } else if scene != "native/tabs" {
        frame.check(
            "glassPainted",
            json!(!w.reduced_transparency()),
            json!(!lenses.is_empty()),
        );
    }
    frame
}

fn read_frame(
    stage: &'static str,
    (viewport_width, viewport_height): (u32, u32),
    w: &mut Window,
    cx: &mut App,
    observe: impl FnOnce(&mut Window, &App) -> (Value, Vec<Value>),
) -> (Frame, Vec<[f32; 6]>) {
    let before = Instant::now();
    let (rgba, device, gpu, width, height, quads, mask_sprites) = w.inspect_frame(cx);
    let readback = millis(before);
    let scale = w.scale_factor();
    let settings = json!({
        "adapter": device, "renderer": "metal", "scale": scale,
        "viewport": {"width": viewport_width, "height": viewport_height},
        "nativeWindow": "hidden", "activation": "simulated",
        "appearance": format!("{:?}", w.appearance()),
        "reducedMotion": unsafe { gpg_reduce_motion() },
        "reducedTransparency": w.reduced_transparency(),
        "increasedContrast": w.increased_contrast(),
    });
    let (mut state, failures) = observe(w, cx);
    let lenses = w.inspect_lenses();
    if let Some(tree) = w.inspect_component_tree() {
        state["componentTree"] = tree;
    }
    state["stage"] = json!(stage);
    state["simulatedActive"] = json!(w.is_window_active());
    state["lenses"] = lenses.iter().map(|&[x,y,width,height,strength,flags]|
        json!({"x":x, "y":y, "width":width, "height":height, "strength":strength, "flags":flags as u8})
    ).collect();
    state["quads"] = json!(quads);
    state["maskSprites"] = json!(mask_sprites);
    state["drawAndReadbackMs"] = json!(readback);
    state["gpuDrawMs"] = json!(gpu);
    let mut frame = Frame {
        stage,
        width,
        height,
        rgba,
        settings,
        state,
        failures,
    };
    frame.check(
        "size",
        json!([
            (viewport_width as f32 * scale) as u32,
            (viewport_height as f32 * scale) as u32
        ]),
        json!([width, height]),
    );
    let painted = frame.rgba.chunks_exact(4).any(|p| p != &frame.rgba[..4]);
    frame.check("paint", json!(true), json!(painted));
    (frame, lenses)
}

fn report(frames: Vec<Frame>, capture: &str) {
    // Keep compression and filesystem I/O out of the interaction.
    let encoding = Instant::now();
    let mut images = Vec::new();
    let mut checkpoints = Vec::new();
    let mut failures = Vec::new();
    let mut checked = 0;
    let settings = frames[0].settings.clone();
    let failed = frames.iter().any(|f| !f.failures.is_empty());
    for frame in frames {
        if capture == "frames"
            || (capture == "failure" && failed)
            || (capture == "always" && frame.stage == "final")
        {
            image::save_buffer(
                format!("{}.png", frame.stage),
                &frame.rgba,
                frame.width,
                frame.height,
                image::ColorType::Rgba8,
            )
            .unwrap();
            images.push(frame.stage);
        }
        checked += frame.state["checked"].as_u64().unwrap();
        failures.extend(frame.failures);
        checkpoints.push(frame.state);
    }
    let result = json!({
        "settings":settings, "firstFrameMs":checkpoints[0]["atMs"], "encodeMs":millis(encoding),
        "checked":checked, "failures":failures, "images":images,
        "observations":{"checkpoints":checkpoints}
    });
    fs::write("report.json", serde_json::to_vec(&result).unwrap()).unwrap();
}

fn main() {
    let started = Instant::now();
    let mut args = env::args().skip(1);
    let scene = args.next().unwrap();
    let scenario = args.next().unwrap();
    let mode = args.next().unwrap();
    if args.next().as_deref() == Some("--tree") {
        Window::enable_inspection_tree();
    }
    let app = gpui_platform::application().with_windowing(gpui::WindowingRequest::Headless);
    app.run(move |cx: &mut App| {
        if scene == "native/library" {
            return scenes::library::run(cx, scenario, mode, started);
        }
        let handle = scenes::open(cx, &scene, &scenario);
        cx.spawn(async move |cx| {
            let contacts = touch::DirectInput::new();
            let mut frames = Vec::new();
            for mut action in scenes::actions(&scene, &scenario) {
                if let Some(delay) = action.run_loop_delay() {
                    cx.background_executor().timer(delay).await;
                }
                if scene == "native/timeline" {
                    action.follow_glide(&scenario, &frames);
                }
                let mut frame = handle
                    .update(cx, |_, w, cx| {
                        capture(&scene, &scenario, &contacts, started, &action, w, cx)
                    })
                    .unwrap();
                if scene == "native/timeline" {
                    // Host corrections and regrips retire the old observer after paint.
                    handle
                        .update(cx, |_, w, cx| {
                            action.check_timeline(w, cx, &scenario, &mut frame)
                        })
                        .unwrap();
                }
                let active = !(matches!(
                    scenario.as_str(),
                    "touch-deactivate"
                        | "touch-drag-deactivate"
                        | "touch-repeat-deactivate"
                        | "mouse-deactivate-row"
                        | "touch-deactivate-row"
                ) && frame.stage == "deactivate"
                    || scenario == "deactivate" && matches!(frame.stage, "deactivate" | "release")
                    || scenario == "glide-deactivate"
                        && matches!(frame.stage, "deactivate" | "handoff"));
                frame.check(
                    "simulatedActive",
                    json!(active),
                    frame.state["simulatedActive"].clone(),
                );
                frame.compare(&frames, &scene, &scenario);
                frame.state["atMs"] = json!(millis(started));
                frames.push(frame);
            }
            report(frames, &mode);
            cx.update(|cx| cx.quit());
        })
        .detach();
    });
}

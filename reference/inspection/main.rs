//! Installed only in the inspector's disposable Cargo workspace.
mod scenes;

use gpui::{App, Application, Window};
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

    fn compare(&mut self, prior: &[Frame], scenario: &str) {
        let initial = prior.first().unwrap_or(self);
        let changed = initial.rgba != self.rgba;
        let settings = initial.settings.clone();
        self.state["differentFromInitial"] = json!(changed);
        self.check("settings", settings, self.settings.clone());
        if matches!(self.stage, "hold" | "preview" | "stretch" | "focus") {
            self.check("pixelsChanged", json!(true), json!(changed));
        }
        // A host can commit the right value with a stuck preview. Require
        // travel at the checkpoints before release, including on reversal.
        let previous = match self.stage {
            "preview" => Some("hold"),
            "return" if scenario == "drag-reverse" => Some("preview"),
            "final" if scenario == "step-right" => Some("focus"),
            _ => None,
        };
        if let Some(stage) = previous {
            let reference = prior.iter().find(|f| f.stage == stage).unwrap();
            self.check("travel", json!(true), json!(reference.rgba != self.rgba));
        }
        if self.stage == "final" {
            let commits = matches!(scenario, "step-right" | "drag-on");
            self.check("finalPixelsChanged", json!(commits), json!(changed));
        }
    }

    fn geometry(&mut self, slider: bool, lenses: &[[f32; 6]]) {
        if self.settings["reducedTransparency"] == true {
            self.check("opaque", json!(0), json!(lenses.len()));
            return;
        }
        if slider {
            let panel = lenses.iter().find(|l| l[2] > 200.);
            self.check(
                "previewStrength",
                self.state["value"].clone(),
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
            (_, "initial" | "final") => {
                self.check("restingThumb", json!(null), json!(center));
                return;
            }
            (true, "hold" | "return") => 180.,
            (true, "stretch") => 310.,
            (false, "hold" | "return") => 171.,
            (false, "preview") => 189.,
            _ => return,
        };
        // The switch is still settling at 160 ms. Check which end it
        // reached without fitting exact intermediate widths to wall time.
        let tolerance = if slider { 1. } else { 5. };
        self.check(
            "thumbCenter",
            json!(true),
            json!(center.is_some_and(|x| (x - expected).abs() <= tolerance)),
        );
        self.state["expectedCenter"] = json!(expected);
        self.state["centerTolerance"] = json!(tolerance);
    }
}

fn capture(action: &scenes::Action, w: &mut Window, cx: &mut App) -> Frame {
    action.apply(w, cx);
    let before = Instant::now();
    let (rgba, device, gpu, width, height, _, quads) = w.inspect_frame(cx);
    let readback = millis(before);
    let stage = action.stage;
    let scale = w.scale_factor();
    let settings = json!({
        "adapter": device, "renderer": "metal", "scale": scale,
        "viewport": {"width": 360, "height": 200},
        "nativeWindow": "hidden", "activation": "simulated",
        "appearance": format!("{:?}", w.appearance()),
        "reducedMotion": unsafe { gpg_reduce_motion() },
        "reducedTransparency": w.reduced_transparency(),
        "increasedContrast": w.inspect_contrast(),
    });
    let (mut state, failures) = action.observe(w, cx);
    let lenses = w.inspect_lenses();
    state["stage"] = json!(stage);
    state["simulatedActive"] = json!(w.is_window_active());
    state["lenses"] = lenses.iter().map(|&[x,y,width,height,strength,flags]|
        json!({"x":x, "y":y, "width":width, "height":height, "strength":strength, "flags":flags as u8})
    ).collect();
    state["quads"] = json!(quads);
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
    frame.geometry(frame.state["value"].is_number(), &lenses);
    frame.check(
        "size",
        json!([(360. * scale) as u32, (200. * scale) as u32]),
        json!([width, height]),
    );
    let painted = frame.rgba.chunks_exact(4).any(|p| p != &frame.rgba[..4]);
    frame.check("paint", json!(true), json!(painted));
    frame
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
    Application::new().run(move |cx: &mut App| {
        let handle = scenes::open(cx, &scene);
        let mut frames = Vec::new();
        for action in scenes::actions(&scene, &scenario) {
            let mut frame = handle
                .update(cx, |_, w, cx| capture(&action, w, cx))
                .unwrap();
            let active =
                !(scenario == "deactivate" && matches!(frame.stage, "deactivate" | "release"));
            frame.check(
                "simulatedActive",
                json!(active),
                frame.state["simulatedActive"].clone(),
            );
            frame.compare(&frames, &scenario);
            frame.state["atMs"] = json!(millis(started));
            frames.push(frame);
        }
        report(frames, &mode);
        cx.quit();
    });
}

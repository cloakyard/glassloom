//! Installed only in the inspector's disposable Cargo workspace.
mod scenes;

use gpui::{App, Application};
use serde_json::{Value, json};
use std::{env, fs, time::Instant};

unsafe extern "C" {
    // Same live setting used by the native slider and switch.
    fn gpg_reduce_motion() -> bool;
}

fn millis(since: Instant) -> f64 {
    since.elapsed().as_secs_f64() * 1000.
}

fn main() {
    let started = Instant::now();
    let mut args = env::args().skip(1);
    let scene = args.next().unwrap();
    let scenario = args.next().unwrap();
    let capture = args.next().unwrap();
    Application::new().run(move |cx: &mut App| {
        let handle = scenes::open(cx, &scene);
        let mut frames = Vec::new();
        let mut failures = Vec::new();
        let mut checkpoints = Vec::new();
        let mut settings = Value::Null;
        let mut checked = 0;
        let mut first_frame_ms = 0.;
        for action in scenes::actions(&scene, &scenario) {
            handle.update(cx, |_, w, cx| {
                action.apply(w, cx);
                let before = Instant::now();
                let (rgba, device, gpu, width, height, glass, quads) = w.inspect_frame(cx);
                let readback = millis(before);
                if frames.is_empty() {
                    first_frame_ms = millis(started);
                }
                let stage = action.stage;
                let scale = w.scale_factor();
                let current = json!({
                    "adapter": device, "renderer": "metal", "scale": scale,
                    "viewport": {"width": 360, "height": 200},
                    "nativeWindow": "hidden", "activation": "simulated", "appearance": format!("{:?}", w.appearance()),
                    "reducedMotion": unsafe { gpg_reduce_motion() },
                    "reducedTransparency": w.reduced_transparency(),
                    "increasedContrast": w.inspect_contrast(),
                });
                if frames.is_empty() { settings = current.clone(); }
                let (mut state, errors) = action.observe(w, cx);
                checked += state["checked"].as_u64().expect("missing check count");
                failures.extend(errors);
                let lenses = w.inspect_lenses().into_iter().map(|[x,y,width,height,strength,flags]|
                    json!({"x":x, "y":y, "width":width, "height":height, "strength":strength, "flags":flags as u8})
                ).collect::<Vec<_>>();
                let changed = frames.first().is_some_and(|(_,_,_,pixels)| pixels != &rgba);
                let mut check = |name: &str, expected: Value, actual: Value| {
                    checked += 1;
                    if expected != actual {
                        failures.push(json!({"check":format!("{stage}.{name}"), "expected":expected, "actual":actual}));
                    }
                };
                check("settings", settings.clone(), current);
                let active = !(scenario == "deactivate" && matches!(stage, "deactivate"|"release"));
                check("simulatedActive", json!(active), json!(w.is_window_active()));
                state["simulatedActive"] = json!(w.is_window_active());
                check("size", json!([(360.*scale) as u32, (200.*scale) as u32]), json!([width,height]));
                check("paint", json!(true), json!(rgba.chunks_exact(4).any(|p| p != &rgba[..4])));
                if matches!(stage, "hold" | "preview" | "stretch") || (stage == "final" && scenario == "step-right") {
                    check("pixelsChanged", json!(true), json!(changed));
                }
                if !w.reduced_transparency() && (scene == "native/strength" || (!settings["reducedMotion"].as_bool().unwrap() && matches!(stage,"hold"|"preview"))) {
                    check("glass", json!(true), json!(glass > 0));
                }
                state["stage"] = json!(stage);
                state["lenses"] = json!(lenses);
                state["quads"] = json!(quads);
                state["differentFromInitial"] = json!(changed);
                state["drawAndReadbackMs"] = json!(readback);
                state["gpuDrawMs"] = json!(gpu);
                state["atMs"] = json!(millis(started));
                checkpoints.push(state);
                frames.push((stage, width, height, rgba));
            }).unwrap();
        }
        // Keep compression and filesystem I/O out of the interaction.
        let encoding = Instant::now();
        let mut images = Vec::new();
        for (stage, width, height, pixels) in frames {
            if capture == "frames" || (capture == "failure" && !failures.is_empty())
                || (capture == "always" && stage == "final") {
                image::save_buffer(format!("{stage}.png"), &pixels, width, height, image::ColorType::Rgba8).unwrap();
                images.push(stage);
            }
        }
        let result = json!({
            "settings":settings, "firstFrameMs":first_frame_ms, "encodeMs":millis(encoding),
            "checked":checked, "failures":failures, "images":images,
            "observations":{"checkpoints":checkpoints}
        });
        fs::write("report.json", serde_json::to_vec(&result).unwrap()).unwrap();
        cx.quit();
    });
}

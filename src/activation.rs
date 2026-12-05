//! Capture the same mounted specimen while focus moves between windows or apps.
use std::{path::Path, time::Duration};

use gpui::{AsyncApp, WindowHandle};

use crate::{Mode, Probe, mac};

pub async fn capture(
    handle: WindowHandle<Probe>,
    cx: &mut AsyncApp,
    directory: &Path,
    app_switch: bool,
) {
    if app_switch {
        mac::start_focus_peer();
    }
    let unfocused = if app_switch { "background" } else { "inactive" };
    let sequence: &[&str] = if app_switch {
        &["key", "inactive", "before-switch", "background", "restored"]
    } else {
        &["key", "inactive", "restored"]
    };
    for (appearance, dark) in [("light", false), ("dark", true)] {
        let output = directory.join(appearance);
        std::fs::create_dir_all(&output).unwrap();
        handle
            .update(cx, |_, w, _| mac::set_capture_appearance(w, dark))
            .unwrap();
        for scene in ["chart", "steps", "ramp"] {
            if app_switch && scene == "ramp" {
                continue;
            }
            let specimens = [
                ("backdrop", Mode::Bare, 0),
                ("gpui-clear", Mode::Glass, 0),
                ("swiftui-clear", Mode::SwiftUI, 0),
                ("gpui-regular", Mode::Glass, 50),
                ("swiftui-regular", Mode::SwiftUI, 50),
                ("gpui-frosted", Mode::Glass, 100),
                ("swiftui-frosted", Mode::SwiftUI, 100),
            ];
            for (specimen, mode, strength) in specimens {
                if scene == "ramp" && mode == Mode::Glass {
                    continue;
                }
                handle
                    .update(cx, |view, _, cx| {
                        view.mode = mode;
                        view.percent = strength;
                        view.neutral = scene == "steps";
                        view.calibration_ramp = scene == "ramp";
                        cx.notify();
                    })
                    .unwrap();
                for &state in sequence {
                    let key = matches!(state, "key" | "before-switch" | "restored");
                    if state == "background" || (app_switch && state == "restored") {
                        mac::set_application_focus(key);
                    } else {
                        handle
                            .update(cx, |_, w, _| mac::set_capture_key(w, key))
                            .unwrap();
                    }
                    cx.background_executor()
                        .timer(Duration::from_millis(800))
                        .await;
                    if scene == "ramp" && state != "inactive" {
                        continue;
                    }
                    let path = output.join(format!("{scene}-{specimen}-{state}.png"));
                    save(handle, cx, &path, key).await;
                }
                println!("Captured {appearance} {scene} {specimen}");
            }
        }
        // Keep the fixture inactive while changing the app-owned strength.
        handle
            .update(cx, |view, w, cx| {
                view.mode = Mode::Glass;
                view.neutral = false;
                view.calibration_ramp = false;
                if app_switch {
                    mac::set_application_focus(false);
                } else {
                    mac::set_capture_key(w, false);
                }
                cx.notify();
            })
            .unwrap();
        for percent in (0..=100).step_by(5) {
            handle
                .update(cx, |view, _, cx| {
                    view.percent = percent;
                    cx.notify();
                })
                .unwrap();
            cx.background_executor()
                .timer(Duration::from_millis(650))
                .await;
            save(
                handle,
                cx,
                &output.join(format!("strength-{percent:03}-{unfocused}.png")),
                false,
            )
            .await;
        }
        if app_switch {
            mac::set_application_focus(true);
            cx.background_executor()
                .timer(Duration::from_millis(800))
                .await;
        }
        handle
            .update(cx, |_, w, _| mac::set_capture_key(w, true))
            .unwrap();
    }
}

async fn save(handle: WindowHandle<Probe>, cx: &mut AsyncApp, path: &Path, key: bool) {
    let written = handle.update(cx, |_, window, _| {
        if window.is_window_active() != key {
            eprintln!("Expected window key status {key} before {}. Let the fixture complete its focus transitions.", path.display());
            std::process::exit(1);
        }
        mac::capture(window, path)
    }).unwrap();
    if !written.await.unwrap_or(false) {
        eprintln!("Could not capture {}", path.display());
        std::process::exit(1);
    }
}

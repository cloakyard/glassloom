//! Capture one unchanged specimen through an actual AppKit key-window round trip.
use std::{path::Path, time::Duration};

use gpui::{AsyncApp, WindowHandle};

use crate::{Mode, Probe, mac};

pub async fn capture(handle: WindowHandle<Probe>, cx: &mut AsyncApp, directory: &Path) {
    for (appearance, dark) in [("light", false), ("dark", true)] {
        let output = directory.join(appearance);
        std::fs::create_dir_all(&output).unwrap();
        handle
            .update(cx, |_, w, _| mac::set_capture_appearance(w, dark))
            .unwrap();
        for scene in ["chart", "steps", "ramp"] {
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
                for (state, key) in [("key", true), ("inactive", false), ("restored", true)] {
                    handle
                        .update(cx, |_, w, _| mac::set_capture_key(w, key))
                        .unwrap();
                    cx.background_executor()
                        .timer(Duration::from_millis(800))
                        .await;
                    if scene == "ramp" && state != "inactive" {
                        continue;
                    }
                    let path = output.join(format!("{scene}-{specimen}-{state}.png"));
                    let written = handle
                        .update(cx, |_, w, _| {
                            assert_eq!(
                                w.is_window_active(),
                                key,
                                "GPUI activation at {}",
                                path.display()
                            );
                            mac::capture(w, &path)
                        })
                        .unwrap();
                    assert!(
                        written.await.unwrap_or(false),
                        "capture failed at {}",
                        path.display()
                    );
                }
                println!("Captured {appearance} {scene} {specimen}");
            }
        }
    }
}

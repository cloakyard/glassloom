//! Rebuild the actual Metal backing layer without reopening the window.
use crate::{Mode, Probe, mac};
use glassloom::{GlassBuffering, use_system_window_background};
use gpui::{AsyncApp, WindowBackgroundAppearance, WindowHandle, px, size};
use std::{path::Path, time::Duration};

pub async fn capture(handle: WindowHandle<Probe>, cx: &mut AsyncApp, dir: &Path) {
    for (phase, width, height) in [
        ("initial", 700., 364.),
        ("resized", 804., 404.),
        ("restored", 700., 364.),
    ] {
        handle
            .update(cx, |_, window, _| {
                // Test the default before setting any appearance. The resized
                // window takes the same transparent path as Library Settings.
                if phase == "resized" {
                    window.set_background_appearance(WindowBackgroundAppearance::Transparent);
                } else if phase == "restored" {
                    window.set_background_appearance(WindowBackgroundAppearance::Opaque);
                }
                assert_eq!(
                    use_system_window_background(window),
                    phase == "resized",
                    "unexpected Metal background at {phase}"
                );
                window.resize(size(px(width), px(height)));
            })
            .unwrap();
        cx.background_executor()
            .timer(Duration::from_millis(450))
            .await;
        handle
            .update(cx, |_, window, _| {
                let mode = if phase == "resized" {
                    GlassBuffering::Double
                } else {
                    GlassBuffering::Triple
                };
                assert!(mode.apply(window));
            })
            .unwrap();
        for (name, mode, shifted, replace) in [
            ("swiftui-a", Mode::SwiftUI, false, false),
            ("swiftui-b", Mode::SwiftUI, true, false),
            ("a", Mode::Glass, false, false),
            ("b", Mode::Glass, true, false),
            ("recovered-a", Mode::Glass, false, true),
            ("recovered-b", Mode::Glass, true, true),
        ] {
            handle
                .update(cx, |view, window, cx| {
                    if replace {
                        mac::replace_surface(window);
                    }
                    view.percent = 50;
                    view.mode = mode;
                    view.shifted = shifted;
                    cx.notify();
                })
                .unwrap();
            cx.background_executor()
                .timer(Duration::from_millis(550))
                .await;
            let path = dir.join(format!("{phase}-{name}.png"));
            let written = handle.update(cx, |_, w, _| mac::capture(w, &path)).unwrap();
            assert!(
                written.await.unwrap_or(false),
                "capture failed at {phase}-{name}"
            );
            println!("Captured {phase}-{name}");
        }
    }
}

//! Rebuild the actual Metal backing layer without reopening the window.
use crate::{Mode, Probe, mac};
use glassloom::{GlassBuffering, use_system_window_background, window_backdrop};
use gpui::{
    AnyWindowHandle, AsyncApp, Context, Render, Window, WindowBackgroundAppearance, WindowHandle,
    div, prelude::*, px, rgb, size,
};
use std::{path::Path, time::Duration};

struct ClearRoot;

impl Render for ClearRoot {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        div()
            .size_full()
            .child(div().w(px(40.)).h_full().bg(rgb(0x347feb)))
    }
}

pub async fn capture(handle: WindowHandle<Probe>, cx: &mut AsyncApp, dir: &Path) {
    use GlassBuffering::{Double, Triple};
    use WindowBackgroundAppearance::{Blurred, Opaque, Transparent};
    for (phase, width, height, background, buffering) in [
        ("initial", 700., 364., Opaque, Triple),
        ("resized", 804., 404., Transparent, Double),
        ("blurred", 804., 404., Blurred, Double),
        ("blur-resized", 700., 364., Blurred, Triple),
        ("unblurred", 700., 364., Transparent, Triple),
        ("restored", 700., 364., Opaque, Triple),
    ] {
        handle
            .update(cx, |_, window, _| {
                // Exercise the default first. Reapplying blur before resize
                // must keep a single effect view underneath the Metal host.
                if phase != "initial" {
                    window.set_background_appearance(background);
                }
                if background == Blurred {
                    // Installing the solid Settings color here would mask
                    // a stale background when entering blur from transparency.
                    assert!(
                        window_backdrop(window).is_none(),
                        "solid backdrop at {phase}"
                    );
                } else {
                    assert_eq!(
                        use_system_window_background(window),
                        background == Transparent,
                        "unexpected Metal background at {phase}"
                    );
                }
                window.resize(size(px(width), px(height)));
            })
            .unwrap();
        cx.background_executor()
            .timer(Duration::from_millis(450))
            .await;
        handle
            .update(cx, |_, window, _| {
                assert!(buffering.apply(window));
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

    // The full-size chart hides the clear alpha. Leave a transparent opening
    // next to an opaque stripe and wait out the display's one-second boost.
    let handle = AnyWindowHandle::from(handle);
    handle
        .update(cx, |_, w, cx| {
            w.replace_root(cx, |_, _| ClearRoot);
        })
        .unwrap();
    cx.background_executor()
        .timer(Duration::from_millis(1400))
        .await;
    for (name, background) in [
        ("idle-opaque", None),
        ("idle-transparent", Some(Transparent)),
        ("idle-blurred", Some(Blurred)),
        ("idle-unblurred", Some(Transparent)),
        ("idle-redrawn", None),
        ("idle-restored", Some(Opaque)),
    ] {
        if let Some(mode) = background {
            handle
                .update(cx, |_, w, _| w.set_background_appearance(mode))
                .unwrap();
        } else if name == "idle-redrawn" {
            // Independent control for the same background with a forced redraw.
            handle.update(cx, |_, w, _| w.refresh()).unwrap();
        }
        cx.background_executor()
            .timer(Duration::from_millis(450))
            .await;
        let path = dir.join(format!("{name}.png"));
        let written = handle.update(cx, |_, w, _| mac::capture(w, &path)).unwrap();
        assert!(written.await.unwrap_or(false), "capture failed at {name}");
        println!("Captured {name}");
    }
}

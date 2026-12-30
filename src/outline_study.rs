//! Repeat the table and sidebar studies with AppKit actions for specific
//! steps. Missing targets fail the replay instead of falling back to input.
use gpui::{
    App, Application, Bounds, Keystroke, Window, WindowBounds, WindowOptions, prelude::*, px, size,
};
use std::{
    ffi::{CString, c_char, c_void},
    path::{Path, PathBuf},
    time::Duration,
};

unsafe extern "C" {
    fn probe_outline_record(
        view: *mut c_void,
        file: *const c_char,
        step: *const c_char,
        input: *const c_char,
        navigation: bool,
    ) -> bool;
    fn probe_outline_action(view: *mut c_void, action: u8, name: *const c_char) -> bool;
}

#[derive(Clone, Copy)]
pub enum Action {
    Select,
    Expand,
    Collapse,
    Sort,
    Press,
    Menu,
    Reveal,
    Focus,
    RejectStale,
}

impl Action {
    pub fn invoke(self, w: &Window, target: &str) {
        let name = CString::new(target).unwrap();
        assert!(
            unsafe { probe_outline_action(crate::mac::host(w), self as u8, name.as_ptr()) },
            "AppKit target {target}"
        );
    }
}

pub fn table(step: &str) -> Option<(Action, &'static str)> {
    use Action::*;
    Some(match step {
        "parent" => (Select, "Albums"),
        "numeric" => (Sort, "Tracks"),
        "reverse" => (Sort, "Tracks, ascending"),
        "restored" => (Sort, "Title"),
        "open-click" | "open" => (Expand, "Albums"),
        "choose" => (Select, "Blue Hour"),
        "close-click" => (Collapse, "Albums"),
        "selected" => (Select, "Cascade"),
        "hidden" => (Press, "Hide Genre"),
        "shown" => (Press, "Show Genre"),
        "manual" => (Press, "Move to top"),
        "command-top" | "command-middle" | "command-bottom" => (Menu, "Cascade"),
        "menu-down" => (Press, "Move down"),
        "menu-up" => (Press, "Move up"),
        _ => return None,
    })
}

pub fn sidebar(step: &str) -> Option<(Action, &'static str)> {
    use Action::*;
    Some(match step {
        "saved" => (Select, "Saved"),
        "expanded" => (Expand, "Local"),
        "hidden" => (Collapse, "Local"),
        "projects" | "reopened" => (Expand, "Projects"),
        "design" => (Expand, "Design"),
        "icons" => (Select, "Icons"),
        "folded" => (Collapse, "Projects"),
        _ => return None,
    })
}

pub fn record(w: &Window, dir: &Path, step: &str, action: Option<(Action, &str)>) {
    snapshot(w, dir, step, action, false)
}

fn snapshot(w: &Window, dir: &Path, step: &str, action: Option<(Action, &str)>, navigation: bool) {
    let path = CString::new(dir.join("outline.jsonl").as_os_str().as_encoded_bytes()).unwrap();
    let step = CString::new(step).unwrap();
    let action = CString::new(action.map_or("", |(_, name)| name)).unwrap();
    assert!(unsafe {
        probe_outline_record(
            crate::mac::host(w),
            path.as_ptr(),
            step.as_ptr(),
            action.as_ptr(),
            navigation,
        )
    });
}

// The short sidebar fits six lines, including both section headings.
// The table retains its normal size for direct comparison with SwiftUI.
enum Input {
    Presentation(glassloom::GlassControlPresentation),
    Initial,
    AX(Action, &'static str),
    Key(&'static str),
}

/// Change the profile on the existing window while an AX-selected row owns
/// keyboard focus. Changing input devices alone must never change row size.
pub fn presentation(dir: PathBuf, dark: bool, table: bool) {
    use Input::*;
    use glassloom::GlassControlPresentation::{Desktop, Touch};
    if table {
        run(
            dir,
            dark,
            (560., 328.),
            &[
                ("initial", Initial),
                ("select", AX(Action::Select, "Cascade")),
                ("touch", Presentation(Touch)),
                ("next", Key("down")),
                ("desktop", Presentation(Desktop)),
                ("back", Key("up")),
                ("again", Presentation(Touch)),
            ],
            |_, _| super::table_study::scene::Library::new(true),
        );
    } else {
        run(
            dir,
            dark,
            (520., 352.),
            &[
                ("initial", Initial),
                ("select", AX(Action::Select, "Saved")),
                ("touch", Presentation(Touch)),
                ("next", Key("down")),
                ("desktop", Presentation(Desktop)),
                ("back", Key("up")),
                ("again", Presentation(Touch)),
            ],
            |w, cx| super::sidebar_study::scene::Library::new(true, w, cx),
        );
    }
}

pub fn navigate(dir: PathBuf, dark: bool, table: bool, inspect: bool) {
    use Action::*;
    use Input::*;
    let steps: &[(&str, Input)] = if inspect {
        &[]
    } else if table {
        &[
            ("initial", Initial),
            ("bottom", AX(Reveal, "Wind")),
            ("first", AX(Select, "Albums")),
            ("last", AX(Focus, "Wind")),
            ("previous", Key("up")),
            ("top", AX(Reveal, "Albums")),
            ("return", AX(Select, "Surf")),
            ("sorted", AX(Sort, "Tracks")),
            ("reverse", AX(Sort, "Tracks, ascending")),
            ("restored", AX(Sort, "Title")),
            ("folder", AX(Focus, "Albums")),
            ("expanded", AX(Expand, "Albums")),
            ("end", AX(Select, "Wind")),
            ("child", AX(Select, "Blue Hour")),
            ("closed", AX(Collapse, "Albums")),
        ]
    } else {
        &[
            ("initial", Initial),
            ("local", AX(Select, "Local")),
            ("expanded", AX(Expand, "Local")),
            ("projects", AX(Expand, "Projects")),
            ("design", AX(Expand, "Design")),
            ("deep", AX(Reveal, "Icons")),
            ("icons", AX(Focus, "Icons")),
            ("first", AX(Select, "Inbox")),
            ("last", AX(Select, "Notes")),
            ("previous", Key("up")),
            ("fold", AX(Collapse, "Projects")),
            ("stale-child", AX(RejectStale, "Icons")),
            ("reopen", AX(Expand, "Projects")),
            ("insert", Key("i")),
            ("shared", AX(Focus, "Shared")),
            ("reverse", Key("m")),
            ("remove", Key("d")),
            ("stale-slot", AX(RejectStale, "Shared")),
            ("next", Key("down")),
        ]
    };
    if table {
        run(dir, dark, (560., 328.), steps, |_, _| {
            super::table_study::scene::Library::new(true)
        });
    } else {
        run(dir, dark, (520., 192.), steps, |w, cx| {
            super::sidebar_study::scene::Library::new(true, w, cx)
        });
    }
}

fn run<T: Render + 'static>(
    dir: PathBuf,
    dark: bool,
    dimensions: (f32, f32),
    steps: &'static [(&'static str, Input)],
    build: fn(&mut Window, &mut App) -> T,
) {
    if !steps.is_empty() {
        std::fs::write(dir.join("outline.jsonl"), []).unwrap();
    }
    Application::new().run(move |cx: &mut App| {
        // AppKit rounds the two edges of a half-point centered window
        // independently. A 193 pt viewport exposes a sliver of a seventh
        // sidebar row and changes the scroll target seen by AX clients.
        let mut bounds = Bounds::centered(None, size(px(dimensions.0), px(dimensions.1)), cx);
        bounds.origin.x = bounds.origin.x.floor();
        bounds.origin.y = bounds.origin.y.floor();
        let handle = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    crate::mac::set_capture_appearance(w, dark);
                    cx.new(|cx| build(w, cx))
                },
            )
            .unwrap();
        cx.activate(true);
        handle.update(cx, |_, w, _| w.resize(bounds.size)).unwrap();
        if steps.is_empty() {
            // Leave the example idle while an independent AX client drives it.
            return;
        }
        cx.spawn(async move |cx| {
            cx.background_executor()
                .timer(Duration::from_millis(500))
                .await;
            for &(name, ref input) in steps {
                println!("navigation {name}");
                let action = match *input {
                    Input::Initial => None,
                    Input::Presentation(profile) => {
                        cx.update(|cx| profile.apply(cx)).unwrap();
                        None
                    }
                    Input::AX(action, label) => {
                        handle
                            .update(cx, |_, w, _| action.invoke(w, label))
                            .unwrap();
                        Some((action, label))
                    }
                    Input::Key(key) => {
                        gpui::AnyWindowHandle::from(handle)
                            .update(cx, |_, w, app| {
                                w.dispatch_keystroke(Keystroke::parse(key).unwrap(), app);
                            })
                            .unwrap();
                        None
                    }
                };
                cx.background_executor()
                    .timer(Duration::from_millis(250))
                    .await;
                if !matches!(input, Input::Initial) {
                    // The AX tree can already describe Local while the last
                    // presented drawable still shows Inbox. GPUI runs frame
                    // callbacks before presentation. Cross one complete frame
                    // before sampling both AX and ScreenCaptureKit, once.
                    let (presented, ready) = futures_channel::oneshot::channel();
                    handle
                        .update(cx, |_, w, _| {
                            w.on_next_frame(move |w, _| {
                                w.on_next_frame(move |_, _| {
                                    let _ = presented.send(());
                                });
                            });
                        })
                        .unwrap();
                    ready.await.expect("window closed before outline capture");
                }
                let capture = handle
                    .update(cx, |_, w, _| {
                        snapshot(w, &dir, name, action, true);
                        crate::mac::capture(w, &dir.join(format!("{name}.png")))
                    })
                    .unwrap();
                assert!(capture.await.unwrap());
            }
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}

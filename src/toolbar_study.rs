//! Play the same command and pane transitions as the Linux and Windows desktops.
#[path = "../crates/glassloom/examples/adaptive_toolbar/scene.rs"]
mod scene;
use gpui::{
    App, Application, Bounds, Keystroke, WindowBounds, WindowOptions, prelude::*, px, size,
};
use std::{
    ffi::{CString, c_char, c_void},
    path::PathBuf,
    time::Duration,
};

unsafe extern "C" {
    fn probe_toolbar_access(view: *mut c_void, step: *const c_char) -> bool;
    fn probe_toolbar_compose(view: *mut c_void, step: *const c_char) -> bool;
    fn probe_toolbar_record(
        view: *mut c_void,
        directory: *const c_char,
        step: *const c_char,
        search: bool,
    ) -> bool;
}

pub fn run(dir: PathBuf, dark: bool, mode: &str) {
    let composing = mode == "--capture-toolbar-composition";
    let search = composing || mode == "--capture-toolbar-search";
    let bidi = mode == "--capture-toolbar-bidi";
    let captions = mode == "--capture-toolbar-captions";
    let direction = mode == "--capture-toolbar-direction";
    let focus_study = mode == "--capture-toolbar-focus";
    let focus = search || bidi || direction || captions || focus_study;
    let early_dir = dir.join("early");
    if focus_study {
        std::fs::create_dir_all(&early_dir).unwrap();
        let old = early_dir.join("tree.json");
        if old.exists() {
            std::fs::remove_file(old).unwrap();
        }
    }
    let steps = if focus {
        let old = dir.join("tree.json");
        if old.exists() {
            std::fs::remove_file(old).unwrap();
        }
        if composing {
            "seed:ime
mark:ime
compact:width:240
narrow:width:180
restore:width:640
convert:ime
commit:ime
undo:cmd-z
redo:cmd-shift-z
preedit:ime
unmark:ime
undo-unmark:cmd-z
ax-value:access
ax-range:access
ax-replace:g"
        } else if search {
            include_str!("../ports/toolbar_search.steps")
        } else if bidi {
            include_str!("../ports/toolbar_bidi.steps")
        } else if direction {
            include_str!("../ports/toolbar_direction.steps")
        } else if captions {
            include_str!("../ports/toolbar_captions.steps")
        } else {
            include_str!("../ports/toolbar_focus.steps")
        }
    } else {
        include_str!("../ports/adaptive_toolbar.steps")
    };
    Application::new().run(move |cx: &mut App| {
        let bounds = Bounds::centered(
            None,
            size(
                px(if bidi || captions { 360. } else { 640. }),
                px(if search { 240. } else { 280. }),
            ),
            cx,
        );
        let handle = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    crate::mac::set_capture_appearance(w, dark);
                    cx.new(|cx| {
                        if search {
                            scene::Places::search_study(w, cx)
                        } else if bidi {
                            scene::Places::bidi_study(w, cx)
                        } else if direction {
                            scene::Places::direction_study(w, cx)
                        } else if captions {
                            scene::Places::caption_study(w, cx)
                        } else if focus {
                            scene::Places::focus_study(w, cx)
                        } else {
                            scene::Places::new(cx, true)
                        }
                    })
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            cx.background_executor()
                .timer(Duration::from_millis(500))
                .await;
            for line in steps.lines() {
                let parts: Vec<_> = line.split(':').collect();
                match &parts[..] {
                    [_] => {}
                    [step, "access"] => {
                        let host = handle.update(cx, |_, w, _| crate::mac::host(w)).unwrap();
                        let step = CString::new(*step).unwrap();
                        assert!(unsafe { probe_toolbar_access(host, step.as_ptr()) });
                    }
                    [step, "ime"] => {
                        // Cocoa calls back into GPUI. End the window update first.
                        let host = handle.update(cx, |_, w, _| crate::mac::host(w)).unwrap();
                        let step = CString::new(*step).unwrap();
                        assert!(unsafe { probe_toolbar_compose(host, step.as_ptr()) });
                    }
                    [_, "width", width] => {
                        let width = px(width.parse().unwrap());
                        handle
                            .update(cx, |_, w, _| w.resize(size(width, px(240.))))
                            .unwrap();
                    }
                    [_, key] => {
                        gpui::AnyWindowHandle::from(handle)
                            .update(cx, |_, w, app| {
                                w.dispatch_keystroke(Keystroke::parse(key).unwrap(), app);
                            })
                            .unwrap();
                    }
                    [_, x, y] => {
                        let at = gpui::point(px(x.parse().unwrap()), px(y.parse().unwrap()));
                        for phase in [0, 2] {
                            handle
                                .update(cx, |_, w, _| crate::mac::strength_pointer(w, phase, at))
                                .unwrap();
                            cx.background_executor()
                                .timer(Duration::from_millis(70))
                                .await;
                        }
                    }
                    _ => panic!("unexpected toolbar step"),
                }
                cx.background_executor()
                    .timer(Duration::from_millis(300))
                    .await;
                let name = parts[0];
                // A width change can update the AX tree a frame before the
                // compositor presents it. Keep both observations, including
                // the first pixels, without sending the keystroke again.
                let reflow = focus_study && matches!(&parts[..], [_, "f5" | "f6" | "f7" | "f8"]);
                if reflow {
                    let path = CString::new(early_dir.as_os_str().as_encoded_bytes()).unwrap();
                    let step = CString::new(name).unwrap();
                    let host = handle.update(cx, |_, w, _| crate::mac::host(w)).unwrap();
                    assert!(unsafe {
                        probe_toolbar_record(host, path.as_ptr(), step.as_ptr(), false)
                    });
                }
                if reflow || name == "cancel" || name.starts_with("press-") {
                    // Keep the first presentation as well as the settled
                    // frame. Do not repeat the input or force a redraw.
                    let early = handle
                        .update(cx, |_, w, _| {
                            crate::mac::capture(w, &dir.join(format!("{name}-early.png")))
                        })
                        .unwrap();
                    assert!(early.await.unwrap());
                    cx.background_executor()
                        .timer(Duration::from_millis(800))
                        .await;
                }
                if focus {
                    let path = CString::new(dir.as_os_str().as_encoded_bytes()).unwrap();
                    let step = CString::new(name).unwrap();
                    // NSTextInputClient re-enters GPUI to read the selection.
                    // Release the window borrow before querying the live NSView.
                    let host = handle.update(cx, |_, w, _| crate::mac::host(w)).unwrap();
                    assert!(unsafe {
                        probe_toolbar_record(host, path.as_ptr(), step.as_ptr(), search)
                    });
                }
                let capture = handle
                    .update(cx, |_, w, _| {
                        crate::mac::capture(w, &dir.join(format!("{name}.png")))
                    })
                    .unwrap();
                assert!(capture.await.unwrap());
                println!("frame {name}");
            }
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}

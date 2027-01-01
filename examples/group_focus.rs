//! Exercise GlassGroup with three checkboxes and compare the actual AppKit tree.
#[cfg(not(target_os = "macos"))]
fn main() {
    eprintln!("The hidden AppKit comparison requires macOS.");
}

#[cfg(target_os = "macos")]
fn main() {
    probe::run()
}

#[cfg(target_os = "macos")]
mod probe {
    use glassloom::{GlassCheckbox, GlassGroup};
    use gpui::{
        Bounds, Context, FocusHandle, Keystroke, Render, Window, WindowBounds, WindowOptions, div,
        prelude::*, px, size,
    };
    use raw_window_handle::{HasWindowHandle, RawWindowHandle};
    use std::ffi::{CString, c_char, c_void};

    unsafe extern "C" {
        fn probe_group_activate_ax(host: *mut c_void);
        fn probe_group_ax(host: *mut c_void, step: *const c_char, focus: *const c_char);
        fn probe_group_reference();
    }

    const NAMES: [&str; 3] = ["First", "Second", "Outside"];

    struct Row {
        focus: [FocusHandle; 3],
        values: [bool; 3],
        count: usize,
        reversed: bool,
    }

    impl Render for Row {
        fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
            let checkbox = |i: usize| {
                let target = cx.weak_entity();
                GlassCheckbox::new(NAMES[i], NAMES[i], self.values[i], move |checked, _, cx| {
                    target
                        .update(cx, |row, cx| {
                            row.values[i] = checked;
                            cx.notify();
                        })
                        .unwrap();
                })
                .track_focus(&self.focus[i])
                .labels_hidden(true)
            };
            let members = GlassGroup::new().children((0..self.count).map(checkbox));
            let pad = |item| div().flex().px(px(4.)).child(item);
            let frame = |item| div().flex().w(px(30.)).child(item);
            let group = if self.reversed {
                members.each(frame).each(pad)
            } else {
                members.each(pad).each(frame)
            };
            div()
                .flex()
                .items_center()
                .gap(px(6.))
                .size_full()
                .children(group)
                .child(checkbox(2))
        }
    }

    fn host(window: &Window) -> *mut c_void {
        let RawWindowHandle::AppKit(handle) =
            HasWindowHandle::window_handle(window).unwrap().as_raw()
        else {
            unreachable!()
        };
        handle.ns_view.as_ptr()
    }

    pub fn run() {
        if std::env::args().nth(1).as_deref() == Some("--reference") {
            unsafe { probe_group_reference() }
            return;
        }
        gpui_platform::application().run(|cx| {
            let bounds = Bounds::centered(None, size(px(160.), px(60.)), cx);
            let app = cx
                .open_window_sync(
                    WindowOptions {
                        window_bounds: Some(WindowBounds::Windowed(bounds)),
                        show: false,
                        focus: false,
                        titlebar: None,
                        ..Default::default()
                    },
                    |w, cx| {
                        // Activate the lazily constructed AppKit tree before
                        // the first frame, while the window owns the view.
                        unsafe { probe_group_activate_ax(host(w)) };
                        cx.new(|cx| {
                            let focus = NAMES.map(|_| cx.focus_handle().tab_stop(true));
                            w.focus(&focus[0], cx);
                            Row {
                                focus,
                                count: 2,
                                reversed: false,
                                values: [false; 3],
                            }
                        })
                    },
                )
                .unwrap();
            cx.spawn(async move |cx| {
                for step in [
                    "start",
                    "first-on",
                    "next",
                    "second-on",
                    "outside",
                    "omit",
                    "back",
                    "out",
                    "reinsert",
                    "empty",
                    "alone",
                    "outside-on",
                    "restored",
                    "prev",
                    "reverse",
                    "normal",
                    "first",
                    "wrap-back",
                    "wrap-next",
                ] {
                    if matches!(step, "first-on" | "second-on" | "outside-on") {
                        cx.update_window(app.into(), |_, w, cx| {
                            w.dispatch_keystroke(Keystroke::parse("space").unwrap(), cx);
                        })
                        .unwrap();
                    } else {
                        app.update(cx, |row, w, cx| {
                            match step {
                                "next" | "outside" | "out" | "alone" | "wrap-next" => {
                                    w.focus_next(cx)
                                }
                                "back" | "prev" | "first" | "wrap-back" => w.focus_prev(cx),
                                "omit" => row.count = 1,
                                "empty" => row.count = 0,
                                "restored" | "reinsert" => row.count = 2,
                                "reverse" => row.reversed = true,
                                "normal" => row.reversed = false,
                                _ => {}
                            }
                            cx.notify();
                        })
                        .unwrap();
                    }
                    for _ in 0..3 {
                        cx.update_window(app.into(), |_, w, cx| w.draw(cx).clear(cx))
                            .unwrap();
                    }
                    // Read AppKit after pending view updates on the main queue.
                    cx.background_executor()
                        .timer(std::time::Duration::from_millis(10))
                        .await;
                    app.update(cx, |row, w, _| {
                        let step = CString::new(step).unwrap();
                        let focused = row
                            .focus
                            .iter()
                            .position(|h| h.is_focused(w))
                            .map(|i| NAMES[i])
                            .unwrap_or("");
                        let focused = CString::new(focused).unwrap();
                        // This runs on the main thread while the GPUI window and
                        // both C strings are alive. The collector only reads them.
                        unsafe { probe_group_ax(host(w), step.as_ptr(), focused.as_ptr()) }
                    })
                    .unwrap();
                }
                cx.update(|cx| cx.quit());
            })
            .detach();
        });
    }
}

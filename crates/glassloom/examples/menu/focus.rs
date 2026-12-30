//! Run the menu example with --focus-study to replay changes to a live
//! trigger and a context popup between two editable fields.
use super::*;
use glassloom::{
    GlassTextField,
    gpui::{AsyncApp, Entity, FocusHandle, Focusable, Keystroke, WindowHandle, point},
};
use std::time::Duration;

#[derive(Clone, Copy, PartialEq)]
enum Change {
    None,
    Disabled,
    Empty,
    RowDisabled,
}

struct Study {
    menu: FocusHandle,
    fields: [Entity<GlassTextField>; 2],
    change: Change,
    popup: Option<GlassMenu>,
}

fn action(_: &mut Window, _: &mut App) {
    panic!("A stale command ran");
}

impl Render for Study {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let trigger = GlassMenu::new("edit", "Edit").track_focus(&self.menu);
        let trigger = match self.change {
            Change::None => trigger.item("Restore", action),
            Change::Disabled => trigger.item("Restore", action).disabled(true),
            Change::Empty => trigger,
            Change::RowDisabled => trigger.disabled_item("Restore"),
        };
        div()
            .size_full()
            .flex()
            .flex_col()
            .p(px(20.))
            .gap(px(12.))
            .child(self.fields[0].clone())
            .child(trigger)
            .child(self.fields[1].clone())
            .children(self.popup.clone())
    }
}

fn draw(app: WindowHandle<Study>, cx: &mut AsyncApp) {
    for _ in 0..3 {
        cx.update_window(app.into(), |_, w, cx| {
            #[cfg(gpui_accesskit)]
            w.draw(cx).clear(cx);
            #[cfg(not(gpui_accesskit))]
            w.draw(cx).clear();
        })
        .unwrap();
    }
}

fn focus(handle: &FocusHandle, w: &mut Window, _cx: &mut App) {
    #[cfg(gpui_accesskit)]
    w.focus(handle, _cx);
    #[cfg(not(gpui_accesskit))]
    w.focus(handle);
}

fn replay(app: WindowHandle<Study>, cx: &mut AsyncApp) {
    use Change::{Disabled, Empty, RowDisabled};
    use Surface::{Closed, Open, Popup};
    #[derive(Clone, Copy, PartialEq)]
    enum Surface {
        Closed,
        Open,
        Popup,
    }

    let mut failed = 0;
    for (step, surface, change, redirect, expected) in [
        ("disable-closed", Closed, Disabled, None, "after"),
        ("disable-open", Open, Disabled, None, "after"),
        ("empty-open", Open, Empty, None, "after"),
        ("remove-selection", Open, RowDisabled, None, "menu"),
        ("disable-popup", Popup, Disabled, None, "before"),
        ("redirect-popup", Popup, Disabled, Some(1), "after"),
        ("redirect-trigger", Open, Disabled, Some(0), "before"),
    ] {
        app.update(cx, |s, _, cx| {
            s.change = Change::None;
            s.popup = None;
            cx.notify();
        })
        .unwrap();
        draw(app, cx);
        app.update(cx, |s, w, cx| {
            assert!(w.is_window_active(), "The study requires the front window");
            if surface == Popup {
                focus(&s.fields[0].focus_handle(cx), w, cx);
                s.popup = Some(
                    GlassMenu::new("point", "Context")
                        .item("Restore", action)
                        .open_at(point(px(40.), px(90.)), w, cx),
                );
            } else {
                focus(&s.menu, w, cx);
            }
            cx.notify();
        })
        .unwrap();
        draw(app, cx);
        if surface != Closed {
            cx.update_window(app.into(), |_, w, cx| {
                assert!(w.dispatch_keystroke(Keystroke::parse("down").unwrap(), cx));
            })
            .unwrap();
            draw(app, cx);
        }
        app.update(cx, |s, w, cx| {
            if let Some(menu) = s.popup.take() {
                assert!(menu.is_popup_open(cx));
                s.popup = Some(menu.disabled(true));
            } else {
                assert!(s.menu.is_focused(w));
                s.change = change;
            }
            if let Some(index) = redirect {
                focus(&s.fields[index].focus_handle(cx), w, cx);
            }
            cx.notify();
        })
        .unwrap();
        draw(app, cx);
        app.update(cx, |s, w, cx| {
            assert!(!s.popup.as_ref().is_some_and(|m| m.is_popup_open(cx)));
            let actual = if s.fields[0].focus_handle(cx).is_focused(w) {
                "before"
            } else if s.fields[1].focus_handle(cx).is_focused(w) {
                "after"
            } else if s.menu.is_focused(w) {
                "menu"
            } else {
                "none"
            };
            let rendered = w.focused(cx).is_some_and(|h| h.is_rendered(w));
            println!("{step} {actual} rendered={rendered}");
            if actual != expected || !rendered {
                failed += 1;
            }
        })
        .unwrap();
    }
    if failed != 0 {
        eprintln!("{failed} menu focus checks failed");
        std::process::exit(1);
    }
}

pub(super) fn run(cx: &mut App) {
    let app = cx.open_window(
        WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(
                None,
                size(px(360.), px(260.)),
                cx,
            ))),
            ..Default::default()
        },
        |w, cx| {
            w.set_window_title("Menu focus");
            cx.new(|cx| Study {
                menu: cx.focus_handle(),
                fields: ["Before", "After"]
                    .map(|label| cx.new(|cx| GlassTextField::new(label, w, cx))),
                change: Change::None,
                popup: None,
            })
        },
    );
    cx.activate(true);
    cx.spawn(async move |cx| {
        #[cfg(gpui_accesskit)]
        let app = app.await.unwrap();
        #[cfg(not(gpui_accesskit))]
        let app = app.unwrap();
        cx.background_executor()
            .timer(Duration::from_millis(650))
            .await;
        replay(app, cx);
        println!("Passed 7 menu focus changes");
        let _ = cx.update(|cx| cx.quit());
    })
    .detach();
}

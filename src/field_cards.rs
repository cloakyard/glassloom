//! Exercise custom and default editing chrome on the same live fields.
#[path = "../crates/glassloom/examples/field_cards/scene.rs"]
mod scene;
use gpui::{
    App, Application, Bounds, Focusable, Keystroke, WindowBounds, WindowOptions, prelude::*,
};
use std::{path::PathBuf, time::Duration};

pub fn run(dir: PathBuf, dark: bool) {
    Application::new().run(move |cx: &mut App| {
        let bounds = Bounds::centered(None, scene::size(), cx);
        let handle = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    crate::mac::set_capture_appearance(w, dark);
                    cx.new(|cx| scene::Cards::new(w, cx))
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            for (name, action, expected_focus) in [
                ("idle", "", None),
                ("title", "enter-form", Some(0)),
                ("defaults", "default-style", Some(0)),
                ("restored", "card-style", Some(0)),
                ("artist", "tab", Some(1)),
                ("reverse", "shift-tab", Some(0)),
                ("typed", "a", Some(0)),
                ("selected", "cmd-a", Some(0)),
                ("reset-selected", "default-style", Some(0)),
                ("styled-selected", "card-style", Some(0)),
                ("undo", "cmd-z", Some(0)),
            ] {
                handle
                    .update(cx, |cards, w, cx| match action {
                        "" => (),
                        "enter-form" => w.focus_next(),
                        "default-style" | "card-style" => {
                            let defaults = action == "default-style";
                            cards.fields[0].update(cx, |field, cx| {
                                field.set_placeholder_color(
                                    (!defaults).then(|| scene::secondary(w)),
                                    cx,
                                );
                                field.set_focus_ring(defaults, cx);
                            });
                        }
                        key => {
                            assert!(
                                w.dispatch_keystroke(Keystroke::parse(key).unwrap(), cx),
                                "{key}"
                            );
                        }
                    })
                    .unwrap();
                cx.background_executor()
                    .timer(Duration::from_millis(350))
                    .await;
                let capture = handle
                    .update(cx, |cards, w, cx| {
                        let focused = cards
                            .fields
                            .iter()
                            .position(|f| f.focus_handle(cx).is_focused(w));
                        assert_eq!(focused, expected_focus, "{name}");
                        let title = cards.fields[0].read(cx);
                        let (text, selection) = match name {
                            "typed" => ("a", 1..1),
                            "selected" | "reset-selected" | "styled-selected" => ("a", 0..1),
                            _ => ("", 0..0),
                        };
                        assert_eq!(title.text(), text, "{name}");
                        assert_eq!(title.selection_utf16(), selection, "{name}");
                        assert!(cards.fields[1].read(cx).text().is_empty());
                        crate::mac::capture(w, &dir.join(format!("{name}.png")))
                    })
                    .unwrap();
                assert!(capture.await.unwrap(), "{name}");
            }
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}

//! A working preferences form. Pass --study and press C for the geometry comparisons.
//! Use --trip, optionally with --de, --ar or --large, for a resizable editor.
#[path = "forms/scene.rs"]
mod scene;
#[path = "forms/trip.rs"]
mod trip;
use glassloom::gpui::{
    App, Application, Bounds, Context, FocusHandle, KeyDownEvent, Render, Window, WindowBounds,
    WindowOptions, prelude::*, px, size,
};

struct Example {
    root: FocusHandle,
    state: usize,
    sounds: bool,
}
impl Render for Example {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let owner = cx.weak_entity();
        scene::panel(w, self.state, self.sounds, move |checked, _, cx| {
            let _ = owner.update(cx, |view, cx| {
                view.sounds = checked;
                println!("form hit sounds-{checked}");
                cx.notify();
            });
        })
        .track_focus(&self.root)
        .on_key_down(glassloom::GlassButton::handle_tab)
        .on_key_down(cx.listener(|view, event: &KeyDownEvent, _, cx| {
            if event.keystroke.key == "c" && !event.is_held {
                view.state = (view.state + 1) % 4;
                cx.notify();
            }
        }))
    }
}

impl Render for trip::Trip {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        self.width = f32::from(w.viewport_size().width).max(264.);
        self.panel(w, cx)
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(520.), px(352.)), cx);
        if std::env::args().any(|arg| arg == "--trip") {
            let opened = cx.open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    window_min_size: Some(size(px(264.), px(330.))),
                    ..Default::default()
                },
                |w, cx| {
                    w.set_window_title("Trip");
                    cx.new(|cx| {
                        let rtl = std::env::args().any(|arg| arg == "--ar");
                        let labels = if rtl {
                            ["اسم المكان", "يظهر على الخريطة", "الوجهة", "الوصول"]
                        } else if std::env::args().any(|arg| arg == "--de") {
                            [
                                "Name des Ortes",
                                "Wird auf der Karte angezeigt",
                                "Reiseziel",
                                "Ankunft",
                            ]
                        } else {
                            ["Place name", "Shown on the map", "Destination", "Arrival"]
                        };
                        let mut trip = trip::Trip::new(labels.map(str::to_owned), rtl, true, w, cx);
                        trip.large = std::env::args().any(|arg| arg == "--large");
                        trip
                    })
                },
            );
            #[cfg(gpui_accesskit)]
            opened.detach_and_log_err(cx);
            #[cfg(not(gpui_accesskit))]
            opened.unwrap();
            cx.activate(true);
            return;
        }
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass forms");
                let root = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                window.focus(&root, cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&root);
                cx.new(|_| Example {
                    state: if std::env::args().any(|a| a == "--study") {
                        0
                    } else {
                        3
                    },
                    root,
                    sounds: true,
                })
            },
        );
        #[cfg(gpui_accesskit)]
        opened.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        opened.unwrap();
        cx.activate(true);
    });
}

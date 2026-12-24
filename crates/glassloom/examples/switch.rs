//! A host-owned switch shared by pointer, keyboard and assistive input.
//! With --study, D disables during a drag, F allows that drag to finish,
//! R removes the switch, E restores it and S toggles the motion override.
#[cfg(gpui_accesskit)]
#[path = "../../../src/probe_profile.rs"]
mod probe_profile;

use glassloom::{
    GlassSwitch,
    gpui::{
        App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, div,
        prelude::*, px, rgb, size,
    },
};

struct Example {
    selected: bool,
    disabled: bool,
    removed: bool,
    finish_drag: bool,
    reduced: bool,
    study: bool,
}

impl Render for Example {
    fn render(&mut self, _window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        #[cfg(gpui_accesskit)]
        if self.study && std::env::var_os("GLASS_STUDY_DESKTOP").is_some() {
            use glassloom::gpui::WindowAppearance;
            let dark = matches!(
                _window.appearance(),
                WindowAppearance::Dark | WindowAppearance::VibrantDark
            );
            println!(
                "desktop contrast={} dark={dark} reduced={}",
                _window.increased_contrast(),
                cx.reduce_motion()
            );
        }
        let view = cx.weak_entity();
        div()
            .size_full()
            .flex()
            .items_center()
            .justify_center()
            .bg(rgb(0x388fa3))
            .when(!self.removed, |el| {
                el.child(
                    GlassSwitch::new(
                        "soundings",
                        "Soundings",
                        self.selected,
                        move |checked, _, cx| {
                            let _ = view.update(cx, |view, cx| {
                                if view.study {
                                    println!("switch change {checked}");
                                }
                                view.selected = checked;
                                cx.notify();
                            });
                        },
                    )
                    .disabled(self.disabled)
                    .finish_drag_when_disabled(self.finish_drag)
                    .reduce_motion(self.reduced),
                )
            })
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        #[cfg(gpui_accesskit)]
        probe_profile::install(cx);
        let bounds = Bounds::centered(None, size(px(360.), px(200.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass switch");
                let study = std::env::args().any(|arg| arg == "--study");
                let example = cx.new(|_| Example {
                    selected: false,
                    disabled: false,
                    removed: false,
                    finish_drag: false,
                    reduced: false,
                    study,
                });
                if study {
                    // Retain the host shortcuts even when the control loses focus or unmounts.
                    let view = example.downgrade();
                    cx.observe_keystrokes(move |event, _, cx| {
                        let _ = view.update(cx, |view, cx| {
                            match event.keystroke.key.as_str() {
                                "d" | "f" => {
                                    view.finish_drag = event.keystroke.key == "f";
                                    view.disabled = true;
                                }
                                "r" => view.removed = true,
                                "e" => {
                                    view.removed = false;
                                    view.disabled = false;
                                }
                                "s" => view.reduced = !view.reduced,
                                _ => return,
                            }
                            cx.notify();
                        });
                    })
                    .detach();
                }
                example
            },
        );
        #[cfg(gpui_accesskit)]
        opened.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        opened.unwrap();
        cx.activate(true);
    });
}

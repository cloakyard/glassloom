//! Toggle the group or either member. Use --button for a glass group toggle. Tab and Space work with keyboard navigation enabled.
//! With --study --button, keys 1–7 change the field without changing the selection.
use glassloom::{
    CheckState, GlassButton, GlassCheckbox,
    gpui::{
        App, Application, Bounds, Context, FocusHandle, Render, Window, WindowBounds,
        WindowOptions, div, prelude::*, px, rgb, size,
    },
};

struct Example {
    items: [bool; 2],
    root: FocusHandle,
    study: bool,
    hidden: bool,
    button: bool,
    opaque: bool,
    background: u32,
    disabled: bool,
}

impl Render for Example {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let group = cx.weak_entity();
        let state = CheckState::from_values(self.items).unwrap();
        let change = move |checked: bool, _: &mut Window, cx: &mut App| {
            let _ = group.update(cx, |view, cx| {
                view.items.fill(checked);
                if view.study {
                    println!("checkbox change {checked}");
                }
                cx.notify();
            });
        };
        let host = rgb(self.background);
        let all = if self.button {
            GlassButton::toggle("all", "Soundings", state, change)
                .opaque_backdrop(host)
                .opaque(self.opaque)
                .disabled(self.disabled)
                .into_any_element()
        } else {
            GlassCheckbox::new("all", "Soundings", state, change)
                .labels_hidden(self.hidden)
                .disabled(self.disabled)
                .into_any_element()
        };

        let mut stack = div().flex().flex_col().gap(px(10.)).child(all);
        if !self.study {
            for (i, label) in ["Harbor", "Coast"].into_iter().enumerate() {
                let view = cx.weak_entity();
                stack = stack.child(GlassCheckbox::new(
                    label,
                    label,
                    self.items[i],
                    move |checked, _, cx| {
                        let _ = view.update(cx, |view, cx| {
                            view.items[i] = checked;
                            cx.notify();
                        });
                    },
                ));
            }
        }
        div()
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .size_full()
            .flex()
            .items_center()
            .justify_center()
            .bg(host)
            .child(stack)
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(360.), px(200.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass checkbox");
                let root = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                window.focus(&root, cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&root);
                let study = std::env::args().any(|arg| arg == "--study");
                let example = cx.new(|_| Example {
                    items: [!study, false],
                    root,
                    study,
                    hidden: study,
                    button: std::env::args().any(|arg| arg == "--button"),
                    opaque: std::env::args().any(|arg| arg == "--opaque"),
                    background: 0x388fa3,
                    disabled: false,
                });
                if study {
                    let view = example.downgrade();
                    cx.observe_keystrokes(move |event, _, cx| {
                        let _ = view.update(cx, |view, cx| {
                            match event.keystroke.key.as_str() {
                                "a" => view.items.fill(true),
                                "n" => view.items.fill(false),
                                "m" => view.items = [true, false],
                                "r" => view.items = [false, true],
                                "d" => view.disabled = true,
                                "e" => view.disabled = false,
                                "l" => view.hidden = !view.hidden,
                                "1" => view.background = 0x000000,
                                "2" => view.background = 0x808080,
                                "3" => view.background = 0xffffff,
                                "4" => view.background = 0xd59f36,
                                "5" => view.background = 0x4261c7,
                                "6" => view.background = 0x388fa3,
                                "7" => view.background = 0xa3617a,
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

//! Real controls in both paint orders for the Linux shader preparation replay.
use glassloom::{
    GlassMenu, GlassSwitch,
    gpui::{
        App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, div,
        prelude::*, px, rgb, size,
    },
};

struct Example {
    case: String,
    checked: bool,
    revealed: bool,
}

impl Render for Example {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let case = self.case.as_str();
        let view = cx.weak_entity();
        let menu = div().absolute().top(px(78.)).left(px(134.)).child(
            GlassMenu::new("layers", "Layers")
                .item("Depth contours", |_, _| println!("action menu"))
                .disabled_item("Currents")
                .item("Soundings", |_, _| println!("action unexpected"))
                .opaque(matches!(case, "switch" | "excluded")),
        );
        let switch = div().absolute().top(px(258.)).left(px(153.)).child(
            GlassSwitch::new("labels", "Labels", self.checked, move |checked, _, cx| {
                println!("action switch {checked}");
                let _ = view.update(cx, |view, cx| {
                    view.checked = checked;
                    cx.notify();
                });
            })
            .opaque(matches!(case, "menu" | "excluded")),
        );
        let root = div().size_full().relative().bg(rgb(0x388fa3));
        match case {
            "reveal" | "after-switch" => {
                root.child(switch).when(self.revealed, |el| el.child(menu))
            }
            "after-menu" => root.child(menu).when(self.revealed, |el| el.child(switch)),
            "reverse" => root.child(switch).child(menu),
            "both" | "switch" | "menu" => root.child(menu).child(switch),
            "excluded" => root
                .child(menu)
                .child(switch)
                .child(
                    div()
                        .flex()
                        .flex_col()
                        .child(GlassMenu::new("empty", "Empty"))
                        .child(
                            GlassMenu::new("disabled", "Disabled")
                                .item("Reset", |_, _| {})
                                .disabled(true),
                        )
                        .child(GlassSwitch::new("off", "Off", false, |_, _, _| {}).disabled(true))
                        .child(
                            GlassSwitch::new("still", "Still", false, |_, _, _| {})
                                .reduce_motion(true),
                        ),
                )
                .child(
                    div()
                        .opacity(0.)
                        .child(GlassMenu::new("hidden", "Hidden").item("Reset", |_, _| {})),
                )
                .child(div().id("clip").size(px(4.)).overflow_hidden().child(
                    div().absolute().top(px(30.)).child(GlassSwitch::new(
                        "clipped",
                        "Clipped",
                        false,
                        |_, _, _| {},
                    )),
                )),
            _ => panic!("unknown preparation case {case}"),
        }
    }
}

fn main() {
    Application::with_platform(gpui_linux::current_platform(false)).run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(360.), px(340.)), cx);
        cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass preparation");
                let example = cx.new(|_| Example {
                    case: std::env::var("GLASS_PREPARATION").unwrap_or_else(|_| "both".into()),
                    checked: false,
                    revealed: false,
                });
                let view = example.downgrade();
                cx.observe_keystrokes(move |event, _, cx| {
                    if event.keystroke.key.as_str() == "r" {
                        let _ = view.update(cx, |view, cx| {
                            view.revealed = !view.revealed;
                            println!("action reveal {}", view.revealed);
                            cx.notify();
                        });
                    }
                })
                .detach();
                example
            },
        )
        .detach_and_log_err(cx);
        cx.activate(true);
    });
}

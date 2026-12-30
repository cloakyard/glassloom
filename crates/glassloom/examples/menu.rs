//! An action menu shared by the Metal and Linux wgpu previews.
#[path = "menu/focus.rs"]
mod focus;
use glassloom::{
    GlassMenu,
    gpui::{
        App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, div,
        prelude::*, px, rgb, size,
    },
};

struct Example {
    selection: &'static str,
    actions: u32,
    study: bool,
    tree: Option<String>,
    opaque: bool,
}

impl Render for Example {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let view = cx.weak_entity();
        let choose = |name: &'static str| {
            let view = view.clone();
            move |_: &mut Window, cx: &mut App| {
                let _ = view.update(cx, |view, cx| {
                    view.selection = name;
                    view.actions += 1;
                    if view.study {
                        println!("menu choose {name}");
                    }
                    cx.notify();
                });
            }
        };
        let text = format!("{} / {}", self.selection, self.actions);
        if std::env::var_os("GLASS_TRACE_FIXTURE").is_some() {
            println!("menu state {text}");
            if self.tree.is_some() {
                use glassloom::gpui::WindowAppearance::{Dark, VibrantDark};
                let dark = matches!(window.appearance(), Dark | VibrantDark);
                println!("menu appearance {}", if dark { "dark" } else { "light" });
            }
        }
        let status = div().id("result").child(text.clone());
        #[cfg(gpui_accesskit)]
        let status = status.role(glassloom::gpui::Role::Label).aria_value(text);
        let tree = self.tree.as_deref();
        let backdrop = rgb(0x388fa3);
        let menu = GlassMenu::new("layers", "Layers")
            .opaque(self.opaque)
            .opaque_backdrop(backdrop)
            .item("Depth contours", choose("Depth contours"))
            .disabled_item("Currents");
        let menu = if tree.is_some() {
            menu.submenu("Style", |style| {
                style
                    .disabled_item("No fill")
                    .item("Ink", choose("Ink"))
                    .separator()
                    .submenu("Weight", |weight| {
                        weight
                            .item("Fine", choose("Fine"))
                            .disabled_item("Medium")
                            .item("Heavy", choose("Heavy"))
                    })
            })
            .submenu("Unavailable", |empty| empty)
        } else {
            menu
        };
        let menu = menu
            .item("Soundings", choose("Soundings"))
            .separator()
            .item("Reset view", choose("Reset view"));
        div()
            .size_full()
            .flex()
            .flex_col()
            .items_center()
            .pt(px(78.))
            .gap(px(if tree.is_some() { 196. } else { 150. }))
            .bg(backdrop)
            .when(tree.is_some(), |el| {
                el.items_start()
                    .pl(px(if tree == Some("left") { 526. } else { 96. }))
            })
            .child(menu)
            .child(status)
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        if std::env::args_os().any(|arg| arg == "--focus-study") {
            return focus::run(cx);
        }
        let tree = std::env::var("GLASS_MENU_TREE").ok().or_else(|| {
            std::env::args()
                .any(|arg| arg == "--submenus")
                .then(|| "right".to_string())
        });
        let width = if tree.is_some() { 640. } else { 360. };
        let bounds = Bounds::centered(None, size(px(width), px(340.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            move |window, cx| {
                window.set_window_title("Glass menu");
                cx.new(|_| Example {
                    selection: "None",
                    actions: 0,
                    study: std::env::args().any(|arg| arg == "--study"),
                    tree,
                    opaque: std::env::args().any(|arg| arg == "--opaque"),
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

//! Space steps through 36 layouts. --focus-study opens two editors instead.
//! F2 changes the application profile while the focused child stays mounted.
#[path = "intrinsic_grid/scene.rs"]
mod scene;

use glassloom::{GlassButton, GlassControlPresentation as Profile};
use gpui::{
    App, Application, Bounds, Context, Entity, FocusHandle, KeyDownEvent, Render, Window,
    WindowBounds, WindowOptions, div, prelude::*, px, size,
};
use scene::{Fields, Tiles};

struct Study {
    root: FocusHandle,
    pose: usize,
    tiles: Entity<Tiles>,
    fields: Option<Entity<Fields>>,
}

impl Render for Study {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        div()
            .size_full()
            .relative()
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|view, event: &KeyDownEvent, _, cx| {
                match event.keystroke.key.as_str() {
                    "space" if view.fields.is_none() => {
                        view.pose = (view.pose + 1) % 36;
                        let i = view.pose;
                        view.tiles.update(cx, |view, cx| {
                            *view = Tiles {
                                dark: i >= 18,
                                rtl: i / 9 % 2 != 0,
                                mode: i / 3 % 3,
                                inserted: i % 3 == 1,
                            };
                            println!("pose {i}");
                            cx.notify();
                        });
                    }
                    "f2" => {
                        let profile = match Profile::current(cx) {
                            Profile::Touch => Profile::Desktop,
                            Profile::Desktop => Profile::Touch,
                        };
                        profile.apply(cx);
                        println!("profile {:?}", Profile::current(cx));
                    }
                    _ => {}
                }
            }))
            .map(|root| {
                if let Some(fields) = &self.fields {
                    root.child(
                        div()
                            .absolute()
                            .left(px(40.))
                            .top(px(34.))
                            .child(fields.clone()),
                    )
                } else {
                    root.child(self.tiles.clone())
                }
            })
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(520.), px(380.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |w, cx| {
                w.set_window_title("Glassloom intrinsic grid");
                let root = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                w.focus(&root, cx);
                #[cfg(not(gpui_accesskit))]
                w.focus(&root);
                let fields = std::env::args()
                    .any(|s| s == "--focus-study")
                    .then(|| cx.new(|cx| Fields::new(w, cx)));
                let tiles = cx.new(|_| Tiles::default());
                cx.new(|_| Study {
                    root,
                    pose: 0,
                    tiles,
                    fields,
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

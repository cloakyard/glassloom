//! Scroll horizontally over the upper capsules and vertically over the lower ones.
#[path = "scroll_glass/scene.rs"]
mod scene;
use glassloom::gpui::{
    App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, prelude::*, px,
    size,
};
use glassloom::{GlassMaterial, GlassSurface};
use scene::ScrollScene;

struct Example {
    scene: ScrollScene,
    study: bool,
    nested: bool,
}

impl Render for Example {
    fn render(&mut self, window: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        use glassloom::gpui::{div, rgb, rgba};
        if self.nested {
            let mut board = self.scene.nested();
            if !self.study {
                let (_, ink) = GlassSurface::new(GlassMaterial::Regular, px(20.))
                    .with_adaptive_foreground(window);
                for (x, label) in [(44., "Column"), (274., "Row")] {
                    board = board.child(
                        div()
                            .absolute()
                            .left(px(x))
                            .top(px(143.))
                            .w(px(112.))
                            .h(px(40.))
                            .flex()
                            .items_center()
                            .justify_center()
                            .text_color(ink)
                            .child(label),
                    );
                }
            }
            return board;
        }
        let mut board = self.scene.draw();
        if self.study {
            return board;
        }
        for (y, instruction) in [(0., "Scroll horizontally"), (176., "Scroll vertically")] {
            board = board.child(
                div()
                    .absolute()
                    .top(px(y + 14.))
                    .left(px(16.))
                    .px(px(9.))
                    .py(px(3.))
                    .rounded(px(6.))
                    .bg(rgba(0x15202bdd))
                    .text_color(rgb(0xffffff))
                    .text_size(px(12.))
                    .child(instruction),
            );
            for (i, (material, label)) in [
                (GlassMaterial::Clear, "Clear"),
                (GlassMaterial::Regular, "Regular"),
                (GlassMaterial::Frosted, "Frosted"),
            ]
            .into_iter()
            .enumerate()
            {
                let (_, ink) =
                    GlassSurface::new(material, px(32.)).with_adaptive_foreground(window);
                board = board.child(
                    div()
                        .absolute()
                        .left(px(36. + 160. * i as f32))
                        .top(px(y + 56.))
                        .w(px(128.))
                        .h(px(64.))
                        .flex()
                        .justify_center()
                        .items_center()
                        .text_color(ink)
                        .child(label),
                );
            }
        }
        board
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(520.), px(352.)), cx);
        let window = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass scroll views");
                cx.new(|_| Example {
                    scene: ScrollScene::default(),
                    nested: std::env::args().any(|arg| arg == "--nested"),
                    study: std::env::args().any(|arg| arg == "--study"),
                })
            },
        );
        #[cfg(gpui_accesskit)]
        window.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        window.unwrap();
        cx.activate(true);
    });
}

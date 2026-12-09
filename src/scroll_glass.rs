#[path = "../crates/glassloom/examples/scroll_glass/scene.rs"]
mod scene;

use gpui::{
    App, Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, prelude::*, px,
    size,
};
use scene::ScrollScene;
use std::ffi::{CString, c_char, c_void};

unsafe extern "C" {
    fn probe_scroll_glass(host: *mut c_void, path: *const c_char);
}

struct Probe {
    scene: ScrollScene,
    nested: bool,
    horizontal_page: bool,
}

impl Render for Probe {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        if self.nested {
            self.scene.nested(self.horizontal_page)
        } else {
            self.scene.draw()
        }
    }
}

pub fn run(directory: &str, dark: bool) {
    let path = CString::new(directory).unwrap();
    Application::new().run(move |cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(520.), px(352.)), cx);
        let handle = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |window, cx| {
                    crate::mac::set_capture_appearance(window, dark);
                    cx.new(|_| Probe {
                        scene: ScrollScene::default(),
                        horizontal_page: std::env::var("GLASSLOOM_NESTED_PAGE").as_deref()
                            == Ok("horizontal"),
                        nested: std::env::var("GLASSLOOM_NESTED_SCROLL").as_deref() == Ok("1"),
                    })
                },
            )
            .unwrap();
        cx.activate(true);
        handle
            .update(cx, |_, w, _| unsafe {
                probe_scroll_glass(crate::mac::host(w), path.as_ptr());
            })
            .unwrap();
    });
}

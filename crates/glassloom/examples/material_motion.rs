//! Advance the Linux or Windows chart only after both rows have been captured.
#[cfg(target_os = "windows")]
#[path = "ranges/dpi.rs"]
mod dpi;

const WIDTH: i32 = 800;
const HEIGHT: i32 = 160;

#[path = "material/motion.rs"]
mod motion;

use glassloom::gpui::{Application, Bounds, WindowBounds, WindowOptions, prelude::*, px, size};
use motion::Scene;
use serde_json::json;
use std::{
    env,
    io::{self, BufRead},
    path::Path,
    thread,
};

fn main() {
    let source = env::args_os()
        .nth(1)
        .expect("supply the reference/groups directory");
    let (send, recv) = async_channel::bounded(1);
    thread::spawn(move || {
        for line in io::stdin().lock().lines() {
            assert_eq!(line.unwrap(), "next");
            if send.send_blocking(()).is_err() {
                break;
            }
        }
    });
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(move |cx| {
        let images = motion::load(cx, Path::new(&source));
        let bounds = Bounds::centered(None, size(px(WIDTH as f32), px(HEIGHT as f32)), cx);
        let window = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                #[cfg(gpui_accesskit)]
                titlebar: None,
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glassloom material motion");
                #[cfg(target_os = "windows")]
                eprintln!("GPUI adapter: {:?}", window.gpu_specs());
                cx.new(|_| Scene::default())
            },
        );
        cx.activate(true);
        cx.spawn(async move |cx| {
            #[cfg(gpui_accesskit)]
            let window = window.await.unwrap();
            #[cfg(not(gpui_accesskit))]
            let window = window.unwrap();
            for n in 0..130 {
                if recv.recv().await.is_err() {
                    break;
                }
                // Wait for the collector to find the window before requesting 2x.
                #[cfg(target_os = "windows")]
                if n == 0 {
                    dpi::simulate("4");
                }
                let mut frame = Scene::frame(n, &images);
                if n < 2 {
                    // Keep the masks distinct from a blank window and from frame 1.
                    frame.n = 65535 - n;
                } else {
                    println!(
                        "{}",
                        json!({"n":frame.n, "scene":frame.name, "dark":frame.dark,
                        "high":frame.high, "solid":frame.solid, "x":frame.offset})
                    );
                }
                window
                    .update(cx, |scene, _, cx| {
                        *scene = frame;
                        cx.notify();
                    })
                    .unwrap();
            }
            // EOF acknowledges the last presented frame.
            let _ = recv.recv().await;
            #[cfg(gpui_accesskit)]
            cx.update(|cx| cx.quit());
            #[cfg(not(gpui_accesskit))]
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}

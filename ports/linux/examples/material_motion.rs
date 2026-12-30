//! Step an actual X11 window only when the reader has captured both rows.
#[path = "../../../crates/glassloom/examples/material/motion.rs"]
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
    Application::with_platform(gpui_linux::current_platform(false)).run(move |cx| {
        let images = motion::load(cx, Path::new(&source));
        let bounds = Bounds::centered(None, size(px(800.), px(160.)), cx);
        let window = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                titlebar: None,
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glassloom material motion");
                cx.new(|_| Scene::default())
            },
        );
        cx.activate(true);
        cx.spawn(async move |cx| {
            let window = window.await.unwrap();
            for n in 0..130 {
                if recv.recv().await.is_err() {
                    break;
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
            cx.update(|cx| cx.quit());
        })
        .detach();
    });
}

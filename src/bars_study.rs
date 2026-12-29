//! Exercise the example with the same inputs as the other two ports.
#[path = "../crates/glassloom/examples/notebook/scene.rs"]
mod notebook;
#[path = "../crates/glassloom/examples/palette/scene.rs"]
mod palette;
#[path = "../crates/glassloom/examples/scroll_bars/scene.rs"]
mod scene;
use gpui::{
    App, Application, Bounds, Keystroke, WindowBounds, WindowOptions, prelude::*, px, size,
};
use std::{path::PathBuf, time::Duration};

pub fn run(dir: PathBuf, dark: bool) {
    let viewport = size(px(720.), px(400.));
    play(
        dir,
        dark,
        viewport,
        include_str!("../ports/scroll_bars.steps"),
        |_| {},
        move |w, cx| {
            // AppKit can open the titled window one point taller on macOS 27.
            // Request the actual client size used by the SwiftUI anchors.
            w.resize(viewport);
            scene::Samples::new(w, cx, None, |_| {})
        },
    )
}

pub fn run_palette(dir: PathBuf, dark: bool) {
    play(
        dir,
        dark,
        size(px(760.), px(540.)),
        include_str!("../ports/palette.steps"),
        |_| {},
        palette::Palette::new,
    )
}

pub fn run_notebook(dir: PathBuf, dark: bool) {
    play(
        dir,
        dark,
        size(px(800.), px(460.)),
        concat!(
            include_str!("../ports/notebook.steps"),
            include_str!("../ports/notebook-mac.steps")
        ),
        notebook::install,
        notebook::Notebook::new,
    )
}

fn mac_key(key: &str) -> &str {
    match key {
        "ctrl-shift-s" => "ctrl-cmd-s",
        "ctrl-shift-i" => "ctrl-cmd-i",
        "ctrl-shift-t" => "alt-cmd-t",
        "ctrl-shift-k" => "shift-cmd-k",
        "ctrl-shift-p" => "shift-cmd-p",
        "ctrl-shift-z" => "shift-cmd-z",
        "ctrl-p" => "cmd-p",
        "ctrl-a" => "cmd-a",
        "ctrl-c" => "cmd-c",
        "ctrl-v" => "cmd-v",
        "ctrl-z" => "cmd-z",
        _ => key,
    }
}

fn play<V: Render + 'static>(
    dir: PathBuf,
    dark: bool,
    dimensions: gpui::Size<gpui::Pixels>,
    steps: &'static str,
    install: fn(&mut App),
    build: impl FnOnce(&mut gpui::Window, &mut gpui::Context<V>) -> V + 'static,
) {
    Application::new().run(move |cx: &mut App| {
        install(cx);
        let bounds = Bounds::centered(None, dimensions, cx);
        let handle = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    crate::mac::set_capture_appearance(w, dark);
                    cx.new(|cx| build(w, cx))
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| {
            cx.background_executor()
                .timer(Duration::from_millis(500))
                .await;
            for line in steps.lines() {
                let mut fields = line.split(':');
                let name = fields.next().unwrap();
                let args: Vec<_> = fields.collect();
                match &args[..] {
                    [] => {}
                    [key] => {
                        gpui::AnyWindowHandle::from(handle)
                            .update(cx, |_, w, app| {
                                w.dispatch_keystroke(Keystroke::parse(mac_key(key)).unwrap(), app);
                            })
                            .unwrap();
                    }
                    ["native", title] => {
                        crate::mac::notebook_menu(&dir.join(format!("{name}.json")), title);
                    }
                    [_, _] | [_, _, _, _] => {
                        let mut at = gpui::point(px(0.), px(0.));
                        for (phase, pair) in args.chunks_exact(2).enumerate() {
                            at = gpui::point(
                                px(pair[0].parse().unwrap()),
                                px(pair[1].parse().unwrap()),
                            );
                            handle
                                .update(cx, |_, w, _| {
                                    crate::mac::strength_pointer(w, phase as u8, at)
                                })
                                .unwrap();
                            cx.background_executor()
                                .timer(Duration::from_millis(80))
                                .await;
                        }
                        handle
                            .update(cx, |_, w, _| crate::mac::strength_pointer(w, 2, at))
                            .unwrap();
                    }
                    _ => panic!("unexpected step {line}"),
                }
                cx.background_executor()
                    .timer(Duration::from_millis(400))
                    .await;
                if args.len() >= 2 && args[0] != "native" {
                    // A queued AppKit mouse-up can leave the pressed frame
                    // on screen past the settling timer. GPUI calls next-frame
                    // handlers before presenting, so cross a full frame before
                    // asking ScreenCaptureKit for the result of the click.
                    let (presented, ready) = futures_channel::oneshot::channel();
                    handle
                        .update(cx, |_, w, _| {
                            w.on_next_frame(move |w, _| {
                                w.on_next_frame(move |_, _| {
                                    let _ = presented.send(());
                                });
                            });
                        })
                        .unwrap();
                    ready.await.expect("window closed before pointer capture");
                }
                let capture = handle
                    .update(cx, |_, w, _| {
                        crate::mac::capture(w, &dir.join(format!("{name}.png")))
                    })
                    .unwrap();
                assert!(capture.await.unwrap());
                println!("frame {name}");
            }
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}

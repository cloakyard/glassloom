//! In-process replay of the front document window and its title-bar controls.
#[allow(dead_code, unused_imports)]
mod control_replay;
#[path = "shapes/inherited.rs"]
mod inherited;
#[path = "shapes/masks.rs"]
mod masks;
#[path = "postcard/scene.rs"]
mod postcard;
#[path = "studio/scene.rs"]
mod scene;
use glassloom::gpui::Application;
use serde_json::{Value, json};
use std::{
    ffi::{CStr, c_char},
    process::Command,
    time::Duration,
};

unsafe extern "C" {
    fn glassloom_edge_appearance(dark: bool);
    fn glassloom_document_redraw();
    fn glassloom_window_button(close: bool) -> bool;
    fn glassloom_document_windows() -> *const c_char;
}

fn main() {
    let dark = std::env::args().nth(1).unwrap() == "dark";
    let steps = std::env::args().nth(2).unwrap();
    Application::new().run(move |cx| {
        unsafe { glassloom_edge_appearance(dark) };
        if std::env::args().any(|arg| arg == "--inherited-study") {
            inherited::install(cx);
        } else if std::env::args().any(|arg| arg == "--shapes-study") {
            masks::install(cx);
        } else if std::env::args().any(|arg| arg == "--postcard-study") {
            postcard::install(cx, |_| {}, Some("actions.tsv".into()));
        } else {
            scene::install(cx, |_| {});
        }
        cx.spawn(async move |cx| {
            let mut rows = vec![];
            for line in steps.lines() {
                let (name, input) = line.split_once(':').unwrap();
                let delay = match input {
                    "" => 750,
                    "native-close" | "minimize" => {
                        assert!(unsafe { glassloom_window_button(input == "native-close") });
                        950
                    }
                    _ => {
                        let handle = cx.update(|cx| cx.active_window().unwrap()).unwrap();
                        handle
                            .update(cx, |_, w, cx| {
                                match input.split_whitespace().collect::<Vec<_>>().as_slice() {
                                    ["release"] => {
                                        control_replay::pointer("release", 197., 124., w, cx)
                                    }
                                    [phase, x, y] => control_replay::pointer(
                                        phase,
                                        x.parse().unwrap(),
                                        y.parse().unwrap(),
                                        w,
                                        cx,
                                    ),
                                    [x, y] => control_replay::pointer(
                                        "click",
                                        x.parse().unwrap(),
                                        y.parse().unwrap(),
                                        w,
                                        cx,
                                    ),
                                    [key] => control_replay::key(key, w, cx),
                                    _ => unreachable!(),
                                }
                                w.refresh();
                            })
                            .unwrap();
                        match name {
                            "restored" | "cancel" | "confirm" | "escape" | "deleteClick"
                            | "reviewClick" | "safe" => 950,
                            "clock" => 1650,
                            _ => 420,
                        }
                    }
                };
                // Injected input bypasses the native event-loop wakeup.
                for _ in 0..5 {
                    cx.background_executor()
                        .timer(Duration::from_millis(delay / 6))
                        .await;
                    unsafe { glassloom_document_redraw() };
                }
                cx.background_executor()
                    .timer(Duration::from_millis(delay / 6))
                    .await;
                let (handle, count) = cx
                    .update(|cx| (cx.active_window().unwrap(), cx.windows().len()))
                    .unwrap();
                let mut row = handle
                    .update(cx, |_, w, _| {
                        json!({
                            "step": name,
                            "scale": w.scale_factor(),
                            "status": {
                                "title": w.window_title(),
                                "windows": count,
                                "window": handle.window_id().as_u64(),
                            },
                            "appearance": format!("{:?}", w.appearance()),
                            "reduced": w.reduced_transparency(),
                        })
                    })
                    .unwrap();
                let windows: Value = unsafe {
                    let data = CStr::from_ptr(glassloom_document_windows());
                    serde_json::from_slice(data.to_bytes()).unwrap()
                };
                let key = windows
                    .as_array()
                    .unwrap()
                    .iter()
                    .find(|w| w["key"] == true)
                    .unwrap();
                assert_eq!(key["title"], row["status"]["title"]);
                let captured = Command::new("/usr/sbin/screencapture")
                    .args([
                        "-x",
                        "-o",
                        "-l",
                        &key["number"].to_string(),
                        &format!("{name}.png"),
                    ])
                    .status()
                    .unwrap();
                assert!(captured.success());
                row["native"] = windows;
                row["peers"] = control_replay::peers(None);
                eprintln!("{name} {}", row["status"]);
                rows.push(row);
            }
            println!("{}", json!(rows));
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}

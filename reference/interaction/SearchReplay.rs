//! Run the public search example without presenting a window.
use glassloom::gpui::{
    App, Application, Bounds, EntityInputHandler, KeyDownEvent, KeyUpEvent, Keystroke, MouseButton,
    MouseDownEvent, MouseUpEvent, PlatformInput, ScrollDelta, ScrollWheelEvent, Window,
    WindowBounds, WindowOptions, point, prelude::*, px, size,
};
use serde_json::{Value, json};

#[path = "search/study.rs"]
mod example;
use example::Recovery;

unsafe extern "C" {
    fn glassloom_edge_appearance(dark: bool);
    fn glassloom_search_report() -> *const std::ffi::c_char;
    fn glassloom_search_press(label: *const std::ffi::c_char) -> bool;
}

fn key(name: &str, w: &mut Window, cx: &mut App) {
    let keystroke = Keystroke::parse(name).unwrap();
    w.dispatch_event(
        PlatformInput::KeyDown(KeyDownEvent {
            keystroke: keystroke.clone(),
            is_held: false,
        }),
        cx,
    );
    w.dispatch_event(PlatformInput::KeyUp(KeyUpEvent { keystroke }), cx);
}

fn click(x: f32, y: f32, w: &mut Window, cx: &mut App) {
    let position = point(px(x), px(y));
    let button = MouseButton::Left;
    w.dispatch_event(
        PlatformInput::MouseDown(MouseDownEvent {
            position,
            button,
            click_count: 1,
            ..Default::default()
        }),
        cx,
    );
    w.draw(cx).clear();
    w.dispatch_event(
        PlatformInput::MouseUp(MouseUpEvent {
            position,
            button,
            click_count: 1,
            ..Default::default()
        }),
        cx,
    );
}

fn snapshot(file: &str, w: &mut Window, cx: &mut App) -> Value {
    let (rgba, device, _, width, height, _, _) = w.inspect_frame(cx);
    image::RgbaImage::from_vec(width, height, rgba)
        .unwrap()
        .save(file)
        .unwrap();

    json!({"device":device,"scale":w.scale_factor(),"appearance":format!("{:?}",w.appearance()),
        "contrast":w.inspect_contrast(),"reduced":w.reduced_transparency()})
}

fn read_ax() -> Value {
    let raw = unsafe { std::ffi::CStr::from_ptr(glassloom_search_report()) };
    serde_json::from_slice(raw.to_bytes()).unwrap()
}

fn press(label: &str) {
    let label = std::ffi::CString::new(label).unwrap();
    assert!(unsafe { glassloom_search_press(label.as_ptr()) });
}

fn recover(mode: String, options: WindowOptions, cx: &mut App) {
    let text: [String; 3] = serde_json::from_str(&std::env::args().nth(3).unwrap()).unwrap();
    let action = text[2].clone();
    let keyboard = mode.starts_with("empty-key");
    let large = keyboard || mode.starts_with("empty-large");
    let app = cx
        .open_window(options, |w, cx| {
            cx.new(|cx| Recovery::new(text, large, w, cx))
        })
        .unwrap();
    cx.spawn(async move |cx| {
        let mut state = cx
            .update(|cx| {
                cx.update_window(app.into(), |_, w, cx| {
                    snapshot(&format!("{mode}.png"), w, cx)
                })
                .unwrap()
            })
            .unwrap();
        state["ax"] = read_ax();
        if keyboard {
            cx.update(|cx| {
                cx.update_window(app.into(), |_, w, cx| {
                    w.inspect_activation(true, cx);
                    w.focus_next();
                    w.draw(cx).clear();
                })
                .unwrap()
            })
            .unwrap();
            let below = cx
                .update(|cx| {
                    cx.update_window(app.into(), |_, w, cx| {
                        w.inspect_advance(cx);
                        snapshot(&format!("{mode}-below.png"), w, cx)
                    })
                    .unwrap()
                })
                .unwrap();
            state["below"] = below;
            state["below"]["ax"] = read_ax();
            cx.update(|cx| {
                cx.update_window(app.into(), |_, w, cx| key("space", w, cx))
                    .unwrap()
            })
            .unwrap();
        } else if large {
            let below = cx
                .update(|cx| {
                    cx.update_window(app.into(), |_, w, cx| {
                        w.inspect_activation(true, cx);
                        w.dispatch_event(
                            PlatformInput::ScrollWheel(ScrollWheelEvent {
                                position: point(px(150.), px(80.)),
                                delta: ScrollDelta::Pixels(point(px(0.), px(-900.))),
                                ..Default::default()
                            }),
                            cx,
                        );
                        snapshot(&format!("{mode}-below.png"), w, cx)
                    })
                    .unwrap()
                })
                .unwrap();
            state["below"] = below;
            state["below"]["ax"] = read_ax();
            let target = state["below"]["ax"]
                .as_array()
                .unwrap()
                .iter()
                .find(|item| item["role"] == "AXButton")
                .unwrap();
            let frame = &target["frame"];
            let x = (frame[0].as_f64().unwrap() + frame[2].as_f64().unwrap() / 2.) as f32;
            let y = (frame[1].as_f64().unwrap() + frame[3].as_f64().unwrap() / 2.) as f32;
            cx.update(|cx| {
                cx.update_window(app.into(), |_, w, cx| click(x, y, w, cx))
                    .unwrap()
            })
            .unwrap();
        } else {
            press(&action);
        }
        cx.update(|cx| {
            cx.update_window(app.into(), |_, w, cx| {
                w.inspect_activation(true, cx);
                w.inspect_advance(cx);
                w.draw(cx).clear();
            })
            .unwrap()
        })
        .unwrap();
        state["calls"] = json!(app.update(cx, |s, _, _| s.calls).unwrap());
        state["after"] = read_ax();
        println!("{state}");
        cx.update(|cx| cx.quit()).unwrap();
    })
    .detach();
}

fn main() {
    let dark = std::env::args().nth(1).unwrap() == "dark";
    let mode = std::env::args().nth(2).unwrap();
    Application::new().run(move |cx| {
        unsafe { glassloom_edge_appearance(dark) };
        let empty = mode.starts_with("empty");
        let viewport = if empty {
            size(
                px(mode.split('-').next_back().unwrap().parse().unwrap()),
                px(
                    if mode.starts_with("empty-large") || mode.starts_with("empty-key") {
                        142.
                    } else {
                        376.
                    },
                ),
            )
        } else {
            size(px(600.), px(448.))
        };
        let options = WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, viewport, cx))),
            show: false,
            focus: false,
            titlebar: None,
            ..Default::default()
        };
        if empty {
            return recover(mode, options, cx);
        }
        let app = cx
            .open_window(options, |w, cx| {
                cx.new(|cx| {
                    if mode == "plain" {
                        example::Example::new(w, cx)
                    } else {
                        example::water(w, cx)
                    }
                })
            })
            .unwrap();
        cx.spawn(async move |cx| {
            let field = app
                .update(cx, |s, w, cx| {
                    w.inspect_activation(true, cx);
                    example::field(s)
                })
                .unwrap();
            let original = include_str!("search.steps");
            let mut steps = original.lines().collect::<Vec<_>>();
            if mode == "water" {
                steps.truncate(8);
                steps.extend([
                    "unchanged same",
                    "invalid invalid",
                    "all set",
                    "reverse ctrl-pagedown",
                    "custom 323 64",
                    "clear 574 26",
                    "prefixAgain l",
                    "take press",
                    "clearAgain 574 26",
                    "find l",
                    "outside ctrl-pageup",
                    "up up",
                    "dismiss escape",
                    "exit escape",
                    "restart 480 26",
                    "query l",
                    "hold hold",
                    "replace a",
                    "narrowRows r",
                    "late release",
                    "fresh 323 64",
                ]);
            }
            let mut states = vec![];
            for line in steps {
                let args: Vec<_> = line.split_whitespace().collect();
                let name = args[0];
                cx.update(|cx| {
                    cx.update_window(app.into(), |_, w, cx| {
                        w.inspect_advance(cx);
                        w.draw(cx).clear();
                        match &args[1..] {
                            [] | ["press"] => (),
                            ["hold"] => {
                                w.dispatch_event(
                                    PlatformInput::MouseDown(MouseDownEvent {
                                        position: point(px(323.), px(64.)),
                                        button: MouseButton::Left,
                                        click_count: 1,
                                        ..Default::default()
                                    }),
                                    cx,
                                );
                            }
                            ["release"] => {
                                w.dispatch_event(
                                    PlatformInput::MouseUp(MouseUpEvent {
                                        position: point(px(323.), px(64.)),
                                        button: MouseButton::Left,
                                        click_count: 1,
                                        ..Default::default()
                                    }),
                                    cx,
                                );
                            }
                            ["same"] => field.update(cx, |s, cx| assert!(!s.set_scope(1, cx))),
                            ["invalid"] => field.update(cx, |s, cx| assert!(!s.set_scope(2, cx))),
                            ["set"] => field.update(cx, |s, cx| assert!(s.set_scope(0, cx))),
                            [x, y] => click(x.parse().unwrap(), y.parse().unwrap(), w, cx),
                            [text] if text.len() == 1 => {
                                field.update(cx, |s, cx| s.replace_text_in_range(None, text, w, cx))
                            }
                            [action] => key(action, w, cx),
                            _ => unreachable!(),
                        }
                    })
                    .unwrap()
                })
                .unwrap();
                if name == "take" {
                    press("Lagoon");
                }
                let mut state = cx
                    .update(|cx| {
                        cx.update_window(app.into(), |_, w, cx| {
                            snapshot(&format!("{mode}-{name}.png"), w, cx)
                        })
                        .unwrap()
                    })
                    .unwrap();
                state["status"] = json!(
                    app.update(cx, |s, _, cx| format!("{name} {}", s.status(cx)))
                        .unwrap()
                );
                state["ax"] = read_ax();
                states.push(state);
            }
            println!("{}", json!(states));
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}

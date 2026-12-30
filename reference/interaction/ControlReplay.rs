//! Hidden Metal replay of a mounted control scene with in-process AppKit peers.
use glassloom::gpui::{
    App, Application, Bounds, KeyDownEvent, KeyUpEvent, Keystroke, MouseButton, MouseDownEvent,
    MouseMoveEvent, MouseUpEvent, PlatformInput, Window, WindowBounds, WindowOptions, point,
    prelude::*, px, size,
};
use serde_json::{Value, json};
use std::ffi::{CStr, CString, c_char};

unsafe extern "C" {
    fn glassloom_edge_appearance(dark: bool);
    fn glassloom_control_peers(action: *const c_char) -> *const c_char;
}

pub(super) fn peers(action: Option<&str>) -> Value {
    let label = action.map(|s| CString::new(s).unwrap());
    unsafe {
        serde_json::from_slice(
            CStr::from_ptr(glassloom_control_peers(
                label.as_ref().map_or(std::ptr::null(), |n| n.as_ptr()),
            ))
            .to_bytes(),
        )
        .unwrap()
    }
}

pub(super) fn key(name: &str, w: &mut Window, cx: &mut App) {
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
pub(super) fn pointer(phase: &str, x: f32, y: f32, w: &mut Window, cx: &mut App) {
    let position = point(px(x), px(y));
    let button = MouseButton::Left;
    if phase == "move" {
        w.dispatch_event(
            PlatformInput::MouseMove(MouseMoveEvent {
                position,
                pressed_button: Some(button),
                ..Default::default()
            }),
            cx,
        );
        return;
    }
    if phase != "release" {
        w.dispatch_event(
            PlatformInput::MouseDown(MouseDownEvent {
                position,
                button,
                click_count: 1,
                ..Default::default()
            }),
            cx,
        );
    }
    if phase == "hold" {
        return;
    }
    if phase == "click" {
        w.draw(cx).clear();
    }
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

pub fn replay<T: Render + 'static>(
    width: f32,
    height: f32,
    build: fn(&mut Window, &mut Context<T>) -> T,
    state: fn(&T) -> Value,
) {
    let dark = std::env::args().nth(1).unwrap() == "dark";
    let steps = std::env::args().nth(2).unwrap();
    Application::new().run(move |cx| {
        unsafe { glassloom_edge_appearance(dark) };
        let opts = WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(
                None,
                size(px(width), px(height)),
                cx,
            ))),
            show: false,
            focus: false,
            titlebar: None,
            ..Default::default()
        };
        let app = cx
            .open_window(opts, |w, cx| cx.new(|cx| build(w, cx)))
            .unwrap();
        cx.spawn(async move |cx| {
            let mut records = vec![];
            for line in steps.lines() {
                let mut args = line.split(':');
                let name = args.next().unwrap();
                let args = args.collect::<Vec<_>>();
                // Hold relative to a visible accessibility peer in this exact
                // frame, before PNG compression or the next animation tick.
                let (args, catch) = match &args[..] {
                    [command @ .., "catch", label, dx, dy] => (command, Some((*label, dx.parse::<f32>().unwrap(), dy.parse::<f32>().unwrap()))),
                    command => (command, None),
                };
                // An explicit wait also works after an input, for requests
                // whose completion is posted by the background executor.
                let (args, delay) = match args {
                    [command @ .., "wait", ms] => (command, ms.parse::<u64>().unwrap()),
                    command => (command, 0),
                };
                if let ["ax", label] = args {
                    assert_eq!(peers(Some(label)), json!(true));
                } else {
                    cx.update(|cx| {
                        cx.update_window(app.into(), |_, w, cx| {
                            w.inspect_activation(true, cx);
                            w.inspect_advance(cx);
                            w.draw(cx).clear();
                            match args {
                                [phase @ ("hold" | "move" | "release"), x, y] => {
                                    pointer(phase, x.parse().unwrap(), y.parse().unwrap(), w, cx)
                                }
                                ["type", text] => {
                                    // Include the platform text delivery that a raw
                                    // key event alone omits in a hidden window.
                                    for ch in text.chars() {
                                        let key = Keystroke::parse(&ch.to_string()).unwrap();
                                        assert!(w.dispatch_keystroke(key, cx));
                                    }
                                }
                                [x, y] => {
                                    pointer("click", x.parse().unwrap(), y.parse().unwrap(), w, cx)
                                }
                                [code] => key(code, w, cx),
                                [] => (),
                                _ => unreachable!(),
                            }
                        })
                        .unwrap()
                    })
                    .unwrap();
                }
                if delay > 0 {
                    cx.background_executor()
                        .timer(std::time::Duration::from_millis(delay))
                        .await;
                }
                // Deferred button actions and orphaned anchors retire on the
                // next frame. Repaint once before reading accessibility.
                for _ in 0..2 {
                    cx.update(|cx| {
                        cx.update_window(app.into(), |_, w, cx| {
                            w.inspect_advance(cx);
                            w.draw(cx).clear();
                        })
                        .unwrap()
                    })
                    .unwrap();
                }
                let mut row = cx
                    .update(|cx| {
                        cx.update_window(app.into(), |_, w, cx| {
                            let (rgba, device, _, width, height, _, _) = w.inspect_frame(cx);
                            let mut row = json!({"step": name, "device": device,"scale": w.scale_factor(),
                            "appearance": format!("{:?}", w.appearance()),
                            "contrast": w.inspect_contrast(), "reduced": w.reduced_transparency()});
                            if let Some((label, dx, dy)) = catch {
                                let nodes = peers(None);
                                let mut matches = nodes.as_array().unwrap().iter().filter(|p| p["label"] == label);
                                let bounds = &matches.next().expect("missing peer for grip")["frame"];
                                assert!(matches.next().is_none(), "ambiguous peer for grip");
                                let x = bounds[0].as_f64().unwrap() as f32 + dx;
                                let y = bounds[1].as_f64().unwrap() as f32 + dy;
                                row["hold"] = json!([x, y]);
                                pointer("hold", x, y, w, cx);
                            }
                            image::RgbaImage::from_vec(width, height, rgba)
                                .unwrap()
                                .save(format!("{name}.png"))
                                .unwrap();
                            row
                        })
                        .unwrap()
                    })
                    .unwrap();
                row["state"] = app.update(cx, |s, _, _| state(s)).unwrap();
                row["ax"] = peers(None);
                records.push(row);
            }
            println!("{}", json!(records));
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}

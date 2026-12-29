//! Replay shared editors and group boxes in an unpresented Mac window.
use glassloom::gpui::{
    App, Application, Bounds, EntityInputHandler, Focusable, KeyDownEvent, KeyUpEvent, Keystroke,
    MouseButton, MouseDownEvent, MouseUpEvent, PlatformInput, Window, WindowBounds, WindowOptions,
    point, prelude::*, px, size,
};
use serde_json::{Value, json};
#[path = "forms/trip.rs"]
mod trip;
unsafe extern "C" {
    fn glassloom_edge_appearance(dark: bool);
    fn glassloom_search_report() -> *const std::ffi::c_char;
}
#[path = "forms/study.rs"]
mod study;
use study::Scene;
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
fn main() {
    let dark = std::env::args().nth(1).unwrap() == "dark";
    let mode = std::env::args().nth(2).unwrap();
    let labels: [String; 4] = serde_json::from_str(&std::env::args().nth(3).unwrap()).unwrap();
    let steps: Vec<String> = serde_json::from_str(&std::env::args().nth(4).unwrap()).unwrap();
    let grouped = matches!(mode.as_str(), "boxes" | "fields");
    Application::new().run(move |cx| {
        unsafe { glassloom_edge_appearance(dark) };
        let viewport = if grouped {
            size(px(420.), px(288.))
        } else {
            size(px(472.), px(540.))
        };
        let opts = WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, viewport, cx))),
            show: false,
            focus: false,
            titlebar: None,
            ..Default::default()
        };
        let app = cx
            .open_window(opts, |w, cx| {
                cx.new(|cx| {
                    let mut trip = trip::Trip::new(labels, mode == "ar", !grouped, w, cx);
                    if grouped {
                        trip.width = 372.;
                    }
                    Scene::new(trip, mode.clone(), dark)
                })
            })
            .unwrap();
        cx.spawn(async move |cx| {
            let mut records = vec![];
            for line in steps {
                let mut args = line.split_whitespace();
                let name = args.next().unwrap();
                let args = args.collect::<Vec<_>>();
                let (fields, hits) = app
                    .update(cx, |s, _w, cx| {
                        match &args[..] {
                            ["width", width, rtl] => {
                                s.trip.width = width.parse().unwrap();
                                s.trip.rtl = *rtl == "rtl";
                                cx.notify();
                            }
                            ["large"] => {
                                s.trip.large = true;
                                cx.notify();
                            }
                            _ => {}
                        }
                        (s.trip.fields.clone(), s.hits.clone())
                    })
                    .unwrap();
                cx.update(|cx| {
                    cx.update_window(app.into(), |_, w, cx| {
                        w.inspect_activation(true, cx);
                        w.inspect_advance(cx);
                        w.draw(cx).clear();
                        match &args[..] {
                            ["key", code] => key(code, w, cx),
                            ["click", x, y] => click(x.parse().unwrap(), y.parse().unwrap(), w, cx),
                            ["edit", text] => {
                                let field = fields
                                    .iter()
                                    .find(|f| f.focus_handle(cx).is_focused(w))
                                    .unwrap();
                                field.update(cx, |s, cx| {
                                    s.select_all(cx);
                                    s.replace_text_in_range(None, text, w, cx);
                                });
                            }
                            _ => (),
                        }
                    })
                    .unwrap()
                })
                .unwrap();
                let mut row = cx
                    .update(|cx| {
                        cx.update_window(app.into(), |_, w, cx| {
                            w.inspect_advance(cx);
                            w.draw(cx).clear();
                            let (rgba, device, _, width, height, _, _) = w.inspect_frame(cx);
                            image::RgbaImage::from_vec(width, height, rgba)
                                .unwrap()
                                .save(format!("{mode}-{name}.png"))
                                .unwrap();
                            json!({
                                "step": name,
                                "hits": *hits.borrow(),
                                "device": device,
                                "scale": w.scale_factor(),
                                "appearance": format!("{:?}", w.appearance()),
                                "contrast": w.inspect_contrast(),
                                "reduced": w.reduced_transparency()
                            })
                        })
                        .unwrap()
                    })
                    .unwrap();
                let raw = unsafe { std::ffi::CStr::from_ptr(glassloom_search_report()) };
                row["ax"] = serde_json::from_slice::<Value>(raw.to_bytes()).unwrap();
                records.push(row);
            }
            println!("{}", json!(records));
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}

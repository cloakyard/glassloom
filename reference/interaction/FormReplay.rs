//! Replay shared editors and group boxes in an unpresented Mac window.
use glassloom::{
    GlassGroupBox, GlassText, GlassTextStyle,
    gpui::{
        App, Application, Bounds, Context, Div, EntityInputHandler, Focusable, KeyDownEvent,
        KeyUpEvent, Keystroke, MouseButton, MouseDownEvent, MouseUpEvent, PlatformInput, Window,
        WindowBounds, WindowOptions, div, point, prelude::*, px, rgb, rgba, size,
    },
};
use serde_json::{Value, json};
use std::{cell::RefCell, rc::Rc};
#[path = "forms/trip.rs"]
mod trip;
unsafe extern "C" {
    fn glassloom_edge_appearance(dark: bool);
    fn glassloom_search_report() -> *const std::ffi::c_char;
}
struct Scene {
    dark: bool,
    mode: String,
    trip: trip::Trip,
    hits: Rc<RefCell<Vec<usize>>>,
}
impl Scene {
    fn groups(&self) -> Div {
        let rtl = self.trip.rtl;
        let tile = |id: usize, width: f32, height: f32| {
            let hits = self.hits.clone();
            div()
                .flex_none()
                .w(px(width))
                .h(px(height))
                .bg(rgb([0xe54441, 0x20a160, 0x2e6ee0, 0xab40bb][id]))
                .on_mouse_down(MouseButton::Left, move |_, _, _| hits.borrow_mut().push(id))
        };
        let body = |index, trailing| {
            div()
                .flex()
                .w_full()
                .when(rtl != trailing, |row| row.justify_end())
                .child(tile(index, 60., 44.))
        };
        let mut groups = div().flex().flex_col().w(px(self.trip.width)).gap(px(16.));
        if self.mode == "boxes" {
            let inner = GlassGroupBox::new(tile(1, 48., 12.))
                .when(rtl, |g| g.mirrored())
                .child(body(2, false));
            groups = groups
                .child(
                    GlassGroupBox::new(tile(0, 76., 14.))
                        .when(rtl, |g| g.mirrored())
                        .child(inner),
                )
                .child(GlassGroupBox::untitled().child(body(3, true)));
        } else {
            let title = if self.trip.large {
                GlassText::new("title", "Destination and arrival")
                    .text_style(GlassTextStyle::SUBHEADLINE.scaled(2.))
            } else {
                GlassText::new("title", "Destination")
            };
            groups = groups
                .child(GlassGroupBox::new(title).child(self.trip.fields[0].clone()))
                .child(GlassGroupBox::untitled().child(self.trip.fields[1].clone()));
        }
        GlassTextStyle::BODY
            .apply(div())
            .size_full()
            .p(px(24.))
            .bg(rgb(if self.dark { 0x202020 } else { 0xf6f6f6 }))
            .text_color(rgba(if self.dark { 0xffffffd9 } else { 0x000000d9 }))
            .child(groups)
    }
}
impl Render for Scene {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        if matches!(self.mode.as_str(), "boxes" | "fields") {
            self.groups()
        } else {
            self.trip.panel(w, cx)
        }
    }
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
                    Scene {
                        trip,
                        dark,
                        mode: mode.clone(),
                        hits: Rc::default(),
                    }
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

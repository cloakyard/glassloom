//! Replay adaptive toolbar placements and custom More commands without showing a window.
use glassloom::{
    GlassControlGroup, GlassLayoutDirection, GlassToolbar, GlassToolbarAction,
    GlassToolbarSpacer::{Fixed, Flexible},
    gpui::{
        self, App, Application, Bounds, Context, FocusHandle, KeyDownEvent, KeyUpEvent, Keystroke,
        MouseButton, MouseDownEvent, MouseMoveEvent, MouseUpEvent, PlatformInput, Window,
        WindowBounds, WindowOptions, div, point, prelude::*, px, rgb, size,
    },
};
use serde_json::{Value, json};
use std::{cell::RefCell, rc::Rc};

struct Scene {
    dark: bool,
    mode: String,
    rtl: bool,
    width: f32,
    pin: FocusHandle,
    save: FocusHandle,
    more: FocusHandle,
    custom: bool,
    calls: Rc<RefCell<Vec<&'static str>>>,
}

impl Scene {
    fn group(&self, id: &'static str, labels: &[&'static str]) -> GlassControlGroup {
        let mut group = GlassControlGroup::new(id);
        for &label in labels {
            let calls = self.calls.clone();
            // A uniform painted marker makes the center measurable across glyphs.
            let marker = div()
                .size(px(10.))
                .bg(rgb(if self.dark { 0xffffff } else { 0x101010 }));
            let action = GlassToolbarAction::new(label, label, marker, move |_, _| {
                calls.borrow_mut().push(label);
            })
            .disabled(label == "Copy");
            group = group.action(match label {
                "Pin" => action.track_focus(&self.pin),
                "Save" => action.track_focus(&self.save),
                _ => action,
            });
        }
        group
    }
}

impl Render for Scene {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let direction = if self.rtl {
            GlassLayoutDirection::RightToLeft
        } else {
            GlassLayoutDirection::LeftToRight
        };
        let bar = match self.mode.as_str() {
            "native" => GlassToolbar::titled("tools", "Places")
                .trailing()
                .group(self.group("nav", &["Previous", "Next"]))
                .spacer(Flexible)
                .group(self.group("organize", &["Pin", "Copy", "Share"]))
                .spacer(Fixed(px(16.)))
                .group(self.group("create", &["Add"])),
            "custom" | "touch" => {
                let bar = GlassToolbar::adaptive("tools", div(), px(120.))
                    .trailing()
                    .group(self.group("write", &["Save"]));
                if self.custom {
                    bar.overflow_group(self.group("trip", &["Duplicate trip"]))
                        .overflow_group(
                            self.group("items", &["Pin", "Copy", "Share"])
                                .overflow_label("Organize"),
                        )
                } else {
                    bar
                }
            }
            "flex" => GlassToolbar::adaptive("tools", div(), px(80.))
                .group(self.group("nav", &["Previous"]))
                .spacer(Flexible)
                .group(self.group("center", &["Pin"]).priority(-1))
                .spacer(Flexible)
                .group(self.group("end", &["Next"])),
            "fixed" => GlassToolbar::adaptive("tools", div(), px(80.))
                .group(self.group("nav", &["Previous"]).priority(-1))
                .spacer(Fixed(px(10.5)))
                .group(self.group("center", &["Pin", "Copy", "Share"])),
            _ => unreachable!(),
        }
        .layout_direction(direction)
        .track_overflow_focus(&self.more);
        div()
            .size_full()
            .when(self.mode == "flex", |el| el.pt(px(228.)))
            .bg(rgb(if self.dark { 0x222226 } else { 0xffffff }))
            .child(div().w(px(self.width)).child(bar))
    }
}

unsafe extern "C" {
    fn glassloom_edge_appearance(dark: bool);
    fn glassloom_toolbar_report() -> *const std::ffi::c_char;
    fn glassloom_toolbar_press(label: *const std::ffi::c_char) -> bool;
}

fn peers() -> Value {
    let p = unsafe { std::ffi::CStr::from_ptr(glassloom_toolbar_report()) };
    serde_json::from_slice(p.to_bytes()).unwrap()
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

fn mouse(phase: &str, x: f32, y: f32, w: &mut Window, cx: &mut App) {
    let position = point(px(x), px(y));
    let button = MouseButton::Left;
    let event = match phase {
        "down" => PlatformInput::MouseDown(MouseDownEvent {
            position,
            button,
            click_count: 1,
            ..Default::default()
        }),
        "move" => PlatformInput::MouseMove(MouseMoveEvent {
            position,
            pressed_button: Some(button),
            ..Default::default()
        }),
        "up" => PlatformInput::MouseUp(MouseUpEvent {
            position,
            button,
            click_count: 1,
            ..Default::default()
        }),
        _ => unreachable!(),
    };
    w.dispatch_event(event, cx);
}

async fn run(app: gpui::WindowHandle<Scene>, mode: &str, cx: &mut gpui::AsyncApp) {
    let mut states = vec![];
    let mut frames = vec![];
    let mut settings = None;
    let steps = std::env::args().nth(4).unwrap();
    app.update(cx, |_, w, cx| w.inspect_activation(true, cx))
        .unwrap();
    let mut last = (0., 0.);
    let start = std::time::Instant::now();
    let contacts = gpui::InspectContacts::default();
    for line in steps.lines() {
        let mut args = line.split(':');
        let name = args.next().unwrap();
        let action = args.collect::<Vec<_>>();
        let mut accepted = None;
        let mut contact = Vec::new();
        match &action[..] {
            ["width", width] => app
                .update(cx, |s, _, cx| {
                    s.width = width.parse().unwrap();
                    cx.notify();
                })
                .unwrap(),
            ["focus", id] => app
                .update(cx, |s, w, _| {
                    w.focus(match *id {
                        "Pin" => &s.pin,
                        "More" => &s.more,
                        "Save" => &s.save,
                        _ => unreachable!(),
                    })
                })
                .unwrap(),
            ["remove"] => app
                .update(cx, |s, _, cx| {
                    s.custom = false;
                    cx.notify();
                })
                .unwrap(),
            ["delay", ms] => {
                cx.background_executor()
                    .timer(std::time::Duration::from_millis(ms.parse().unwrap()))
                    .await
            }
            ["wait"] => {
                cx.background_executor()
                    .timer(std::time::Duration::from_millis(435))
                    .await
            }
            ["press", id] => {
                let label = std::ffi::CString::new(*id).unwrap();
                accepted = Some(unsafe { glassloom_toolbar_press(label.as_ptr()) });
            }
            _ => cx
                .update(|cx| {
                    cx.update_window(app.into(), |_, w, cx| match &action[..] {
                        ["next"] => w.focus_next(),
                        ["previous"] => w.focus_prev(),
                        ["key", id] => key(id, w, cx),
                        ["click" | "hold" | "touch", id] => {
                            let peers = peers();
                            let row = peers
                                .as_array()
                                .unwrap()
                                .iter()
                                .find(|p| p["label"] == *id && p["role"] != "AXMenu")
                                .unwrap_or_else(|| panic!("{line}, {peers}"));
                            let frame = row["frame"].as_array().unwrap();
                            let center = |i: usize| {
                                (frame[i].as_f64().unwrap() + frame[i + 2].as_f64().unwrap() / 2.)
                                    as f32
                            };
                            last = (center(0), center(1));
                            if action[0] == "touch" {
                                contact = contacts.send(
                                    1,
                                    gpui::TouchPhase::Started,
                                    [last.0, last.1],
                                    start.elapsed(),
                                    w,
                                    cx,
                                );
                            } else {
                                mouse("down", last.0, last.1, w, cx);
                            }
                            if action[0] == "click" {
                                w.draw(cx).clear();
                                mouse("up", last.0, last.1, w, cx);
                            }
                        }
                        ["lift" | "cancel"] => {
                            let phase = if action[0] == "lift" {
                                gpui::TouchPhase::Ended
                            } else {
                                gpui::TouchPhase::Cancelled
                            };
                            contact =
                                contacts.send(1, phase, [last.0, last.1], start.elapsed(), w, cx);
                        }
                        ["release"] => mouse("up", last.0, last.1, w, cx),
                        ["gap", x] => {
                            let x = x.parse().unwrap();
                            mouse("down", x, 26., w, cx);
                            w.draw(cx).clear();
                            mouse("up", x, 26., w, cx);
                        }
                        _ => unreachable!(),
                    })
                    .unwrap()
                })
                .unwrap(),
        }
        let elapsed = start.elapsed().as_secs_f64() * 1000.;
        cx.update(|cx| {
            cx.update_window(app.into(), |_, w, cx| {
                w.inspect_advance(cx);
                let (rgba, device, _, width, height, _, _) = w.inspect_frame(cx);
                // Keep PNG encoding off the reveal's sampling path.
                frames.push((
                    name,
                    image::RgbaImage::from_vec(width, height, rgba).unwrap(),
                ));
                settings.get_or_insert_with(|| {
                    json!({
                        "device": device, "scale":w.scale_factor(),
                        "appearance":format!("{:?}",w.appearance()),
                        "contrast":w.inspect_contrast(), "reduced":w.reduced_transparency()
                    })
                });
            })
            .unwrap()
        })
        .unwrap();
        // Wait until the app update releases peers removed by this frame.
        let peers = peers();
        let state = app
            .update(cx, |s, w, _| {
                let focused = [("Save", &s.save), ("Pin", &s.pin), ("More", &s.more)]
                    .into_iter()
                    .find(|(_, h)| h.is_focused(w))
                    .map(|(name, _)| name);
                let mut state = json!({"step":name,"width":s.width,"focus":focused,"peers":peers,
                                 "calls":*s.calls.borrow(),"accepted":accepted});
                if mode == "touch" {
                    state["contact"] = json!(contact);
                    state["ms"] = json!(elapsed);
                }
                state
            })
            .unwrap();
        states.push(state);
    }
    for (name, image) in frames {
        image.save(format!("{mode}-{name}.png")).unwrap();
    }
    println!("{}", json!({"settings":settings,"states":states}));
    cx.update(|cx| cx.quit()).unwrap();
}

fn main() {
    let dark = std::env::args().nth(1).unwrap() == "dark";
    let mode = std::env::args().nth(2).unwrap();
    let rtl = std::env::args().nth(3).unwrap() == "rtl";
    Application::new().run(move |cx| {
        unsafe { glassloom_edge_appearance(dark) };
        let app = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(Bounds::centered(
                        None,
                        size(px(640.), px(280.)),
                        cx,
                    ))),
                    show: false,
                    focus: false,
                    titlebar: None,
                    ..Default::default()
                },
                |_, cx| {
                    cx.new(|cx| Scene {
                        dark,
                        mode: mode.clone(),
                        rtl,
                        width: 640.,
                        custom: true,
                        pin: cx.focus_handle(),
                        save: cx.focus_handle(),
                        more: cx.focus_handle(),
                        calls: Rc::default(),
                    })
                },
            )
            .unwrap();
        cx.spawn(async move |cx| run(app, &mode, cx).await).detach();
    });
}

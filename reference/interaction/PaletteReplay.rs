//! Replay the public palette with real GPUI controls in a hidden Mac window.
use glassloom::gpui::{
    App, Application, Bounds, KeyDownEvent, KeyUpEvent, Keystroke, MouseButton, MouseDownEvent,
    MouseUpEvent, PlatformInput, Window, WindowBounds, WindowOptions, point, prelude::*, px, size,
};
use serde_json::{Value, json};
use std::ffi::{CStr, CString, c_char};

mod scene {
    include!("palette/scene.rs");

    impl Palette {
        pub fn report(&self) -> serde_json::Value {
            let bytes = |v: Rgba| [v.r, v.g, v.b, v.a].map(|x| (x * 255.).round() as u8);
            serde_json::json!({"preview":bytes(self.preview),"selection":bytes(self.tint.color()),
                "commits":self.commits, "resets":self.resets, "presented":self.tint.is_presented(),
                "details":self.details.is_presented(), "rgbOnly":self.rgb_only})
        }
    }
}

unsafe extern "C" {
    fn glassloom_edge_appearance(dark: bool);
    fn glassloom_palette(action: *const c_char) -> *const c_char;
}

fn peers(action: Option<&str>) -> Value {
    let label = action.map(|s| CString::new(s).unwrap());
    unsafe {
        serde_json::from_slice(
            CStr::from_ptr(glassloom_palette(
                label.as_ref().map_or(std::ptr::null(), |n| n.as_ptr()),
            ))
            .to_bytes(),
        )
        .unwrap()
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
    let steps = std::env::args().nth(2).unwrap();
    Application::new().run(move |cx| {
        unsafe { glassloom_edge_appearance(dark) };
        let opts = WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(
                None,
                size(px(760.), px(540.)),
                cx,
            ))),
            show: false,
            focus: false,
            titlebar: None,
            ..Default::default()
        };
        let app = cx
            .open_window(opts, |w, cx| {
                cx.new(|cx| {
                    let mut scene = scene::Palette::new(w, cx);
                    // Enable the same F5 host replacement as the interactive study.
                    // State is sampled below after all callbacks have run.
                    scene.record = Some(|_| {});
                    scene
                })
            })
            .unwrap();
        cx.spawn(async move |cx| {
            let mut records = vec![];
            for line in steps.lines() {
                let mut args = line.split(':');
                let name = args.next().unwrap();
                let args = args.collect::<Vec<_>>();
                if let ["ax", label] = &args[..] {
                    assert_eq!(peers(Some(label)), json!(true));
                } else {
                    cx.update(|cx| {
                        cx.update_window(app.into(), |_, w, cx| {
                            w.inspect_activation(true, cx);
                            w.inspect_advance(cx);
                            w.draw(cx).clear();
                            match &args[..] {
                                [x, y] => click(x.parse().unwrap(), y.parse().unwrap(), w, cx),
                                [code] => key(code, w, cx),
                                [] => (),
                                _ => unreachable!(),
                            }
                        })
                        .unwrap()
                    })
                    .unwrap();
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
                            image::RgbaImage::from_vec(width, height, rgba)
                                .unwrap()
                                .save(format!("{name}.png"))
                                .unwrap();
                            json!({"step": name, "device": device,"scale": w.scale_factor(),
                            "appearance": format!("{:?}", w.appearance()),
                            "contrast": w.inspect_contrast(), "reduced": w.reduced_transparency()})
                        })
                        .unwrap()
                    })
                    .unwrap();
                row["state"] = app.update(cx, |s, _, _| s.report()).unwrap();
                row["ax"] = peers(None);
                records.push(row);
            }
            println!("{}", json!(records));
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}

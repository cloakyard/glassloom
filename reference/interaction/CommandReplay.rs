//! Render the public notebook and query native AppKit validation in hidden windows.
use glassloom::gpui::{
    self, App, Application, Bounds, KeyDownEvent, KeyUpEvent, Keystroke, PlatformInput, Window,
    WindowBounds, WindowOptions, prelude::*, px, size,
};
use serde_json::{Value, json};
use std::ffi::{CStr, CString, c_char};

mod scene {
    include!("notebook/scene.rs");

    impl Notebook {
        pub fn report(&self, w: &Window, cx: &App) -> serde_json::Value {
            let focus = [
                ("title", self.title.read(cx).focus_handle(cx)),
                ("location", self.location.read(cx).focus_handle(cx)),
                ("sidebar", self.shelf.clone()),
            ]
            .into_iter()
            .find(|(_, handle)| handle.is_focused(w))
            .map(|(id, _)| id);
            serde_json::json!({"pinned":self.pinned,"sidebar":self.sidebar,"snapshot":self.snapshot,
                               "archive":self.archive,"focus":focus, "text":self.note(cx)})
        }
        pub fn sync_titles(&self, w: &Window, cx: &App) {
            self.commands.sync_native_titles(w, cx);
        }
        pub fn focus_shelf(&self, w: &mut Window) {
            w.focus(&self.shelf);
        }
    }
}

unsafe extern "C" {
    fn glassloom_edge_appearance(dark: bool);
    fn glassloom_main_command_window(name: *const c_char) -> bool;
    fn glassloom_menu_rows() -> *const c_char;
    fn glassloom_command_press(label: *const c_char) -> bool;
    fn glassloom_commands(action: *const c_char) -> *const c_char;
}

fn commands(action: &str) -> Value {
    unsafe {
        serde_json::from_slice(
            CStr::from_ptr(glassloom_commands(CString::new(action).unwrap().as_ptr())).to_bytes(),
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

fn click(x: f32, w: &mut Window, cx: &mut App) {
    let position = gpui::point(px(x), px(28.));
    let button = gpui::MouseButton::Left;
    w.dispatch_event(
        PlatformInput::MouseDown(gpui::MouseDownEvent {
            position,
            button,
            click_count: 1,
            ..Default::default()
        }),
        cx,
    );
    w.draw(cx).clear();
    w.dispatch_event(
        PlatformInput::MouseUp(gpui::MouseUpEvent {
            position,
            button,
            click_count: 1,
            ..Default::default()
        }),
        cx,
    );
}

async fn run(apps: [gpui::WindowHandle<scene::Notebook>; 2], cx: &mut gpui::AsyncApp) {
    let mut states = vec![];
    let mut active = 0;
    let steps = std::env::args().nth(2).unwrap();
    for line in steps.lines() {
        let (step, action) = line.split_once(':').unwrap();
        let mut accepted = None;
        if let Some(name) = action.strip_prefix("window:") {
            active = usize::from(name == "Second");
            assert!(unsafe { glassloom_main_command_window(CString::new(name).unwrap().as_ptr()) });
            for index in [1 - active, active] {
                cx.update(|cx| {
                    cx.update_window(apps[index].into(), |_, w, cx| {
                        w.inspect_activation(active == index, cx)
                    })
                    .unwrap()
                })
                .unwrap();
            }
            // An inactive window must not overwrite the active titles.
            apps[1 - active]
                .update(cx, |s, w, cx| s.sync_titles(w, cx))
                .unwrap();
        }
        let app = apps[active];
        if let Some(label) = action.strip_prefix("native:") {
            accepted = commands(label)["accepted"].as_bool();
        } else if let Some(stroke) = action.strip_prefix("key:") {
            cx.update(|cx| {
                cx.update_window(app.into(), |_, w, cx| key(stroke, w, cx))
                    .unwrap()
            })
            .unwrap();
        } else if let Some(x) = action.strip_prefix("click:") {
            cx.update(|cx| {
                cx.update_window(app.into(), |_, w, cx| {
                    click(x.parse().unwrap(), w, cx);
                    w.inspect_advance(cx);
                })
                .unwrap()
            })
            .unwrap();
            cx.background_executor()
                .timer(std::time::Duration::from_millis(440))
                .await;
        } else if let Some(label) = action.strip_prefix("press:") {
            accepted =
                Some(unsafe { glassloom_command_press(CString::new(label).unwrap().as_ptr()) });
        } else if action == "shelf" {
            app.update(cx, |s, w, _| s.focus_shelf(w)).unwrap();
        }
        let settings = cx
            .update(|cx| {
                cx.update_window(app.into(), |_, w, cx| {
                    w.inspect_advance(cx);
                    let (rgba, device, _, width, height, _, _) = w.inspect_frame(cx);
                    image::RgbaImage::from_vec(width, height, rgba)
                        .unwrap()
                        .save(format!("{step}.png"))
                        .unwrap();
                    json!({
                        "device": device, "scale": w.scale_factor(),
                        "appearance": format!("{:?}", w.appearance()),
                        "reduced": w.reduced_transparency()
                    })
                })
                .unwrap()
            })
            .unwrap();
        let state = app.update(cx, |s, w, cx| s.report(w, cx)).unwrap();
        let other = apps[1 - active]
            .update(cx, |s, w, cx| s.report(w, cx))
            .unwrap();
        let menu = commands("");
        let rows: Value = unsafe {
            serde_json::from_slice(CStr::from_ptr(glassloom_menu_rows()).to_bytes()).unwrap()
        };
        states.push(json!({"step":step,"state":state,"other":other,"native":menu,"rows":rows,"accepted":accepted,"settings":settings}));
    }
    println!("{}", json!(states));
    cx.update(|cx| cx.quit()).unwrap();
}

fn main() {
    let dark = std::env::args().nth(1).unwrap() == "dark";
    Application::new().run(move |cx| {
        unsafe { glassloom_edge_appearance(dark) };
        scene::install(cx);
        let apps = ["First", "Second"].map(|name| {
            cx.open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(Bounds::centered(
                        None,
                        size(px(800.), px(460.)),
                        cx,
                    ))),
                    show: false,
                    focus: false,
                    titlebar: None,
                    ..Default::default()
                },
                |w, cx| {
                    w.set_window_title(name);
                    cx.new(|cx| scene::Notebook::new(w, cx))
                },
            )
            .unwrap()
        });
        cx.spawn(async move |cx| run(apps, cx).await).detach();
    });
}

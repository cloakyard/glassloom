//! Hidden GPUI Metal replay of the table example, including AppKit peers.
use glassloom::{
    GlassTable, GlassTableData, GlassTableState,
    gpui::{
        self, App, Application, Bounds, Context, FocusHandle, KeyDownEvent, KeyUpEvent, Keystroke,
        MouseButton, MouseDownEvent, MouseMoveEvent, MouseUpEvent, PlatformInput, Window,
        WindowBounds, WindowOptions, div, point, prelude::*, px, size,
    },
};
use serde_json::{Value, json};

mod example {
    include!("table/scene.rs");

    pub fn library() -> (GlassTableData, GlassTableState) {
        let view = Library::new(false);
        (view.data, view.state)
    }
}

struct Scene {
    data: GlassTableData,
    state: GlassTableState,
    focus: FocusHandle,
    changes: usize,
    moved: usize,
    reject: bool,
}

impl Scene {
    fn new(cx: &mut Context<Self>) -> Self {
        let (data, state) = example::library();
        Self {
            data,
            state,
            focus: cx.focus_handle(),
            changes: 0,
            moved: 0,
            reject: false,
        }
    }

    fn summary(&self, w: &Window) -> Value {
        let widths = GlassTable::new(
            "releases",
            "Releases",
            &self.data,
            &self.state,
            |_, _, _| {},
        )
        .column_widths()
        .into_iter()
        .map(f32::from)
        .collect::<Vec<_>>();
        let order = self.data.column_order(&self.state);
        json!({
            "selection": self.state.current().unwrap_or_default(),
            "members": self.state.selection(), "ids": self.data.visible_rows(&self.state).as_ref(),
            "sort": self.state.sort(), "widths": widths,
            "columns": order.iter().map(|s| s.as_ref()).collect::<Vec<&str>>(),
            "focused": self.focus.is_focused(w),
            "changes": self.changes, "moved": self.moved
        })
    }
}

impl Render for Scene {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let host = cx.weak_entity();
        let reorder = host.clone();
        let table = GlassTable::new(
            "releases",
            "Releases",
            &self.data,
            &self.state,
            move |state, _, cx| {
                host.update(cx, |scene, cx| {
                    scene.changes += 1;
                    scene.state = state;
                    cx.notify();
                })
                .unwrap();
            },
        )
        .track_focus(&self.focus)
        .reorderable_columns(true)
        .multiple_selection(true)
        .width_editor(true)
        .on_move_rows(move |op, _, cx| {
            reorder
                .update(cx, |scene, cx| {
                    if !scene.reject && scene.data.move_rows(op) {
                        scene.moved += 1;
                        cx.notify();
                    }
                })
                .unwrap();
        });
        div().size_full().pt(px(64.)).child(table)
    }
}

unsafe extern "C" {
    fn glassloom_edge_appearance(dark: bool);
    fn glassloom_read_table() -> *const std::ffi::c_char;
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

fn dispatch(action: &[&str], w: &mut Window, cx: &mut App) {
    match action {
        [] => (),
        [name] => key(name, w, cx),
        [x, y] => {
            let (x, y) = (x.parse().unwrap(), y.parse().unwrap());
            mouse("down", x, y, w, cx);
            w.draw(cx).clear();
            mouse("up", x, y, w, cx);
        }
        [phase, x, y] => {
            if *phase == "cancel-release" {
                key("escape", w, cx);
            }
            mouse("up", x.parse().unwrap(), y.parse().unwrap(), w, cx);
        }
        [.., x, y, tx, ty] => {
            let (tx, ty) = (tx.parse().unwrap(), ty.parse().unwrap());
            mouse("down", x.parse().unwrap(), y.parse().unwrap(), w, cx);
            w.draw(cx).clear();
            mouse("move", tx, ty, w, cx);
            if action[0] != "hold" {
                w.draw(cx).clear();
                mouse("up", tx, ty, w, cx);
            }
        }
    }
}

async fn run(app: gpui::WindowHandle<Scene>, mode: &str, cx: &mut gpui::AsyncApp) {
    let mut states = vec![];
    let mut settings = None;
    let steps = match mode {
        "core" => include_str!("table.steps"),
        "columns" => include_str!("table_columns.steps"),
        "groups" => {
            "group-first:100:109\ngroup-pair:shift-down\ngroup-drag:100:109:100:188\ngroup-up:alt-up\ngroup-down:alt-down\ngroup-top\nhold:hold:100:109:100:325\ngroup-append:release:100:325"
        }
        "reject-edge" => {
            "select:100:109\nrange:shift-down\nhold:hold:100:109:100:325\nrefused:release:100:325"
        }
        "single" => "select:100:109\ndrop:100:109:100:326",
        "pair" | "reject" => "select:100:109\nrange:shift-down\ndrop:100:109:100:326",
        "reversed" => "select:100:133\nrange:shift-up\ndrop:100:109:100:326",
        "escape" => {
            "select:100:109\nrange:shift-down\npreview:hold:100:109:100:236\ncancel:cancel-release:100:236"
        }
        "change" => {
            "select:100:109\nrange:shift-down\npreview:hold:100:109:100:236\nnew:shift-up\nlate:release:100:236"
        }
        "replaced" => {
            "select:100:109\nrange:shift-down\npreview:hold:100:109:100:236\nreplace\nlate:release:100:236"
        }
        _ => unreachable!(),
    };
    app.update(cx, |s, w, cx| {
        if !matches!(mode, "core" | "columns") {
            s.state.clear_sort();
            s.data.move_to_start(3);
            s.data.move_to_start(2);
            s.reject = mode.starts_with("reject");
        }
        w.inspect_activation(true, cx);
        cx.notify();
    })
    .unwrap();
    for line in steps
        .lines()
        .take(if mode == "columns" { 21 } else { usize::MAX })
    {
        let parts: Vec<_> = line.split(':').collect();
        let name = parts[0];
        if name == "replace" {
            app.update(cx, |s, _, cx| {
                s.data = example::library().0;
                s.data.move_to_start(3);
                s.data.move_to_start(2);
                cx.notify();
            })
            .unwrap();
        }
        if name == "group-top" {
            app.update(cx, |s, _, cx| {
                let request = s.data.selection_move_to(&s.state, 1).unwrap();
                assert!(s.data.move_rows(request));
                cx.notify();
            })
            .unwrap();
        }
        cx.update(|cx| {
            cx.update_window(app.into(), |_, w, cx| {
                w.inspect_advance(cx);
                w.draw(cx).clear();
                dispatch(&parts[1..], w, cx);
            })
            .unwrap()
        })
        .unwrap();
        if name == "hold" {
            // Keep the pointer stationary while the rows travel to the end.
            for _ in 0..24 {
                cx.background_executor()
                    .timer(std::time::Duration::from_millis(16))
                    .await;
                cx.update(|cx| {
                    cx.update_window(app.into(), |_, w, cx| {
                        w.inspect_advance(cx);
                        w.refresh();
                        w.draw(cx).clear();
                    })
                    .unwrap()
                })
                .unwrap();
            }
        }
        let ax = cx
            .update(|cx| {
                cx.update_window(app.into(), |_, w, cx| {
                    let (rgba, device, _, width, height, _, _) = w.inspect_frame(cx);
                    image::RgbaImage::from_vec(width, height, rgba)
                        .unwrap()
                        .save(format!("{mode}-{name}.png"))
                        .unwrap();
                    settings.get_or_insert_with(|| {
                        json!({
                            "device": device,
                            "scale": w.scale_factor(),
                            "appearance": format!("{:?}", w.appearance()),
                            "increaseContrast": w.inspect_contrast(),
                            "reducedTransparency": w.reduced_transparency()
                        })
                    });
                    let info = unsafe { std::ffi::CStr::from_ptr(glassloom_read_table()) };
                    serde_json::from_slice::<Value>(info.to_bytes()).unwrap()
                })
                .unwrap()
            })
            .unwrap();
        let state = app.update(cx, |s, w, _| s.summary(w)).unwrap();
        states.push(json!({"step":name,"state":state,"ax":ax}));
    }
    println!("{}", json!({"settings":settings,"states":states}));
    cx.update(|cx| cx.quit()).unwrap();
}

fn main() {
    let dark = std::env::args().nth(1).unwrap() == "dark";
    let mode = std::env::args().nth(2).unwrap();
    Application::new().run(move |cx| {
        unsafe { glassloom_edge_appearance(dark) };
        let app = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(Bounds::centered(
                        None,
                        size(px(560.), px(328.)),
                        cx,
                    ))),
                    show: false,
                    focus: false,
                    titlebar: None,
                    ..Default::default()
                },
                |_, cx| cx.new(Scene::new),
            )
            .unwrap();
        cx.spawn(async move |cx| run(app, &mode, cx).await).detach();
    });
}

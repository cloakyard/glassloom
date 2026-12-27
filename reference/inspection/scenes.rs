//! Native examples driven through GPUI's rendered hit targets and key handlers.
use glassloom::{
    GlassSwitch,
    gpui::{
        self, App, Bounds, Context, FocusHandle, KeyDownEvent, KeyUpEvent, Keystroke, MouseButton,
        MouseDownEvent, MouseMoveEvent, MouseUpEvent, PlatformInput, Render, Window, WindowBounds,
        WindowOptions, div, point, prelude::*, px, rgb, size,
    },
};
use serde::Serialize;
use serde_json::{Value, json};
use std::time::Duration;

#[allow(dead_code)]
#[path = "../slider.rs"]
mod slider;

#[derive(Clone, Copy, Serialize)]
#[serde(untagged)]
enum Control {
    Strength(f64),
    Soundings(bool),
}

struct Viewer {
    root: FocusHandle,
    value: Control,
    changes: usize,
    press_handled: bool,
}

impl Render for Viewer {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let view = cx.weak_entity();
        let change = move |value, cx: &mut App| {
            let _ = view.update(cx, |host, cx| {
                host.changes += 1;
                host.value = value;
                cx.notify();
            });
        };
        match self.value {
            Control::Strength(value) => slider::slider_scene(&self.root, value, move |v, _, cx| {
                change(Control::Strength(v), cx)
            }),
            // Same enabled, unmodified control and centered host as examples/switch.rs.
            Control::Soundings(checked) => div()
                .size_full()
                .flex()
                .items_center()
                .justify_center()
                .bg(rgb(0x388fa3))
                .child(GlassSwitch::new(
                    "soundings",
                    "Soundings",
                    checked,
                    move |v, _, cx| change(Control::Soundings(v), cx),
                )),
        }
    }
}

pub fn open(cx: &mut App, scene: &str) -> gpui::AnyWindowHandle {
    let value = match scene {
        "native/strength" => Control::Strength(50.),
        "native/soundings" => Control::Soundings(false),
        _ => panic!("unknown native scene {scene}"),
    };
    let bounds = Bounds::new(point(px(128.), px(128.)), size(px(360.), px(200.)));
    cx.open_window(
        WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(bounds)),
            show: false,
            focus: false,
            titlebar: None,
            ..Default::default()
        },
        move |window, cx| {
            let root = cx.focus_handle().tab_stop(false);
            if matches!(value, Control::Strength(_)) {
                window.focus(&root);
            }
            cx.new(|_| Viewer {
                root,
                value,
                changes: 0,
                press_handled: false,
            })
        },
    )
    .expect("open hidden inspection window")
    .into()
}

#[derive(Clone, Copy, Serialize)]
#[serde(tag = "kind", content = "args", rename_all = "kebab-case")]
enum Input {
    Initial,
    Deactivate,
    Reactivate,
    FocusNext,
    ArrowRight,
    Press(u16, u16),
    Drag(u16, u16),
    Release(u16, u16),
    WaitMs(u64),
}

pub struct Action {
    pub stage: &'static str,
    input: Input,
    expected: Control,
    changes: usize,
}

pub fn actions(scene: &str, scenario: &str) -> Vec<Action> {
    use Input::*;
    let slider = |stage, input, value, changes| Action {
        stage,
        input,
        expected: Control::Strength(value),
        changes,
    };
    let switch = |stage, input, checked| Action {
        stage,
        input,
        expected: Control::Soundings(checked),
        changes: usize::from(checked),
    };
    match (scene, scenario) {
        ("native/strength", "step-right") => vec![
            slider("initial", Initial, 50., 0),
            slider("focus", FocusNext, 50., 0),
            slider("final", ArrowRight, 55., 1),
        ],
        ("native/strength", "drag-return") => vec![
            slider("initial", Initial, 50., 0),
            slider("press", Press(180, 90), 50., 0),
            slider("hold", WaitMs(150), 50., 0),
            // Beyond the 280 pt track, but inside the window. Return to the
            // original stop without lifting or re-acquiring the thumb.
            slider("beyond", Drag(340, 90), 100., 1),
            slider("stretch", WaitMs(50), 100., 1),
            slider("return", Drag(180, 90), 50., 2),
            slider("release", Release(180, 90), 50., 2),
            slider("final", WaitMs(250), 50., 2),
        ],
        ("native/soundings", "drag-on" | "drag-reverse" | "deactivate") => {
            let commit = scenario == "drag-on";
            let mut steps = vec![
                switch("initial", Initial, false),
                switch("press", Press(171, 100), false),
                switch("hold", WaitMs(230), false),
                switch("drag", Drag(196, 100), false),
                switch("preview", WaitMs(160), false),
            ];
            if scenario == "deactivate" {
                steps.push(switch("deactivate", Deactivate, false));
            } else if !commit {
                steps.push(switch("reverse", Drag(164, 100), false));
                steps.push(switch("return", WaitMs(160), false));
            }
            steps.push(switch(
                "release",
                Release(if scenario == "drag-reverse" { 164 } else { 196 }, 100),
                commit,
            ));
            if scenario == "deactivate" {
                steps.push(switch("reactivate", Reactivate, false));
            }
            steps.push(switch("final", WaitMs(520), commit));
            steps
        }
        _ => panic!("unknown native scenario {scene}/{scenario}"),
    }
}

fn viewer(window: &Window) -> gpui::Entity<Viewer> {
    window
        .root::<Viewer>()
        .flatten()
        .expect("native inspection host")
}

impl Action {
    pub fn apply(&self, window: &mut Window, cx: &mut App) {
        use Input::*;
        let at = |x: u16, y: u16| point(px(x as f32), px(y as f32));
        match self.input {
            Initial | Reactivate => window.inspect_activation(true, cx),
            Deactivate => window.inspect_activation(false, cx),
            // Move to the example's only tab stop independently of the Mac
            // keyboard navigation preference. The arrow itself is dispatched.
            FocusNext => window.focus_next(),
            ArrowRight => {
                let keystroke = Keystroke::parse("right").unwrap();
                window.dispatch_event(
                    PlatformInput::KeyDown(KeyDownEvent {
                        keystroke: keystroke.clone(),
                        is_held: false,
                    }),
                    cx,
                );
                window.dispatch_event(PlatformInput::KeyUp(KeyUpEvent { keystroke }), cx);
            }
            Press(x, y) => {
                let dispatch = window.dispatch_event(
                    PlatformInput::MouseDown(MouseDownEvent {
                        button: MouseButton::Left,
                        position: at(x, y),
                        click_count: 1,
                        ..Default::default()
                    }),
                    cx,
                );
                // A missed press could otherwise pass a complete reversal,
                // which intentionally leaves the host unchanged.
                viewer(window).update(cx, |host, _| host.press_handled = !dispatch.propagate);
            }
            Drag(x, y) => {
                window.dispatch_event(
                    PlatformInput::MouseMove(MouseMoveEvent {
                        pressed_button: Some(MouseButton::Left),
                        position: at(x, y),
                        ..Default::default()
                    }),
                    cx,
                );
            }
            Release(x, y) => {
                window.dispatch_event(
                    PlatformInput::MouseUp(MouseUpEvent {
                        button: MouseButton::Left,
                        position: at(x, y),
                        click_count: 1,
                        ..Default::default()
                    }),
                    cx,
                );
            }
            WaitMs(ms) => std::thread::sleep(Duration::from_millis(ms)),
        }
    }

    pub fn observe(&self, window: &mut Window, cx: &App) -> (Value, Vec<Value>) {
        let entity = viewer(window);
        let host = entity.read(cx);
        let mut observed = json!({"input": self.input});
        let mut failures = vec![];
        let mut checked = 0;
        let mut check = |name: &str, expected: Value, actual: Value| {
            checked += 1;
            if expected != actual {
                failures.push(json!({
                    "check": format!("{}.{name}", self.stage),
                    "expected": expected,
                    "actual": actual,
                }));
            }
            observed[name] = actual;
        };
        check("value", json!(self.expected), json!(host.value));
        check("changes", json!(self.changes), json!(host.changes));
        match self.input {
            Input::Press(..) => check("pressHandled", json!(true), json!(host.press_handled)),
            Input::FocusNext | Input::ArrowRight => {
                let focused = window.focused(cx).is_some_and(|focus| focus != host.root);
                check("focused", json!(true), json!(focused));
            }
            _ => {}
        }
        observed["checked"] = json!(checked);
        (observed, failures)
    }
}

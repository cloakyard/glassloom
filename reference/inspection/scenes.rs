//! Native examples driven through GPUI's rendered hit targets and key handlers.
use glassloom::{
    GlassButton, GlassCheckbox, GlassSegmentedPicker, GlassSwitch, GlassTab, GlassTabSection,
    GlassTabView,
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

#[path = "stepper.rs"]
mod stepper;

#[path = "context.rs"]
pub(super) mod context;

#[path = "menu.rs"]
pub(super) mod menu;

#[path = "split.rs"]
pub(super) mod split;

#[path = "timeline.rs"]
mod timeline;

#[path = "library.rs"]
pub(crate) mod library;

#[path = "studio.rs"]
mod studio;

#[derive(Clone, Copy, Serialize)]
#[serde(untagged)]
enum Control {
    Strength(f64),
    Timeline(f64),
    Soundings(bool),
    Command(usize),
    Check(bool),
    Toggle(bool),
    Range(usize),
    Copies(usize),
    PointMenu(usize),
    Menu(usize),
    Split(u16),
    Views(usize),
    Flat(usize),
    Scroll(f32),
    Studio([f64; 2], bool),
}

// Reserve room above the flat bar for the raised glass. The inspector
// reports and replays absolute window points, including burst events.
pub(super) const FLAT_TOP: u16 = 20;
pub(super) const FLAT_ROW: u16 = FLAT_TOP + 11;
const FLAT_EDGE: u16 = FLAT_TOP + 1;
const PANEL_CENTER: (u16, u16) = (180, 48);

struct Viewer {
    root: FocusHandle,
    pin: Option<FocusHandle>,
    pinned: bool,
    value: Control,
    changes: usize,
    press_handled: bool,
    cover_notes: bool,
    relocated: Option<bool>,
    replaced_choice: Option<usize>,
    shared_picker: bool,
    toggle_requests: Option<Vec<bool>>,
    reject_next: bool,
    switch_disabled: bool,
    finish_disabled_drag: bool,
    scroll: crate::scroll::Scroll,
    popup: Option<glassloom::GlassMenu>,
    menu: menu::Menu,
    split: split::Layout,
    timeline: timeline::Timeline,
}

impl Render for Viewer {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let view = cx.weak_entity();
        let change = move |value, cx: &mut App| {
            let _ = view.update(cx, |host, cx| {
                if let Some(values) = &mut host.toggle_requests
                    && let Control::Soundings(v) | Control::Check(v) | Control::Toggle(v) = value
                {
                    values.push(v);
                }
                host.changes += 1;
                if std::mem::take(&mut host.reject_next) {
                    // Deliberately leave the host unchanged, without notifying.
                    return;
                }
                host.value = value;
                cx.notify();
            });
        };
        let centered = || {
            div()
                .size_full()
                .flex()
                .items_center()
                .justify_center()
                .bg(rgb(0x388fa3))
        };
        let host = match self.value {
            Control::PointMenu(_) => context::control(self, cx.weak_entity(), change),
            Control::Menu(_) => self.menu.control(change),
            Control::Split(value) => div()
                .size_full()
                .child(self.split.control(value, window, change)),
            Control::Studio(..) => unreachable!("Glass Studio owns its window"),
            Control::Timeline(value) => centered()
                .track_focus(&self.root)
                .child(self.timeline.render(value, cx.weak_entity(), change)),
            Control::Scroll(_) => self
                .scroll
                .render(move |_, cx| change(Control::Scroll(0.), cx)),
            Control::Toggle(checked) => centered().track_focus(&self.root).child(
                GlassButton::toggle("soundings", "Soundings", checked, move |v, _, cx| {
                    change(Control::Toggle(v), cx)
                })
                .in_touch_target(size(px(152.), px(56.))),
            ),
            Control::Check(checked) => centered()
                .relative()
                .track_focus(&self.root)
                .child(div().w(px(120.)).h(px(44.)).flex().items_center().child(
                    GlassCheckbox::new("soundings", "Soundings", checked, move |v, _, cx| {
                        change(Control::Check(v), cx)
                    }),
                ))
                .child(
                    div()
                        .absolute()
                        .left(px(120.))
                        .top(px(128.))
                        .text_color(rgb(0xffffff))
                        .child(format!("Changes {}", self.changes)),
                ),
            Control::Command(count) => centered()
                .flex_col()
                .gap(px(12.))
                .child(GlassButton::new("soundings", "Soundings", move |_, cx| {
                    change(Control::Command(count + 1), cx)
                }))
                .child(format!("Actions {count}")),
            Control::Copies(value) => centered()
                .relative()
                .child(stepper::controls(value, change)),
            Control::Range(value) if self.shared_picker => {
                // Match the material picker on Aperture's shared 60 pt plate.
                let (surface, ink) = glassloom::GlassSurface::at_strength(0.42, px(30.))
                    .content_backing(0.35)
                    .with_adaptive_foreground(window);
                let labels = ["Clear", "Regular", "Frosted"];
                let picker = GlassSegmentedPicker::new(
                    "range",
                    "Material",
                    labels,
                    value,
                    move |index, _, cx| change(Control::Range(index), cx),
                )
                .on_shared_surface(
                    size(px(85.), px(48.)),
                    ink,
                    move |index, color| {
                        div()
                            .text_color(color)
                            .text_size(px(15.))
                            .font_weight(if index == value {
                                gpui::FontWeight::SEMIBOLD
                            } else {
                                gpui::FontWeight::MEDIUM
                            })
                            .child(labels[index])
                    },
                );
                centered().child(
                    div()
                        .relative()
                        .flex_none()
                        .flex()
                        .items_center()
                        .justify_center()
                        .occlude()
                        .px(px(6.))
                        .h(px(60.))
                        .child(surface)
                        .child(picker),
                )
            }
            Control::Range(value) => centered().child(
                GlassSegmentedPicker::new(
                    "range",
                    "Range",
                    {
                        let mut choices = ["Near", "Mid", "Far"];
                        if let Some(index) = self.replaced_choice {
                            choices[index] = "New";
                        }
                        choices
                    },
                    value,
                    move |index, _, cx| change(Control::Range(index), cx),
                )
                .strength(0.5)
                .touch_targets(size(px(64.), px(44.))),
            ),
            Control::Views(value) | Control::Flat(value) => {
                let flat = matches!(self.value, Control::Flat(_));
                let mut tabs = GlassTabView::new("journal", value, move |index, _, cx| {
                    change(
                        if flat {
                            Control::Flat(index)
                        } else {
                            Control::Views(index)
                        },
                        cx,
                    )
                });
                let mut group = GlassTabSection::new("Journal");
                for (key, title) in ["Today", "Map", "Notes"].into_iter().enumerate() {
                    let (key, title) = if self.replaced_choice == Some(key) {
                        (3, "Draft")
                    } else {
                        (key, title)
                    };
                    let item = GlassTab::new(key, title, move || {
                        div()
                            .size_full()
                            .flex()
                            .items_center()
                            .justify_center()
                            .text_color(rgb(0xffffff))
                            .child(title)
                    });
                    if flat {
                        tabs = tabs.tab(item);
                    } else {
                        group = group.tab(item);
                    }
                }
                div()
                    .size_full()
                    .bg(rgb(0x388fa3))
                    .when(flat, |host| host.pt(px(f32::from(FLAT_TOP))))
                    .child(if flat { tabs } else { tabs.section(group) })
                    .when(self.cover_notes, |host| {
                        host.child(
                            div()
                                .absolute()
                                .top(px(if flat { f32::from(FLAT_TOP) } else { 150. }))
                                .right_0()
                                .w(px(132.))
                                .h(px(44.))
                                .occlude()
                                .bg(rgb(0x172e44)),
                        )
                    })
            }
            Control::Strength(value) => slider::slider_scene(&self.root, value, move |v, _, cx| {
                change(Control::Strength(v), cx)
            }),
            // Same centered host as examples/switch.rs.
            Control::Soundings(checked) => centered().child(
                GlassSwitch::new("soundings", "Soundings", checked, move |v, _, cx| {
                    change(Control::Soundings(v), cx)
                })
                .disabled(self.switch_disabled)
                .finish_drag_when_disabled(self.finish_disabled_drag),
            ),
        };
        if let Some(shifted) = self.relocated {
            let y = if shifted { 32. } else { 0. };
            return div()
                .size_full()
                .relative()
                .bg(rgb(0x388fa3))
                .child(host.absolute().top(px(y)).left_0());
        }
        if let Some(pin) = self.pin.as_ref() {
            let view = cx.weak_entity();
            // Keep Pin clear of the dock and the destination title.
            let top = if matches!(self.value, Control::Views(_) | Control::Split(_)) {
                24.
            } else {
                162.
            };
            host.relative().child(
                div().absolute().left(px(260.)).top(px(top)).child(
                    GlassCheckbox::new("pin", "Pin", self.pinned, move |pinned, _, cx| {
                        let _ = view.update(cx, |host, cx| {
                            host.pinned = pinned;
                            cx.notify();
                        });
                    })
                    .track_focus(pin),
                ),
            )
        } else {
            host
        }
    }
}

pub fn open(cx: &mut App, scene: &str, scenario: &str) -> gpui::AnyWindowHandle {
    let shared_picker = scenario.contains("-shared-");
    let value = match scene {
        "native/studio" => return studio::open(cx, scenario),
        "native/views" => Control::Views(0),
        "native/tabs" => Control::Flat(0),
        "native/scroll" => Control::Scroll(0.),
        "native/command" => Control::Command(0),
        "native/check" => Control::Check(false),
        "native/toggle" => Control::Toggle(false),
        "native/range" => Control::Range(usize::from(shared_picker)),
        "native/stepper" => Control::Copies(5),
        "native/context" => Control::PointMenu(0),
        "native/menu" => Control::Menu(0),
        "native/split" => Control::Split(split::Layout::for_scenario(scenario).size()),
        "native/strength" => Control::Strength(50.),
        "native/timeline" => Control::Timeline(0.5),
        "native/soundings" => Control::Soundings(matches!(
            scenario,
            "touch-short-left" | "touch-short-tie-left"
        )),
        _ => panic!("unknown native scene {scene}"),
    };
    let timeline = timeline::Timeline::new(scenario);
    let transfer = scenario.contains("transfer");
    let relocated = scenario.ends_with("-relocate").then_some(false);
    let finish_disabled_drag = scenario.ends_with("-finish-disabled");
    let bounds = Bounds::new(point(px(128.), px(128.)), size(px(360.), px(200.)));
    cx.open_window_sync(
        WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(bounds)),
            show: false,
            focus: false,
            titlebar: None,
            ..Default::default()
        },
        move |window, cx| {
            let root = cx.focus_handle().tab_stop(false);
            if matches!(
                value,
                Control::Strength(_)
                    | Control::Check(_)
                    | Control::Toggle(_)
                    | Control::Timeline(_)
                    | Control::PointMenu(_)
            ) {
                window.focus(&root, cx);
            }
            cx.new(|cx| Viewer {
                root,
                pin: transfer.then(|| cx.focus_handle()),
                pinned: false,
                value,
                changes: 0,
                press_handled: false,
                cover_notes: false,
                relocated,
                replaced_choice: None,
                shared_picker,
                toggle_requests: scenario.contains("-rapid-").then(Vec::new),
                reject_next: false,
                switch_disabled: false,
                finish_disabled_drag,
                scroll: Default::default(),
                popup: None,
                menu: menu::Menu::new(scenario),
                split: split::Layout::for_scenario(scenario),
                timeline,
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
    FocusReset,
    SetPercent(u8),
    Resize(u16),
    StudioResize(u16, u16),
    Disable,
    Enable,
    Relocate(bool),
    CoverNotes(bool),
    SwapCommand(bool),
    ReplaceChoice(Option<usize>),
    SetRange(usize),
    RejectToggle,
    ReduceMotion,
    Contact {
        id: u32,
        phase: Contact,
        x: u16,
        y: u16,
        #[serde(rename = "timestampMs", skip_serializing_if = "Option::is_none")]
        timestamp_ms: Option<u64>,
        #[serde(rename = "focusNext", skip_serializing_if = "std::ops::Not::not")]
        focus_next: bool,
        #[serde(skip)]
        expect: &'static [&'static str],
    },
    ArrowRight,
    ArrowDown,
    Home,
    Space,
    Escape,
    Hover(u16, u16),
    Wheel(i16),
    // Deliver all events against the same frame, as happens when input
    // arrives faster than the next display callback.
    Burst(&'static [Input]),
    RightClick(u16, u16),
    Press(u16, u16),
    Drag(u16, u16),
    Release(u16, u16),
    WaitMs(u64),
    // Yield to the native event loop so platform long-press and control
    // timers run between input samples. WaitMs only advances wall time.
    RunLoopMs(u64),
}

#[derive(Clone, Copy, Serialize)]
#[serde(rename_all = "lowercase")]
enum Contact {
    Down,
    Move,
    Up,
    Cancel,
}

const fn sample(id: u32, phase: Contact, x: u16, y: u16, expect: &'static [&'static str]) -> Input {
    Input::Contact {
        id,
        phase,
        x,
        y,
        timestamp_ms: None,
        focus_next: false,
        expect,
    }
}

// Transfer focus and release through the contact recognizer before
// another paint can deliver blur notifications.
fn transfer_lift(x: u16, y: u16, drag: bool) -> Input {
    Input::Contact {
        id: 1,
        phase: Contact::Up,
        x,
        y,
        timestamp_ms: None,
        focus_next: true,
        expect: if drag { &["drag-ended"] } else { &["tap"] },
    }
}

pub struct Action {
    pub stage: &'static str,
    input: Input,
    expected: Control,
    changes: usize,
}

pub fn actions(scene: &str, scenario: &str) -> Vec<Action> {
    use Input::*;
    if scene == "native/stepper" {
        return stepper::actions(scenario);
    }
    if scene == "native/context" {
        return context::actions(scenario);
    }
    if scene == "native/menu" {
        return menu::actions(scenario);
    }
    if scene == "native/split" {
        return split::actions(scenario);
    }
    if scene == "native/timeline" {
        return timeline::actions(scenario);
    }
    if scene == "native/studio" {
        return studio::actions(scenario);
    }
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
        changes: usize::from(
            checked != (matches!(scenario, "touch-short-left" | "touch-short-tie-left")),
        ),
    };
    let picker = |stage, input, selected, changes| Action {
        stage,
        input,
        expected: Control::Range(selected),
        changes,
    };
    let check = |stage, input, changes| Action {
        stage,
        input,
        expected: Control::Check(changes % 2 == 1),
        changes,
    };
    let command = |stage, input, count| Action {
        stage,
        input,
        expected: Control::Command(count),
        changes: count,
    };
    let tab = |stage, input, selected, changes| Action {
        stage,
        input,
        expected: if scene == "native/tabs" {
            Control::Flat(selected)
        } else {
            Control::Views(selected)
        },
        changes,
    };
    use self::Contact::{Cancel, Down, Move, Up};
    let claim: &'static [&'static str] = &["drag-started", "drag-moved"];
    let scroll = |stage, input, offset, changes| Action {
        stage,
        input,
        expected: Control::Scroll(offset),
        changes,
    };
    let step = |stage, input, changed| match scene {
        "native/check" => check(stage, input, changed),
        "native/command" => command(stage, input, changed),
        "native/soundings" => switch(stage, input, changed != 0),
        "native/range" => picker(stage, input, 2 * changed, changed),
        _ => slider(stage, input, if changed == 0 { 50. } else { 75. }, changed),
    };
    let mut steps = match (scene, scenario) {
        ("native/scroll", "wheel-return") => vec![
            scroll("initial", Initial, 0., 0),
            // Center the button under the fixed panel. A click must not
            // reach it, but a wheel event at the same point must pass.
            scroll("wheel", Wheel(-102), 102., 0),
            scroll("rest", WaitMs(120), 102., 0),
            scroll(
                "covered-press",
                Press(PANEL_CENTER.0, PANEL_CENTER.1),
                102.,
                0,
            ),
            scroll(
                "covered-release",
                Release(PANEL_CENTER.0, PANEL_CENTER.1),
                102.,
                0,
            ),
            scroll("exposed", Wheel(54), 48., 0),
            scroll("press", Press(180, 102), 48., 0),
            scroll("release", Release(180, 102), 48., 1),
            scroll("settle", WaitMs(450), 48., 1),
            scroll("final", Wheel(48), 0., 1),
        ],
        ("native/scroll", "touch-scroll" | "touch-cancel" | "touch-hold-scroll") => {
            let hold = if scenario == "touch-hold-scroll" {
                540
            } else {
                180
            };
            let end = if scenario == "touch-cancel" {
                sample(1, Cancel, 180, 102, &["scroll-cancelled"])
            } else {
                sample(1, Up, 180, 102, &["scroll-ended"])
            };
            vec![
                scroll("initial", Initial, 0., 0),
                scroll("press", sample(1, Down, 180, 150, &["begin"]), 0., 0),
                scroll("hold", WaitMs(hold), 0., 0),
                scroll(
                    "pan",
                    sample(1, Move, 180, 126, &["drag-started", "scroll-started"]),
                    24.,
                    0,
                ),
                scroll(
                    "travel",
                    sample(1, Move, 180, 102, &["scroll-moved"]),
                    48.,
                    0,
                ),
                scroll("pause", WaitMs(160), 48., 0),
                scroll("release", end, 48., 0),
                scroll("rest", WaitMs(350), 48., 0),
                scroll("retry", sample(1, Down, 180, 102, &["begin"]), 48., 0),
                scroll("tap", sample(1, Up, 180, 102, &["tap"]), 48., 1),
                scroll("final", WaitMs(450), 48., 1),
            ]
        }
        (
            "native/command",
            "touch-tap"
            | "touch-scroll"
            | "touch-interrupt"
            | "touch-slide"
            | "touch-slide-return"
            | "touch-slide-exit"
            | "touch-slide-cancel"
            | "touch-slide-interrupt"
            | "touch-slide-hold-exit"
            | "touch-slide-hold-return"
            | "touch-slide-left"
            | "touch-slide-right",
        ) => {
            let held_exit = scenario.starts_with("touch-slide-hold-");
            let mut steps = vec![
                command("initial", Initial, 0),
                command("press", sample(1, Down, 180, 82, &["begin"]), 0),
                command("hold", WaitMs(if held_exit { 540 } else { 200 }), 0),
            ];
            if scenario.starts_with("touch-slide") {
                // A sparse first move can go straight beyond the resting
                // face, either 36 pt after a long hold or 64 pt after 200 ms.
                let first = match scenario {
                    "touch-slide-left" => 70,
                    "touch-slide-right" => 290,
                    _ if held_exit => 262,
                    _ => 198,
                };
                steps.extend([
                    command("slide", sample(1, Move, first, 82, claim), 0),
                    command("travel", WaitMs(220), 0),
                ]);
                let count = usize::from(matches!(
                    scenario,
                    "touch-slide" | "touch-slide-return" | "touch-slide-hold-return"
                ));
                match scenario {
                    "touch-slide-interrupt" => steps.extend([
                        command(
                            "interrupt",
                            sample(2, Down, 208, 82, &["drag-cancelled"]),
                            0,
                        ),
                        command("first-up", sample(1, Up, 198, 82, &[]), 0),
                        command("second-up", sample(2, Up, 208, 82, &[]), 0),
                    ]),
                    "touch-slide-cancel" => steps.extend([
                        command("cancel", sample(1, Cancel, 198, 82, &["drag-cancelled"]), 0),
                        command("late-up", sample(1, Up, 198, 82, &[]), 0),
                    ]),
                    _ => {
                        let x = match scenario {
                            "touch-slide-return" | "touch-slide-hold-return" => {
                                if !held_exit {
                                    steps.extend([
                                        command(
                                            "outside",
                                            sample(1, Move, 302, 82, &["drag-moved"]),
                                            0,
                                        ),
                                        command("away", WaitMs(220), 0),
                                    ]);
                                }
                                steps.extend([
                                    command("back", sample(1, Move, 162, 82, &["drag-moved"]), 0),
                                    command("return", WaitMs(220), 0),
                                ]);
                                162
                            }
                            // GPUI ends the drag at the lift position, even without a final move.
                            "touch-slide-exit" => 302,
                            _ => first,
                        };
                        steps.push(command(
                            "release",
                            sample(1, Up, x, 82, &["drag-ended"]),
                            count,
                        ));
                    }
                }
                steps.extend([
                    command("rebound", WaitMs(210), count),
                    command("final", WaitMs(270), count),
                ]);
            } else if scenario == "touch-scroll" {
                steps.extend([
                    command(
                        "pan",
                        sample(1, Move, 180, 32, &["drag-started", "scroll-started"]),
                        0,
                    ),
                    command("release", sample(1, Up, 180, 32, &["scroll-ended"]), 0),
                    command("final", WaitMs(480), 0),
                ]);
            } else {
                if scenario == "touch-interrupt" {
                    steps.extend([
                        command("interrupt", sample(2, Down, 208, 82, &["cancel-press"]), 0),
                        command("first-up", sample(1, Up, 180, 82, &[]), 0),
                        command("second-up", sample(2, Up, 208, 82, &[]), 0),
                        command("rest", WaitMs(450), 0),
                        command("retry", sample(1, Down, 180, 82, &["begin"]), 0),
                    ]);
                }
                steps.extend([
                    command("release", sample(1, Up, 180, 82, &["tap"]), 1),
                    command("final", WaitMs(480), 1),
                ]);
            }
            steps
        }
        ("native/range" | "native/views", "touch-far" | "touch-reverse" | "touch-cancel") => {
            let tabs = scene == "native/views";
            let (near, far, y) = if tabs {
                (64, 296, 178)
            } else {
                (116, 244, 100)
            };
            let event = |stage, input, choice, count| {
                if tabs {
                    tab(stage, input, choice, count)
                } else {
                    picker(stage, input, choice, count)
                }
            };
            let start_actions: &'static [&'static str] = if tabs {
                &["drag-moved"]
            } else {
                &["drag-started", "drag-moved"]
            };
            let mut steps = vec![
                event("initial", Initial, 0, 0),
                event("press", sample(1, Down, near, y, &["begin"]), 0, 0),
                event("hold", WaitMs(170), 0, 0),
                event("mid", sample(1, Move, 180, y, start_actions), 0, 0),
                event("cross", sample(1, Move, far, y, &["drag-moved"]), 0, 0),
                event("preview", WaitMs(220), 0, 0),
            ];
            let mut x = far;
            if scenario == "touch-reverse" {
                x = near;
                steps.extend([
                    event("reverse", sample(1, Move, near, y, &["drag-moved"]), 0, 0),
                    event("return", WaitMs(250), 0, 0),
                ]);
            }
            let release = if scenario == "touch-cancel" {
                sample(1, Cancel, x, y, &["drag-cancelled"])
            } else {
                sample(1, Up, x, y, &["drag-ended"])
            };
            let changes = usize::from(scenario == "touch-far");
            steps.extend([
                event("release", release, 2 * changes, changes),
                event("final", WaitMs(720), 2 * changes, changes),
            ]);
            steps
        }
        (
            "native/strength" | "native/soundings" | "native/check" | "native/command"
            | "native/range",
            "mouse-relocate" | "mouse-drag-relocate" | "touch-relocate" | "touch-drag-relocate",
        )
        | (
            "native/soundings",
            "mouse-disable"
            | "mouse-drag-disable"
            | "touch-disable"
            | "touch-drag-disable"
            | "mouse-drag-finish-disabled"
            | "touch-drag-finish-disabled",
        ) => {
            // Restore the original location or enabled state before lifting.
            // Neither must revive an interrupted preview. Only the switch's
            // explicit opt-in may finish a drag while it remains disabled.
            let slider_scene = scene == "native/strength";
            let touch = scenario.starts_with("touch-");
            let drag = scenario.contains("-drag-");
            let (x, y, end) = match scene {
                "native/strength" => (180, 90, 245),
                "native/check" => (128, 100, 128),
                "native/command" => (180, 82, if drag { 198 } else { 180 }),
                "native/range" => (if drag { 116 } else { 244 }, 100, 244),
                _ => (171, 100, 196),
            };
            let relocate = scenario.ends_with("-relocate");
            let finish = scenario.ends_with("-finish-disabled");
            let press = if touch {
                sample(1, Down, x, y, &["begin"])
            } else {
                Press(x, y)
            };
            let mut events = vec![
                step("initial", Initial, 0),
                step("press", press, 0),
                step("hold", WaitMs(215), 0),
            ];
            if drag {
                let cross = if touch {
                    sample(1, Move, end, y, claim)
                } else {
                    Drag(end, y)
                };
                if scene == "native/command" {
                    events.push(step("slide", cross, 0));
                } else {
                    events.push(step("cross", cross, usize::from(slider_scene)));
                    events.push(step(
                        if slider_scene { "mid" } else { "preview" },
                        WaitMs(255),
                        usize::from(slider_scene),
                    ));
                }
            }
            // The relocated paint still has the supplied slider value.
            // Its deferred rollback must land by the next frame.
            let interrupted = |stage, input| {
                if slider_scene && drag && touch && stage != "relocated" {
                    slider(stage, input, 50., 2)
                } else {
                    step(stage, input, usize::from(slider_scene && drag))
                }
            };
            events.push(interrupted(
                if relocate { "relocated" } else { "disabled" },
                if relocate { Relocate(true) } else { Disable },
            ));
            if !finish {
                events.push(interrupted(
                    "restored",
                    if relocate { Relocate(false) } else { Enable },
                ));
            }
            let up = if touch {
                sample(
                    1,
                    Up,
                    if drag { end } else { x },
                    y,
                    if drag { &["drag-ended"] } else { &["tap"] },
                )
            } else {
                Release(if slider_scene && drag { 115 } else { end }, y)
            };
            if finish {
                events.push(switch("release", up, true));
                events.push(switch("restored", Enable, true));
            } else {
                events.push(interrupted("late-up", up));
                let retry = if slider_scene && drag && !touch {
                    115
                } else {
                    end
                };
                let changes = 1 + usize::from(drag) + usize::from(touch && drag);
                let commit = |stage, input| {
                    if slider_scene {
                        slider(stage, input, if retry == 115 { 25. } else { 75. }, changes)
                    } else {
                        step(stage, input, 1)
                    }
                };
                if touch {
                    events.push(interrupted("retry", sample(2, Down, retry, y, &["begin"])));
                    events.push(commit("release", sample(2, Up, retry, y, &["tap"])));
                } else {
                    events.push(if slider_scene {
                        commit("retry", Press(retry, y))
                    } else {
                        step("retry", Press(retry, y), 0)
                    });
                    events.push(commit("release", Release(retry, y)));
                }
                events.push(commit("final", WaitMs(540)));
            }
            if finish {
                events.push(switch("final", WaitMs(540), true));
            }
            events
        }
        ("native/command", "press-return" | "press-exit") => {
            let mut events = vec![
                command("initial", Initial, 0),
                command("press", Press(180, 82), 0),
                command("hold", WaitMs(180), 0),
                command("outside", Drag(302, 82), 0),
                command("exit", WaitMs(200), 0),
            ];
            if scenario == "press-return" {
                events.extend([
                    command("back", Drag(180, 82), 0),
                    command("return", WaitMs(180), 0),
                    command("release", Release(180, 82), 1),
                    command("final", WaitMs(420), 1),
                ]);
            } else {
                events.extend([
                    command("release", Release(302, 82), 0),
                    command("final", WaitMs(420), 0),
                ]);
            }
            events
        }
        (
            "native/check" | "native/command" | "native/soundings" | "native/range"
            | "native/strength",
            "mouse-transfer"
            | "mouse-transfer-burst"
            | "touch-transfer"
            | "touch-drag-transfer"
            | "touch-transfer-burst"
            | "touch-drag-transfer-burst"
            | "mouse-move-transfer-burst"
            | "touch-claim-transfer-burst"
            | "touch-move-transfer-burst",
        ) => {
            // Exercise focus traversal both with and without a paint between
            // moving to Pin and releasing the original control.
            let (x, y, start, end, burst) = match scene {
                "native/check" => (128, 100, 128, 128, Burst(&[FocusNext, Release(128, 100)])),
                "native/command" => (180, 82, 180, 198, Burst(&[FocusNext, Release(180, 82)])),
                "native/soundings" => (171, 100, 171, 196, Burst(&[FocusNext, Release(171, 100)])),
                "native/strength" => (245, 90, 180, 245, Burst(&[FocusNext, Release(245, 90)])),
                _ => (244, 100, 116, 244, Burst(&[FocusNext, Release(244, 100)])),
            };
            let touch = scenario.starts_with("touch-");
            let drag = scenario.starts_with("touch-drag-") || scenario.starts_with("touch-move-");
            let strength = scene == "native/strength";
            let down = if touch {
                let at = if drag || scenario == "touch-claim-transfer-burst" {
                    start
                } else {
                    x
                };
                sample(1, Down, at, y, &["begin"])
            } else {
                Press(if strength { start } else { x }, y)
            };
            let mut events = vec![
                step("initial", Initial, 0),
                step("focus", FocusNext, 0),
                step("press", down, 0),
                step("hold", WaitMs(200), 0),
            ];
            if drag {
                events.push(step(
                    if scene == "native/command" {
                        "slide"
                    } else if strength {
                        "mid"
                    } else {
                        "cross"
                    },
                    sample(1, Move, end, y, claim),
                    usize::from(strength),
                ));
            }
            let step = |stage, input, changed| {
                if strength && drag {
                    slider(stage, input, 50., 2)
                } else {
                    step(stage, input, changed)
                }
            };
            if scenario == "mouse-move-transfer-burst" {
                events.extend([
                    step("transfer", Burst(&[FocusNext, Drag(245, 90)]), 0),
                    step("late-up", Release(245, 90), 0),
                ]);
            } else if matches!(
                scenario,
                "touch-move-transfer-burst" | "touch-claim-transfer-burst"
            ) {
                let move_x = if strength {
                    115
                } else if drag {
                    start
                } else {
                    end
                };
                events.extend([
                    step(
                        "transfer",
                        Contact {
                            id: 1,
                            phase: Move,
                            x: move_x,
                            y,
                            timestamp_ms: None,
                            focus_next: true,
                            expect: if drag { &["drag-moved"] } else { claim },
                        },
                        0,
                    ),
                    step("late-up", sample(1, Up, move_x, y, &["drag-ended"]), 0),
                ]);
            } else if scenario == "mouse-transfer-burst" {
                events.push(step("transfer", burst, 0));
            } else if scenario.ends_with("-burst") {
                events.push(step(
                    "transfer",
                    transfer_lift(if drag { end } else { x }, y, drag),
                    0,
                ));
            } else {
                let release = if drag {
                    sample(1, Up, end, y, &["drag-ended"])
                } else if touch {
                    sample(1, Up, x, y, &["tap"])
                } else {
                    Release(x, y)
                };
                events.extend([step("transfer", FocusNext, 0), step("late-up", release, 0)]);
            }
            events.extend([step("activate", Space, 0), step("final", WaitMs(520), 0)]);
            events
        }
        ("native/check" | "native/command", "mouse-key-burst") => {
            // Host callbacks run immediately, but the next paint has not
            // had a chance to retire a press from the old model yet.
            let burst = if scene == "native/check" {
                Burst(&[Press(128, 100), Space, Release(128, 100)])
            } else {
                Burst(&[Press(180, 82), Space, Release(180, 82)])
            };
            vec![
                step("initial", Initial, 0),
                step("focus", FocusNext, 0),
                step("burst", burst, 1),
                step("final", WaitMs(520), 1),
            ]
        }
        ("native/range", "touch-drag-space")
        | (
            "native/check" | "native/command" | "native/soundings" | "native/range"
            | "native/strength",
            "touch-escape"
            | "touch-deactivate"
            | "touch-key"
            | "touch-drag-escape"
            | "touch-drag-deactivate"
            | "touch-drag-key",
        ) => {
            // A pending preview can still produce a tap, unlike an accepted
            // drag. Deliver both kinds of late release to the same control.
            let dragging = scenario.starts_with("touch-drag-");
            let (x, y, drag_start, drag_end) = match scene {
                "native/check" => (170, 100, 170, 170),
                "native/command" => (180, 82, 180, 198),
                "native/soundings" => (171, 100, 171, 196),
                "native/range" => (244, 100, 116, 244),
                _ => (245, 90, 180, 245),
            };
            let slider_drag = dragging && scene == "native/strength";
            let deactivate = scenario.ends_with("-deactivate");
            let mut events = vec![step("initial", Initial, 0)];
            if !deactivate {
                events.push(step("focus", FocusNext, 0));
            }
            let (down, lift) = if dragging {
                (drag_start, drag_end)
            } else {
                (x, x)
            };
            events.extend([
                step("press", sample(1, Down, down, y, &["begin"]), 0),
                step("hold", WaitMs(200), 0),
            ]);
            if dragging {
                let stage = if slider_drag {
                    "mid"
                } else if scene == "native/command" {
                    "slide"
                } else {
                    "cross"
                };
                events.push(step(
                    stage,
                    sample(1, Move, lift, y, claim),
                    usize::from(slider_drag),
                ));
            }
            let late = sample(
                1,
                Up,
                lift,
                y,
                if dragging { &["drag-ended"] } else { &["tap"] },
            );
            if scenario == "touch-drag-space" {
                events.extend([
                    picker("key", Space, 0, 0),
                    picker("late-up", late, 0, 0),
                    picker("cursor", ArrowRight, 0, 0),
                    picker("activate", Space, 1, 1),
                    picker("final", WaitMs(520), 1, 1),
                ]);
            } else if scenario.ends_with("-key") {
                if scene == "native/range" {
                    events.extend([
                        picker("key", ArrowRight, 0, 0),
                        picker("late-up", late, 0, 0),
                        picker("activate", Space, 1, 1),
                        picker("final", WaitMs(520), 1, 1),
                    ]);
                } else if scene == "native/strength" {
                    let (value, count) = if dragging { (80., 2) } else { (55., 1) };
                    events.extend([
                        slider("key", ArrowRight, value, count),
                        slider("late-up", late, value, count),
                        slider("final", WaitMs(520), value, count),
                    ]);
                } else {
                    events.extend([
                        step("key", Space, 1),
                        step("late-up", late, 1),
                        step("final", WaitMs(520), 1),
                    ]);
                }
            } else {
                let retry = |stage, input, changed| {
                    if slider_drag {
                        // The move and rollback each published one value.
                        slider(
                            stage,
                            input,
                            if changed == 0 { 50. } else { 75. },
                            2 + changed,
                        )
                    } else {
                        step(stage, input, changed)
                    }
                };
                if deactivate {
                    events.extend([
                        retry("deactivate", Deactivate, 0),
                        retry("reactivate", Reactivate, 0),
                    ]);
                } else {
                    events.push(retry("escape", Escape, 0));
                }
                events.extend([
                    retry("cancelled", WaitMs(520), 0),
                    retry("late-up", late, 0),
                    retry("retry", sample(2, Down, x, y, &["begin"]), 0),
                    retry("release", sample(2, Up, x, y, &["tap"]), 1),
                    retry("final", WaitMs(520), 1),
                ]);
            }
            events
        }
        (
            "native/check" | "native/command" | "native/soundings" | "native/range"
            | "native/strength",
            "mouse-owner" | "mouse-away" | "mouse-takeover",
        ) => {
            // A held mouse must survive both a tap on the same control and
            // a promoted click elsewhere. A mouse can also take over from
            // a touch preview before its first decisive movement.
            let (x, other, y) = match scene {
                "native/check" => (170, 128, 100),
                "native/command" => (180, 190, 82),
                "native/soundings" => (171, 189, 100),
                "native/range" => (244, 180, 100),
                _ => (180, 115, 90),
            };
            let takeover = scenario == "mouse-takeover";
            let same = scenario == "mouse-owner";
            let other = if scenario == "mouse-away" { 330 } else { other };
            let contact = sample(1, Down, other, y, &["begin"]);
            let lift = sample(
                1,
                Up,
                other,
                y,
                if same { &["drag-ended"] } else { &["tap"] },
            );
            let mut steps = vec![step("initial", Initial, 0)];
            if takeover {
                steps.push(step("pending", contact, 0));
            }
            steps.extend([step("press", Press(x, y), 0), step("hold", WaitMs(180), 0)]);
            if !takeover {
                steps.push(step("intruder", contact, 0));
            }
            steps.extend([
                step("intruder-up", lift, 0),
                step("maintain", WaitMs(180), 0),
            ]);
            if scene == "native/strength" {
                steps.extend([
                    step("mid", Drag(245, y), 1),
                    step("release", Release(245, y), 1),
                ]);
            } else {
                steps.push(step("release", Release(x, y), 1));
            }
            steps.push(step("final", WaitMs(520), 1));
            steps
        }
        ("native/check" | "native/toggle" | "native/soundings", name)
            if name.contains("-rapid-") =>
        {
            // Use the visible label of the checkbox and the switch's left
            // endpoint. A key can force a paint, so exercise both orders.
            const PRESS: Input = Press(171, 100);
            const LIFT: Input = Release(171, 100);
            const BEGIN: Input = sample(1, Down, 171, 100, &["begin"]);
            const TAP: Input = sample(1, Up, 171, 100, &["tap"]);
            const PAD: Input = sample(1, Down, 171, 123, &["begin"]);
            const PAD_UP: Input = sample(1, Up, 171, 123, &["tap"]);
            let toggle = |stage, input, on, changes| Action {
                stage,
                input,
                changes,
                expected: match scene {
                    "native/check" => Control::Check(on),
                    "native/toggle" => Control::Toggle(on),
                    _ => Control::Soundings(on),
                },
            };
            let mut steps = vec![toggle("initial", Initial, false, 0)];
            if name.starts_with("key-") || name.ends_with("-space") {
                steps.push(toggle("focus", FocusNext, false, 0));
            }
            let (inputs, on, changes): (&'static [Input], _, _) = match name {
                "mouse-rapid-double" => (&[PRESS, LIFT, PRESS, LIFT], false, 2),
                "mouse-rapid-triple" => (&[PRESS, LIFT, PRESS, LIFT, PRESS, LIFT], true, 3),
                "mouse-rapid-next" | "mouse-rapid-away" | "mouse-rapid-far-click" => {
                    (&[PRESS, LIFT, PRESS], true, 1)
                }
                "key-rapid-reject" => (&[RejectToggle, Space], false, 1),
                "mouse-rapid-reject" => (&[RejectToggle, PRESS, LIFT], false, 1),
                "key-rapid-double" => (&[Space, Space], false, 2),
                "key-rapid-click" => (&[Space, PRESS, LIFT], false, 2),
                "mouse-rapid-space" => (&[PRESS, LIFT, Space], false, 2),
                "touch-rapid-click" => (&[BEGIN, TAP, PRESS, LIFT], false, 2),
                "mouse-rapid-tap" => (&[PRESS, LIFT, BEGIN, TAP], false, 2),
                "touch-rapid-double" => (&[BEGIN, TAP, BEGIN, TAP], false, 2),
                "touch-rapid-padding" => (&[PAD, PAD_UP, PAD, PAD_UP], false, 2),
                "touch-rapid-padding-click" => (&[PAD, PAD_UP, PRESS, LIFT], false, 2),
                "mouse-rapid-padding" => (&[PRESS, LIFT, PAD, PAD_UP], false, 2),
                "mouse-rapid-stay" => (
                    &[
                        PRESS,
                        LIFT,
                        Press(189, 100),
                        Drag(198, 100),
                        Release(198, 100),
                    ],
                    true,
                    1,
                ),
                "mouse-rapid-reverse" => (
                    &[PRESS, LIFT, Press(189, 100), Drag(171, 100), LIFT],
                    false,
                    2,
                ),
                _ => unreachable!(),
            };
            steps.push(toggle("queued", Burst(inputs), on, changes));
            match name {
                "mouse-rapid-next" => steps.push(toggle("release", LIFT, false, 2)),
                "mouse-rapid-away" => {
                    steps.push(toggle("drag", Drag(342, 50), true, 1));
                    steps.push(toggle("outside", Release(342, 50), true, 1));
                }
                // Without a drag event a switch interprets even a distant
                // up as a click. Buttons require release over their face.
                "mouse-rapid-far-click" => {
                    let switch = scene == "native/soundings";
                    steps.push(toggle(
                        "outside",
                        Release(342, 50),
                        !switch,
                        if switch { 2 } else { 1 },
                    ));
                }
                "key-rapid-reject" => steps.push(toggle("retry", Space, true, 2)),
                "mouse-rapid-reject" => {
                    steps.push(toggle("retry", PRESS, false, 1));
                    steps.push(toggle("release", LIFT, true, 2));
                }
                _ => {}
            }
            let last = steps.last().unwrap();
            steps.push(Action {
                stage: "final",
                input: WaitMs(650),
                expected: last.expected,
                changes: last.changes,
            });
            steps
        }
        ("native/check", "click" | "lost-burst" | "restart-outside") => {
            let mut steps = vec![check("initial", Initial, 0)];
            if scenario == "lost-burst" {
                steps.push(check(
                    "lost",
                    Burst(&[Press(128, 100), Hover(128, 100), Release(128, 100)]),
                    0,
                ));
            } else if scenario == "restart-outside" {
                steps.push(check(
                    "lost",
                    Burst(&[Press(128, 100), Press(337, 35), Release(128, 100)]),
                    0,
                ));
            }
            steps.extend([
                check("press", Press(128, 100), 0),
                check("release", Release(128, 100), 1),
                check("final", WaitMs(120), 1),
            ]);
            steps
        }
        ("native/check", "key-toggle") => vec![
            check("initial", Initial, 0),
            check("focus", FocusNext, 0),
            check("activate", Space, 1),
            check("final", Space, 2),
        ],
        ("native/check", "touch-tap") => vec![
            check("initial", Initial, 0),
            // Tap the visible label rather than the 16 pt mark.
            check("press", sample(1, Down, 170, 100, &["begin"]), 0),
            check("hold", WaitMs(170), 0),
            check("release", sample(1, Up, 170, 100, &["tap"]), 1),
            check("final", WaitMs(120), 1),
        ],
        ("native/range", name) if name.contains("-queued-") => {
            // The mouse can deliver several events between paints. Key
            // dispatch can force a draw, so check both input orders too.
            const DOWN: Input = Press(180, 100);
            const UP: Input = Release(180, 100);
            const FAR: Input = Press(244, 100);
            const LIFT: Input = Release(244, 100);
            let mut steps = vec![picker("initial", Initial, 0, 0)];
            if name.starts_with("key-") || name.ends_with("-key") {
                steps.push(picker("focus", FocusNext, 0, 0));
            }
            let events: &'static [Input] = match name {
                "mouse-queued-repeat" => &[DOWN, UP, DOWN, UP],
                "mouse-queued-return" => &[DOWN, UP, Press(116, 100), Release(116, 100)],
                "mouse-queued-next" | "mouse-queued-cancel" => &[DOWN, UP, FAR],
                "mouse-queued-drag" => &[DOWN, UP, Press(116, 100), Drag(244, 100)],
                "mouse-queued-redirect" => &[DOWN, UP, DOWN, SetRange(2)],
                "mouse-queued-reject" => &[DOWN, UP, SetRange(0)],
                "mouse-queued-replace" => &[DOWN, UP, FAR, ReplaceChoice(Some(2))],
                "key-queued-repeat" => &[ArrowRight, Space, Space],
                "key-queued-return" => &[ArrowRight, Space, ArrowRight, ArrowRight, Space],
                "key-queued-next" => &[ArrowRight, Space, ArrowRight],
                "mouse-queued-key" => &[DOWN, UP, ArrowRight],
                "key-queued-mouse" => &[ArrowRight, Space, FAR],
                _ => unreachable!(),
            };
            let (value, changes) = match name {
                "mouse-queued-return" | "key-queued-return" => (0, 2),
                "mouse-queued-redirect" => (2, 1),
                "mouse-queued-reject" => (0, 1),
                _ => (1, 1),
            };
            steps.push(picker("queued", Burst(events), value, changes));
            match name {
                "mouse-queued-cancel" => {
                    steps.push(picker("cancel", Escape, 1, 1));
                    steps.push(picker("late-up", LIFT, 1, 1));
                }
                "mouse-queued-redirect" => steps.push(picker("late-up", UP, 2, 1)),
                "mouse-queued-reject" => steps.push(picker("retry", Burst(&[DOWN, UP]), 1, 2)),
                "mouse-queued-replace" => {
                    steps.push(picker("restore", ReplaceChoice(None), 1, 1));
                    steps.push(picker("late-up", LIFT, 1, 1));
                }
                "key-queued-next" | "mouse-queued-key" => {
                    steps.push(picker("release", Space, 2, 2))
                }
                "mouse-queued-next" | "key-queued-mouse" | "mouse-queued-drag" => {
                    steps.push(picker("release", LIFT, 2, 2));
                }
                _ => {}
            }
            let last = steps.last().unwrap();
            steps.push(Action {
                stage: "final",
                input: WaitMs(160),
                expected: last.expected,
                changes: last.changes,
            });
            steps
        }
        ("native/range", name) if name.contains("-shared-catch-") => {
            let touch = name.starts_with("touch-");
            let left = name.ends_with("-left");
            let at = |dx: u16| if left { 180 - dx } else { 180 + dx };
            let down = |x| {
                if touch {
                    sample(1, Down, x, 100, &["begin"])
                } else {
                    Press(x, 100)
                }
            };
            let drag = |x, first| {
                if touch {
                    sample(1, Move, x, 100, if first { claim } else { &["drag-moved"] })
                } else {
                    Drag(x, 100)
                }
            };
            let up = |x| {
                if touch {
                    sample(1, Up, x, 100, &["drag-ended"])
                } else {
                    Release(x, 100)
                }
            };
            // Lift inside Regular, then press the returning capsule on
            // either side of the divider before the spring finishes.
            let grip = if name.contains("-outer-") { 50 } else { 25 };
            let goal = if left { 0 } else { 2 };
            vec![
                picker("initial", Initial, 1, 0),
                picker("press", down(180), 1, 0),
                picker("outward", drag(at(38), true), 1, 0),
                picker("lift", up(at(38)), 1, 0),
                picker("returning", WaitMs(45), 1, 0),
                picker("catch", down(at(grip)), 1, 0),
                picker("resume", drag(at(grip + 15), true), 1, 0),
                picker("reverse", drag(at(grip), false), 1, 0),
                picker("edge", drag(at(100), false), 1, 0),
                picker("release", up(at(100)), goal, 1),
                picker("final", WaitMs(650), goal, 1),
            ]
        }
        ("native/range", name) if name.contains("-shared-") => {
            let touch = name.starts_with("touch-");
            let unselected = name.ends_with("-unselected");
            let left = name.ends_with("-left");
            // Grip eight points right of center, pass a divider, then
            // return to exactly the original coordinate without lifting.
            let pickup = if unselected { 103 } else { 188 };
            let across = if unselected {
                188
            } else if left {
                103
            } else {
                273
            };
            let end = if left { 273 } else { 103 };
            let drag = |x, first| {
                if touch {
                    sample(1, Move, x, 100, if first { claim } else { &["drag-moved"] })
                } else {
                    Drag(x, 100)
                }
            };
            let down = if touch {
                sample(1, Down, pickup, 100, &["begin"])
            } else {
                Press(pickup, 100)
            };
            let up = if touch {
                sample(1, Up, end, 100, &["drag-ended"])
            } else {
                Release(end, 100)
            };
            let goal = if left { 2 } else { 0 };
            let mut steps = vec![
                picker("initial", Initial, 1, 0),
                picker("press", down, 1, 0),
                picker("across", drag(across, true), 1, 0),
                picker("pickup", drag(pickup, false), 1, 0),
            ];
            if !unselected {
                steps.push(picker("opposite", drag(end, false), 1, 0));
            }
            steps.extend([
                picker("release", up, goal, 1),
                picker("final", WaitMs(650), goal, 1),
            ]);
            steps
        }
        ("native/range", name) if name.contains("-choice-") => {
            // The selected value and the three segment bounds stay fixed.
            // Change the label in one slot, then allow the old input to finish.
            let key = name.starts_with("key-");
            let touch = name.starts_with("touch-");
            let other = name.ends_with("-other");
            let drag = !key && (other || name.ends_with("-target") || name.ends_with("-origin"));
            let x = if drag { 116 } else { 244 };
            let y = if name.ends_with("-expanded") { 82 } else { 100 };
            let mut steps = vec![picker("initial", Initial, 0, 0)];
            if key {
                steps.extend([
                    picker("focus", FocusNext, 0, 0),
                    picker("cursor", ArrowRight, 0, 0),
                ]);
            } else {
                let start = if touch {
                    sample(1, Down, x, y, &["begin"])
                } else {
                    Press(x, y)
                };
                steps.push(picker("press", start, 0, 0));
                if drag {
                    let cross = if touch {
                        sample(1, Move, 244, y, claim)
                    } else {
                        Drag(244, y)
                    };
                    steps.push(picker("cross", cross, 0, 0));
                }
            }
            let replacement = if name.ends_with("-origin") {
                0
            } else if key != other {
                1
            } else {
                2
            };
            steps.push(picker("replace", ReplaceChoice(Some(replacement)), 0, 0));
            if name.ends_with("-restore") {
                steps.push(picker("restore", ReplaceChoice(None), 0, 0));
            }
            let finish = if key {
                Space
            } else if touch {
                sample(1, Up, 244, y, if drag { &["drag-ended"] } else { &["tap"] })
            } else {
                Release(244, y)
            };
            let goal = if key { 1 } else { 2 };
            let changed = usize::from(other);
            steps.push(picker("late-up", finish, goal * changed, changed));
            if !other {
                let retry = if key {
                    ArrowRight
                } else if touch {
                    sample(2, Down, 244, y, &["begin"])
                } else {
                    Press(244, y)
                };
                let lift = if touch {
                    sample(2, Up, 244, y, &["tap"])
                } else {
                    finish
                };
                steps.extend([
                    picker("retry", retry, 0, 0),
                    picker("release", lift, goal, 1),
                ]);
            }
            steps.push(picker("final", ReplaceChoice(None), goal, 1));
            steps
        }
        ("native/range", "touch-tap") => vec![
            picker("initial", Initial, 0, 0),
            picker("press", sample(1, Down, 244, 100, &["begin"]), 0, 0),
            picker("hold", WaitMs(180), 0, 0),
            picker("release", sample(1, Up, 244, 100, &["tap"]), 2, 1),
            picker("final", WaitMs(520), 2, 1),
        ],
        ("native/strength", "touch-tap") => vec![
            slider("initial", Initial, 50., 0),
            slider("press", sample(1, Down, 245, 90, &["begin"]), 50., 0),
            slider("hold", WaitMs(180), 50., 0),
            slider("release", sample(1, Up, 245, 90, &["tap"]), 75., 1),
            slider("final", WaitMs(520), 75., 1),
        ],
        ("native/soundings", "touch-tap") => vec![
            switch("initial", Initial, false),
            switch("press", sample(1, Down, 171, 100, &["begin"]), false),
            switch("hold", WaitMs(180), false),
            switch("release", sample(1, Up, 171, 100, &["tap"]), true),
            switch("final", WaitMs(520), true),
        ],
        ("native/range", "restart-outside") => vec![
            picker("initial", Initial, 0, 0),
            picker(
                "lost",
                Burst(&[Press(244, 100), Press(337, 35), Release(244, 100)]),
                0,
                0,
            ),
            picker("press", Press(244, 100), 0, 0),
            picker("final", Release(244, 100), 2, 1),
        ],
        ("native/command", "lost-burst") => vec![
            command("initial", Initial, 0),
            command(
                "lost",
                Burst(&[Press(180, 82), Hover(180, 82), Release(180, 82)]),
                0,
            ),
            command("press", Press(180, 82), 0),
            command("release", Release(180, 82), 1),
            command("final", WaitMs(420), 1),
        ],
        ("native/command", "key-press") => vec![
            command("initial", Initial, 0),
            command("focus", FocusNext, 0),
            command("activate", Space, 1),
            command("final", WaitMs(400), 1),
        ],
        ("native/range", "mouse-space-burst") => vec![
            picker("initial", Initial, 0, 0),
            picker("focus", FocusNext, 0, 0),
            picker("press", Press(244, 100), 0, 0),
            picker("late-up", Burst(&[Space, Release(244, 100)]), 0, 0),
            picker("cursor", ArrowRight, 0, 0),
            picker("activate", Space, 1, 1),
            picker("final", WaitMs(520), 1, 1),
        ],
        ("native/range", "drag-far") => vec![
            picker("initial", Initial, 0, 0),
            picker("press", Press(116, 100), 0, 0),
            picker("mid", Drag(180, 100), 0, 0),
            picker("far", Drag(244, 100), 0, 0),
            picker("release", Release(244, 100), 2, 1),
            picker("final", WaitMs(250), 2, 1),
        ],
        ("native/range", "key-commit") => vec![
            picker("initial", Initial, 0, 0),
            picker("focus", FocusNext, 0, 0),
            picker("cursor", ArrowRight, 0, 0),
            picker("final", Space, 1, 1),
        ],
        ("native/range", "cancel-retry") => vec![
            picker("initial", Initial, 0, 0),
            picker(
                "lost",
                Burst(&[
                    Press(116, 100),
                    Hover(180, 100),
                    Drag(244, 100),
                    Release(244, 100),
                ]),
                0,
                0,
            ),
            picker("press", Press(244, 100), 0, 0),
            picker("final", Release(244, 100), 2, 1),
        ],
        (
            "native/views" | "native/tabs",
            "restart-outside" | "touch-owner" | "mouse-owner" | "touch-covered" | "mouse-covered",
        ) => {
            let flat = scene == "native/tabs";
            let (first, last, y) = if flat {
                (109, 251, FLAT_ROW)
            } else {
                (64, 296, 178)
            };
            let mut steps = vec![tab("initial", Initial, 0, 0)];
            if scenario == "restart-outside" {
                // No move with the button up. A fresh press in the page
                // must not transfer the old drag to another destination.
                let burst = if flat {
                    Burst(&[
                        Press(109, FLAT_ROW),
                        Drag(251, FLAT_ROW),
                        Press(330, 100),
                        Release(251, FLAT_ROW),
                    ])
                } else {
                    Burst(&[
                        Press(64, 178),
                        Drag(296, 178),
                        Press(330, 100),
                        Release(296, 178),
                    ])
                };
                steps.push(tab("lost", burst, 0, 0));
                steps.push(tab("retry", Press(first, y), 0, 0));
                steps.push(tab("cross", Drag(last, y), 0, 0));
                steps.push(tab("release", Release(last, y), 2, 1));
            } else if scenario.ends_with("-covered") {
                let [press, cross, lift] = if scenario == "touch-covered" {
                    [
                        sample(1, Down, first, y, &["begin"]),
                        sample(1, Move, last, y, &["drag-moved"]),
                        sample(1, Up, last, y, &["drag-ended"]),
                    ]
                } else {
                    [Press(first, y), Drag(last, y), Release(last, y)]
                };
                steps.extend([
                    tab("press", press, 0, 0),
                    tab("cross", cross, 0, 0),
                    tab("cover", CoverNotes(true), 0, 0),
                    tab("covered-up", lift, 0, 0),
                    tab("uncover", CoverNotes(false), 0, 0),
                    tab("retry", press, 0, 0),
                    tab("retry-cross", cross, 0, 0),
                    tab("release", lift, 2, 1),
                ]);
            } else {
                // The owner drags to Notes. Another device taps Map
                // before the owner lifts. Only Notes may be published.
                let [press, cross, intruder, other_up, clear, release] =
                    if scenario == "touch-owner" {
                        [
                            sample(1, Down, first, y, &["begin"]),
                            sample(1, Move, last, y, &["drag-moved"]),
                            Press(180, y),
                            Release(180, y),
                            Hover(330, 100),
                            sample(1, Up, last, y, &["drag-ended"]),
                        ]
                    } else {
                        [
                            Press(first, y),
                            Drag(last, y),
                            sample(1, Down, 180, y, &["begin"]),
                            sample(1, Up, 180, y, &["drag-ended"]),
                            Drag(last, y),
                            Release(last, y),
                        ]
                    };
                steps.extend([
                    tab("press", press, 0, 0),
                    tab("cross", cross, 0, 0),
                    tab("intruder", intruder, 0, 0),
                    tab("intruder-up", other_up, 0, 0),
                    tab("clear", clear, 0, 0),
                    tab("release", release, 2, 1),
                ]);
            }
            steps.push(tab("final", WaitMs(720), 2, 1));
            steps
        }
        (
            "native/views",
            "mouse-drag-transfer"
            | "mouse-drag-transfer-burst"
            | "touch-drag-transfer"
            | "touch-drag-transfer-burst"
            | "mouse-drag-escape"
            | "touch-drag-escape"
            | "mouse-arrow-burst"
            | "mouse-home-burst",
        ) => {
            let touch = scenario.starts_with("touch-");
            let [down, drag, up] = if touch {
                [
                    sample(1, Down, 64, 178, &["begin"]),
                    sample(1, Move, 296, 178, &["drag-moved"]),
                    sample(1, Up, 296, 178, &["drag-ended"]),
                ]
            } else {
                [Press(64, 178), Drag(296, 178), Release(296, 178)]
            };
            let mut steps = vec![
                tab("initial", Initial, 0, 0),
                tab("focus", FocusNext, 0, 0),
                tab("press", down, 0, 0),
                tab("hold", WaitMs(170), 0, 0),
                tab("cross", drag, 0, 0),
                tab("preview", WaitMs(220), 0, 0),
            ];
            if scenario.contains("transfer") {
                if scenario.ends_with("-burst") {
                    let input = if touch {
                        transfer_lift(296, 178, true)
                    } else {
                        Burst(&[FocusNext, Release(296, 178)])
                    };
                    steps.push(tab("transfer", input, 0, 0));
                } else {
                    // Keep the contact down until the lens has had time
                    // to settle. A late-up guard alone cannot clear it.
                    steps.extend([
                        tab("transfer", FocusNext, 0, 0),
                        tab("returning", WaitMs(720), 0, 0),
                        tab("rest", WaitMs(16), 0, 0),
                        tab("late-up", up, 0, 0),
                    ]);
                }
                steps.extend([
                    tab("clear", Hover(330, 100), 0, 0),
                    tab("activate", Space, 0, 0),
                    tab("final", WaitMs(720), 0, 0),
                ]);
            } else {
                if scenario.ends_with("-escape") {
                    steps.extend([
                        tab("cancelled", Escape, 0, 0),
                        tab("late-up", up, 0, 0),
                        tab("advance", ArrowRight, 1, 1),
                    ]);
                } else if scenario == "mouse-home-burst" {
                    // Home stays on Today. No model update retires the drag.
                    steps.extend([
                        tab("cancelled", Burst(&[Home, Release(296, 178)]), 0, 0),
                        tab("advance", ArrowRight, 1, 1),
                    ]);
                } else {
                    steps.push(tab(
                        "advance",
                        Burst(&[ArrowRight, Release(296, 178)]),
                        1,
                        1,
                    ));
                }
                steps.extend([
                    tab("clear", Hover(330, 100), 1, 1),
                    tab("final", WaitMs(720), 1, 1),
                ]);
            }
            steps
        }
        ("native/views" | "native/tabs", name) if name.contains("-queued-") => {
            // Map commits first. No inspector paint separates it from
            // the second click or re-grip.
            let flat = scene == "native/tabs";
            const fn pair(y: u16, x: u16) -> [Input; 4] {
                [Press(180, y), Release(180, y), Press(x, y), Release(x, y)]
            }
            let inputs: &'static [_] = match (flat, name) {
                (true, "mouse-queued-repeat") => &const { pair(FLAT_ROW, 180) },
                (false, "mouse-queued-repeat") => &const { pair(178, 180) },
                (true, "mouse-queued-return") => &const { pair(FLAT_ROW, 109) },
                (false, "mouse-queued-return") => &const { pair(178, 64) },
                (true, "mouse-queued-next") => &[
                    Press(180, FLAT_ROW),
                    Release(180, FLAT_ROW),
                    Press(251, FLAT_ROW),
                ],
                (false, "mouse-queued-next") => {
                    &[Press(180, 178), Release(180, 178), Press(296, 178)]
                }
                _ => unreachable!(),
            };
            let (value, changes) = if name == "mouse-queued-return" {
                (0, 2)
            } else {
                (1, 1)
            };
            let mut steps = vec![
                tab("initial", Initial, 0, 0),
                tab("queued", Burst(inputs), value, changes),
            ];
            if name == "mouse-queued-next" {
                let release = if flat {
                    Release(251, FLAT_ROW)
                } else {
                    Release(296, 178)
                };
                steps.extend([
                    tab("regrip", WaitMs(410), 1, 1),
                    tab("release", release, 2, 2),
                    tab("final", WaitMs(720), 2, 2),
                ]);
            } else {
                steps.push(tab("final", WaitMs(720), value, changes));
            }
            steps
        }
        ("native/views" | "native/tabs", name) if name.contains("-rim-") => {
            let (first, last, y, rim) = if scene == "native/views" {
                (64, 296, 178, 163)
            } else {
                (109, 251, FLAT_ROW, FLAT_EDGE)
            };
            let mut steps = vec![tab("initial", Initial, 0, 0)];
            if name == "mouse-rim-owner" {
                steps.extend([
                    tab("press", Press(first, y), 0, 0),
                    tab("cross", Drag(last, y), 0, 0),
                    tab("intruder", sample(1, Down, 180, rim, &["begin"]), 0, 0),
                    tab(
                        "intruder-up",
                        sample(1, Up, 180, rim, &["drag-ended"]),
                        0,
                        0,
                    ),
                    tab("release", Release(last, y), 2, 1),
                    tab("clear", Hover(330, 100), 2, 1),
                    tab("final", WaitMs(720), 2, 1),
                ]);
            } else {
                let start = if name == "touch-rim-release" { y } else { rim };
                let end = if name == "touch-rim-cross" { y } else { rim };
                steps.extend([
                    tab("press", sample(1, Down, first, start, &["begin"]), 0, 0),
                    tab("hold", WaitMs(170), 0, 0),
                    tab("cross", sample(1, Move, last, end, &["drag-moved"]), 0, 0),
                    tab("preview", WaitMs(220), 0, 0),
                ]);
                let (x, phase, action, value, changes): (_, _, &'static [_], _, _) = match name {
                    "touch-rim-cancel" => (last, Cancel, &["drag-cancelled"], 0, 0),
                    "touch-rim-replace" => {
                        // Removing Notes and restoring the same key cannot
                        // resurrect a contact on the former destination.
                        steps.extend([
                            tab("replace", ReplaceChoice(Some(2)), 0, 0),
                            tab("restore", ReplaceChoice(None), 0, 0),
                        ]);
                        (last, Up, &["drag-ended"], 0, 0)
                    }
                    "touch-rim-reverse" => {
                        steps.extend([
                            tab(
                                "reverse",
                                sample(1, Move, first, end, &["drag-moved"]),
                                0,
                                0,
                            ),
                            tab("return", WaitMs(250), 0, 0),
                        ]);
                        (first, Up, &["drag-ended"], 0, 0)
                    }
                    _ => (last, Up, &["drag-ended"], 2, 1),
                };
                steps.extend([
                    tab("release", sample(1, phase, x, end, action), value, changes),
                    tab("final", WaitMs(720), value, changes),
                ]);
            }
            steps
        }
        ("native/views", "cancel-retry") => vec![
            tab("initial", Initial, 0, 0),
            tab("press", Press(180, 178), 0, 0),
            tab(
                "lost",
                Burst(&[Deactivate, Reactivate, Release(180, 178)]),
                0,
                0,
            ),
            tab("retry", Press(180, 178), 0, 0),
            tab("release", Release(180, 178), 1, 1),
            tab("final", WaitMs(720), 1, 1),
        ],
        ("native/range", "escape-burst" | "lost-button") => vec![
            picker("initial", Initial, 0, 0),
            picker("focus", FocusNext, 0, 0),
            picker("press", Press(116, 100), 0, 0),
            picker(
                "cancel",
                if scenario == "escape-burst" {
                    Burst(&[Escape, Drag(244, 100), Release(244, 100)])
                } else {
                    Burst(&[Hover(180, 100), Drag(244, 100), Release(244, 100)])
                },
                0,
                0,
            ),
            picker("final", WaitMs(200), 0, 0),
        ],
        ("native/views", "drag-far") => vec![
            tab("initial", Initial, 0, 0),
            tab("press", Press(64, 178), 0, 0),
            tab("hold", WaitMs(180), 0, 0),
            tab("cross", Drag(296, 178), 0, 0),
            tab("preview", WaitMs(200), 0, 0),
            tab("release", Release(296, 178), 2, 1),
            tab("final", WaitMs(720), 2, 1),
        ],
        ("native/views", "edge-click" | "gap-click") => {
            let (x, y, value) = if scenario == "edge-click" {
                (180, 163, 1)
            } else {
                (122, 178, 0)
            };
            vec![
                tab("initial", Initial, 0, 0),
                tab("press", Press(x, y), 0, 0),
                tab("release", Release(x, y), value, value),
                tab("final", WaitMs(720), value, value),
            ]
        }
        ("native/tabs", "click-mid" | "edge-click" | "lost-button" | "drag-far") => {
            let y = if scenario == "edge-click" {
                FLAT_EDGE
            } else {
                FLAT_ROW
            };
            let (start, end, value) = match scenario {
                "drag-far" => (109, 251, 2),
                "lost-button" => (180, 180, 0),
                _ => (180, 180, 1),
            };
            let mut steps = vec![
                tab("initial", Initial, 0, 0),
                tab("press", Press(start, y), 0, 0),
            ];
            if value == 0 {
                steps.push(tab("lost", Hover(end, y), 0, 0));
            }
            if value == 2 {
                steps.push(tab("drag", Drag(end, y), 0, 0));
            }
            let changes = usize::from(value != 0);
            steps.push(tab("release", Release(end, y), value, changes));
            steps.push(tab("final", WaitMs(720), value, changes));
            steps
        }
        ("native/views", "click-mid" | "lost-button") => {
            let mut steps = vec![
                tab("initial", Initial, 0, 0),
                tab("press", Press(180, 178), 0, 0),
            ];
            let value = usize::from(scenario == "click-mid");
            if value == 0 {
                steps.push(tab("lost", Hover(180, 178), 0, 0));
            }
            steps.push(tab("release", Release(180, 178), value, value));
            steps.push(tab("final", WaitMs(720), value, value));
            steps
        }
        ("native/views", "key-burst") => vec![
            tab("initial", Initial, 0, 0),
            tab("focus", FocusNext, 0, 0),
            tab("advance", Burst(&[ArrowRight, ArrowRight]), 2, 2),
            tab("final", WaitMs(720), 2, 2),
        ],
        ("native/strength", "touch-far" | "touch-reverse" | "touch-cancel" | "touch-retry") => {
            // The slider publishes each new stop during tracking. Cancellation
            // restores the original binding exactly once, even beyond the rail.
            let mut steps = vec![
                slider("initial", Initial, 50., 0),
                slider("press", sample(1, Down, 180, 90, &["begin"]), 50., 0),
                slider("hold", WaitMs(170), 50., 0),
                slider("mid", sample(1, Move, 245, 90, claim), 75., 1),
                slider("cross", sample(1, Move, 340, 90, &["drag-moved"]), 100., 2),
                slider("preview", WaitMs(170), 100., 2),
            ];
            if scenario == "touch-reverse" {
                steps.extend([
                    slider("reverse", sample(1, Move, 180, 90, &["drag-moved"]), 50., 3),
                    slider("return", WaitMs(170), 50., 3),
                ]);
            }
            let (release, value, changes) = match scenario {
                "touch-far" => (sample(1, Up, 340, 90, &["drag-ended"]), 100., 2),
                "touch-reverse" => (sample(1, Up, 180, 90, &["drag-ended"]), 50., 3),
                _ => (sample(1, Cancel, 340, 90, &["drag-cancelled"]), 50., 3),
            };
            steps.push(slider("release", release, value, changes));
            if scenario == "touch-retry" {
                steps.extend([
                    slider("rollback", WaitMs(260), 50., 3),
                    slider("retry", sample(2, Down, 180, 90, &["begin"]), 50., 3),
                    slider("regrip", WaitMs(170), 50., 3),
                    slider("retry-drag", sample(2, Move, 115, 90, claim), 25., 4),
                    slider("retry-preview", WaitMs(170), 25., 4),
                    slider("commit", sample(2, Up, 115, 90, &["drag-ended"]), 25., 4),
                    slider("final", WaitMs(260), 25., 4),
                ]);
            } else {
                steps.push(slider("final", WaitMs(260), value, changes));
            }
            steps
        }
        (
            "native/soundings",
            "touch-short"
            | "touch-short-return"
            | "touch-short-left"
            | "touch-short-tie"
            | "touch-short-tie-left",
        ) => {
            // Cross the 8 pt drag threshold while the finger remains on
            // its starting side of the track. The host changes only on up.
            let on = matches!(scenario, "touch-short-left" | "touch-short-tie-left");
            let travel = if scenario.starts_with("touch-short-tie") {
                9
            } else {
                10
            };
            let (down, near) = if on {
                (192, 192 - travel)
            } else {
                (168, 168 + travel)
            };
            let mut steps = vec![
                switch("initial", Initial, on),
                switch("press", sample(1, Down, down, 100, &["begin"]), on),
                switch("hold", WaitMs(500), on),
                switch("drag", sample(1, Move, near, 100, claim), on),
                switch("preview", WaitMs(500), on),
            ];
            let (end, value) = if scenario == "touch-short-return" {
                steps.extend([
                    switch("reverse", sample(1, Move, down, 100, &["drag-moved"]), on),
                    switch("return", WaitMs(500), on),
                ]);
                (down, on)
            } else {
                (near, !on)
            };
            steps.push(switch(
                "release",
                sample(1, Up, end, 100, &["drag-ended"]),
                value,
            ));
            steps.push(switch("final", WaitMs(520), value));
            steps
        }
        ("native/soundings", "touch-on" | "touch-reverse" | "touch-cancel" | "touch-retry") => {
            // The switch previews the destination without updating its host
            // until the finger lifts. A cancelled contact never toggles it.
            let mut steps = vec![
                switch("initial", Initial, false),
                switch("press", sample(1, Down, 171, 100, &["begin"]), false),
                switch("hold", WaitMs(230), false),
                switch("drag", sample(1, Move, 196, 100, claim), false),
                switch("preview", WaitMs(180), false),
            ];
            if scenario == "touch-reverse" {
                steps.extend([
                    switch("reverse", sample(1, Move, 164, 100, &["drag-moved"]), false),
                    switch("return", WaitMs(180), false),
                ]);
            }
            let release = match scenario {
                "touch-on" => sample(1, Up, 196, 100, &["drag-ended"]),
                "touch-reverse" => sample(1, Up, 164, 100, &["drag-ended"]),
                _ => sample(1, Cancel, 196, 100, &["drag-cancelled"]),
            };
            steps.push(switch("release", release, scenario == "touch-on"));
            if scenario == "touch-retry" {
                steps.extend([
                    switch("rollback", WaitMs(520), false),
                    switch("retry", sample(2, Down, 171, 100, &["begin"]), false),
                    switch("regrip", WaitMs(230), false),
                    switch("retry-drag", sample(2, Move, 196, 100, claim), false),
                    switch("retry-preview", WaitMs(180), false),
                    switch("commit", sample(2, Up, 196, 100, &["drag-ended"]), true),
                ]);
            }
            steps.push(switch(
                "final",
                WaitMs(520),
                matches!(scenario, "touch-on" | "touch-retry"),
            ));
            steps
        }
        ("native/strength", "restart-outside" | "restart-inside") => {
            let inside = scenario == "restart-inside";
            let (x, y, value, changes) = if inside {
                (115, 90, 25., 1)
            } else {
                (337, 35, 50., 0)
            };
            vec![
                slider("initial", Initial, 50., 0),
                slider("press", Press(180, 90), 50., 0),
                slider("hold", WaitMs(170), 50., 0),
                slider(
                    if inside { "restart" } else { "background" },
                    Press(x, y),
                    value,
                    changes,
                ),
                slider(
                    if inside { "second-hold" } else { "abandoned" },
                    WaitMs(190),
                    value,
                    changes,
                ),
                slider("release", Release(x, y), value, changes),
                slider("final", WaitMs(260), value, changes),
            ]
        }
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
    };
    if matches!(scene, "native/views" | "native/tabs") {
        // The lens retires during paint. The next render restores the
        // resting fill, border and shadow. Keep both frames for inspection.
        let last = steps.last_mut().unwrap();
        last.stage = "landing";
        let rest = Action {
            stage: "final",
            input: WaitMs(16),
            expected: last.expected,
            changes: last.changes,
        };
        steps.push(rest);
    }
    steps
}

pub(super) fn strength(window: &Window, cx: &App) -> f64 {
    let Control::Strength(value) = viewer(window).read(cx).value else {
        unreachable!()
    };
    value
}

fn viewer(window: &Window) -> gpui::Entity<Viewer> {
    window
        .root::<Viewer>()
        .flatten()
        .expect("native inspection host")
}

impl Input {
    fn apply(
        self,
        window: &mut Window,
        cx: &mut App,
        contacts: &crate::touch::DirectInput,
        timestamp: Duration,
    ) -> Vec<&'static str> {
        use Input::*;
        let at = |x: u16, y: u16| point(px(x as f32), px(y as f32));
        match self {
            Initial | Reactivate => window.inspect_activation(true, cx),
            Deactivate => window.inspect_activation(false, cx),
            // Move to the example's only tab stop independently of the Mac
            // keyboard navigation preference. The arrow itself is dispatched.
            FocusNext => window.focus_next(cx),
            FocusReset => studio::focus_reset(window, cx),
            StudioResize(width, height) => {
                window.inspect_resize(gpui::size(px(f32::from(width)), px(f32::from(height))), cx)
            }
            Resize(rail_pt) => viewer(window).update(cx, |host, cx| {
                host.timeline.rail_pt = rail_pt;
                cx.notify();
            }),
            SwapCommand(alternate) => viewer(window).update(cx, |host, cx| {
                host.menu.alternate = alternate;
                cx.notify();
            }),
            SetRange(index) => viewer(window).update(cx, |host, cx| {
                host.value = Control::Range(index);
                cx.notify();
            }),
            ReplaceChoice(index) => viewer(window).update(cx, |host, cx| {
                host.replaced_choice = index;
                cx.notify();
            }),
            CoverNotes(covered) => viewer(window).update(cx, |host, cx| {
                host.cover_notes = covered;
                cx.notify();
            }),
            Relocate(offset) => viewer(window).update(cx, |host, cx| {
                host.relocated = Some(offset);
                cx.notify();
            }),
            Enable | Disable | ReduceMotion => viewer(window).update(cx, |host, cx| {
                if matches!(self, ReduceMotion) {
                    host.timeline.reduced = true;
                } else if matches!(host.value, Control::Soundings(_)) {
                    host.switch_disabled = matches!(self, Disable);
                } else {
                    host.timeline.disabled = matches!(self, Disable);
                }
                cx.notify();
            }),
            RejectToggle => viewer(window).update(cx, |host, _| host.reject_next = true),
            SetPercent(percent) => viewer(window).update(cx, |host, cx| {
                host.value = Control::Timeline(f64::from(percent) / 100.);
                cx.notify();
            }),
            Contact {
                id,
                phase,
                x,
                y,
                timestamp_ms,
                focus_next,
                ..
            } => {
                if focus_next {
                    window.focus_next(cx);
                }
                let timestamp = timestamp_ms.map(Duration::from_millis).unwrap_or(timestamp);
                let phase = match phase {
                    self::Contact::Down => gpui::TouchPhase::Started,
                    self::Contact::Move => gpui::TouchPhase::Moved,
                    self::Contact::Up => gpui::TouchPhase::Ended,
                    self::Contact::Cancel => gpui::TouchPhase::Cancelled,
                };
                let mut routes = Vec::new();
                contacts.input(id, phase, [x as f32, y as f32], |mut event| {
                    event.sample_time = timestamp;
                    routes.extend(window.inspect_contact(event, cx));
                    true
                });
                return routes;
            }
            Wheel(dy) => {
                window.dispatch_event(
                    PlatformInput::Scroll(gpui::ScrollEvent {
                        position: at(PANEL_CENTER.0, PANEL_CENTER.1),
                        delta: gpui::ScrollDelta::Pixels(point(px(0.), px(dy as f32))),
                        ..Default::default()
                    }),
                    cx,
                );
            }
            Burst(inputs) => {
                let mut routes = vec![];
                for input in inputs {
                    let events = input.apply(window, cx, contacts, timestamp);
                    if matches!(input, Contact { .. }) {
                        routes.extend(events);
                    } else {
                        assert!(events.is_empty());
                    }
                    if matches!(input, Press(..))
                        && let Some(entity) = window.root::<Viewer>().flatten()
                    {
                        let host = entity.read(cx);
                        if matches!(host.value, Control::Check(_)) {
                            routes.push(if host.press_handled {
                                "handled"
                            } else {
                                "background"
                            });
                        }
                    }
                }
                return routes;
            }
            ArrowRight | ArrowDown | Home | Space | Escape => {
                let key = match self {
                    ArrowRight => "right",
                    ArrowDown => "down",
                    Home => "home",
                    Space => "space",
                    _ => "escape",
                };
                let keystroke = Keystroke::parse(key).unwrap();
                window.dispatch_event(
                    PlatformInput::KeyDown(KeyDownEvent {
                        keystroke: keystroke.clone(),
                        is_held: false,
                        prefer_character_input: false,
                    }),
                    cx,
                );
                window.dispatch_event(PlatformInput::KeyUp(KeyUpEvent { keystroke }), cx);
            }
            RightClick(x, y) => {
                window.dispatch_event(
                    PlatformInput::MouseDown(MouseDownEvent {
                        button: MouseButton::Right,
                        position: at(x, y),
                        click_count: 1,
                        ..Default::default()
                    }),
                    cx,
                );
                window.dispatch_event(
                    PlatformInput::MouseUp(MouseUpEvent {
                        button: MouseButton::Right,
                        position: at(x, y),
                        click_count: 1,
                        ..Default::default()
                    }),
                    cx,
                );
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
                if let Some(host) = window.root::<Viewer>().flatten() {
                    host.update(cx, |host, _| host.press_handled = !dispatch.propagate);
                }
            }
            Drag(x, y) | Hover(x, y) => {
                window.dispatch_event(
                    PlatformInput::MouseMove(MouseMoveEvent {
                        pressed_button: matches!(self, Drag(..)).then_some(MouseButton::Left),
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
            RunLoopMs(_) => {}
            WaitMs(ms) => std::thread::sleep(Duration::from_millis(ms)),
        }
        Vec::new()
    }
}
impl Action {
    pub fn run_loop_delay(&self) -> Option<Duration> {
        match self.input {
            Input::RunLoopMs(ms) => Some(Duration::from_millis(ms)),
            _ => None,
        }
    }

    pub fn apply(
        &self,
        window: &mut Window,
        cx: &mut App,
        contacts: &crate::touch::DirectInput,
        timestamp: Duration,
    ) -> Vec<&'static str> {
        let actions = self.input.apply(window, cx, contacts, timestamp);
        if matches!(self.expected, Control::Timeline(_)) {
            timeline::advance(self, window, cx);
        }
        actions
    }

    pub fn check_timeline(&self, w: &Window, cx: &App, scenario: &str, frame: &mut crate::Frame) {
        let host = viewer(w);
        timeline::verify(self, host.read(cx), scenario, frame);
    }

    pub fn observe(
        &self,
        window: &mut Window,
        cx: &App,
        actions: Vec<&str>,
    ) -> (Value, Vec<Value>) {
        if let Control::Studio(..) = self.expected {
            return (studio::observe(self, window, cx), Vec::new());
        }
        let entity = viewer(window);
        let host = entity.read(cx);
        let mut observed = json!({"input": self.input});
        if matches!(self.input, Input::Wheel(_)) {
            // Keep args as the signed pixel delta for existing readers.
            observed["input"]["positionPt"] = json!(PANEL_CENTER);
        }
        if let Some(values) = &host.toggle_requests {
            observed["toggleRequests"] = json!(values);
        }
        if matches!(host.value, Control::Views(_)) && host.pin.is_none() {
            // This scene has one keyboard stop, on the selected tab.
            observed["tabFocused"] = json!(window.focused(cx).is_some());
        }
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
        let value = match host.value {
            Control::Scroll(_) => Control::Scroll(host.scroll.offset()),
            value => value,
        };
        if !matches!(self.expected, Control::Timeline(_)) {
            check("value", json!(self.expected), json!(value));
            check("changes", json!(self.changes), json!(host.changes));
        }
        if let Input::ReplaceChoice(choice) = self.input {
            check("replacedChoice", json!(choice), json!(host.replaced_choice));
        }
        if matches!(host.value, Control::Soundings(_))
            && matches!(self.input, Input::Disable | Input::Enable)
        {
            check(
                "disabled",
                json!(matches!(self.input, Input::Disable)),
                json!(host.switch_disabled),
            );
        }
        match self.input {
            Input::Contact { expect, .. } => check("actions", json!(expect), json!(actions)),
            Input::Burst(inputs) if host.toggle_requests.is_some() => {
                let mut expected = Vec::new();
                for input in inputs {
                    match input {
                        Input::Press(..) if matches!(host.value, Control::Check(_)) => {
                            expected.push("handled")
                        }
                        Input::Contact { expect, .. } => expected.extend_from_slice(expect),
                        _ => {}
                    }
                }
                check("actions", json!(expected), json!(actions));
            }
            Input::Burst(inputs)
                if matches!(host.value, Control::Check(_)) && host.pin.is_none() =>
            {
                let expected = if matches!(inputs[1], Input::Press(..)) {
                    json!(["handled", "background"])
                } else {
                    json!(["handled"])
                };
                check("pressRoute", expected, json!(actions));
            }
            Input::Press(..)
                if matches!(
                    host.value,
                    Control::Strength(_) | Control::Soundings(_) | Control::Check(_)
                ) =>
            {
                check(
                    "pressHandled",
                    json!(self.stage != "background"),
                    json!(host.press_handled),
                )
            }
            Input::FocusNext | Input::ArrowRight | Input::Space => {
                let focused = window.focused(cx).is_some_and(|focus| focus != host.root);
                check("focused", json!(true), json!(focused));
            }
            _ => {}
        }
        if let Some(pin) = host.pin.as_ref() {
            let transferred = matches!(
                self.stage,
                "transfer"
                    | "returning"
                    | "rest"
                    | "late-up"
                    | "clear"
                    | "activate"
                    | "landing"
                    | "final"
            );
            check(
                "pinFocused",
                json!(transferred),
                json!(pin.is_focused(window)),
            );
            check(
                "pinned",
                json!(matches!(self.stage, "activate" | "landing" | "final")),
                json!(host.pinned),
            );
        }
        observed["checked"] = json!(checked);
        (observed, failures)
    }
}

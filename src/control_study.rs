//! Live comparison using the public Rust control and the SwiftUI fixture's event driver.
#[path = "../crates/glassloom/examples/button/grid.rs"]
mod grid;
#[path = "../crates/glassloom/examples/indicators/scene.rs"]
mod indicators;
#[path = "../crates/glassloom/examples/calibration/menu_texture.rs"]
mod menu_texture;
#[path = "../crates/glassloom/examples/sheet/nested.rs"]
mod nested;
use glassloom::{
    CheckState, GlassButton, GlassButtonSize, GlassButtonStyle, GlassCheckbox, GlassMenu,
    GlassSegmentedPicker, GlassSheet, GlassSlider, GlassStepper, GlassSwitch, SheetAction,
};
use gpui::{
    App, Application, AsyncApp, Bounds, Context, FocusHandle, Render, Window, WindowBounds,
    WindowHandle, WindowOptions, div, prelude::*, px, rgb, size,
};
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use std::{
    ffi::{CString, c_char, c_void},
    path::PathBuf,
};

#[derive(Clone, Copy, PartialEq)]
enum Control {
    Button,
    Picker,
    Slider,
    Stepper,
    Indicators,
    Checkbox,
    Switch,
    Menu,
    Sheet,
}

struct Specimen {
    focus: FocusHandle,
    actions: i32,
    switch_renders: i32,
    sheet: Option<GlassSheet>,
    sheet_interrupts: bool,
    menu_tree: bool,
    menu_frame: Option<futures_channel::oneshot::Receiver<()>>,
    menu_scene: Option<usize>,
    textures: menu_texture::Textures,
    nested: Option<gpui::Entity<nested::NestedSheet>>,
    grid: Option<gpui::Entity<grid::ButtonGrid>>,
    opaque_percent: Option<u8>,
    control_tone: Option<u32>,
    fallback: FocusHandle,
    fallback_actions: i32,
    cancelled: i32,
    control: Control,
    selection: usize,
    slider_steps: Option<Vec<i32>>,
    disabled: bool,
    middle_disabled: bool,
    alternate: bool,
    progress: indicators::Mode,
    removed: bool,
    input: Option<BackdropInput>,
}

#[derive(Default)]
struct BackdropInput {
    anchor: Option<f32>,
    offset: i32,
    photo: usize,
}

impl Specimen {
    fn move_backdrop(&mut self, kind: i32, offset: i32, w: &mut Window, cx: &mut Context<Self>) {
        let (Some(input), Some(grid)) = (&mut self.input, &self.grid) else {
            return;
        };
        if !(0..=384).contains(&offset) || input.offset == offset {
            return;
        }
        // A stationary drag may be repeated by GPUI during tracking.
        input.offset = offset;
        unsafe { probe_button_input(kind, offset) };
        grid.update(cx, |grid, cx| {
            grid.scroll_photo(input.photo, offset as usize, cx)
        });
        if std::env::var("GLASS_BUTTON_LAYER").as_deref() == Ok("1") {
            let start = std::time::Instant::now();
            let accepted = glassloom::request_glass_frame(w);
            let micros = start.elapsed().as_secs_f64() * 1e6;
            unsafe { probe_button_layer_cost(if accepted { micros } else { -1. }) };
        }
    }
}

impl Render for Specimen {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let view = cx.weak_entity();
        if let Some(grid) = &self.grid {
            let root = div().size_full().child(grid.clone());
            if self.input.is_none() {
                return root;
            }
            return root
                .on_mouse_down(
                    gpui::MouseButton::Left,
                    cx.listener(|this, e: &gpui::MouseDownEvent, _, _| {
                        this.input.as_mut().unwrap().anchor = Some(f32::from(e.position.x));
                    }),
                )
                .on_mouse_up(
                    gpui::MouseButton::Left,
                    cx.listener(|this, _: &gpui::MouseUpEvent, _, _| {
                        this.input.as_mut().unwrap().anchor = None;
                    }),
                )
                .on_mouse_move(cx.listener(|this, e: &gpui::MouseMoveEvent, w, cx| {
                    if e.dragging()
                        && let Some(start) = this.input.as_ref().and_then(|i| i.anchor)
                    {
                        this.move_backdrop(
                            1,
                            (start - f32::from(e.position.x)).round() as i32,
                            w,
                            cx,
                        );
                    }
                }))
                .on_scroll_wheel(cx.listener(|this, e: &gpui::ScrollWheelEvent, w, cx| {
                    if let gpui::ScrollDelta::Pixels(delta) = e.delta {
                        let x =
                            this.input.as_ref().unwrap().offset + f32::from(delta.x).round() as i32;
                        this.move_backdrop(2, x, w, cx);
                    }
                }));
        }
        if let Some(nested) = &self.nested {
            return div().size_full().child(nested.clone());
        }
        if self.control == Control::Sheet {
            let opener = view.clone();
            let trigger = GlassButton::new("map-options", "Map options", move |w, cx| {
                let _ = opener.update(cx, |v, cx| {
                    if v.sheet.is_none() {
                        v.selection += 1;
                        let sheet = GlassSheet::present(&v.focus, w, cx);
                        v.sheet = Some(if v.sheet_interrupts || v.selection >= 3 {
                            sheet.strength(0.5)
                        } else {
                            sheet
                        });
                        cx.notify();
                    }
                });
            })
            .track_focus(&self.focus)
            .control_size(GlassButtonSize::Regular)
            .presenting_sheet(self.sheet.as_ref());
            return div()
                .size_full()
                .relative()
                .bg(rgb(0x388fa3))
                .when(!self.removed, |el| {
                    el.child(
                        div()
                            .absolute()
                            .top(px(272.))
                            .w_full()
                            .flex()
                            .justify_center()
                            .child(trigger),
                    )
                })
                .when(self.sheet_interrupts, |el| {
                    let layers = view.clone();
                    el.child(
                        div()
                            .absolute()
                            .top(px(272.))
                            .left(px(244.))
                            .w(px(100.))
                            .flex()
                            .justify_center()
                            .child(
                                GlassButton::new("layers", "Layers", move |_, cx| {
                                    let _ = layers.update(cx, |v, _| v.fallback_actions += 1);
                                })
                                .control_size(GlassButtonSize::Regular)
                                .track_focus(&self.fallback)
                                .disabled(self.sheet.is_some()),
                            ),
                    )
                })
                .when_some(self.sheet.as_ref(), |el, sheet| {
                    el.child(sheet.confirmation(
                        "Reset view?",
                        "Restore the original map position.",
                        "Reset",
                        move |action, _, cx| {
                            let _ = view.update(cx, |v, cx| {
                                v.sheet = None;
                                match action {
                                    SheetAction::Cancel => v.cancelled += 1,
                                    SheetAction::Confirm => v.actions += 1,
                                }
                                cx.notify();
                            });
                        },
                    ))
                });
        }
        if self.control == Control::Menu {
            let select = |index| {
                let view = view.clone();
                move |_: &mut Window, cx: &mut App| {
                    let _ = view.update(cx, |view, cx| {
                        view.selection = index;
                        view.actions += 1;
                        cx.notify();
                    });
                }
            };
            let backdrop = rgb(self.control_tone.unwrap_or(0x388fa3));
            let menu = GlassMenu::new("layers", "Layers")
                .track_focus(&self.focus)
                .item("Depth contours", select(1))
                .disabled_item("Currents");
            let menu = if self.menu_tree {
                menu.submenu("Style", |style| {
                    style
                        .disabled_item("No fill")
                        .item("Ink", select(5))
                        .separator()
                        .submenu("Weight", |weight| {
                            weight
                                .item("Fine", select(6))
                                .disabled_item("Medium")
                                .item("Heavy", select(7))
                        })
                })
                .disabled_item("Unavailable")
            } else {
                menu
            };
            let menu = menu
                .item("Soundings", select(3))
                .separator()
                .item("Reset view", select(4));
            let mut host = div().size_full().relative().bg(backdrop);
            let menu = if let Some(scene) = self.menu_scene {
                let dark = matches!(
                    window.appearance(),
                    gpui::WindowAppearance::Dark | gpui::WindowAppearance::VibrantDark
                );
                let card = self
                    .textures
                    .card(std::path::Path::new("."), scene, dark, cx)
                    .expect("menu reference artwork");
                let surface = glassloom::GlassMenuSurface::default();
                let menu = if surface.is_opaque(window) {
                    menu.opaque_backdrop(self.textures.panel_color(&card))
                        .opaque_trigger_backdrop(backdrop)
                } else {
                    menu
                };
                host = host.child(
                    div()
                        .absolute()
                        .left(px(52.))
                        .top(px(103.))
                        .child(card.element()),
                );
                menu
            } else {
                menu.opaque_backdrop(backdrop)
            };
            return host.child(
                div()
                    .absolute()
                    .top(px(78.))
                    .w_full()
                    .when(self.menu_tree, |el| el.w(px(284.)))
                    .flex()
                    .justify_center()
                    .child(menu),
            );
        }
        if self.control == Control::Indicators {
            let tint =
                self.control_tone
                    .unwrap_or(if self.alternate { 0xf04f7a } else { 0xffb333 });
            if std::env::var("GLASS_INDICATOR_ACTIVITY").as_deref() == Ok("compact") {
                let plain = std::env::var("GLASS_INDICATOR_PLAIN").as_deref() == Ok("1");
                return indicators::compact(self.selection, window, plain);
            }
            return indicators::scene(self.selection, tint, self.progress);
        }
        if self.control == Control::Stepper {
            let view = cx.weak_entity();
            return div()
                .size_full()
                .flex()
                .items_center()
                .justify_center()
                .bg(rgb(if self.alternate { 0xa3617a } else { 0x388fa3 }))
                .child(
                    GlassStepper::new(
                        "quantity",
                        "Quantity",
                        0.0..=20.0,
                        self.selection as f64,
                        move |value, _, cx| {
                            let _ = view.update(cx, |v, cx| {
                                v.selection = value as usize;
                                v.actions += 1;
                                cx.notify();
                            });
                        },
                    )
                    .step(2.)
                    .disabled(self.disabled),
                );
        }
        if self.control == Control::Slider {
            if std::env::var("GLASS_SLIDER_GEOMETRY").as_deref() == Ok("1") {
                return div()
                    .size_full()
                    .flex()
                    .p(px(16.))
                    .gap(px(24.))
                    .bg(rgb(0x388fa3))
                    .children([140usize, 280, 408].into_iter().map(|width| {
                        div().w(px(width as f32)).children((0..10).map(|i| {
                            let slider = GlassSlider::new(
                                ("rail", width * 10 + i),
                                "Distance",
                                0.0..=1.0,
                                (i % 5) as f64 / 4.,
                                |_, _, _| {},
                            );
                            let slider = if i >= 5 { slider.step(0.05) } else { slider };
                            div().h(px(44.)).flex().items_center().child(slider)
                        }))
                    }));
            }
            let schedule = std::env::var("GLASS_SLIDER_SCHEDULE");
            let hint = matches!(schedule.as_deref(), Ok("layer" | "both"));
            let smooth = matches!(
                schedule.as_deref(),
                Ok("smooth" | "smooth-double" | "smooth-reduced")
            );
            let stepped = self.slider_steps.is_some();
            let slider = GlassSlider::new(
                "specimen",
                "Distance",
                0.0..=10000.0,
                self.selection as f64,
                move |value, w, cx| {
                    let _ = view.update(cx, |view, cx| {
                        view.selection = value.round() as usize;
                        if let Some(edits) = view.slider_steps.as_mut() {
                            assert_eq!(value % 500., 0., "slider published an off-grid step");
                            edits.push(view.selection as i32);
                        }
                        cx.notify();
                        view.actions += 1;
                        if hint && !glassloom::request_glass_frame(w) {
                            view.cancelled += 1;
                        }
                    });
                },
            )
            .disabled(self.disabled)
            .smooth_tracking(smooth)
            .reduce_motion(schedule.as_deref() == Ok("smooth-reduced"));
            let slider = if stepped { slider.step(500.) } else { slider };
            return div()
                .size_full()
                .flex()
                .items_center()
                .justify_center()
                .bg(rgb(0x388fa3))
                .child(div().w(px(if stepped { 272. } else { 252. })).child(slider));
        }
        if self.control == Control::Checkbox {
            let host =
                rgb(self
                    .control_tone
                    .unwrap_or(if self.alternate { 0xa3617a } else { 0x388fa3 }));
            let stage = div()
                .size_full()
                .flex()
                .items_center()
                .justify_center()
                .bg(host);
            if let Ok(style) = std::env::var("GLASS_TRACK_ACTION") {
                let style = match style.as_str() {
                    "Glass" => GlassButtonStyle::Glass,
                    "Prominent" => GlassButtonStyle::GlassProminent,
                    "Plain" => GlassButtonStyle::Plain,
                    "Bordered" => GlassButtonStyle::Bordered,
                    _ => panic!("unexpected action style {style}"),
                };
                return stage.child(
                    GlassButton::new("specimen", "Soundings", move |_, cx| {
                        let _ = view.update(cx, |v, cx| {
                            v.actions += 1;
                            cx.notify();
                        });
                    })
                    .control_size(GlassButtonSize::Regular)
                    .style(style)
                    .opaque_backdrop(host)
                    .track_focus(&self.focus)
                    .disabled(self.disabled),
                );
            }
            let items = [self.selection & 1 != 0, self.selection & 2 != 0];
            let state = CheckState::from_values(items).unwrap();
            let change = move |on: bool, _: &mut Window, cx: &mut App| {
                let _ = view.update(cx, |v, cx| {
                    let next = if on { 3 } else { 0 };
                    v.actions += (v.selection ^ next).count_ones() as i32;
                    v.selection = next;
                    cx.notify();
                });
            };
            let toggle = if std::env::var("GLASS_CHECKBOX_BUTTON").as_deref() == Ok("1") {
                GlassButton::toggle("specimen", "Soundings", state, change)
                    .opaque_backdrop(host)
                    .track_focus(&self.focus)
                    .disabled(self.disabled)
                    .into_any_element()
            } else {
                GlassCheckbox::new("specimen", "Soundings", state, change)
                    .track_focus(&self.focus)
                    .labels_hidden(true)
                    .disabled(self.disabled)
                    .into_any_element()
            };
            return stage.child(toggle);
        }
        if self.control == Control::Switch {
            self.switch_renders += 1;
            return div()
                .size_full()
                .flex()
                .items_center()
                .justify_center()
                .bg(rgb(if self.alternate { 0xa3617a } else { 0x388fa3 }))
                .when(!self.removed, |root| {
                    root.child(
                        GlassSwitch::new(
                            "specimen",
                            "Soundings",
                            self.selection != 0,
                            move |on, _, cx| {
                                let _ = view.update(cx, |view, cx| {
                                    view.selection = usize::from(on);
                                    view.actions += 1;
                                    cx.notify();
                                });
                            },
                        )
                        .track_focus(&self.focus)
                        .finish_drag_when_disabled(true)
                        .disabled(self.disabled),
                    )
                });
        }
        if self.control == Control::Picker {
            return div()
                .size_full()
                .flex()
                .items_center()
                .justify_center()
                .bg(rgb(if self.alternate { 0xa3617a } else { 0x388fa3 }))
                .child(
                    GlassSegmentedPicker::new(
                        "specimen",
                        "Range",
                        ["Near", "Mid", "Far"],
                        self.selection,
                        move |index, _, cx| {
                            let _ = view.update(cx, |view, cx| {
                                view.selection = index;
                                view.actions += 1;
                                cx.notify();
                            });
                        },
                    )
                    .track_focus(&self.focus)
                    .disabled_option(1, self.middle_disabled)
                    .disabled(self.disabled),
                );
        }
        div()
            .size_full()
            .relative()
            .bg(rgb(self.control_tone.unwrap_or(if self.alternate {
                0xa3617a
            } else {
                0x388fa3
            })))
            .when(!self.removed, |root| {
                root.child(
                    div()
                        .absolute()
                        .top(px(76.))
                        .h(px(28.))
                        .w_full()
                        .flex()
                        .justify_center()
                        .items_center()
                        .child(
                            GlassButton::new("specimen", "Soundings", move |_, cx| {
                                let _ = view.update(cx, |view, _| view.actions += 1);
                            })
                            .prominent(
                                std::env::var("GLASS_BUTTON_PROMINENT").as_deref() == Ok("1"),
                            )
                            .track_focus(&self.focus)
                            .when_some(self.opaque_percent, |button, percent| {
                                button.opaque(true).strength(f32::from(percent) / 100.)
                            })
                            .disabled(self.disabled),
                        ),
                )
            })
    }
}

unsafe extern "C" {
    fn probe_button_rendered(offset: i32);
    fn probe_button_input(kind: i32, offset: i32);
    fn probe_button_layer_cost(micros: f64);
    fn probe_start_sheet_replay(
        view: *mut c_void,
        path: *const c_char,
        context: *mut c_void,
        command: extern "C" fn(*mut c_void, i32) -> i32,
    );
    fn probe_start_menu_replay(
        view: *mut c_void,
        path: *const c_char,
        context: *mut c_void,
        command: extern "C" fn(*mut c_void, i32) -> i32,
    );
    fn probe_start_control_tracking(
        view: *mut c_void,
        path: *const c_char,
        context: *mut c_void,
        command: extern "C" fn(*mut c_void, i32) -> i32,
    );
    fn probe_start_picker_replay(
        view: *mut c_void,
        path: *const c_char,
        context: *mut c_void,
        command: extern "C" fn(*mut c_void, i32) -> i32,
    );
    fn probe_start_indicators_replay(
        view: *mut c_void,
        path: *const c_char,
        context: *mut c_void,
        command: extern "C" fn(*mut c_void, i32) -> i32,
    );
    fn probe_start_stepper_replay(
        view: *mut c_void,
        path: *const c_char,
        context: *mut c_void,
        command: extern "C" fn(*mut c_void, i32) -> i32,
    );
    fn probe_start_slider_replay(
        view: *mut c_void,
        path: *const c_char,
        context: *mut c_void,
        command: extern "C" fn(*mut c_void, i32) -> i32,
    );
    fn probe_start_checkbox_replay(
        view: *mut c_void,
        path: *const c_char,
        context: *mut c_void,
        command: extern "C" fn(*mut c_void, i32) -> i32,
    );
    fn probe_start_switch_replay(
        view: *mut c_void,
        path: *const c_char,
        context: *mut c_void,
        command: extern "C" fn(*mut c_void, i32) -> i32,
    );
    fn probe_start_button_replay(
        view: *mut c_void,
        path: *const c_char,
        context: *mut c_void,
        command: extern "C" fn(*mut c_void, i32) -> i32,
    );
}

extern "C" fn command(context: *mut c_void, op: i32) -> i32 {
    if op == 9 {
        unsafe {
            drop(Box::from_raw(
                context.cast::<(WindowHandle<Specimen>, AsyncApp)>(),
            ))
        };
        return 0;
    }
    let (handle, cx) = unsafe { &mut *context.cast::<(WindowHandle<Specimen>, AsyncApp)>() };
    handle
        .update(cx, |v, w, cx| {
            // Sample GPUI activation alongside the AppKit key window.
            // A background window intentionally rejects contact previews.
            if op == -1 {
                return i32::from(w.is_window_active());
            }
            // The Swift driver polls from the main actor. Never block the
            // event loop or invalidate the scene while awaiting the frame.
            if op == -2 && v.control == Control::Menu {
                let ready = v
                    .menu_frame
                    .get_or_insert_with(|| crate::mac::capture_barrier(w));
                return match ready.try_recv() {
                    Ok(None) => 0,
                    Ok(Some(())) => {
                        v.menu_frame = None;
                        1
                    }
                    Err(_) => -1,
                };
            }
            if let Some(grid) = &v.grid {
                if (100..=799).contains(&op)
                    && let Some(input) = &mut v.input
                {
                    input.photo = (op / 100 - 1) as usize;
                    input.offset = op % 100;
                }
                return grid.update(cx, |v, cx| {
                    match op {
                        10..=19 => {
                            GlassButton::focus_for_navigation(&v.stops[(op - 10) as usize], w, cx)
                        }
                        2 => v.set_layout(grid::Layout::Disabled, w, cx),
                        4 => v.set_layout(grid::Layout::Removed, w, cx),
                        5 => v.set_layout(grid::Layout::All, w, cx),
                        20 => v.set_layout(grid::Layout::Pair, w, cx),
                        21 => v.set_layout(grid::Layout::Wrap, w, cx),
                        22 => v.set_layout(grid::Layout::Host, w, cx),
                        23 => v.set_layout(grid::Layout::Empty, w, cx),
                        70 => w.refresh(),
                        100..=799 => {
                            if op >= 400 {
                                // GPUI evaluates the grid on the main thread, on the same
                                // host clock as the SwiftUI reference and capture driver.
                                v.on_scroll_render =
                                    Some(|x| unsafe { probe_button_rendered(x as i32) });
                            }
                            v.scroll_photo((op / 100 - 1) as usize, (op % 100) as usize, cx);
                            if op >= 400
                                && std::env::var("GLASS_BUTTON_LAYER").as_deref() == Ok("1")
                                && !glassloom::request_glass_frame(w)
                            {
                                return -1;
                            }
                        }
                        40..=69 => v.set_detail((op - 40) as usize, cx),
                        30..=37 => v.set_tone((op - 30) as usize, cx),
                        3 => {
                            v.backdrop = 0xa3617a;
                            cx.notify();
                        }
                        6 => {
                            return v
                                .stops
                                .iter()
                                .position(|h| h.is_focused(w))
                                .map_or(-1, |i| i as i32);
                        }
                        _ => {}
                    }
                    v.actions
                });
            }
            if let Some(nested) = &v.nested {
                return nested.update(cx, |v, cx| match op {
                    1 => {
                        w.focus(&v.opener);
                        0
                    }
                    2 => v.opens,
                    3 => v.applied,
                    4 => v.cancelled,
                    5 => match v
                        .child
                        .as_ref()
                        .or(v.parent.as_ref())
                        .and_then(|s| s.focused_action(w))
                    {
                        Some(SheetAction::Cancel) => 2,
                        Some(SheetAction::Confirm) => 3,
                        None if v.route.is_focused(w) => 6,
                        None if v.layers.is_focused(w) => 4,
                        None if v.places.is_focused(w) => 5,
                        None => i32::from(v.opener.is_focused(w)),
                    },
                    6 => {
                        v.removed = true;
                        cx.notify();
                        0
                    }
                    7 => v.visits[1],
                    10 => i32::from(v.child.is_some()),
                    11 => v.reviews,
                    12 => v.declined,
                    13 => v.visits[0],
                    14 => v.visits[2],
                    _ => i32::from(v.parent.is_some()),
                });
            }
            if v.control == Control::Indicators {
                if op == 1 || op == 2 {
                    v.progress = indicators::Mode::Waiting(op == 2);
                    cx.notify();
                } else if op == 3 || op == 4 {
                    v.progress = indicators::Mode::timer(op == 4, false);
                    cx.notify();
                } else if (0x01000000..=0x01ffffff).contains(&op) {
                    v.control_tone = Some(op as u32 & 0xffffff);
                    cx.notify();
                } else if (100..=200).contains(&op) || (300..=400).contains(&op) {
                    v.control_tone = None;
                    v.progress = indicators::Mode::Known;
                    v.alternate = op >= 300;
                    v.selection = ((op - 100) % 200) as usize;
                    cx.notify();
                }
                return match v.progress {
                    indicators::Mode::Waiting(false) => -1,
                    indicators::Mode::Waiting(true) => -2,
                    indicators::Mode::Timer { down, .. } => {
                        if down {
                            -4
                        } else {
                            -3
                        }
                    }
                    indicators::Mode::Known => v.selection as i32,
                };
            }
            if v.control == Control::Stepper {
                match op {
                    1 => v.selection = 10,
                    2 => v.selection = 0,
                    3 => v.selection = 20,
                    4 => v.disabled = true,
                    5 => return v.actions,
                    6 => v.disabled = false,
                    7 => {
                        v.disabled = false;
                        v.alternate = true;
                    }
                    _ => return v.selection as i32,
                }
                cx.notify();
                return v.selection as i32;
            }
            if v.control == Control::Slider {
                return match op {
                    2 | 3 => {
                        v.disabled = op == 2;
                        cx.notify();
                        v.selection as i32
                    }
                    5 => v.actions,
                    6 => v.cancelled,
                    100.. => v
                        .slider_steps
                        .as_ref()
                        .and_then(|steps| steps.get((op - 100) as usize))
                        .copied()
                        .unwrap_or(-1),
                    _ => v.selection as i32,
                };
            }
            if v.control == Control::Sheet && op != 1 {
                return match op {
                    2 => v.selection as i32,
                    3 => v.actions,
                    4 => v.cancelled,
                    5 => match v.sheet.as_ref().and_then(|s| s.focused_action(w)) {
                        Some(SheetAction::Cancel) => 2,
                        Some(SheetAction::Confirm) => 3,
                        None if v.fallback.is_focused(w) => 4,
                        None => i32::from(v.focus.is_focused(w)),
                    },
                    6 => {
                        v.removed = true;
                        cx.notify();
                        0
                    }
                    7 => v.fallback_actions,
                    _ => i32::from(v.sheet.is_some()),
                };
            }
            match op {
                10..=11 if v.control == Control::Picker => v.middle_disabled = op == 10,
                10..=13 if v.control == Control::Checkbox => v.selection = (op - 10) as usize,
                1 if matches!(
                    v.control,
                    Control::Button | Control::Checkbox | Control::Menu
                ) =>
                {
                    GlassButton::focus_for_navigation(&v.focus, w, cx)
                }
                1 => w.focus(&v.focus),
                2 => v.disabled = true,
                3 => {
                    v.disabled = false;
                    v.alternate = true;
                }
                4 => v.removed = true,
                14 if v.control == Control::Switch => return v.switch_renders,
                7 if v.control == Control::Switch => {
                    v.disabled = false;
                    v.removed = false;
                }
                8 if v.control == Control::Switch => {
                    // Account for the same host reset as the SwiftUI binding.
                    v.actions += i32::from(v.selection != 0);
                    v.selection = 0;
                }
                0x02000000..=0x02000003 if v.control == Control::Menu => {
                    let scene = (op - 0x02000000) as usize;
                    assert!(scene < menu_texture::NAMES.len());
                    v.menu_scene = Some(scene);
                }
                0x01000000..=0x01ffffff
                    if matches!(v.control, Control::Menu | Control::Checkbox) =>
                {
                    v.control_tone = Some(op as u32 & 0xffffff);
                }
                80..=86 if v.control == Control::Button => {
                    let tones = [
                        0x388fa3, 0x252830, 0xeee7d6, 0xa3617a, 0x858585, 0xd59f36, 0x4261c7,
                    ];
                    v.control_tone = Some(tones[(op - 80) as usize]);
                }
                5 if v.control == Control::Button => {
                    v.disabled = false;
                    v.removed = false;
                }
                5 => return v.actions,
                6 => return i32::from(v.focus.is_focused(w)),
                _ if v.control != Control::Button => return v.selection as i32,
                _ => return v.actions,
            }
            cx.notify();
            v.actions
        })
        .unwrap_or(-1)
}

pub fn run(directory: PathBuf, dark: bool, flag: &str) {
    #[cfg(feature = "presentation-trace")]
    if std::env::var("GLASS_BUTTON_PRESENTATION").as_deref() == Ok("1") {
        unsafe extern "C" {
            fn probe_button_allow_repeat() -> bool;
            fn probe_button_drawable(
                drawable: *mut c_void,
                buffer: *mut c_void,
                transaction: bool,
                image_x: f32,
            );
        }
        if matches!(
            std::env::var("GLASS_BUTTON_DEFER_REPEATS").as_deref(),
            Ok("adaptive" | "timeout")
        ) {
            gpui::GLASS_REPEAT_FILTER
                .set(probe_button_allow_repeat)
                .expect("install the repeat filter once");
        }
        if std::env::var("GLASS_BUTTON_LEGACY_LAYER").as_deref() == Ok("1")
            || std::env::var("GLASS_BUTTON_QUEUED").as_deref() == Ok("1")
        {
            gpui::GLASS_REUSE_LINK.set(false).unwrap();
        }
        if std::env::var("GLASS_BUTTON_QUEUED").as_deref() == Ok("1") {
            gpui::GLASS_QUEUE_LAYER
                .set(true)
                .expect("configure the fixed-window presentation probe once");
        }
        gpui::GLASS_PRESENTATION_TRACE
            .set(probe_button_drawable)
            .expect("install the presentation observer once");
    }
    let stepped = std::env::var("GLASS_SLIDER_STEPPED").as_deref() == Ok("1");
    let control = match flag {
        "--capture-indicators" => Control::Indicators,
        "--capture-stepper" => Control::Stepper,
        "--capture-slider-motion" => Control::Slider,
        "--capture-checkbox" => Control::Checkbox,
        "--capture-switch" => Control::Switch,
        "--capture-menu" => Control::Menu,
        "--capture-sheet" => Control::Sheet,
        "--capture-picker" => Control::Picker,
        _ => Control::Button,
    };
    let menu_tree =
        control == Control::Menu && std::env::var("GLASS_MENU_SUBMENUS").as_deref() == Ok("1");
    std::fs::create_dir_all(&directory).unwrap();
    Application::new().run(move |cx: &mut App| {
        if control == Control::Menu {
            crate::probe_profile::install(cx);
        }
        let width = if menu_tree { 640. } else { 360. };
        let dimensions = if control == Control::Slider
            && std::env::var("GLASS_SLIDER_GEOMETRY").as_deref() == Ok("1")
        {
            size(px(908.), px(472.))
        } else {
            size(px(width), px(340.))
        };
        let bounds = Bounds::centered(None, dimensions, cx);
        let handle = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    titlebar: None,
                    ..Default::default()
                },
                |_, cx| {
                    cx.new(|cx| Specimen {
                        menu_tree,
                        menu_frame: None,
                        menu_scene: None,
                        textures: Default::default(),
                        focus: cx.focus_handle(),
                        actions: 0,
                        switch_renders: 0,
                        sheet: None,
                        control_tone: None,
                        opaque_percent: std::env::var("GLASS_BUTTON_OPAQUE_PERCENT")
                            .ok()
                            .map(|v| v.parse().expect("button strength in percent")),
                        grid: (control == Control::Button
                            && std::env::var("GLASS_BUTTON_SIZES").as_deref() == Ok("1"))
                        .then(|| cx.new(grid::ButtonGrid::new)),
                        nested: (control == Control::Sheet
                            && std::env::var("GLASS_SHEET_NESTED").as_deref() == Ok("1"))
                        .then(|| cx.new(nested::NestedSheet::new)),
                        sheet_interrupts: std::env::var("GLASS_SHEET_INTERRUPTS").as_deref()
                            == Ok("1"),
                        fallback: cx.focus_handle(),
                        fallback_actions: 0,
                        cancelled: 0,
                        control,
                        slider_steps: stepped.then(Vec::new),
                        selection: match control {
                            Control::Slider if stepped => 6000,
                            Control::Slider => 5000,
                            Control::Stepper => 10,
                            _ => 0,
                        },
                        disabled: false,
                        middle_disabled: false,
                        alternate: false,
                        progress: indicators::Mode::Known,
                        removed: false,
                        input: matches!(
                            std::env::var("GLASS_BUTTON_SCROLL").as_deref(),
                            Ok("input" | "stripes")
                        )
                        .then(BackdropInput::default),
                    })
                },
            )
            .unwrap();
        cx.activate(true);
        let context = Box::new((handle, cx.to_async()));
        handle
            .update(cx, |view, window, cx| {
                crate::mac::set_capture_appearance(window, dark);
                if control == Control::Slider
                    && matches!(
                        std::env::var("GLASS_SLIDER_SCHEDULE").as_deref(),
                        Ok("double" | "both" | "smooth-double")
                    )
                {
                    assert!(glassloom::GlassBuffering::Double.apply(window));
                }
                if let Some(grid) = &view.grid {
                    grid.update(cx, |grid, cx| grid.initial_focus(window, cx));
                } else if matches!(view.control, Control::Button | Control::Checkbox) {
                    GlassButton::focus_for_navigation(&view.focus, window, cx);
                }
                let RawWindowHandle::AppKit(host) =
                    HasWindowHandle::window_handle(window).unwrap().as_raw()
                else {
                    unreachable!()
                };
                let path = CString::new(directory.as_os_str().as_encoded_bytes()).unwrap();
                unsafe {
                    let start = match control {
                        Control::Picker
                        | Control::Slider
                        | Control::Stepper
                        | Control::Checkbox
                        | Control::Switch
                            if std::env::var("GLASS_CONTROL_TRACKING").as_deref() == Ok("1") =>
                        {
                            probe_start_control_tracking
                        }
                        Control::Button => probe_start_button_replay,
                        Control::Picker => probe_start_picker_replay,
                        Control::Slider => probe_start_slider_replay,
                        Control::Stepper => probe_start_stepper_replay,
                        Control::Indicators => probe_start_indicators_replay,
                        Control::Checkbox => probe_start_checkbox_replay,
                        Control::Switch => probe_start_switch_replay,
                        Control::Menu => probe_start_menu_replay,
                        Control::Sheet => probe_start_sheet_replay,
                    };
                    start(
                        host.ns_view.as_ptr(),
                        path.as_ptr(),
                        Box::into_raw(context).cast(),
                        command,
                    )
                };
            })
            .unwrap();
    });
}

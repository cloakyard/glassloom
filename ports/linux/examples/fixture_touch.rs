//! Simulated contacts through the platform mapper, GPUI recognizer and controls
//! in a real X11 or Wayland window.
#[path = "../renderer/contacts.rs"]
mod glass_contacts;
#[path = "fixture_touch/input.rs"]
mod input;
#[path = "../tests/support/xinput.rs"]
mod samples;
#[path = "../renderer/x11_touch.rs"]
mod x11_touch;

use glassloom::{
    GlassButton, GlassLayoutDirection, GlassSlider, GlassSplitView, GlassSwitch, gpui::*,
};
use input::Stream;
use std::{
    cell::{Cell, RefCell},
    rc::Rc,
};

#[derive(Clone, Default)]
struct Record {
    gain: Rc<Cell<i32>>,
    changes: Rc<RefCell<Vec<i32>>>,
    editing: Rc<RefCell<Vec<bool>>>,
    pans: Rc<RefCell<Vec<[i32; 2]>>>,
    switches: Rc<RefCell<Vec<bool>>>,
    disabled: Rc<Cell<bool>>,
    finish_drag: Rc<Cell<bool>>,
    taps: Rc<Cell<usize>>,
    sizes: Rc<Cell<[i32; 2]>>,
    direction: Rc<Cell<GlassLayoutDirection>>,
    constrained: Rc<Cell<bool>>,
    shifted: Rc<Cell<bool>>,
    widths: Rc<RefCell<Vec<i32>>>,
    commits: Rc<RefCell<Vec<(usize, i32)>>>,
}

struct Scene(Record);

impl Render for Scene {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let pane = |axis: usize| {
            let sizes = self.0.sizes.clone();
            canvas(
                |_, _, _| (),
                move |bounds, _, _, _| {
                    let mut next = sizes.get();
                    let size = if axis == 0 {
                        bounds.size.width
                    } else {
                        bounds.size.height
                    };
                    next[axis] = f32::from(size).round() as i32;
                    sizes.set(next);
                },
            )
            .size_full()
        };
        let observe = |axis| {
            let commits = self.0.commits.clone();
            move |value: Pixels, _: &mut Window, _: &mut App| {
                commits
                    .borrow_mut()
                    .push((axis, f32::from(value).round() as i32));
            }
        };
        let detail = GlassSplitView::vertical("preview", pane(1), div())
            .minimums(px(48.), px(64.))
            .initial_size(px(96.))
            .on_resize(observe(1));
        let minimum = if self.0.constrained.get() { 168. } else { 112. };
        let split = div()
            .w(px(400.))
            .h(px(208.))
            .ml(px(if self.0.shifted.get() { 36. } else { 0. }))
            .child(
                GlassSplitView::horizontal("list", pane(0), detail)
                    .layout_direction(self.0.direction.get())
                    .minimums(px(88.), px(minimum))
                    .initial_size(px(160.))
                    .on_resize(observe(0)),
            );
        let gain = self.0.gain.clone();
        let changes = self.0.changes.clone();
        let editing = self.0.editing.clone();
        let slider = GlassSlider::new(
            "gain",
            "Gain",
            0.0..=100.0,
            gain.get() as f64,
            move |value, w, _| {
                gain.set(value as i32);
                changes.borrow_mut().push(gain.get());
                w.refresh();
            },
        )
        .step(5.)
        .opaque(true)
        .reduce_motion(true)
        .on_editing_change(move |active, _, _| editing.borrow_mut().push(active));
        let pans = self.0.pans.clone();
        let switches = self.0.switches.clone();
        let checked = switches.borrow().last().copied().unwrap_or(false);
        let switch = GlassSwitch::new("play", "Play", checked, move |value, w, _| {
            switches.borrow_mut().push(value);
            w.refresh();
        })
        .opaque(true)
        .reduce_motion(true)
        .disabled(self.0.disabled.get())
        .finish_drag_when_disabled(self.0.finish_drag.get());
        let taps = self.0.taps.clone();
        let button = GlassButton::new("reset", "Reset", move |_, _| taps.set(taps.get() + 1));
        div()
            .relative()
            .size_full()
            .on_scroll(move |e, _, _| {
                if e.touch_phase == TouchPhase::Started
                    && e.source == ScrollSource::Touch
                    && let ScrollDelta::Pixels(delta) = e.delta
                {
                    pans.borrow_mut()
                        .push([f32::from(delta.x) as i32, f32::from(delta.y) as i32]);
                }
            })
            .child(split)
            .child(
                div()
                    .absolute()
                    .left(px(120.))
                    .top(px(300.))
                    .w(px(54.))
                    .h(px(24.))
                    .child(switch),
            )
            .child(
                div()
                    .absolute()
                    .left(px(0.))
                    .top(px(300.))
                    .w(px(90.))
                    .child(button),
            )
            .child(
                div()
                    .absolute()
                    .left(px(0.))
                    .top(px(240.))
                    .w(px(230.))
                    .h(px(26.))
                    .child(slider),
            )
    }
}

fn replay(w: &mut Window, record: Record, mut contacts: Stream, step: usize) {
    w.on_next_frame(move |w, cx| {
        let active = w.is_window_active();
        let mut send = |input: Option<(u32, TouchEvent)>| {
            let (surface, event) = input.expect("missing contact");
            assert_eq!(surface, 1);
            w.dispatch_event(PlatformInput::Touch(event), cx);
        };
        let sizes = record.sizes.get();
        if step >= 29 {
            record.widths.borrow_mut().push(sizes[0]);
        }
        let position = |x| point(px(x), px(104.));
        let key = |name| PlatformInput::KeyDown(KeyDownEvent {
            keystroke: Keystroke::parse(name).unwrap(),
            is_held: false,
            prefer_character_input: false,
        });
        eprintln!(
            "step {step} painted {sizes:?} active {active} committed {:?}",
            record.commits.borrow()
        );
        match step {
            0 => {
                assert_eq!(sizes, [160, 96]);
                // Start inside the extended grip, reverse from the trailing limit.
                send(contacts.down(3, 1, 179., 104.));
                send(contacts.motion(3, 350., 104.));
            }
            1 => {
                assert_eq!(sizes, [287, 96]);
                assert!(record.commits.borrow().is_empty());
                send(contacts.motion(3, 209., 104.));
            }
            2 => {
                assert_eq!(sizes, [190, 96]);
                send(contacts.down(8, 2, 12., 12.));
                assert!(contacts.up(3).is_none());
                assert!(contacts.up(8).is_none());
            }
            3 => {
                assert_eq!(sizes, [160, 96]);
                assert!(record.commits.borrow().is_empty());
                send(contacts.down(3, 1, 160., 104.));
                send(contacts.motion(3, 200., 104.));
                send(contacts.up(3));
            }
            4 => {
                assert_eq!(sizes, [200, 96]);
                assert_eq!(*record.commits.borrow(), [(0, 200)]);
                send(contacts.down(1, 1, 300., 114.));
                send(contacts.motion(1, 300., 150.));
            }
            5 => {
                assert_eq!(sizes, [200, 132]);
                send(contacts.cancel());
                assert!(contacts.up(1).is_none());
            }
            6 => {
                assert_eq!(sizes, [200, 96]);
                send(contacts.down(1, 1, 300., 96.));
                send(contacts.motion(1, 300., 78.));
                send(contacts.up(1));
            }
            7 => {
                assert_eq!(sizes, [200, 78]);
                // A cancelled tap must not become a synthetic click.
                send(contacts.down(1, 1, 18., 312.));
                send(contacts.cancel());
                assert_eq!(record.taps.get(), 0);
                send(contacts.down(1, 1, 18., 312.));
                send(contacts.up(1));
            }
            8 => {
                assert_eq!(record.taps.get(), 1);
                send(contacts.down(2, 1, 115., 253.));
                send(contacts.motion(2, 175., 253.));
            }
            9 => {
                assert_eq!(record.gain.get(), 80);
                send(contacts.cancel());
                assert_eq!(record.gain.get(), 50);
            }
            10 => {
                send(contacts.down(2, 1, 115., 253.));
                send(contacts.motion(2, 55., 253.));
            }
            11 => {
                assert_eq!(record.gain.get(), 20);
                // The host replaces the preview before the release arrives.
                record.gain.set(65);
            }
            12 => {
                send(contacts.motion(2, 35., 253.));
                send(contacts.up(2));
                assert_eq!(record.gain.get(), 65);
            }
            13 => {
                send(contacts.down(2, 1, 145., 253.));
                send(contacts.motion(2, 155., 253.));
                send(contacts.up(2));
            }
            14 => {
                // A tap on the track should still make one ordinary edit.
                send(contacts.down(2, 1, 95., 253.));
                send(contacts.up(2));
            }
            15 => {
                assert_eq!(record.gain.get(), 40);
                // Crossing the slider with slight horizontal jitter keeps the
                // whole vertical movement, including the first four points.
                send(contacts.down(2, 1, 155., 253.));
                send(contacts.motion(2, 158., 249.));
                send(contacts.motion(2, 150., 220.));
                send(contacts.cancel());
                assert_eq!(record.gain.get(), 40);
                send(contacts.down(1, 1, 219., 104.));
                send(contacts.motion(1, 223., 142.));
                send(contacts.cancel());
                // The thin mouse strip should pass through scrolling too.
                send(contacts.down(1, 1, 200., 104.));
                send(contacts.motion(1, 202., 80.));
                send(contacts.cancel());
                assert_eq!(*record.pans.borrow(), [[0, -33], [0, 38], [0, -24]]);
            }
            16 => {
                assert!(active, "switch replay requires an active window");
                // A tap toggles once. A vertical swipe on the same switch scrolls.
                send(contacts.down(1, 1, 130., 312.));
                send(contacts.up(1));
                assert_eq!(*record.switches.borrow(), [true]);
                send(contacts.down(1, 1, 130., 312.));
                send(contacts.motion(1, 133., 291.));
                send(contacts.cancel());
            }
            17 => {
                // Drag to off and reverse to the starting side.
                send(contacts.down(1, 1, 162., 312.));
                send(contacts.motion(1, 126., 312.));
            }
            18 => {
                assert_eq!(*record.switches.borrow(), [true]);
                send(contacts.motion(1, 163., 312.));
                send(contacts.up(1));
                send(contacts.down(1, 1, 162., 312.));
                send(contacts.motion(1, 125., 312.));
                send(contacts.cancel());
                assert_eq!(*record.switches.borrow(), [true]);
            }
            19 => {
                send(contacts.down(1, 1, 162., 312.));
                send(contacts.motion(1, 125., 312.));
                record.disabled.set(true);
            }
            20 => {
                send(contacts.up(1));
                assert_eq!(*record.switches.borrow(), [true]);
                record.disabled.set(false);
                record.finish_drag.set(true);
            }
            21 => {
                // Repeat with the opt-in policy. Only the original drag may finish.
                send(contacts.down(1, 1, 162., 312.));
                send(contacts.motion(1, 125., 312.));
                record.disabled.set(true);
            }
            22 => {
                send(contacts.up(1));
                assert_eq!(*record.switches.borrow(), [true, false]);
                send(contacts.down(1, 1, 135., 312.));
                send(contacts.up(1));
                record.disabled.set(false);
            }
            23 => {
                assert_eq!(*record.switches.borrow(), [true, false]);
                send(contacts.down(1, 1, 126., 312.));
                send(contacts.motion(1, 162., 312.));
                send(contacts.up(1));
            }
            24 => {
                assert_eq!(*record.switches.borrow(), [true, false, true]);
                send(contacts.down(1, 1, 162., 312.));
                send(contacts.motion(1, 125., 312.));
                w.dispatch_event(key("escape"), cx);
            }
            25 => {
                send(contacts.up(1));
                assert_eq!(*record.switches.borrow(), [true, false, true]);
            }
            26 => {
                assert_eq!(sizes, [200, 78]);
                w.dispatch_event(PlatformInput::MouseDown(MouseDownEvent {
                    position: position(200.), button: MouseButton::Left, click_count: 1, ..Default::default()
                }), cx);
                w.dispatch_event(PlatformInput::MouseMove(MouseMoveEvent {
                    position: position(175.), pressed_button: Some(MouseButton::Left), ..Default::default()
                }), cx);
            }
            27 => {
                assert_eq!(sizes, [175, 78]);
                w.dispatch_event(key("escape"), cx);
                w.dispatch_event(PlatformInput::MouseUp(MouseUpEvent {
                    position: position(175.), button: MouseButton::Left, click_count: 1, ..Default::default()
                }), cx);
            }
            28 => {
                assert_eq!(sizes, [200, 78]);
                assert_eq!(*record.commits.borrow(), [(0, 200), (1, 78)]);
                w.dispatch_event(key("right"), cx);
            }
            29 => {
                assert_eq!(sizes, [208, 78]);
                send(contacts.down(1, 1, 208., 104.));
                send(contacts.motion(1, 248., 104.));
            }
            30 => {
                assert_eq!(sizes, [248, 78]);
                record.direction.set(GlassLayoutDirection::RightToLeft);
            }
            31 => {
                // Release in the old coordinate system cannot commit a mirrored size.
                assert_eq!(sizes, [208, 78]);
                send(contacts.motion(1, 258., 104.));
                send(contacts.up(1));
            }
            32 => {
                assert_eq!(sizes, [208, 78]);
                // Moving left grows the leading pane now that it's on the right.
                send(contacts.down(1, 1, 191., 104.));
                send(contacts.motion(1, 159., 104.));
                send(contacts.up(1));
            }
            33 => {
                assert_eq!(sizes, [240, 78]);
                w.dispatch_event(key("right"), cx);
            }
            34 => {
                assert_eq!(sizes, [232, 78]);
                // The child remains a vertical split, now on the left.
                send(contacts.down(1, 1, 80., 78.));
                send(contacts.motion(1, 80., 106.));
                send(contacts.up(1));
            }
            35 => {
                assert_eq!(sizes, [232, 106]);
                send(contacts.down(1, 1, 167., 104.));
                send(contacts.motion(1, 202., 104.));
            }
            36 => {
                assert_eq!(sizes, [197, 106]);
                record.constrained.set(true);
            }
            37 => {
                assert_eq!(sizes, [231, 106]);
                send(contacts.up(1));
                record.constrained.set(false);
            }
            38 => {
                assert_eq!(sizes, [232, 106]);
                send(contacts.down(1, 1, 167., 104.));
                send(contacts.motion(1, 147., 104.));
            }
            39 => {
                assert_eq!(sizes, [252, 106]);
                record.shifted.set(true);
            }
            40 => {
                send(contacts.up(1));
                record.shifted.set(false);
                record.direction.set(GlassLayoutDirection::LeftToRight);
            }
            41 => {
                assert_eq!(sizes, [232, 106]);
                send(contacts.down(1, 1, 95., 253.));
                send(contacts.motion(1, 175., 253.));
                w.dispatch_event(key("right"), cx);
            }
            42 => {
                assert_eq!(record.gain.get(), 85);
                assert_eq!(record.editing.borrow().last(), Some(&false));
                send(contacts.motion(1, 55., 253.));
                send(contacts.up(1));
                assert_eq!(record.gain.get(), 85);
                send(contacts.down(1, 1, 162., 312.));
                send(contacts.motion(1, 125., 312.));
                w.dispatch_event(key("space"), cx);
            }
            43 => {
                assert_eq!(*record.switches.borrow(), [true, false, true, false]);
                send(contacts.motion(1, 162., 312.));
                send(contacts.up(1));
                // An unclaimed drag can start a fling which consumes the next
                // contact. Check this outside the grip after the control edits.
                send(contacts.down(1, 1, 260., 104.));
                send(contacts.motion(1, 283., 104.));
                send(contacts.up(1));
            }
            _ => {
                assert_eq!(record.taps.get(), 1);
                assert_eq!(*record.pans.borrow(), [[0, -33], [0, 38], [0, -24], [0, -21], [23, 0]]);
                assert_eq!(record.gain.get(), 85);
                assert_eq!(*record.switches.borrow(), [true, false, true, false]);
                assert_eq!(*record.changes.borrow(), [80, 50, 20, 70, 40, 80, 85]);
                assert_eq!(*record.editing.borrow(), [true, false].repeat(5));
                assert_eq!(sizes, [232, 106]);
                assert_eq!(*record.commits.borrow(), [
                    (0, 200), (1, 78), (0, 208), (0, 240), (0, 232), (1, 106),
                ]);
                println!(
                    "{}",
                    serde_json::json!({"scale":w.scale_factor(),"sizes":sizes,"taps":record.taps.get(),
                    "layout_change_widths":*record.widths.borrow(),
                    "scroll_deltas":*record.pans.borrow(),
                    "switch_changes":*record.switches.borrow(),
                    "slider":{"changes":*record.changes.borrow(), "editing":*record.editing.borrow(), "value":record.gain.get()},
                    "commits":*record.commits.borrow(),"frames":step+1})
                );
                cx.quit();
                return;
            }
        }
        w.refresh();
        // Wait through a draw before reading the new pane bounds.
        w.on_next_frame(move |w, _| replay(w, record, contacts, step + 1));
    });
}

fn main() {
    Application::with_platform(gpui_linux::current_platform(false)).run(|cx| {
        cx.open_window(WindowOptions::default(), |w, cx| {
            w.set_window_title("Glassloom contact replay");
            let record = Record::default();
            record.gain.set(50);
            let observations = record.clone();
            w.on_next_frame(move |w, _| replay(w, observations, Stream::new(w), 0));
            cx.new(|_| Scene(record))
        })
        .detach_and_log_err(cx);
        cx.activate(true);
    });
}

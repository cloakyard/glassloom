//! Simulated contacts through the platform mapper, GPUI recognizer and controls
//! in a real X11 or Wayland window.
#[path = "fixture_touch/edit.rs"]
mod edit;
#[path = "../renderer/contacts.rs"]
mod glass_contacts;
#[path = "fixture_touch/input.rs"]
mod input;
#[path = "fixture_touch/menu.rs"]
mod menu;
#[path = "fixture_touch/navigation.rs"]
mod navigation;
#[path = "fixture_touch/nested.rs"]
mod nested;
#[path = "fixture_touch/position.rs"]
mod position;
#[path = "fixture_touch/rows.rs"]
mod rows;
#[path = "../tests/support/xinput.rs"]
mod samples;
#[path = "fixture_touch/targets.rs"]
mod targets;
#[path = "../renderer/x11_touch.rs"]
mod x11_touch;

use glassloom::{
    GlassButton, GlassCalendarSize, GlassDate, GlassDatePicker, GlassDateRange,
    GlassLayoutDirection, GlassMultiDatePicker, GlassSlider, GlassSplitView, GlassSwitch, gpui::*,
};
use input::Stream;
use std::{
    cell::{Cell, RefCell},
    rc::Rc,
};

#[derive(Clone, Default)]
struct Record {
    dates: Rc<RefCell<Vec<GlassDate>>>,
    sessions: Rc<RefCell<Vec<Vec<GlassDate>>>>,
    no_swipe: Rc<Cell<bool>>,
    roomy: Rc<Cell<bool>>,
    gain: Rc<Cell<i32>>,
    narrow_slider: Rc<Cell<bool>>,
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
        let dates = self.0.dates.clone();
        let date = |month, day| GlassDate::new(2024, month, day).unwrap();
        let selection = dates.borrow().last().copied().unwrap_or(date(1, 31));
        let calendar = GlassDatePicker::new("date", selection, move |value, w, _| {
            dates.borrow_mut().push(value);
            w.refresh();
        })
        .range(GlassDateRange::new(date(1, 1)..=date(4, 30)))
        .layout_direction(self.0.direction.get())
        .size(if self.0.roomy.get() {
            GlassCalendarSize::Touch
        } else {
            GlassCalendarSize::Large
        })
        .swipe_to_page(!self.0.no_swipe.get())
        .opaque(true);
        let sessions = self.0.sessions.clone();
        let selected = sessions
            .borrow()
            .last()
            .cloned()
            .unwrap_or_else(|| vec![date(1, 3)]);
        let compact = GlassMultiDatePicker::new(
            "sessions",
            date(1, 31),
            selected.into_iter().collect(),
            move |value, w, _| {
                sessions.borrow_mut().push(value.into_iter().collect());
                w.refresh();
            },
        )
        .range(GlassDateRange::new(date(1, 1)..=date(2, 29)).excluding([date(2, 29)]))
        .size(GlassCalendarSize::Desktop)
        .opaque(true);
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
            .child(div().absolute().left(px(260.)).top(px(240.)).child(compact))
            .child(div().absolute().left(px(430.)).top(px(0.)).child(calendar))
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
                    .w(px(if self.0.narrow_slider.get() {
                        130.
                    } else {
                        230.
                    }))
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
        if (29..=44).contains(&step) {
            record.widths.borrow_mut().push(sizes[0]);
        }
        let position = |x| point(px(x), px(104.));
        let slider_down = |x| PlatformInput::MouseDown(MouseDownEvent {
            position: point(px(x), px(253.)), button: MouseButton::Left, click_count: 1, ..Default::default()
        });
        let late_mouse = |w: &mut Window, cx: &mut App| {
            let position = point(px(175.), px(253.));
            w.dispatch_event(PlatformInput::MouseMove(MouseMoveEvent {
                position, pressed_button: Some(MouseButton::Left), ..Default::default()
            }), cx);
            w.dispatch_event(PlatformInput::MouseUp(MouseUpEvent {
                position, button: MouseButton::Left, click_count: 1, ..Default::default()
            }), cx);
        };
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
                // Moving the parent must withdraw the preview while the
                // finger is still down. A late lift must not commit it.
                assert_eq!(sizes, [232, 106]);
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
                // Page twice from January 31 through leap February. Keep
                // the host untouched until Enter confirms the focused day.
                send(contacts.down(1, 1, 660., 140.));
                send(contacts.motion(1, 510., 140.));
                send(contacts.up(1));
            }
            44 => {
                assert!(record.dates.borrow().is_empty());
                send(contacts.down(1, 1, 660., 140.));
                send(contacts.motion(1, 510., 140.));
                send(contacts.up(1));
            }
            45 => {
                assert!(record.dates.borrow().is_empty());
                w.dispatch_event(key("enter"), cx);
                assert_eq!(*record.dates.borrow(), [GlassDate::new(2024, 3, 31).unwrap()]);
            }
            46 => {
                // A reversed swipe and a second contact both abandon paging.
                send(contacts.down(1, 1, 660., 140.));
                send(contacts.motion(1, 510., 140.));
                send(contacts.motion(1, 649., 140.));
                send(contacts.up(1));
                send(contacts.down(1, 1, 660., 140.));
                send(contacts.motion(1, 510., 140.));
                send(contacts.down(2, 1, 575., 140.));
                assert!(contacts.up(1).is_none());
                assert!(contacts.up(2).is_none());
            }
            47 => {
                send(contacts.down(1, 1, 660., 140.));
                send(contacts.motion(1, 510., 140.));
                record.direction.set(GlassLayoutDirection::RightToLeft);
            }
            48 => {
                send(contacts.up(1));
                // Now a leftward swipe goes back to February.
                send(contacts.down(1, 1, 660., 140.));
                send(contacts.motion(1, 510., 140.));
                send(contacts.up(1));
            }
            49 => {
                assert_eq!(record.dates.borrow().len(), 1);
                w.dispatch_event(key("enter"), cx);
                assert_eq!(record.dates.borrow()[1], GlassDate::new(2024, 2, 29).unwrap());
            }
            50 => {
                // Interrupt a horizontal swipe before asking the parent
                // to handle vertical movement over the same cell.
                send(contacts.down(1, 1, 510., 140.));
                send(contacts.motion(1, 620., 140.));
                w.dispatch_event(key("escape"), cx);
            }
            51 => {
                send(contacts.up(1));
                send(contacts.down(1, 1, 510., 140.));
                send(contacts.motion(1, 511., 178.));
                send(contacts.cancel());
                record.no_swipe.set(true);
                record.direction.set(GlassLayoutDirection::LeftToRight);
            }
            52 => {
                w.dispatch_event(key("enter"), cx);
                assert_eq!(record.dates.borrow().len(), 2);
            }
            53 => {
                // The compact picker uses a smaller threshold. Its last
                // February day is excluded, so the cursor should land on 28.
                send(contacts.down(1, 1, 360., 320.));
                send(contacts.motion(1, 320., 320.));
                send(contacts.up(1));
            }
            54 => {
                assert!(record.sessions.borrow().is_empty());
                w.dispatch_event(key("enter"), cx);
                assert_eq!(record.sessions.borrow()[0], [
                    GlassDate::new(2024, 1, 3).unwrap(), GlassDate::new(2024, 2, 28).unwrap(),
                ]);
            }
            55 => {
                // A late lift after focus leaves cannot claim it back.
                send(contacts.down(1, 1, 320., 320.));
                send(contacts.motion(1, 365., 320.));
                w.blur(cx);
            }
            56 => {
                send(contacts.up(1));
                assert!(w.focused(cx).is_none());
            }
            57 => {
                // The day button under the swipe region still receives taps.
                send(contacts.down(1, 1, 329., 322.));
                send(contacts.up(1));
            }
            58 => {
                assert_eq!(record.sessions.borrow()[1], [
                    GlassDate::new(2024, 1, 3).unwrap(), GlassDate::new(2024, 2, 14).unwrap(),
                    GlassDate::new(2024, 2, 28).unwrap(),
                ]);
                // A short drift into the adjacent rectangular button must not toggle it.
                send(contacts.down(1, 1, 317., 324.));
                send(contacts.motion(1, 323., 324.));
                send(contacts.up(1));
                assert_eq!(record.sessions.borrow().len(), 2);
                // Compact day cell corner, outside its 16 pt button.
                send(contacts.down(1, 1, 302., 317.));
                send(contacts.up(1));
            }
            59 => {
                assert_eq!(record.sessions.borrow()[2][1], GlassDate::new(2024, 2, 13).unwrap());
                // The old 30 pt face leaves an untappable margin in this 40 by 38 pt cell.
                send(contacts.down(1, 1, 526., 164.));
                send(contacts.up(1));
                record.roomy.set(true);
            }
            60 => {
                assert_eq!(record.dates.borrow()[2], GlassDate::new(2024, 2, 13).unwrap());
                // Direct touches use the whole slot. Mouse clicks keep the small circular face.
                let position = point(px(578.), px(178.));
                w.dispatch_event(PlatformInput::MouseDown(MouseDownEvent {
                    position, button: MouseButton::Left, click_count: 1, ..Default::default()
                }), cx);
                w.dispatch_event(PlatformInput::MouseUp(MouseUpEvent {
                    position, button: MouseButton::Left, click_count: 1, ..Default::default()
                }), cx);
            }
            61 => {
                assert_eq!(record.dates.borrow().len(), 3);
                // Drift four points across a cell boundary without arming either day.
                send(contacts.down(1, 1, 574., 178.));
                send(contacts.motion(1, 578., 178.));
                send(contacts.up(1));
            }
            62 => {
                assert_eq!(record.dates.borrow().len(), 3);
                send(contacts.down(1, 1, 578., 178.));
                send(contacts.up(1));
            }
            63 => {
                assert_eq!(record.dates.borrow()[3], GlassDate::new(2024, 2, 14).unwrap());
                // Next month also has a 44 pt slot. Paging must not select.
                send(contacts.down(1, 1, 750., 16.));
                send(contacts.up(1));
            }
            64 => {
                assert_eq!(record.dates.borrow().len(), 4);
                w.dispatch_event(key("enter"), cx);
            }
            65 => {
                assert_eq!(record.dates.borrow()[4], GlassDate::new(2024, 3, 14).unwrap());
                assert_eq!(record.dates.borrow().len(), 5);
                // Reflow during a touch preview must undo just this gesture.
                send(contacts.down(1, 1, 185., 253.));
                send(contacts.motion(1, 55., 253.));
                assert_eq!(record.gain.get(), 20);
                record.narrow_slider.set(true);
            }
            66 => {
                assert_eq!(record.gain.get(), 85, "touch preview survived reflow");
                assert_eq!(record.editing.borrow().last(), Some(&false));
                send(contacts.motion(1, 115., 253.));
                send(contacts.up(1));
                assert_eq!(record.gain.get(), 85);
                // Mouse changes are live. Keep the last value from the old track.
                w.dispatch_event(slider_down(55.), cx);
                assert_eq!(record.gain.get(), 40);
                record.narrow_slider.set(false);
            }
            67 => {
                assert_eq!(record.editing.borrow().last(), Some(&false));
                late_mouse(w, cx);
                assert_eq!(record.gain.get(), 40);
                w.dispatch_event(slider_down(55.), cx);
                w.dispatch_event(key("right"), cx);
                assert_eq!(record.gain.get(), 25);
            }
            68 => {
                late_mouse(w, cx);
                assert_eq!(record.gain.get(), 25, "mouse overwrote keyboard");
                w.dispatch_event(slider_down(115.), cx);
                assert_eq!(record.gain.get(), 50);
                record.gain.set(65);
            }
            69 => {
                late_mouse(w, cx);
                assert_eq!(record.gain.get(), 65, "mouse overwrote app edit");
            }
            70 => {
                send(contacts.down(1, 1, 145., 253.));
                send(contacts.motion(1, 175., 253.));
                send(contacts.up(1));
            }
            71 => {
                // Finish with the unclaimed drag. A fling can consume the next contact.
                send(contacts.down(1, 1, 510., 140.));
                send(contacts.motion(1, 573., 140.));
                send(contacts.up(1));
            }
            _ => {
                assert_eq!(record.taps.get(), 1);
                assert_eq!(record.sessions.borrow().len(), 3);
                let sessions: Vec<Vec<_>> = record.sessions.borrow().iter().map(|set| {
                    set.iter().map(ToString::to_string).collect()
                }).collect();
                assert_eq!(*record.pans.borrow(), [[0, -33], [0, 38], [0, -24], [0, -21], [0, 38], [63, 0]]);
                assert_eq!(record.gain.get(), 80);
                assert_eq!(*record.switches.borrow(), [true, false, true, false]);
                assert_eq!(*record.changes.borrow(), [80, 50, 20, 70, 40, 80, 85, 20, 85, 40, 20, 25, 50, 80]);
                assert_eq!(*record.editing.borrow(), [true, false].repeat(10));
                assert_eq!(sizes, [232, 106]);
                assert_eq!(*record.commits.borrow(), [
                    (0, 200), (1, 78), (0, 208), (0, 240), (0, 232), (1, 106),
                ]);
                println!(
                    "{}",
                    serde_json::json!({"scale":w.scale_factor(),"sizes":sizes,"taps":record.taps.get(),
                    "layout_change_widths":*record.widths.borrow(),
                    "scroll_deltas":*record.pans.borrow(),
                    "sessions":sessions,
                    "dates":record.dates.borrow().iter().map(ToString::to_string).collect::<Vec<_>>(),
                    "switch_changes":*record.switches.borrow(),
                    "slider":{"changes":*record.changes.borrow(), "editing":*record.editing.borrow(), "value":record.gain.get()},
                    "commits":*record.commits.borrow(),"frames":step+1})
                );
                cx.quit();
                return;
            }
        }
        w.refresh();
        // The first draw at the shifted origin detects the stale grab in
        // paint. Read the restored bounds after the resulting layout pass.
        w.on_next_frame(move |w, _| {
            if step == 39 {
                w.on_next_frame(move |w, _| replay(w, record, contacts, step + 1));
            } else {
                replay(w, record, contacts, step + 1);
            }
        });
    });
}

// On the live desktop GNOME maps and focuses the window asynchronously.
// Wait for the seat before sending the initial down, which would otherwise
// be discarded while inactive. Keep the Xvfb/Sway fixture clocks unchanged.
fn start(w: &mut Window, next: impl FnOnce(&mut Window, &mut App) + 'static) {
    fn wait(
        w: &mut Window,
        opened: std::time::Instant,
        mut request_activation: bool,
        next: impl FnOnce(&mut Window, &mut App) + 'static,
    ) {
        w.on_next_frame(move |w, cx| {
            if w.is_window_active() {
                next(w, cx);
            } else {
                // GNOME may leave a newly mapped XWayland window behind
                // the terminal. Ask the window manager once, after mapping.
                let elapsed = opened.elapsed();
                if request_activation && elapsed >= std::time::Duration::from_millis(400) {
                    w.activate_window();
                    request_activation = false;
                }
                assert!(
                    elapsed < std::time::Duration::from_secs(10),
                    "desktop window did not activate"
                );
                wait(w, opened, request_activation, next);
            }
        });
    }
    if desktop() {
        let x11 = std::env::args().any(|arg| arg == "--x11");
        wait(w, std::time::Instant::now(), x11, next);
    } else {
        w.on_next_frame(next);
    }
}

fn desktop() -> bool {
    std::env::args().any(|arg| arg == "--desktop")
}

fn main() {
    // RUST_LOG=gpui_renderer_wgpu=info identifies the adapter used by this window.
    // Keep the JSON on stdout independent of renderer diagnostics.
    env_logger::init();
    Application::with_platform(gpui_linux::current_platform(false)).run(|cx| {
        if std::env::var_os("GLASS_TOUCH_NAVIGATION").is_some() {
            return navigation::open(cx);
        }
        if std::env::var_os("GLASS_TOUCH_NESTED").is_some() {
            return nested::open(cx);
        }
        if let Ok(steps) = std::env::var("GLASS_TOUCH_EDIT") {
            return edit::open(cx, &steps);
        }
        if let Ok(steps) = std::env::var("GLASS_TOUCH_TARGETS") {
            return targets::open(cx, &steps);
        }
        if std::env::var_os("GLASS_TOUCH_TABLE").is_some() {
            return position::open(cx);
        }
        if let Ok(steps) = std::env::var("GLASS_TOUCH_ROWS") {
            return rows::open(cx, &steps);
        }
        if std::env::var_os("GLASS_TOUCH_MENU").is_some() {
            return menu::open(cx);
        }
        cx.open_window(WindowOptions::default(), |w, cx| {
            w.set_window_title("Glassloom contact replay");
            let record = Record::default();
            record.gain.set(50);
            let observations = record.clone();
            start(w, move |w, _| replay(w, observations, Stream::new(w), 0));
            cx.new(|_| Scene(record))
        })
        .detach_and_log_err(cx);
        cx.activate(true);
    });
}

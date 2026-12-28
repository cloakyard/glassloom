//! Exercise the actual scroll geometry, modal capture and release over multiple frames.
use super::Stream;
use glassloom::{GlassButton, GlassMenu, GlassMenuSurface, gpui::*};
use std::{
    cell::{Cell, RefCell},
    rc::Rc,
    time::{Duration, Instant},
};

const REVEAL: Duration = Duration::from_millis(400);

#[derive(Default)]
struct Record {
    actions: RefCell<Vec<usize>>,
    outside: Cell<usize>,
    scrolls: Cell<usize>,
    replace: Cell<bool>,
}

struct Scene(Rc<Record>);

impl Render for Scene {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let action = |id| {
            let record = self.0.clone();
            move |_: &mut Window, _: &mut App| record.actions.borrow_mut().push(id)
        };
        let first = if self.0.replace.get() { "New" } else { "First" };
        let mut menu = GlassMenu::new("actions", "Actions")
            .surface(GlassMenuSurface::default().reveal_duration(REVEAL))
            .opaque(true)
            .item(first, action(0))
            .disabled_item("Disabled")
            .submenu("More", |m| {
                m.item("Child command", action(1)).item("Other", action(2))
            })
            .separator()
            .item("Fourth", action(3));
        for index in 4..40 {
            menu = menu.item(format!("Row {index}"), action(index));
        }
        let taps = self.0.clone();
        let scrolls = self.0.clone();
        div()
            .relative()
            .size_full()
            .on_scroll(move |_, _, _| scrolls.scrolls.set(scrolls.scrolls.get() + 1))
            .child(
                div()
                    .absolute()
                    .left(px(330.))
                    .top(px(14.))
                    .child(GlassButton::new("outside", "Outside", move |_, _| {
                        taps.outside.set(taps.outside.get() + 1)
                    })),
            )
            .child(
                div()
                    .absolute()
                    .left(px(20.))
                    .top(px(56.))
                    .child(GlassButton::new("below", "Below", action(99))),
            )
            .child(div().absolute().left(px(20.)).top(px(14.)).child(menu))
    }
}

fn replay(w: &mut Window, record: Rc<Record>, contacts: Stream, step: usize) {
    // A fast compositor can draw several frames before the newly opened
    // root or submenu accepts contacts. Keep painting through its reveal.
    if matches!(step, 1 | 12 | 13 | 15 | 20 | 23 | 28 | 29 | 31) {
        wait_for_reveal(w, record, contacts, step, Instant::now() + REVEAL);
    } else {
        w.on_next_frame(move |w, cx| advance(w, cx, record, contacts, step));
    }
}

fn wait_for_reveal(
    w: &mut Window,
    record: Rc<Record>,
    contacts: Stream,
    step: usize,
    until: Instant,
) {
    w.refresh();
    if Instant::now() < until {
        w.on_next_frame(move |w, _| wait_for_reveal(w, record, contacts, step, until));
        return;
    }
    // Give the settled panel a layout pass before dispatching input.
    w.on_next_frame(move |w, cx| advance(w, cx, record, contacts, step));
}

fn advance(w: &mut Window, cx: &mut App, record: Rc<Record>, mut contacts: Stream, step: usize) {
    let mut send = |event: Option<(u32, TouchEvent)>| {
        let (surface, event) = event.unwrap();
        assert_eq!(surface, 1);
        w.dispatch_event(PlatformInput::Touch(event), cx);
    };
    let mut tap = |x, y| {
        send(contacts.down(1, 1, x, y));
        send(contacts.up(1));
    };
    let key = |name| {
        PlatformInput::KeyDown(KeyDownEvent {
            keystroke: Keystroke::parse(name).unwrap(),
            is_held: false,
            prefer_character_input: false,
        })
    };
    let actions = record.actions.borrow().clone();
    eprintln!(
        "menu step {step}, actions {actions:?}, outside {}",
        record.outside.get()
    );
    match step {
        0 => tap(45., 25.),
        1 => tap(48., 108.), // Disabled
        2 => tap(48., 184.), // Divider
        3 => send(contacts.down(1, 1, 48., 70.)),
        4 => send(contacts.cancel()),
        5 => {
            send(contacts.down(1, 1, 48., 70.));
            send(contacts.down(2, 1, 48., 212.));
            assert!(contacts.up(1).is_none() && contacts.up(2).is_none());
        }
        6 => {
            // A short drift into the disabled row must not commit the first command.
            send(contacts.down(1, 1, 48., 87.));
            send(contacts.motion(1, 48., 94.));
            send(contacts.up(1));
        }
        7 => {
            assert!(actions.is_empty());
            send(contacts.down(1, 1, 48., 70.));
            record.replace.set(true);
        }
        8 => send(contacts.up(1)),
        9 => {
            assert!(actions.is_empty());
            record.replace.set(false);
        }
        10 => tap(48., 84.), // Below a compact first row, inside a touch row
        11 => {
            assert_eq!(actions, [0]);
            tap(45., 25.);
        }
        12 => tap(48., 155.), // Enter More
        13 => tap(180., 155.),
        14 => {
            assert_eq!(actions, [0, 1]);
            tap(45., 25.);
        }
        15 => {
            send(contacts.down(1, 1, 48., 212.));
            send(contacts.motion(1, 90., 212.));
            send(contacts.motion(1, 48., 212.));
            send(contacts.up(1));
        }
        16 => {
            send(contacts.down(1, 1, 48., 400.));
            send(contacts.motion(1, 48., 268.));
        }
        17 => send(contacts.up(1)),
        18 => {
            assert_eq!(actions, [0, 1]);
            tap(48., 75.); // Scrolled 132 points, including the divider
        }
        19 => {
            assert_eq!(actions, [0, 1, 3]);
            tap(45., 25.);
        }
        20 => tap(355., 25.),
        21 => {
            assert_eq!(record.outside.get(), 0);
            tap(355., 25.);
        }
        22 => {
            assert_eq!(record.outside.get(), 1);
            tap(45., 25.);
        }
        23 => send(contacts.down(1, 1, 48., 70.)),
        24 => {
            w.dispatch_event(key("escape"), cx);
        }
        25 => send(contacts.up(1)),
        26 => {
            assert_eq!(actions, [0, 1, 3]);
            tap(48., 70.); // Now the button behind the dismissed popup
        }
        27 => {
            assert_eq!(actions, [0, 1, 3, 99]);
            // Mouse opening restores compact rows, even on a hybrid device.
            let position = point(px(45.), px(25.));
            w.dispatch_event(
                PlatformInput::MouseDown(MouseDownEvent {
                    position,
                    button: MouseButton::Left,
                    click_count: 1,
                    ..Default::default()
                }),
                cx,
            );
            w.dispatch_event(
                PlatformInput::MouseUp(MouseUpEvent {
                    position,
                    button: MouseButton::Left,
                    click_count: 1,
                    ..Default::default()
                }),
                cx,
            );
        }
        28 => tap(48., 105.),  // Compact More, disabled in a touch-sized menu
        29 => tap(180., 129.), // Second compact child
        30 => {
            assert_eq!(actions, [0, 1, 3, 99, 2]);
            tap(45., 25.);
        }
        31 => send(contacts.down(1, 1, 48., 70.)),
        32 => {
            w.dispatch_event(key("end"), cx);
        }
        33 => send(contacts.up(1)),
        34 => {
            // Keyboard takes over the open menu before the finger lifts.
            assert_eq!(actions, [0, 1, 3, 99, 2]);
            w.dispatch_event(key("enter"), cx);
        }
        _ => {
            assert_eq!(actions, [0, 1, 3, 99, 2, 39]);
            assert_eq!(record.scrolls.get(), 0);
            println!(
                "{}",
                serde_json::json!({"scale":w.scale_factor(),"frames":step+1,
                    "actions":actions,"outside":record.outside.get(),"parent_scrolls":record.scrolls.get()})
            );
            cx.quit();
            return;
        }
    }
    w.refresh();
    w.on_next_frame(move |w, _| replay(w, record, contacts, step + 1));
}

pub fn open(cx: &mut App) {
    cx.open_window(WindowOptions::default(), |w, cx| {
        let record = Rc::new(Record::default());
        let observations = record.clone();
        super::start(w, move |w, _| replay(w, observations, Stream::new(w), 0));
        cx.new(|_| Scene(record))
    })
    .detach_and_log_err(cx);
    cx.activate(true);
}

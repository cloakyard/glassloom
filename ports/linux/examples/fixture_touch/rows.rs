//! Replay the shared desktop contacts, then replace a row under a held
//! finger and interleave keyboard navigation with touch.
#[path = "../../../../crates/glassloom/examples/rows/scene.rs"]
mod scene;

use super::Stream;
use glassloom::{GlassRowSize, gpui::*};
use scene::Recordings;
use serde_json::{Value, json};
use std::time::{Duration, Instant};

// Move the same table without changing its data, focus or row metrics.
struct Host {
    view: Entity<Recordings>,
    offset: Pixels,
}

impl Render for Host {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        div()
            .relative()
            .size_full()
            .top(self.offset)
            .child(self.view.clone())
    }
}

struct Replay {
    host: Entity<Host>,
    view: Entity<Recordings>,
    contacts: Stream,
    sequence: Vec<Value>,
    trace: Vec<Value>,
    after_mouse_move: Vec<usize>,
}

impl Replay {
    // Keep painting without sending any more pointer motion. At 44 pt
    // per row, a hold 4 pt inside the edge travels over 600 pt per second.
    fn hold(self, until: Instant, w: &mut Window, cx: &mut App) {
        if Instant::now() >= until {
            self.advance(w, cx);
        } else {
            w.refresh();
            w.on_next_frame(move |w, cx| self.hold(until, w, cx));
        }
    }

    // A timer can fire between two slow frames. Wait for the actual popup
    // before timing its reveal. Unpainted commands reject the next tap.
    fn hold_for_menu(self, deadline: Instant, w: &mut Window, cx: &mut App) {
        let open = self
            .view
            .read(cx)
            .menu
            .as_ref()
            .is_some_and(|m| m.is_popup_open(cx));
        if open {
            super::menu::after_reveal(w, move |w, cx| self.advance(w, cx));
        } else if Instant::now() >= deadline {
            self.advance(w, cx);
        } else {
            w.refresh();
            w.on_next_frame(move |w, cx| self.hold_for_menu(deadline, w, cx));
        }
    }

    // The table caps each edge-scroll tick at 50 ms. A slow renderer
    // can spend two wall seconds on fewer than ten frames. Count only
    // the time the drag could actually use, without injecting motion.
    fn hold_edge(self, remaining: Duration, w: &mut Window) {
        let start = Instant::now();
        w.refresh();
        w.on_next_frame(move |w, cx| {
            let tick = start.elapsed().min(Duration::from_millis(50));
            if tick >= remaining {
                self.advance(w, cx);
            } else {
                self.hold_edge(remaining - tick, w);
            }
        });
    }

    fn advance(mut self, w: &mut Window, cx: &mut App) {
        let step = self.trace.len();
        let station = self.view.read(cx).stations.selection;
        let clip = self.view.read(cx).clips.current();
        let width = self.view.read(cx).clips.width("name");
        eprintln!("row step {step}: {station:?}, {clip:?}");
        let mut key = |name| {
            w.dispatch_event(
                PlatformInput::KeyDown(KeyDownEvent {
                    keystroke: Keystroke::parse(name).unwrap(),
                    is_held: false,
                    prefer_character_input: false,
                }),
                cx,
            );
        };
        let delivery = if step < self.sequence.len() {
            self.contacts.sample(&self.sequence, step)
        } else {
            let action = step - self.sequence.len();
            match action {
                0 => {
                    assert_eq!(width, Some(px(225.)));
                    self.view.update(cx, |s, cx| {
                        s.clips.clear_sort();
                        cx.notify();
                    });
                    None
                }
                1 => self.contacts.down(1, 1, 330., 214.),
                2 => {
                    self.view.update(cx, |s, cx| {
                        assert!(s.data.move_to_start(9));
                        cx.notify();
                    });
                    None
                }
                3 => self.contacts.up(1),
                4 => {
                    assert_eq!(clip, Some(4), "replacement inherited a tap");
                    self.contacts.down(1, 1, 330., 214.)
                }
                5 => self.contacts.up(1),
                6 => {
                    assert_eq!(clip, Some(5));
                    self.contacts.down(1, 1, 330., 80.)
                }
                7 => {
                    key("pagedown");
                    None
                }
                8 => {
                    // The five following rows are 6, 7, 8, 10 and 11 after moving 9.
                    assert_eq!(clip, Some(11));
                    self.contacts.up(1)
                }
                9 => {
                    assert_eq!(clip, Some(11));
                    self.contacts.down(1, 1, 110., 170.)
                }
                10 => self.contacts.up(1),
                11 => {
                    assert_eq!(station, Some(3));
                    self.contacts.down(1, 1, 110., 240.)
                }
                12 => {
                    key("down");
                    None
                }
                13 => self.contacts.up(1),
                14 => {
                    assert_eq!(station, Some(4));
                    self.contacts.down(1, 1, 110., 240.)
                }
                15 => self.contacts.motion(1, 110., 152.),
                16 => {
                    std::thread::sleep(std::time::Duration::from_millis(65));
                    self.contacts.up(1)
                }
                17 => {
                    assert_eq!(station, Some(4));
                    self.contacts.down(1, 1, 110., 171.)
                }
                18 => self.contacts.up(1),
                19 => {
                    assert_eq!(station, Some(5));
                    self.contacts.down(1, 1, 105., 312.)
                }
                20 => self.contacts.up(1),
                21 => self.contacts.down(1, 1, 130., 58.),
                22 => self.contacts.up(1),
                23 => {
                    // Same top row and remainder, despite switching 44 pt to 32 pt.
                    assert_eq!(station, Some(3));
                    self.contacts.down(1, 1, 105., 312.)
                }
                24 => self.contacts.up(1),
                25 => self.contacts.down(1, 1, 330., 170.),
                26 => self.contacts.up(1),
                27 => {
                    key("home");
                    None
                }
                28 | 53 | 61 => {
                    assert_eq!(clip, Some(if action == 28 { 9 } else { 1 }));
                    let position = if action == 61 {
                        point(px(435.), px(31.)) // First column divider.
                    } else {
                        point(px(330.), px(80.))
                    };
                    w.dispatch_event(
                        PlatformInput::MouseDown(MouseDownEvent {
                            position,
                            button: MouseButton::Left,
                            click_count: 1,
                            ..Default::default()
                        }),
                        cx,
                    );
                    None
                }
                29 | 54 | 62 => {
                    let position = if action == 62 {
                        point(px(459.), px(31.))
                    } else {
                        point(px(330.), px(225.))
                    };
                    w.dispatch_event(
                        PlatformInput::MouseMove(MouseMoveEvent {
                            position,
                            pressed_button: Some(MouseButton::Left),
                            ..Default::default()
                        }),
                        cx,
                    );
                    None
                }
                30 | 56 | 64 => {
                    let position = if action == 64 {
                        point(px(480.), px(31.))
                    } else {
                        point(px(330.), px(225.))
                    };
                    w.dispatch_event(
                        PlatformInput::MouseUp(MouseUpEvent {
                            position,
                            button: MouseButton::Left,
                            click_count: 1,
                            ..Default::default()
                        }),
                        cx,
                    );
                    None
                }
                // Shared contacts already checked cancellation, multi-touch
                // and a 24 pt commit. Escape must keep that committed width.
                31 => self.contacts.down(1, 1, 459., 31.),
                32 => self.contacts.motion(1, 401., 31.),
                33 => {
                    key("escape");
                    None
                }
                34 => self.contacts.up(1),
                35 => {
                    assert_eq!(width, Some(px(225.)));
                    assert_eq!(self.view.read(cx).clips.width("seconds"), Some(px(98.)));
                    self.contacts.down(1, 1, 459., 31.)
                }
                36 => self.contacts.motion(1, 520., 31.),
                37 | 63 => {
                    // Touch previews stay local. Mouse changes are live.
                    // In either case the app's later update must win.
                    if action == 63 {
                        assert_eq!(width, Some(px(225.)));
                    }
                    self.view.update(cx, |s, cx| {
                        s.clips.set_width("name", px(235.));
                        cx.notify();
                    });
                    None
                }
                38 => self.contacts.up(1),
                39 => {
                    assert_eq!(width, Some(px(235.)));
                    self.contacts.down(1, 1, 469., 31.)
                }
                40 => self.contacts.motion(1, 580., 31.),
                41 => self.contacts.up(1),
                42 => {
                    assert_eq!(width, Some(px(275.)));
                    assert_eq!(self.view.read(cx).clips.width("seconds"), Some(px(48.)));
                    let s = self.view.read(cx);
                    let order = s.data.visible_rows(&s.clips);
                    assert_eq!(&order[..5], &[1, 2, 3, 9, 4]);
                    self.after_mouse_move = order[..5].to_vec();
                    // Restore enough width for the grip.
                    self.view.update(cx, |s, cx| {
                        s.clips.reset_widths();
                        cx.notify();
                    });
                    None
                }
                43 => {
                    key("home");
                    None
                }
                44 | 48 | 58 => {
                    assert_eq!(clip, Some(1));
                    // Each drag must find the same folder after cancellation,
                    // even if the previous drag scrolled to the edge.
                    self.contacts.down(1, 1, 535., 83.)
                }
                45 | 49 | 59 => self.contacts.motion(1, 535., 277.),
                46 => {
                    key("escape");
                    None
                }
                47 | 51 | 60 => self.contacts.up(1),
                50 | 55 => {
                    self.host.update(cx, |host, cx| {
                        host.offset = px(16.);
                        cx.notify();
                    });
                    None
                }
                52 | 57 => {
                    let s = self.view.read(cx);
                    assert_eq!(clip, Some(1));
                    assert_eq!(
                        &s.data.visible_rows(&s.clips)[..5],
                        &self.after_mouse_move,
                        "a release after reflow moved a row"
                    );
                    self.host.update(cx, |host, cx| {
                        host.offset = px(0.);
                        cx.notify();
                    });
                    None
                }
                _ => {
                    let s = self.view.read(cx);
                    let order = s.data.visible_rows(&s.clips);
                    assert_eq!(clip, Some(1));
                    assert_eq!(&order[..3], &[3, 9, 4]);
                    assert_eq!(&order[17..], &[20, 1, 2]);
                    assert_eq!(width, Some(px(235.)));
                    println!(
                        "{}",
                        json!({"scale": w.scale_factor(), "frames":step,
                      "shared_samples": self.sequence.len(), "after_mouse_move":self.after_mouse_move,
                      "after_touch_hold":&order[17..],
                      "fields":["station","station_open","clip","clip_open","seconds_ascending","compact","first_clip","menu","selection","first_column_width"],
                      "changes": self.trace.iter().enumerate()
                      .filter(|(i,state)| *i == 0 || self.trace[*i-1] != **state)
                      .map(|(i,state)| json!([i,state])).collect::<Vec<_>>() })
                    );
                    cx.quit();
                    return;
                }
            }
        };
        let started = delivery
            .as_ref()
            .is_some_and(|(_, event)| event.phase == TouchPhase::Started);
        if let Some((surface, event)) = delivery {
            assert_eq!(surface, 1);
            w.dispatch_event(PlatformInput::Touch(event), cx);
        }
        let s = self.view.read(cx);
        let actual = json!([
            s.stations.selection.unwrap_or(0),
            s.stations.is_expanded(1),
            s.clips.current().unwrap_or(0),
            s.clips.is_expanded(1),
            s.clips.sort() == Some(("seconds", false)),
            s.size == GlassRowSize::Desktop,
            s.data.visible_rows(&s.clips)[0],
            s.menu.as_ref().is_some_and(|m| m.is_popup_open(cx)),
            s.clips.selection(),
            s.clips.width("name").map(f32::from)
        ]);
        if let Some(expected) = self.sequence.get(step) {
            if step + 1 != self.sequence.len() {
                assert_eq!(
                    s.clips.width("name"),
                    None,
                    "preview escaped into host state"
                );
            }
            if expected[10].as_array().is_some_and(|ids| !ids.is_empty()) {
                assert_eq!(
                    expected[10],
                    json!(&s.data.visible_rows(&s.clips)[..4]),
                    "step {step}"
                );
            }
            assert_eq!(
                &expected.as_array().unwrap()[1..10],
                &actual.as_array().unwrap()[..9],
                "step {step}: {}",
                expected[0]
            );
        } else {
            assert!(
                !s.menu.as_ref().is_some_and(|m| m.is_popup_open(cx)),
                "step {step}: an interrupted hold opened a menu"
            );
        }
        self.trace.push(actual);
        w.refresh();
        if let Some(next) = self.sequence.get(step + 1)
            && next[0][0] == "hold"
        {
            if next[8] == true {
                return self.hold_for_menu(Instant::now() + Duration::from_secs(5), w, cx);
            }
            return self.hold(Instant::now() + Duration::from_millis(780), w, cx);
        }
        // Only explicit holds should wait on the renderer. Otherwise send
        // the first move, lift or interruption in the same input batch.
        // Two software-rendered frames can exceed the long-press deadline.
        // A small drift is still a candidate for a long press. Deliver
        // its lift in this batch too, so a slow frame cannot open a menu.
        let drift = step > 0
            && self.sequence.get(step).is_some_and(|sample| {
                let down = &self.sequence[step - 1][0];
                let at = &sample[0];
                down[0] == "down"
                    && at[0] == "move"
                    && (1..=2)
                        .all(|i| down[i].as_i64().unwrap().abs_diff(at[i].as_i64().unwrap()) <= 6)
            });
        if started || drift {
            return self.advance(w, cx);
        }
        match step.checked_sub(self.sequence.len()) {
            // Keep the contact down past the timer after replacement or
            // keyboard navigation. A late hold must not follow the new row.
            Some(2 | 7 | 12) => self.hold(Instant::now() + Duration::from_millis(780), w, cx),
            Some(45 | 49) => self.hold(Instant::now() + Duration::from_millis(400), w, cx),
            Some(59) => self.hold_edge(Duration::from_secs(2), w),
            _ => w.on_next_frame(move |w, _| w.on_next_frame(move |w, cx| self.advance(w, cx))),
        }
    }
}

pub fn open(cx: &mut App, steps: &str) {
    let sequence = serde_json::from_str(steps).unwrap();
    cx.open_window(WindowOptions::default(), |w, cx| {
        let view = cx.new(|_| Recordings::new(false));
        let host = cx.new(|_| Host {
            view: view.clone(),
            offset: px(0.),
        });
        let replay = Replay {
            host: host.clone(),
            view,
            contacts: Stream::new(w),
            sequence,
            trace: Vec::new(),
            after_mouse_move: Vec::new(),
        };
        super::start(w, move |w, _| {
            w.on_next_frame(move |w, cx| replay.advance(w, cx))
        });
        host
    })
    .detach_and_log_err(cx);
    cx.activate(true);
}

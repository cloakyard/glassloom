//! Replay the shared desktop contacts, then replace a row under a held
//! finger and interleave keyboard navigation with touch.
#[path = "../../../../crates/glassloom/examples/rows/scene.rs"]
mod scene;

use super::Stream;
use glassloom::{GlassRowSize, gpui::*};
use scene::Recordings;
use serde_json::{Value, json};

struct Replay {
    view: Entity<Recordings>,
    contacts: Stream,
    sequence: Vec<Value>,
    trace: Vec<Value>,
}

impl Replay {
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
        let delivery = if let Some(expected) = self.sequence.get(step) {
            let event = &expected[0];
            let slot = event[3].as_i64().unwrap_or(1) as i32;
            let xy = || (event[1].as_f64().unwrap(), event[2].as_f64().unwrap());
            match event[0].as_str().unwrap() {
                "initial" => None,
                "down" => Some(self.contacts.down(slot, 1, xy().0, xy().1).unwrap()),
                "move" => Some(self.contacts.motion(slot, xy().0, xy().1).unwrap()),
                "cancel" => Some(self.contacts.cancel().unwrap()),
                "up" => {
                    if step > 0 && self.sequence[step - 1][0][0] == "move" {
                        // Rest before lifting after a pan. This measures the
                        // scroll distance without a variable release velocity.
                        std::thread::sleep(std::time::Duration::from_millis(65));
                    }
                    self.contacts.up(slot)
                }
                _ => unreachable!(),
            }
        } else {
            match step - self.sequence.len() {
                0 => {
                    assert_eq!(width, Some(px(225.)));
                    self.view.update(cx, |s, cx| {
                        s.clips.reset_widths();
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
                28 => {
                    assert_eq!(clip, Some(9));
                    w.dispatch_event(
                        PlatformInput::MouseDown(MouseDownEvent {
                            position: point(px(330.), px(80.)),
                            button: MouseButton::Left,
                            click_count: 1,
                            ..Default::default()
                        }),
                        cx,
                    );
                    None
                }
                29 => {
                    w.dispatch_event(
                        PlatformInput::MouseMove(MouseMoveEvent {
                            position: point(px(330.), px(225.)),
                            pressed_button: Some(MouseButton::Left),
                            ..Default::default()
                        }),
                        cx,
                    );
                    None
                }
                30 => {
                    w.dispatch_event(
                        PlatformInput::MouseUp(MouseUpEvent {
                            position: point(px(330.), px(225.)),
                            button: MouseButton::Left,
                            click_count: 1,
                            ..Default::default()
                        }),
                        cx,
                    );
                    None
                }
                // The mouse separator ends four points from the rule at
                // x=435. The wider touch strip should still claim x=443.
                31 => self.contacts.down(1, 1, 443., 31.),
                32 => self.contacts.motion(1, 481., 31.),
                33 => {
                    assert_eq!(width, None);
                    self.contacts.cancel()
                }
                34 => self.contacts.down(1, 1, 435., 31.),
                35 => self.contacts.motion(1, 400., 31.),
                36 => {
                    assert_eq!(width, None);
                    self.contacts.down(2, 1, 360., 125.)
                }
                37 => {
                    assert!(self.contacts.up(1).is_none() && self.contacts.up(2).is_none());
                    assert_eq!(width, None);
                    self.contacts.down(1, 1, 435., 31.)
                }
                38 => self.contacts.motion(1, 401., 31.),
                39 => {
                    key("escape");
                    None
                }
                40 => self.contacts.up(1),
                41 => {
                    assert_eq!(width, None);
                    self.contacts.down(1, 1, 443., 31.)
                }
                42 => self.contacts.motion(1, 491., 31.),
                43 => self.contacts.motion(1, 467., 31.),
                44 => {
                    assert_eq!(width, None);
                    self.contacts.up(1)
                }
                45 => {
                    assert_eq!(width, Some(px(225.)));
                    assert_eq!(self.view.read(cx).clips.width("seconds"), Some(px(98.)));
                    self.contacts.down(1, 1, 459., 31.)
                }
                46 => self.contacts.motion(1, 520., 31.),
                47 => {
                    self.view.update(cx, |s, cx| {
                        s.clips.set_width("name", px(235.));
                        cx.notify();
                    });
                    None
                }
                48 => self.contacts.up(1),
                49 => {
                    assert_eq!(width, Some(px(235.)));
                    self.contacts.down(1, 1, 469., 31.)
                }
                50 => self.contacts.motion(1, 580., 31.),
                51 => self.contacts.up(1),
                _ => {
                    assert_eq!(width, Some(px(275.)));
                    assert_eq!(self.view.read(cx).clips.width("seconds"), Some(px(48.)));
                    let s = self.view.read(cx);
                    let order = s.data.visible_rows(&s.clips);
                    assert_eq!(&order[..5], &[1, 2, 3, 9, 4]);
                    println!(
                        "{}",
                        json!({"scale": w.scale_factor(), "frames":step,
                      "shared_samples": self.sequence.len(), "after_mouse_move":&order[..5],
                      "fields":["station","station_open","clip","clip_open","seconds_ascending","compact","first_column_width"],
                      "changes": self.trace.iter().enumerate()
                      .filter(|(i,state)| *i == 0 || self.trace[*i-1] != **state)
                      .map(|(i,state)| json!([i,state])).collect::<Vec<_>>() })
                    );
                    cx.quit();
                    return;
                }
            }
        };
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
            s.clips.width("name").map(f32::from)
        ]);
        if let Some(expected) = self.sequence.get(step) {
            assert_eq!(
                &expected.as_array().unwrap()[1..],
                &actual.as_array().unwrap()[..6],
                "step {step}: {}",
                expected[0]
            );
        }
        self.trace.push(actual);
        w.refresh();
        w.on_next_frame(move |w, _| w.on_next_frame(move |w, cx| self.advance(w, cx)));
    }
}

pub fn open(cx: &mut App, steps: &str) {
    let sequence = serde_json::from_str(steps).unwrap();
    cx.open_window(WindowOptions::default(), |w, cx| {
        let view = cx.new(|_| Recordings::new(false));
        let replay = Replay {
            view: view.clone(),
            contacts: Stream::new(w),
            sequence,
            trace: Vec::new(),
        };
        w.on_next_frame(move |w, _| w.on_next_frame(move |w, cx| replay.advance(w, cx)));
        view
    })
    .detach_and_log_err(cx);
    cx.activate(true);
}

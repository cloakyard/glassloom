//! Exercise touch targets, including external edits during position entry
//! and header drags. Include the scene here to inspect its private host state.
include!("../../../../crates/glassloom/examples/table/scene.rs");

use super::Stream;
use glassloom::gpui::{App, Entity, Keystroke, PlatformInput, WindowOptions};
use serde_json::{Value, json};
use std::time::{Duration, Instant};

struct Replay {
    view: Entity<Library>,
    contacts: Stream,
    trace: Vec<Value>,
}

impl Replay {
    fn touch(&mut self, x: f64, y: f64, cancel: bool, w: &mut Window, cx: &mut App) {
        let (_, event) = self.contacts.down(1, 1, x, y).unwrap();
        w.dispatch_event(PlatformInput::Touch(event), cx);
        let end = if cancel {
            self.contacts.cancel()
        } else {
            self.contacts.up(1)
        };
        w.dispatch_event(PlatformInput::Touch(end.unwrap().1), cx);
    }

    fn drag_header(&mut self, from: f64, to: f64, w: &mut Window, cx: &mut App) {
        let events = [
            self.contacts.down(1, 1, from, 76.),
            self.contacts.motion(1, to, 76.),
        ];
        for input in events {
            w.dispatch_event(PlatformInput::Touch(input.unwrap().1), cx);
        }
    }

    // Let the platform recognize a stationary hold. Do not release the
    // contact until focus leaves the table or the test deadline expires.
    fn hold_header(self, until: Instant, w: &mut Window, cx: &mut App) {
        if self.view.read(cx).focus.as_ref().unwrap().is_focused(w) {
            assert!(
                Instant::now() < until,
                "heading hold did not open the width field"
            );
            w.refresh();
            w.on_next_frame(move |w, cx| self.hold_header(until, w, cx));
        } else {
            self.advance(34, w, cx);
        }
    }

    // An outside tap returns focus after the popover finishes its exit.
    // Let the popover drive the animation, then give the table a paint to
    // retire the editor before the next tap tries to open a new one.
    fn outside_return(self, until: Instant, w: &mut Window, cx: &mut App) {
        if self.view.read(cx).focus.as_ref().unwrap().is_focused(w) {
            w.refresh();
            w.on_next_frame(move |w, cx| self.advance(10, w, cx));
        } else {
            assert!(
                Instant::now() < until,
                "outside tap did not return table focus"
            );
            w.on_next_frame(move |w, cx| self.outside_return(until, w, cx));
        }
    }

    fn advance(mut self, step: usize, w: &mut Window, cx: &mut App) {
        let toolbar = f64::from(f32::from(w.viewport_size().width)) / 2. + 175.;
        let key = |key: &'static str, w: &mut Window, cx: &mut App| {
            w.dispatch_keystroke(Keystroke::parse(key).unwrap(), cx);
        };
        let host = self.view.read(cx);
        let ids = host.data.visible_rows(&host.state);
        let focused = host.focus.as_ref().unwrap().is_focused(w);
        let original: Vec<_> = (1..=13).collect();
        if step > 1 {
            assert_eq!(host.state.current(), Some(3), "step {step}");
            assert_eq!(
                host.state.selection().iter().copied().collect::<Vec<_>>(),
                [2, 3]
            );
        }
        if (3..26).contains(&step) {
            assert!(host.state.sort().is_none(), "unexpected sort at {step}");
        }
        if step > 26 {
            let widths =
                ["tracks", "genre", "title"].map(|k| f32::from(host.state.width(k).unwrap()));
            let expected = match step {
                27..=30 => [129., 172., 222.],
                31..=36 => [140.5, 172., 210.5],
                _ => [140.5, 180., 202.5],
            };
            assert_eq!(widths, expected, "step {step}");
            assert_eq!(host.state.sort(), Some(("title", false)));
            assert_eq!(ids.as_slice(), original);
            let order = host.data.column_order(&host.state);
            assert_eq!(
                order,
                if step < 41 {
                    ["tracks", "genre", "title"]
                } else {
                    ["genre", "tracks", "title"]
                }
            );
            assert_eq!(
                focused,
                matches!(step, 27 | 32 | 33 | 38 | 43),
                "table focus at step {step}"
            );
            let label = match step {
                27 => "cancelled divider tap",
                28 => "tap divider",
                30 => "cancelled Apply contact",
                31 => "fractional width",
                33 => "cancelled heading hold",
                35 => "held Genre",
                37 => "apply Genre",
                41 => "host moves column while editing",
                42 => "stale Apply ignored",
                43 => "back to rows",
                _ => "",
            };
            if !label.is_empty() {
                self.trace.push(json!({"state":label,"widths":widths,"table_focus":focused,"cursor":host.state.current()}));
            }
        }
        if (17..=26).contains(&step) {
            let columns = host.data.column_order(&host.state);
            let expected = match step {
                17..=19 => ["title", "genre", "tracks"],
                20..=21 => ["genre", "tracks", "title"],
                _ => ["tracks", "genre", "title"],
            };
            assert_eq!(columns, expected, "step {step}");
            assert!(focused, "table lost focus at {step}");
            let widths = ["tracks", "genre", "title"]
                .map(|k| host.state.width(k).map(|n| f32::from(n).round() as i32));
            if step >= 25 {
                assert_eq!(widths, [Some(129), Some(172), Some(222)]);
            } else {
                assert_eq!(widths, [None; 3], "premature resize at {step}");
            }
            if step == 26 {
                assert_eq!(host.state.sort(), Some(("title", false)));
                assert_eq!(ids.as_slice(), original);
            } else {
                assert_eq!(ids.as_slice(), [13, 1, 4, 5, 2, 3, 6, 7, 8, 9, 10, 11, 12]);
            }
            let label = match step {
                17 => "header preview",
                18 => "header cancel",
                20 => "header drop",
                23 => "late release after host move",
                24 => "divider preview",
                25 => "divider commit",
                26 => "tap moved title",
                _ => "",
            };
            if !label.is_empty() {
                self.trace.push(json!({"state": label, "columns": expected,
                    "tracks_width": widths[0], "sort": host.state.sort(), "cursor": host.state.current()}));
            }
        }
        let checkpoint = match step {
            4 => Some(("opened", false)),
            6 => Some(("cancelled contact", false)),
            7 => Some(("cancel button", true)),
            10 => Some(("outside tap", true)),
            13 => Some(("changed snapshot", true)),
            16 => Some(("confirmed", true)),
            _ => None,
        };
        if let Some((label, table_focus)) = checkpoint {
            assert_eq!(focused, table_focus, "{label}");
            let mut expected = original;
            if step >= 13 {
                expected.rotate_right(1);
            }
            if step == 16 {
                expected.retain(|id| ![2, 3].contains(id));
                expected.splice(4..4, [2, 3]);
            }
            assert_eq!(ids.as_slice(), expected, "{label}");
            self.trace
                .push(json!({"state": label, "table_focus": focused, "order": ids}));
        }
        // Touch just outside the visible faces but inside their 44 pt hit areas.
        match step {
            0 => self.touch(100., 133., false, w, cx),
            1 => key("shift-down", w, cx),
            2 | 3 | 7 | 10 | 13 => self.touch(toolbar, 13., false, w, cx),
            4 | 8 | 11 | 14 => {
                assert!(!focused, "position editor did not open at step {step}");
                key("5", w, cx);
            }
            5 => self.touch(374., 267., true, w, cx),
            6 => self.touch(280., 267., false, w, cx),
            9 => {
                assert!(!focused, "position editor closed before outside tap");
                self.touch(100., 230., false, w, cx);
                let until = Instant::now() + Duration::from_secs(2);
                return w.on_next_frame(move |w, cx| self.outside_return(until, w, cx));
            }
            12 => self.view.update(cx, |view, cx| {
                assert!(view.data.move_to_start(13));
                cx.notify();
            }),
            15 => self.touch(374., 267., false, w, cx),
            16 | 18 => self.drag_header(100., 510., w, cx),
            17 => {
                w.dispatch_event(PlatformInput::Touch(self.contacts.cancel().unwrap().1), cx);
            }
            19 | 22 | 24 => {
                w.dispatch_event(PlatformInput::Touch(self.contacts.up(1).unwrap().1), cx);
            }
            20 => self.drag_header(380., 30., w, cx),
            21 => self.view.update(cx, |view, cx| {
                assert!(view.data.move_column(&mut view.state, "genre", 2));
                cx.notify();
            }),
            23 => self.drag_header(118., 138., w, cx),
            25 => self.touch(380., 76., false, w, cx),
            26 => self.touch(138., 76., true, w, cx),
            27 => self.touch(138., 76., false, w, cx),
            28 => {
                for digit in ["1", "4", "0", ".", "5"] {
                    key(digit, w, cx);
                }
            }
            29 => self.touch(374., 267., true, w, cx),
            30 | 36 => self.touch(374., 267., false, w, cx),
            31 | 37 | 42 => key("escape", w, cx),
            32 => self.touch(203., 76., true, w, cx),
            33 => {
                let (_, event) = self.contacts.down(1, 1, 203., 76.).unwrap();
                w.dispatch_event(PlatformInput::Touch(event), cx);
                return self.hold_header(Instant::now() + Duration::from_secs(5), w, cx);
            }
            34 => {
                w.dispatch_event(PlatformInput::Touch(self.contacts.up(1).unwrap().1), cx);
            }
            35 => {
                for digit in ["1", "8", "0"] {
                    key(digit, w, cx);
                }
            }
            38 => self.touch(150., 76., false, w, cx),
            39 => {
                for digit in ["1", "6", "0"] {
                    key(digit, w, cx);
                }
            }
            40 => {
                // Press Apply, then invalidate the layout before lifting.
                let (_, event) = self.contacts.down(1, 1, 374., 267.).unwrap();
                w.dispatch_event(PlatformInput::Touch(event), cx);
                self.view.update(cx, |view, cx| {
                    assert!(view.data.move_column(&mut view.state, "genre", 1));
                    cx.notify();
                });
            }
            41 => {
                w.dispatch_event(PlatformInput::Touch(self.contacts.up(1).unwrap().1), cx);
            }
            43 => {
                println!(
                    "{}",
                    json!({"scale": w.scale_factor(), "trace": self.trace})
                );
                cx.quit();
                return;
            }
            _ => unreachable!(),
        }
        w.refresh();
        w.on_next_frame(move |w, _| {
            w.on_next_frame(move |w, cx| self.advance(step + 1, w, cx));
        });
    }
}

pub fn open(cx: &mut App) {
    cx.open_window(WindowOptions::default(), |w, cx| {
        let view = cx.new(|_| Library::new(false));
        let replay = Replay {
            view: view.clone(),
            contacts: Stream::new(w),
            trace: Vec::new(),
        };
        super::start(w, move |w, _| {
            w.on_next_frame(move |w, cx| replay.advance(0, w, cx))
        });
        view
    })
    .detach_and_log_err(cx);
    cx.activate(true);
}

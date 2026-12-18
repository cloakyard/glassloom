//! Exercise the public table's touch targets, including an external reorder
//! during an edit. Include the scene here to inspect its private host state.
include!("../../../../crates/glassloom/examples/table/scene.rs");

use super::Stream;
use glassloom::gpui::{App, Entity, Keystroke, PlatformInput, WindowOptions};
use serde_json::{Value, json};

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
        if step >= 3 {
            assert!(host.state.sort().is_none());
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
            4 | 8 | 11 | 14 => key("5", w, cx),
            5 => self.touch(374., 267., true, w, cx),
            6 => self.touch(280., 267., false, w, cx),
            9 => self.touch(100., 230., false, w, cx),
            12 => self.view.update(cx, |view, cx| {
                assert!(view.data.move_to_start(13));
                cx.notify();
            }),
            15 => self.touch(374., 267., false, w, cx),
            16 => {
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
        w.on_next_frame(move |w, _| w.on_next_frame(move |w, cx| replay.advance(0, w, cx)));
        view
    })
    .detach_and_log_err(cx);
    cx.activate(true);
}

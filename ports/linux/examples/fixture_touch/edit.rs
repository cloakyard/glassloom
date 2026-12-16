//! The cross-platform contact recording, then interleave live keyboard and
//! input-method changes. Only offsets and focus are included in the trace.
#[path = "../../../../crates/glassloom/examples/touch_edit/scene.rs"]
mod scene;

use super::Stream;
use glassloom::{GlassSearch, gpui::*};
use scene::Notes;
use serde_json::{Value, json};
use std::time::{Duration, Instant};

struct Demo {
    notes: Entity<Notes>,
    search: Entity<GlassSearch>,
}

impl Render for Demo {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        div()
            .size_full()
            .child(div().w(px(396.)).h(px(320.)).child(self.notes.clone()))
            .child(div().w(px(280.)).child(self.search.clone()))
    }
}

struct Replay {
    notes: Entity<Notes>,
    search: Entity<GlassSearch>,
    sequence: Vec<Value>,
    shared: usize,
    contacts: Stream,
    trace: Vec<Value>,
}

impl Replay {
    fn hold(self, until: Instant, w: &mut Window, cx: &mut App) {
        if Instant::now() >= until {
            self.advance(w, cx);
        } else {
            w.refresh();
            w.on_next_frame(move |w, cx| self.hold(until, w, cx));
        }
    }

    fn advance(mut self, w: &mut Window, cx: &mut App) {
        let step = self.trace.len();
        let Some(sample) = self.sequence.get(step) else {
            println!(
                "{}",
                json!({"scale":w.scale_factor(),"frames":step,
                "shared_samples":self.shared, "samples":self.trace})
            );
            cx.quit();
            return;
        };
        let event = &sample[0];
        let notes = self.notes.read(cx);
        let title = notes.title.clone();
        let note = notes.note.clone();
        let code = notes.code.clone();
        let board = notes.board.clone();
        match event[0].as_str().unwrap() {
            "key" => {
                w.dispatch_event(
                    PlatformInput::KeyDown(KeyDownEvent {
                        keystroke: Keystroke::parse_with_os(
                            event[1].as_str().unwrap(),
                            OperatingSystem::Linux,
                        )
                        .unwrap(),
                        is_held: false,
                        prefer_character_input: false,
                    }),
                    cx,
                );
            }
            "mark" => title.update(cx, |field, cx| {
                field.replace_and_mark_text_in_range(None, "日", Some(1..1), w, cx)
            }),
            "commit" => title.update(cx, |field, cx| {
                field.replace_text_in_range(None, "山道", w, cx)
            }),
            "reset" => title.update(cx, |field, cx| field.set_text("New", cx)),
            "replace" => note.update(cx, |doc, cx| doc.replace_selection("Continue", cx)),
            "undo" => note.update(cx, |doc, cx| doc.undo(cx)),
            "longer" => note.update(cx, |doc, cx| {
                doc.set_text("One\nTwo\nThree\nFour\nFive\nSix\nSeven\nEight\nNine", cx);
                doc.select_utf16(0..0, cx);
            }),
            "visible" | "edge" | "rest" => note.update(cx, |doc, cx| {
                if event[0] == "visible" {
                    assert_eq!(doc.selection_utf16(), 0..0, "scroll moved the caret");
                }
                assert_eq!(
                    doc.character_index_for_point(point(px(32.), px(146.)), w, cx),
                    Some(event[1].as_u64().unwrap() as usize)
                );
            }),
            _ => {
                if let Some((surface, event)) = self.contacts.sample(&self.sequence, step) {
                    assert_eq!(surface, 1);
                    w.dispatch_event(PlatformInput::Touch(event), cx);
                }
            }
        }
        let search = self.search.read(cx);
        let actual = if search.focus_handle(cx).is_focused(w) {
            let range = search.selection_utf16();
            format!("search {} {}", range.start, range.end)
        } else {
            self.notes.read(cx).selection(w, cx)
        };
        assert_eq!(actual, sample[1].as_str().unwrap(), "step {step} {event}");
        let mark = title.update(cx, |field, cx| field.marked_text_range(w, cx));
        if sample[2] == "marked" {
            assert_eq!(mark, Some(0..1));
            assert_eq!(title.read(cx).text(), "日 trail");
        } else {
            assert!(mark.is_none());
        }
        if event[0] == "commit" {
            assert_eq!(title.read(cx).text(), "山道 trail");
        }
        if event[0] == "replace" {
            assert_eq!(note.read(cx).text(), "North shore\nContinue");
        }
        if event[0] == "undo" {
            assert_eq!(
                note.read(cx).text(),
                "North shore\nVisible at dawn\nReturn by noon"
            );
        }
        assert_eq!(board.text().as_deref(), Some("untouched"));
        assert_eq!(code.read(cx).len_utf16(), 5);
        self.trace.push(json!([event, actual, mark.is_some()]));
        w.refresh();
        if self
            .sequence
            .get(step + 1)
            .is_some_and(|s| matches!(s[0][0].as_str(), Some("hold" | "edge" | "rest")))
        {
            return self.hold(Instant::now() + Duration::from_millis(650), w, cx);
        }
        w.on_next_frame(move |w, _| w.on_next_frame(move |w, cx| self.advance(w, cx)));
    }
}

pub fn open(cx: &mut App, steps: &str) {
    let mut sequence: Vec<Value> = serde_json::from_str(steps).unwrap();
    let shared = sequence.len();
    // A key or an input method takes precedence even while a finger is down.
    sequence.extend(
        json!([
            [["key", "shift-left"], "route 10 11"],
            [["down", 36, 276], "route 10 11"],
            [["hold", 36, 276], "code 0 5"],
            [["key", "ctrl-c"], "code 0 5"],
            [["key", "ctrl-x"], "code 0 5"],
            [["up", 36, 276], "code 0 5"],
            [["down", 38, 84], "code 0 5"],
            [["hold", 38, 84], "title 0 5"],
            [["mark"], "title 1 1", "marked"],
            [["move", 340, 84], "title 1 1", "marked"],
            [["cancel", 340, 84], "title 1 1", "marked"],
            [["down", 340, 84], "title 1 1", "marked"],
            [["up", 340, 84], "title 1 1", "marked"],
            [["down", 340, 84], "title 1 1", "marked"],
            [["hold", 340, 84], "title 1 1", "marked"],
            [["up", 340, 84], "title 1 1", "marked"],
            [["commit"], "title 2 2"],
            [["down", 340, 84], "title 2 2"],
            [["hold", 340, 84], "title 3 8"],
            [["key", "left"], "title 3 3"],
            [["move", 25, 84], "title 3 3"],
            [["up", 25, 84], "title 3 3"],
            [["down", 340, 84], "title 3 3"],
            [["hold", 340, 84], "title 3 8"],
            [["reset"], "title 3 3"],
            [["cancel", 340, 84], "title 3 3"],
            [["down", 42, 166], "title 3 3"],
            [["hold", 42, 166], "route 12 19"],
            [["move", 340, 186], "route 12 42"],
            [["up", 340, 186], "route 12 42"],
            [["replace"], "route 20 20"],
            [["undo"], "route 12 42"],
            [["down", 44, 338], "route 12 42"],
            [["hold", 44, 338], "search 0 5"],
            [["move", 216, 338], "search 0 11"],
            [["up", 216, 338], "search 0 11"],
            [["key", "right"], "search 11 11"],
            [["down", 44, 338], "search 11 11"],
            [["key", "left"], "search 10 10"],
            [["hold", 44, 338], "search 10 10"],
            [["up", 44, 338], "search 10 10"],
            [["longer"], "search 10 10"],
            [["visible", 0], "search 10 10"],
            [["down", 42, 197], "search 10 10"],
            [["move", 42, 157], "search 10 10"],
            [["up", 42, 157], "search 10 10"],
            [["visible", 8], "search 10 10"],
            [["down", 42, 146], "search 10 10"],
            [["hold", 42, 146], "route 8 13"],
            [["up", 42, 146], "route 8 13"],
        ])
        .as_array()
        .unwrap()
        .clone(),
    );
    sequence.extend(
        json!([
            // Hold the end handle beyond the field without repeated moves.
            // Reverse past the fixed byte, then roll back the range and scroll.
            [["down", 69, 158], "route 8 13"],
            [["move", 340, 260], "route 8 33"],
            [["edge", 24], "route 8 44"],
            [["move", 22, 84], "route 8 19"],
            [["edge", 0], "route 0 8"],
            [["down", 130, 166, 2], "route 8 13"],
            [["up", 130, 166, 2], "route 8 13"],
            [["up", 22, 84], "route 8 13"],
            [["rest", 8], "route 8 13"],
            // The original long press can also scroll. On release the
            // selection and visible rows must stay put.
            [["down", 42, 166], "route 8 13"],
            [["hold", 42, 166], "route 14 18"],
            [["move", 340, 260], "route 14 33"],
            [["edge", 24], "route 14 44"],
            [["up", 340, 260], "route 14 44"],
            [["rest", 24], "route 14 44"],
            // A programmatic change while a frame is pending must win.
            [["down", 64, 222], "route 14 44"],
            [["move", 22, 84], "route 14 19"],
            [["longer"], "route 0 0"],
            [["cancel", 22, 84], "route 0 0"],
            [["rest", 0], "route 0 0"]
        ])
        .as_array()
        .unwrap()
        .clone(),
    );
    cx.open_window(WindowOptions::default(), move |w, cx| {
        let notes = cx.new(|cx| {
            let mut n = Notes::new(w, cx, true);
            n.report = false;
            n.board.set_text(Some("untouched".to_owned()));
            n
        });
        let search = cx.new(|cx| {
            let mut search = GlassSearch::new("Search trails", w, cx);
            search.set_query("River trail", cx);
            search
        });
        let replay = Replay {
            notes: notes.clone(),
            search: search.clone(),
            contacts: Stream::new(w),
            sequence,
            shared,
            trace: Vec::new(),
        };
        w.on_next_frame(move |w, _| w.on_next_frame(move |w, cx| replay.advance(w, cx)));
        cx.new(|_| Demo { notes, search })
    })
    .detach_and_log_err(cx);
    cx.activate(true);
}

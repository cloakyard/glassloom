//! The cross-platform contact recording, then interleave live keyboard and
//! input-method changes. Only offsets and focus are included in the trace.
#[path = "../../../../crates/glassloom/examples/touch_edit/scene.rs"]
mod scene;

use super::Stream;
use glassloom::{GlassSearch, gpui::*};
#[path = "edit/geometry.rs"]
mod geometry;
use scene::Notes;
use serde_json::{Value, json};
use std::time::Duration;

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
            "lift" => {
                let (surface, sample) = self.contacts.up(1).unwrap();
                assert_eq!(surface, 1);
                w.dispatch_event(PlatformInput::Touch(sample), cx);
            }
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
            "tap" | "caret" if event[1] == "title" => {
                geometry::seam(&title, &mut self.contacts, event, w, cx)
            }
            "tap" | "caret" => geometry::seam(&note, &mut self.contacts, event, w, cx),
            "deleted" => {
                assert_eq!(title.read(cx).text(), "A בג B");
            }
            "restored" => {
                assert_eq!(title.read(cx).text(), "A אבג B");
            }
            "mixed" => {
                self.search
                    .update(cx, |search, cx| search.set_query("אבג", cx));
                title.update(cx, |field, cx| field.set_text("A אבג B", cx));
                note.update(cx, |doc, cx| {
                    doc.set_text("A אבג B\nאבג\nA אבג B", cx);
                    doc.select_utf16(0..0, cx);
                });
            }
            "runs" => {
                title.update(cx, |field, cx| geometry::check_run(field, 84., w, cx));
                note.update(cx, |field, cx| geometry::check_run(field, 146., w, cx));
            }
            "wrap" => note.update(cx, |doc, cx| {
                doc.set_text(&format!("North {}", "ridge ".repeat(18)), cx);
                doc.select_utf16(0..0, cx);
            }),
            "side" => note.update(cx, |doc, cx| {
                geometry::check_wrap(doc, event[1].as_u64().unwrap(), w, cx)
            }),
            "wide" => title.update(cx, |field, cx| {
                field.set_text(&format!("Cafe\u{301} {}shore", "Wi ".repeat(23)), cx);
            }),
            "line" => title.update(cx, |field, cx| {
                let index = event[1].as_u64().unwrap() as usize;
                let viewport = Bounds::new(point(px(26.), px(74.)), size(px(344.), px(19.)));
                let bounds = field
                    .bounds_for_range(index..index, viewport, w, cx)
                    .unwrap();
                let probe = if index == 0 { px(27.) } else { px(368.) };
                assert!(
                    (bounds.left() - probe).abs() <= px(4.),
                    "caret {index} at {bounds:?}"
                );
                assert_eq!(
                    field.character_index_for_point(point(probe, px(84.)), w, cx),
                    Some(index)
                );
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
        if sample[1] == "break" || sample[1] == "through" {
            note.update(cx, |doc, cx| {
                let cut = geometry::wrap_offset(doc, w, cx);
                let start = if sample[1] == "break" { cut } else { 0 };
                assert_eq!(
                    actual,
                    format!("route {start} {cut}"),
                    "step {step} {event}"
                );
            });
        } else if sample[1] == "partial" {
            // A finger well outside the clip still hits the visible text.
            // Font advances can vary, so assert the intermediate range rather
            // than hardcoding the particular character at the clipping edge.
            let range = title.read(cx).selection_utf16();
            assert!(title.read(cx).focus_handle(cx).is_focused(w));
            assert_eq!(range.start, 0);
            assert!(
                (6..80).contains(&range.end),
                "step {step} {event} {range:?}"
            );
        } else {
            assert_eq!(actual, sample[1].as_str().unwrap(), "step {step} {event}");
        }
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
        let next = self.sequence.get(step + 1).and_then(|s| s[0][0].as_str());
        // A slow software frame can exceed the long-press deadline. Only
        // explicit holds should wait after contact. Keep a tap, initial
        // motion or keyboard interruption in the same dispatch turn.
        let immediate = event[0] == "down" && matches!(next, Some("up" | "move" | "key"));
        if immediate || next == Some("lift") {
            // A final move and lift also precede the first scroll frame.
            return self.advance(w, cx);
        }
        if matches!(next, Some("hold" | "edge" | "rest" | "line")) {
            // Leave the window idle. Polling with refresh() here would mask
            // a missing frame request in the editor's own scroll clock.
            let delay = if matches!(next, Some("edge" | "line")) {
                1200
            } else {
                650
            };
            w.spawn(cx, async move |cx| {
                cx.background_executor()
                    .timer(Duration::from_millis(delay))
                    .await;
                cx.update(|w, cx| self.advance(w, cx)).unwrap();
            })
            .detach();
            return;
        }
        w.refresh();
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
            [["rest", 0], "route 0 0"],
            [["down", 42, 146], "route 0 0"],
            [["hold", 42, 146], "route 0 3"],
            [["up", 42, 146], "route 0 3"],
            [["down", 59, 158], "route 0 3"],
            [["move", 340, 260], "route 0 23"],
            [["lift"], "route 0 23"],
            [["rest", 0], "route 0 23"],
            // Search uses the same handles. Password text stays indivisible
            // even if a new drag begins exactly where a handle would be.
            [["down", 44, 338], "route 0 23"],
            [["hold", 44, 338], "search 0 5"],
            [["up", 44, 338], "search 0 5"],
            [["down", 71, 348], "search 0 5"],
            [["move", 208, 348], "search 0 11"],
            [["up", 208, 348], "search 0 11"],
            [["down", 40, 335], "search 0 11"],
            [["move", 208, 335], "search 11 11"],
            [["cancel", 208, 335], "search 0 11"],
            [["down", 36, 276], "search 0 11"],
            [["hold", 36, 276], "code 0 5"],
            [["up", 36, 276], "code 0 5"],
            [["down", 29, 268], "code 0 5"],
            [["move", 96, 268], "code 0 5"],
            [["up", 96, 268], "code 0 5"],
            [["down", 340, 276], "code 0 5"],
            [["up", 340, 276], "code 5 5"]
        ])
        .as_array()
        .unwrap()
        .clone(),
    );
    sequence.extend(
        json!([
            [["down", 340, 84], "code 5 5"],
            [["up", 340, 84], "title 3 3"],
            [["wide"], "title 80 80"],
            [["key", "home"], "title 0 0"],
            [["down", 38, 84], "title 0 0"],
            [["hold", 38, 84], "title 0 5"],
            [["up", 38, 84], "title 0 5"],
            [["down", 60, 92], "title 0 5"],
            [["move", 780, 92], "partial"],
            [["line", 80], "title 0 80"],
            [["move", -50, 92], "partial"],
            [["line", 0], "title 0 0"],
            [["move", 780, 92], "partial"],
            [["line", 80], "title 0 80"],
            [["down", 200, 84, 2], "title 0 5"],
            [["up", 200, 84, 2], "title 0 5"],
            [["up", 780, 92], "title 0 5"],
            [["line", 0], "title 0 5"],
            [["down", 60, 92], "title 0 5"],
            [["move", 780, 92], "partial"],
            [["line", 80], "title 0 80"],
            [["up", 780, 92], "title 0 80"],
            [["line", 80], "title 0 80"],
            [["key", "left"], "title 0 0"],
            [["line", 0], "title 0 0"]
        ])
        .as_array()
        .unwrap()
        .clone(),
    );
    geometry::append(&mut sequence);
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

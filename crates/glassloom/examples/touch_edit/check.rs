//! Run the same geometry and keyboard checks against each platform shaper.
#[path = "run.rs"]
mod run;
use super::scene::Notes;
use glassloom::{GlassTextEditor, GlassTextField, gpui::*};

pub(super) fn start(view: Entity<Notes>, w: &mut Window, cx: &mut App) {
    // The optional second face exercises installed font lookup and invalidates
    // any assumption that a glyph index identifies a caret across fonts.
    cx.text_system()
        .add_fonts(vec![std::borrow::Cow::Borrowed(include_bytes!(
            "stops.ttf"
        ))])
        .unwrap();
    probe_font(view, false, w, cx);
}

fn probe_font(view: Entity<Notes>, noto: bool, w: &mut Window, cx: &mut App) {
    let name = if noto { "Noto Sans" } else { "Glassloom Stops" };
    view.update(cx, |v, cx| {
        v.test_font = Some(name);
        v.title.update(cx, |field, cx| field.set_text("mffm", cx));
        v.note.update(cx, |doc, cx| doc.set_text("mffim", cx));
        cx.notify();
    });
    after_paint(w, move |w, cx| {
        let title = view.read(cx).title.clone();
        let note = view.read(cx).note.clone();
        let ff = title.update(cx, |field, cx| check_latin(field, 1..3, 84., w, cx));
        let ffi = note.update(cx, |doc, cx| check_latin(doc, 1..4, 146., w, cx));
        // 1000 units/em. Include the final edge to catch disabled substitution.
        let (two, three) = if noto {
            ([301., 688.], [315., 631., 946.])
        } else {
            ([240., 900.], [240., 820., 1200.])
        };
        for (edges, design, size) in [(&ff, &two[..], 13.), (&ffi, &three[..], 14.)] {
            for (x, units) in edges.iter().zip(design) {
                assert!(
                    (x - units * size / 1000.).abs() < 0.01,
                    "{name} at {size}: {edges:?} vs {design:?}"
                );
            }
        }
        println!(
            "ligature-check {}",
            serde_json::json!({"font":name,"field_ff":ff,"note_ffi":ffi})
        );
        if !noto && std::env::var_os("GLASSLOOM_CHECK_NOTO").is_some() {
            probe_font(view, true, w, cx);
        } else {
            view.update(cx, |v, cx| {
                v.test_font = None;
                cx.notify();
            });
            system_font(view, w, cx);
        }
    });
}

fn system_font(view: Entity<Notes>, w: &mut Window, cx: &mut App) {
    let title = view.read(cx).title.clone();
    let note = view.read(cx).note.clone();
    title.update(cx, |field, cx| field.set_text("office", cx));
    note.update(cx, |doc, cx| doc.set_text("éoffice", cx));
    after_paint(w, move |w, cx| {
        title.update(cx, |field, cx| check_latin(field, 1..4, 84., w, cx));
        note.update(cx, |doc, cx| check_latin(doc, 2..5, 146., w, cx));
        mixed(title, note, w, cx);
    });
}

// Depending on the font, "ffi" may be one glyph, two, or three. Every
// source letter still has two distinct, reachable caret edges.
fn check_latin<T: EntityInputHandler + 'static>(
    field: &mut T,
    letters: std::ops::Range<usize>,
    y: f32,
    w: &mut Window,
    cx: &mut Context<T>,
) -> Vec<f64> {
    let viewport = Bounds::new(point(px(20.), px(y - 12.)), size(px(356.), px(24.)));
    let word = field
        .bounds_for_range(letters.clone(), viewport, w, cx)
        .unwrap();
    let mut edge = word.left();
    let mut edges = Vec::new();
    for i in letters {
        let rect = field.bounds_for_range(i..i + 1, viewport, w, cx).unwrap();
        assert!(
            rect.size.width > px(0.) && (rect.left() - edge).abs() < px(0.01),
            "Latin letter {i}: {rect:?} in {word:?}"
        );
        for (part, expected) in [(0.2, i), (0.8, i + 1)] {
            let at = point(rect.left() + rect.size.width * part, px(y));
            assert_eq!(
                field.character_index_for_point(at, w, cx),
                Some(expected),
                "Latin letter {i} at {at:?} in {rect:?}"
            );
        }
        edge = rect.right();
        let caret = field
            .bounds_for_range(i + 1..i + 1, viewport, w, cx)
            .unwrap();
        assert!(
            (edge - caret.left()).abs() < px(0.01),
            "letter {i}: {edge:?} vs {caret:?}"
        );
        edges.push((f64::from(f32::from(edge - word.left())) * 1000.).round() / 1000.);
    }
    assert!((edge - word.right()).abs() < px(0.01));
    edges
}

fn mixed(
    title: Entity<GlassTextField>,
    note: Entity<GlassTextEditor>,
    w: &mut Window,
    cx: &mut App,
) {
    title.update(cx, |field, cx| field.set_text("A אבג B", cx));
    note.update(cx, |doc, cx| doc.set_text("A אבג B", cx));
    let check = Check {
        title,
        note,
        xs: Vec::new(),
        rows: Vec::new(),
    };
    after_paint(w, move |w, cx| {
        let word = check
            .title
            .update(cx, |field, cx| run::check_run(field, 84., w, cx));
        check
            .note
            .update(cx, |doc, cx| run::check_run(doc, 146., w, cx));
        click(w, cx, word.right() - px(1.), 84.);
        check.arrows(w, cx);
    });
}

fn after_paint(w: &mut Window, callback: impl FnOnce(&mut Window, &mut App) + 'static) {
    w.refresh();
    w.on_next_frame(move |w, _| {
        w.refresh();
        w.on_next_frame(callback);
    });
}

fn click(w: &mut Window, cx: &mut App, x: Pixels, y: f32) {
    let position = point(x, px(y));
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

fn viewport() -> Bounds<Pixels> {
    // Deliberately wider than the clip. Clamping an overflowing line to
    // the actual viewport could make a broken wrap look like a good one.
    Bounds::new(point(px(0.), px(0.)), size(px(2000.), px(320.)))
}

struct Check {
    title: Entity<GlassTextField>,
    note: Entity<GlassTextEditor>,
    xs: Vec<f32>,
    rows: Vec<usize>,
}

const OFFSETS: [usize; 7] = [2, 3, 4, 5, 4, 3, 2];

impl Check {
    fn arrows(mut self, w: &mut Window, cx: &mut App) {
        let n = self.xs.len();
        let i = OFFSETS[n];
        let x = self.title.update(cx, |field, cx| {
            assert_eq!(field.selection_utf16(), i..i, "arrow {n}");
            field
                .bounds_for_range(i..i, viewport(), w, cx)
                .unwrap()
                .left()
        });
        self.xs.push(f32::from(x));
        if n > 0 {
            assert!(
                if n <= 3 {
                    self.xs[n] < self.xs[n - 1]
                } else {
                    self.xs[n] > self.xs[n - 1]
                },
                "{:?}",
                self.xs
            );
        }
        if n + 1 < OFFSETS.len() {
            let key = if n < 3 { "left" } else { "right" };
            assert!(w.dispatch_keystroke(Keystroke::parse(key).unwrap(), cx));
            after_paint(w, move |w, cx| self.arrows(w, cx));
            return;
        }
        assert!((self.xs[0] - self.xs[n]).abs() < 0.5);
        self.title
            .update(cx, |field, cx| field.set_text("אבג  ", cx));
        self.note.update(cx, |doc, cx| {
            doc.set_text(&"אבג ".repeat(30), cx);
            doc.select_utf16(0..0, cx);
        });
        after_paint(w, move |w, cx| self.wrapped(w, cx));
    }

    fn wrapped(mut self, w: &mut Window, cx: &mut App) {
        self.title.update(cx, |field, cx| {
            // A field has no soft breaks. The last letter and both
            // trailing spaces must still have separate selectable cells.
            let mut previous: Option<Pixels> = None;
            for i in 2..5 {
                let rect = field.bounds_for_range(i..i + 1, viewport(), w, cx).unwrap();
                assert!(rect.size.width > px(1.), "RTL cell {i} at {rect:?}");
                if let Some(left) = previous {
                    assert!((rect.right() - left).abs() < px(0.5), "gap at {i}");
                }
                previous = Some(rect.left());
                for (part, expected) in [(0.2, i + 1), (0.8, i)] {
                    let p = point(rect.left() + rect.size.width * part, px(84.));
                    assert_eq!(field.character_index_for_point(p, w, cx), Some(expected));
                }
            }
        });
        self.note.update(cx, |doc, cx| {
            let mut start = 0;
            for n in 0..4 {
                let y = px(146. + 20. * n as f32);
                let mut hit = |x| {
                    doc.character_index_for_point(point(px(x), y), w, cx)
                        .unwrap()
                };
                let (right, left) = (hit(370.), hit(25.));
                assert_eq!(right, start, "row {n} right edge");
                #[cfg(not(gpui_accesskit))]
                assert_eq!(
                    doc.first_rect_range(start..120, cx),
                    start..left,
                    "first rectangle must stop at the same soft break as hit testing"
                );
                // At a soft break the space itself must remain selectable,
                // even when the platform hangs trailing whitespace.
                let space = doc
                    .bounds_for_range(left.saturating_sub(1)..left, viewport(), w, cx)
                    .unwrap();
                assert!(
                    left > start && left % 4 == 0 && space.size.width > px(1.),
                    "row {n} ends at {left}, last character {space:?}, next {:?}",
                    doc.bounds_for_range(left..left + 1, viewport(), w, cx)
                );
                let rect = doc
                    .bounds_for_range(start..left, viewport(), w, cx)
                    .unwrap();
                assert!(
                    rect.right() <= px(365.) && rect.size.width > px(1.),
                    "row {n} overflows {rect:?}"
                );
                assert!(
                    (rect.origin.y - (y - px(10.))).abs() < px(1.),
                    "row {n} at {rect:?}"
                );
                self.rows.push(left);
                start = left;
                if left == doc.len_utf16() {
                    break;
                }
            }
            assert_eq!(start, 120, "missing text after {:?}", self.rows);
            assert!(self.rows.len() >= 2);
        });
        click(w, cx, px(32.), 146.);
        self.cross(0, w, cx);
    }

    fn cross(self, n: usize, w: &mut Window, cx: &mut App) {
        let i = self.rows[0];
        self.note.update(cx, |doc, cx| {
            assert_eq!(doc.selection_utf16(), i..i);
            let caret = doc.bounds_for_range(i..i, viewport(), w, cx).unwrap();
            let row = if n == 1 { 156. } else { 136. };
            assert!(
                (caret.top() - px(row)).abs() < px(1.),
                "cross {n} {caret:?}"
            );
            let next = doc.bounds_for_range(i..i + 1, viewport(), w, cx).unwrap();
            assert!((next.top() - px(156.)).abs() < px(1.));
        });
        if n < 2 {
            let key = if n == 0 { "left" } else { "right" };
            assert!(w.dispatch_keystroke(Keystroke::parse(key).unwrap(), cx));
            after_paint(w, move |w, cx| self.cross(n + 1, w, cx));
            return;
        }
        self.more(w, cx);
    }
}

#[path = "continuation.rs"]
mod continuation;

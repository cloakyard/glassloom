//! Continue after measuring the number of Hebrew words that fit on this device.
use super::*;
use serde_json::json;

fn key(w: &mut Window, cx: &mut App, name: &'static str) {
    assert!(w.dispatch_keystroke(Keystroke::parse(name).unwrap(), cx));
}

impl Check {
    pub(super) fn more(self, w: &mut Window, cx: &mut App) {
        self.title
            .update(cx, |field, cx| field.set_text("ل\u{64e}ا", cx));
        self.note.update(cx, |doc, cx| {
            doc.set_text(
                &format!("{}ABCDEFG אבג", "אבג ".repeat(self.rows[0] / 4)),
                cx,
            );
            doc.select_utf16(0..0, cx);
        });
        after_paint(w, move |w, cx| self.arabic(w, cx));
    }

    fn arabic(self, w: &mut Window, cx: &mut App) {
        // Lam with fatha and alef can share a glyph. The mark must not
        // acquire a caret stop even when it gets its own positioned glyph.
        self.title.update(cx, |field, cx| {
            let lam = field.bounds_for_range(0..2, viewport(), w, cx).unwrap();
            let alef = field.bounds_for_range(2..3, viewport(), w, cx).unwrap();
            assert!(
                (alef.right() - lam.left()).abs() < px(0.5),
                "{lam:?} {alef:?}"
            );
            for (rect, start, end) in [(lam, 0, 2), (alef, 2, 3)] {
                for (part, i) in [(0.8, start), (0.2, end)] {
                    let p = point(rect.left() + rect.size.width * part, px(84.));
                    assert_eq!(
                        field.character_index_for_point(p, w, cx),
                        Some(i),
                        "Arabic at {p:?}"
                    );
                }
            }
        });
        click(w, cx, px(210.), 84.);
        assert_eq!(self.title.read(cx).selection_utf16(), 0..0);
        key(w, cx, "left");
        assert_eq!(self.title.read(cx).selection_utf16(), 2..2);
        key(w, cx, "backspace");
        assert_eq!(self.title.read(cx).text(), "ا");
        key(
            w,
            cx,
            if cfg!(target_os = "macos") {
                "cmd-z"
            } else {
                "ctrl-z"
            },
        );
        assert_eq!(self.title.read(cx).text(), "ل\u{64e}ا");
        assert_eq!(self.title.read(cx).selection_utf16(), 0..2);
        let cut = self.rows[0];
        self.note.update(cx, |doc, cx| {
            assert_eq!(doc.len_utf16(), cut + 11);
            let latin = doc
                .bounds_for_range(cut..cut + 7, viewport(), w, cx)
                .unwrap();
            let hebrew = doc
                .bounds_for_range(cut + 8..cut + 11, viewport(), w, cx)
                .unwrap();
            assert!(
                (latin.top() - px(156.)).abs() < px(1.) && hebrew.right() < latin.left(),
                "continued paragraph {latin:?} {hebrew:?}"
            );
            assert_eq!(
                doc.character_index_for_point(point(latin.right() - px(1.), px(166.)), w, cx),
                Some(cut + 7)
            );
        });
        click(w, cx, px(32.), 146.);
        assert_eq!(self.note.read(cx).selection_utf16(), cut..cut);
        key(w, cx, "left");
        after_paint(w, move |w, cx| self.mixed(0, w, cx));
    }

    fn mixed(self, n: usize, w: &mut Window, cx: &mut App) {
        let cut = self.rows[0];
        let i = cut + [7, 6, 7, 0][n];
        self.note.update(cx, |doc, cx| {
            assert_eq!(
                doc.selection_utf16(),
                i..i,
                "entering a Latin run, step {n}"
            );
            let caret = doc.bounds_for_range(i..i, viewport(), w, cx).unwrap();
            if n == 3 {
                assert!((caret.top() - px(136.)).abs() < px(1.));
            } else {
                let letter = doc
                    .bounds_for_range(cut + 6..cut + 7, viewport(), w, cx)
                    .unwrap();
                let edge = if n == 1 {
                    letter.left()
                } else {
                    letter.right()
                };
                assert!((caret.left() - edge).abs() < px(0.5));
            }
        });
        if n < 3 {
            key(w, cx, ["left", "right", "right"][n]);
            after_paint(w, move |w, cx| self.mixed(n + 1, w, cx));
            return;
        }
        self.note.update(cx, |doc, cx| {
            doc.set_text(&"א\u{5b7}".repeat(89), cx);
            doc.select_utf16(0..0, cx);
        });
        after_paint(w, move |w, cx| self.unbroken(w, cx));
    }

    fn unbroken(self, w: &mut Window, cx: &mut App) {
        let ends = self.note.update(cx, |doc, cx| {
            let mut ends = Vec::new();
            let mut start = 0;
            for n in 0..4 {
                let y = px(146. + n as f32 * 20.);
                let end = doc
                    .character_index_for_point(point(px(25.), y), w, cx)
                    .unwrap();
                let first = doc
                    .character_index_for_point(point(px(370.), y), w, cx)
                    .unwrap();
                assert_eq!(first, start);
                assert!(
                    end > start && end % 2 == 0,
                    "break inside a combining sequence at {end}"
                );
                let rect = doc.bounds_for_range(start..end, viewport(), w, cx).unwrap();
                assert!(rect.right() <= px(365.), "overflow {rect:?}");
                ends.push(end);
                start = end;
                if end == 178 {
                    break;
                }
            }
            assert_eq!(start, 178);
            ends
        });
        println!(
            "text-check {}",
            json!({"platform":std::env::consts::OS,"scale":w.scale_factor(),
            "offsets":OFFSETS,"caret_x":self.xs,"row_ends":self.rows,"unbroken_ends":ends})
        );
        cx.quit();
    }
}

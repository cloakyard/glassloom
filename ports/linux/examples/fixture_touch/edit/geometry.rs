//! Compare GPUI's UTF-16 input handler with the rendered line and real contacts.
//! Font metrics differ across backends, so derive the soft break from both rows.
use glassloom::{GlassTextEditor, gpui::*};
use serde_json::{Value, json};

pub(super) fn check_run<T: EntityInputHandler + 'static>(
    field: &mut T,
    y: f32,
    w: &mut Window,
    cx: &mut Context<T>,
) {
    let viewport = Bounds::new(point(px(20.), px(y - 12.)), size(px(356.), px(24.)));
    let mut bounds = |range| field.bounds_for_range(range, viewport, w, cx).unwrap();
    let word = bounds(2..5);
    let letters = [bounds(2..3), bounds(3..4), bounds(4..5)];
    assert!(
        letters[0].left() > letters[1].left() && letters[1].left() > letters[2].left(),
        "Hebrew letters should go right to left {letters:?}"
    );
    assert_eq!(word.left(), letters[2].left());
    assert_eq!(word.right(), letters[0].right());
    for (i, rect) in letters.into_iter().enumerate() {
        for (part, expected) in [(0.2, 3 + i), (0.8, 2 + i)] {
            let at = point(rect.left() + rect.size.width * part, px(y));
            assert_eq!(
                field.character_index_for_point(at, w, cx),
                Some(expected),
                "letter {i} at {at:?}"
            );
        }
    }
}

// The same UTF-16 offset is reachable on either side of the Hebrew run.
// Probe one point inside the adjacent glyph. Read the caret back on the
// next frame so a correct model with a misplaced caret still fails.
pub(super) fn seam<T: EntityInputHandler>(
    owner: &Entity<T>,
    contacts: &mut super::Stream,
    event: &Value,
    w: &mut Window,
    cx: &mut App,
) {
    let y = if event[1] == "title" { 84. } else { 146. };
    let index = event[2].as_u64().unwrap() as usize;
    let right = event[3] == "right";
    let viewport = Bounds::new(point(px(20.), px(y - 12.)), size(px(356.), px(24.)));
    let x = owner.update(cx, |field, cx| {
        let word = field.bounds_for_range(2..5, viewport, w, cx).unwrap();
        let x = if right { word.right() } else { word.left() };
        if event[0] == "caret" {
            let caret = field
                .bounds_for_range(index..index, viewport, w, cx)
                .unwrap();
            assert!(
                (caret.left() - x).abs() < px(0.5),
                "{event}: expected {x:?}, found {caret:?}"
            );
        }
        x
    });
    if event[0] == "tap" {
        let probe = f64::from(f32::from(x)) + if index == 2 { -1. } else { 1. };
        let (_, down) = contacts.down(1, 1, probe, y.into()).unwrap();
        w.dispatch_event(PlatformInput::Touch(down), cx);
        let (_, up) = contacts.up(1).unwrap();
        w.dispatch_event(PlatformInput::Touch(up), cx);
    }
}

pub(super) fn wrap_offset(
    doc: &mut GlassTextEditor,
    w: &mut Window,
    cx: &mut Context<GlassTextEditor>,
) -> usize {
    let mut index = |x, y| {
        doc.character_index_for_point(point(px(x), px(y)), w, cx)
            .unwrap()
    };
    let end = index(368., 146.);
    let start = index(26., 166.);
    assert_eq!(end, start, "both sides of a soft break must share a byte");
    assert!(end > 6 && end < doc.len_utf16());
    end
}

pub(super) fn check_wrap(
    doc: &mut GlassTextEditor,
    side: u64,
    w: &mut Window,
    cx: &mut Context<GlassTextEditor>,
) {
    let cut = wrap_offset(doc, w, cx);
    let viewport = Bounds::new(point(px(31.), px(136.)), size(px(334.), px(88.)));
    let caret = doc.bounds_for_range(cut..cut, viewport, w, cx).unwrap();
    assert!(
        (caret.top() - px(136. + 20. * side as f32)).abs() <= px(1.),
        "caret {caret:?}"
    );
    let next = doc.bounds_for_range(cut..cut + 1, viewport, w, cx).unwrap();
    assert!(
        (next.top() - px(156.)).abs() <= px(1.) && next.size.width > px(1.),
        "first glyph after wrap {next:?}"
    );
    if side == 0 {
        assert!(caret.left() > px(240.));
    } else {
        assert!(caret.left() < px(40.));
    }
}

pub(super) fn append(sequence: &mut Vec<Value>) {
    sequence.extend(
        json!([
            [["mixed"], "title 7 7"],
            [["runs"], "title 7 7"],
            [["down", 48, 84], "title 7 7"],
            [["hold", 48, 84], "title 2 5"],
            [["up", 48, 84], "title 2 5"],
            // The start of the selected word is the right-hand handle.
            [["down", 58, 76], "title 2 5"],
            [["move", 340, 76], "title 5 7"],
            [["cancel", 340, 76], "title 2 5"],
            [["down", 38, 92], "title 2 5"],
            [["move", 340, 92], "title 2 7"],
            [["up", 340, 92], "title 2 7"],
            [["down", 340, 166], "title 2 7"],
            [["up", 340, 166], "route 8 8"],
            [["down", 22, 166], "route 8 8"],
            [["up", 22, 166], "route 11 11"],
            [["down", 42, 166], "route 11 11"],
            [["hold", 42, 166], "route 8 11"],
            [["up", 42, 166], "route 8 11"],
            [["tap", "title", 2, "left"], "title 2 2"],
            [["caret", "title", 2, "left"], "title 2 2"],
            [["down", 48, 84], "title 2 2"],
            [["hold", 48, 84], "title 2 5"],
            [["cancel", 48, 84], "title 2 2"],
            [["caret", "title", 2, "left"], "title 2 2"],
            [["tap", "title", 2, "right"], "title 2 2"],
            [["caret", "title", 2, "right"], "title 2 2"],
            [["key", "left"], "title 3 3"],
            [["key", "left"], "title 4 4"],
            [["key", "left"], "title 5 5"],
            [["caret", "title", 5, "left"], "title 5 5"],
            [["key", "right"], "title 4 4"],
            [["key", "right"], "title 3 3"],
            [["key", "right"], "title 2 2"],
            [["caret", "title", 2, "right"], "title 2 2"],
            [["key", "right"], "title 6 6"],
            [["key", "left"], "title 5 5"],
            [["caret", "title", 5, "right"], "title 5 5"],
            [["key", "left"], "title 3 3"],
            [["key", "backspace"], "title 2 2"],
            [["deleted"], "title 2 2"],
            [["key", "ctrl-z"], "title 2 3"],
            [["restored"], "title 2 3"],
            [["key", "left"], "title 3 3"],
            [["key", "right"], "title 2 2"]
        ])
        .as_array()
        .unwrap()
        .clone(),
    );
    sequence.extend(
        json!([
            // A touch in a right-to-left search starts at the right edge.
            [["down", 208, 338], "title 2 2"],
            [["up", 208, 338], "search 0 0"],
            [["key", "left"], "search 1 1"],
            [["key", "left"], "search 2 2"],
            [["key", "right"], "search 1 1"],
            [["key", "shift-right"], "search 1 2"],
            [["key", "right"], "search 1 1"],
            [["tap", "route", 5, "left"], "route 5 5"],
            [["caret", "route", 5, "left"], "route 5 5"],
            [["tap", "route", 5, "right"], "route 5 5"],
            [["caret", "route", 5, "right"], "route 5 5"],
            // Carry the chosen column across the shorter middle row.
            [["key", "down"], "route 8 8"],
            [["key", "down"], "route 17 17"],
            [["key", "up"], "route 8 8"],
            [["key", "up"], "route 5 5"],
            [["caret", "route", 5, "right"], "route 5 5"],
            [["key", "down"], "route 8 8"],
            [["key", "left"], "route 9 9"],
            [["key", "left"], "route 10 10"],
            [["key", "left"], "route 11 11"],
            [["key", "left"], "route 12 12"],
            [["key", "left"], "route 11 11"],
            [["key", "right"], "route 10 10"],
            [["wrap"], "route 0 0"],
            [["down", 368, 146], "route 0 0"],
            [["up", 368, 146], "break"],
            [["side", 0], "break"],
            [["key", "right"], "break"],
            [["side", 1], "break"],
            [["key", "left"], "break"],
            [["side", 0], "break"],
            [["down", 26, 166], "break"],
            [["up", 26, 166], "break"],
            [["side", 1], "break"],
            [["down", 42, 146], "break"],
            [["hold", 42, 146], "route 0 5"],
            [["move", 368, 146], "through"],
            [["cancel", 368, 146], "break"],
            [["side", 1], "break"]
        ])
        .as_array()
        .unwrap()
        .clone(),
    );
}

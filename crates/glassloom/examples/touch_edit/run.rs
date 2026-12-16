//! Probe each Hebrew letter through the platform text input handler.
use glassloom::gpui::*;

pub(crate) fn check_run<T: EntityInputHandler + 'static>(
    field: &mut T,
    y: f32,
    w: &mut Window,
    cx: &mut Context<T>,
) -> Bounds<Pixels> {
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
    word
}

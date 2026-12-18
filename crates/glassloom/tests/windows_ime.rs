//! Exercise the conversion used by the IMM adapter without an installed IME.
#[path = "../../../ports/windows/renderer/ime.rs"]
mod ime;

use ime::{Edit::*, edits, exclusion, read_utf16};

#[test]
fn commit_then_start_a_second_mark_in_the_same_message() {
    let pending = "🌊東京".to_string();
    let changes = edits(Some("水".into()), Some(pending.clone()), Some(2)).collect::<Vec<_>>();
    assert_eq!(changes, [Commit("水".into()), Mark(pending, Some(2..2))]);
    let done = edits(Some("東京".into()), Some(String::new()), Some(0)).collect::<Vec<_>>();
    assert_eq!(done, [Commit("東京".into())]);
    assert_eq!(edits(None, Some(String::new()), None).next(), Some(Cancel));
}

#[test]
fn missing_cursor_and_imm_errors_do_not_create_a_bogus_selection() {
    for cursor in [None, Some(-1), Some(-2), Some(4)] {
        assert_eq!(
            edits(None, Some("🌊東".into()), cursor).next(),
            Some(Mark("🌊東".into(), None))
        );
    }
    assert_eq!(
        edits(None, Some("東京".into()), Some(0)).next(),
        Some(Mark("東京".into(), Some(0..0)))
    );
}

#[test]
fn a_short_second_read_does_not_append_zeros_or_cancel_the_mark() {
    let text = read_utf16(|buffer| {
        if buffer.is_empty() {
            return 12;
        }
        buffer[..3].copy_from_slice(&[0xd83c, 0xdf0a, 0x4eac]);
        6
    });
    assert_eq!(text.as_deref(), Some("🌊京"));
    for count in [-2, -1, 0, 3, 8] {
        assert_eq!(read_utf16(|b| if b.is_empty() { 4 } else { count }), None);
    }
    assert_eq!(read_utf16(|_| 0), Some(String::new()));
}

#[test]
fn fractional_dpi_excludes_the_whole_caret_line_after_a_wrap() {
    for scale in [1.0, 1.25, 1.5, 2.0] {
        let [x, top, right, bottom] = exclusion(31.25, 156.25, 1., 19., scale);
        assert!(x as f32 <= 31.25 * scale && right as f32 >= 32.25 * scale);
        assert!(top as f32 <= 156.25 * scale && bottom as f32 >= 175.25 * scale);
        assert!((bottom as f32 - 175.25 * scale) < 1.);
        let next = exclusion(77., 176.25, 0., 19., scale);
        assert!(next[1] >= bottom && next[2] > next[0]);
    }
}

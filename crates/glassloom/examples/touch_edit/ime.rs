//! Test fixture for a Windows session without an installed East Asian input method.
//! Only the marked strings are supplied here. The Windows message handler sets
//! the candidate form and handles cancellation, including a duplicate clear.
use super::scene::Notes;
use glassloom::gpui::*;
use windows::Win32::UI::Input::{Ime::*, KeyboardAndMouse::GetActiveWindow};

const LONG: &str = "🌊東京湾 North South West Return";

pub(super) fn step(notes: &Notes, key: &str, w: &mut Window, cx: &mut App) -> bool {
    if key == "f9" {
        report();
        return true;
    }
    if !matches!(key, "f1" | "f2" | "f3" | "f4") {
        return false;
    }
    if notes.title.read(cx).focus_handle(cx).is_focused(w) {
        supply(&notes.title, key, w, cx);
    } else if notes.note.read(cx).focus_handle(cx).is_focused(w) {
        supply(&notes.note, key, w, cx);
    }
    true
}

fn supply<T: EntityInputHandler + 'static>(
    field: &Entity<T>,
    key: &str,
    w: &mut Window,
    cx: &mut App,
) {
    field.update(cx, |field, cx| {
        if key == "f4" {
            field.replace_text_in_range(None, "東京", w, cx);
        } else {
            let text = if key == "f1" { "みず" } else { LONG };
            let pos = if key == "f3" {
                2
            } else {
                text.encode_utf16().count()
            };
            field.replace_and_mark_text_in_range(None, text, Some(pos..pos), w, cx);
        }
    });
}

fn report() {
    // Read IMM on the window's own thread, without changing system settings.
    unsafe {
        let hwnd = GetActiveWindow();
        let context = ImmGetContext(hwnd);
        if context.is_invalid() {
            println!("ime null");
            return;
        }
        let mut panel = CANDIDATEFORM::default();
        let mut mark = COMPOSITIONFORM::default();
        let has_panel = ImmGetCandidateWindow(context, 0, &mut panel).as_bool();
        let has_mark = ImmGetCompositionWindow(context, &mut mark).as_bool();
        let _ = ImmReleaseContext(hwnd, context);
        let area = panel.rcArea;
        let data = serde_json::json!({
            "candidate": has_panel, "composition": has_mark,
            "exclude": panel.dwStyle == CFS_EXCLUDE, "point": mark.dwStyle == CFS_POINT,
            "area": [area.left, area.top, area.right, area.bottom],
            "panel": [panel.ptCurrentPos.x, panel.ptCurrentPos.y],
            "mark": [mark.ptCurrentPos.x, mark.ptCurrentPos.y],
        });
        println!("ime {data}");
    }
}

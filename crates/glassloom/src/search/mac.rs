use super::{Choice, GlassSearch};
use crate::editor::mac::{self, Request, Role};
use gpui::{Context, SharedString, prelude::*};

pub(super) fn element(
    search: &GlassSearch,
    choice: Option<Choice>,
    label: SharedString,
    cx: &Context<GlassSearch>,
) -> impl IntoElement + use<> {
    let owner = cx.weak_entity();
    let expected = label.clone();
    let cursor = search.cursor;
    let (kind, selected) = match choice {
        None => (Role::Search, false),
        Some(Choice::Scope(i)) => (Role::Scope, i == search.scope),
        Some(Choice::Completion(_)) => (Role::Completion, cursor == choice),
    };
    mac::element(
        label,
        kind,
        &search.editor,
        &search.layout,
        search.focus.clone(),
        selected,
        cursor == choice,
        move |request, w, cx| {
            let _ = owner.update(cx, |s, cx| {
                if s.editor.marked.is_some() {
                    return;
                }
                if let Some(item) = choice {
                    if matches!(request, Request::Press) {
                        s.activate(item, &expected, w, cx);
                    } else if matches!(request, Request::Focus) && s.current(item, &expected) {
                        s.cursor = choice;
                        s.present(w, cx);
                    }
                    return;
                }
                s.cursor = None;
                s.present(w, cx);
                match request {
                    Request::Select(range) => s.editor.select(s.editor.bytes(range)),
                    Request::ReplaceSelection(value) => {
                        s.editor.replace_separately(&value);
                        s.refresh(cx);
                    }
                    Request::Replace(value) => {
                        s.editor.replace(Some(0..usize::MAX), &value, false, None);
                        s.refresh(cx);
                    }
                    _ => {}
                }
            });
        },
    )
}

//! A move is a single host request, even when the user edits the
//! destination many times. Drafts are tied to the original snapshot.
use super::*;
use crate::{GlassButton, GlassPopover, GlassText, GlassTextField};
use gpui::{AnyElement, Focusable, Subscription};

gpui::actions!(glassloom, [EditTablePosition]);

pub(super) struct PositionEditor {
    data: GlassTableData,
    state: GlassTableState,
    range: GlassTablePosition,
    panel: GlassPopover,
    field: Entity<GlassTextField>,
    input: FocusHandle,
    cancel: FocusHandle,
    confirm: FocusHandle,
    _observe: Subscription,
}

#[derive(Debug, PartialEq, Eq)]
enum Draft {
    Empty,
    Invalid,
    Unchanged,
    Move(usize),
}

impl GlassTablePosition {
    fn classify(self, text: &str) -> Draft {
        let digits = text.trim();
        if digits.is_empty() {
            return Draft::Empty;
        }
        if !digits.bytes().all(|b| b.is_ascii_digit()) {
            return Draft::Invalid;
        }
        match digits.parse::<usize>() {
            Ok(n) if Some(n) == self.current => Draft::Unchanged,
            Ok(n) if (1..=self.max_start).contains(&n) => Draft::Move(n),
            _ => Draft::Invalid,
        }
    }
}

impl View {
    pub(super) fn open_position(&self, w: &mut Window, cx: &mut App) -> bool {
        let live = self.live.read(cx);
        if !self.position_editor
            || live.drag.is_some()
            || live.editor.is_some()
            || !live
                .state
                .current()
                .is_some_and(|id| live.state.selection().contains(&id))
        {
            return false;
        }
        let Some(range) = self.data.selection_position(&live.state) else {
            return false;
        };
        let state = live.state.clone();
        let opener = live.focus.clone();
        let panel = GlassPopover::new(size(px(300.), px(182.)))
            .label("Move to position")
            .content_backing(0.85);
        let field = cx.new(|cx| {
            let mut field = GlassTextField::new(
                format!("Starting position, 1 to {}", range.max_start),
                w,
                cx,
            )
            .height(px(44.));
            if let Some(pos) = range.current {
                field.set_text(&pos.to_string(), cx);
            }
            field
        });
        let input = field.focus_handle(cx);
        panel.present(&opener, &input, w, cx);
        self.live.update(cx, |live, cx| {
            live.taps.cancel();
            let observe = cx.observe_in(&field, w, |_, _, w, _| w.refresh());
            live.editor = Some(Rc::new(PositionEditor {
                data: self.data.clone(),
                state,
                range,
                panel,
                field,
                input,
                cancel: cx.focus_handle().tab_stop(true),
                confirm: cx.focus_handle().tab_stop(true),
                _observe: observe,
            }));
        });
        true
    }
}

impl PositionEditor {
    pub(super) fn valid(&self, data: &GlassTableData, state: &GlassTableState) -> bool {
        self.panel.is_presented() && self.data.same_snapshot(data) && self.state == *state
    }

    pub(super) fn dismiss(&self, w: &mut Window, cx: &mut App) {
        self.panel.dismiss(w, cx);
    }

    pub(super) fn anchor(&self, header: impl IntoElement) -> AnyElement {
        self.panel.anchor(header).w_full().into_any_element()
    }

    fn draft(&self, cx: &App) -> Draft {
        self.range.classify(self.field.read(cx).text())
    }

    fn submit(&self, view: &View, w: &mut Window, cx: &mut App) {
        let live = view.live.read(cx);
        let Some(handler) = &view.on_move else { return };
        if !self.valid(&view.data, &live.state) || self.field.read(cx).composing() {
            return;
        }
        let Draft::Move(position) = self.draft(cx) else {
            self.field.update(cx, |f, cx| f.select_all(cx));
            return;
        };
        let Some(request) = view.data.selection_move_to(&live.state, position) else {
            return;
        };
        view.live.update(cx, |live, _| {
            live.editor = None;
            live.reveal_after_move = live.state.current();
        });
        self.dismiss(w, cx);
        (handler.submit)(request, w, cx);
    }

    // GlassTextField consumes Tab itself. Capture it before the field
    // so the panel's three controls form one local traversal ring.
    fn key(&self, event: &KeyDownEvent, view: &View, w: &mut Window, cx: &mut App) {
        let key = &event.keystroke;
        let mods = key.modifiers;
        if key.key == "tab" && !mods.control && !mods.platform && !mods.alt {
            let valid = matches!(self.draft(cx), Draft::Move(_));
            let target = if self.input.is_focused(w) {
                if mods.shift && valid {
                    &self.confirm
                } else {
                    &self.cancel
                }
            } else if self.cancel.is_focused(w) {
                if !mods.shift && valid {
                    &self.confirm
                } else {
                    &self.input
                }
            } else if mods.shift {
                &self.cancel
            } else {
                &self.input
            };
            focus::focus(target, w, cx);
        } else if key.key == "enter"
            && mods == Modifiers::default()
            && !self.field.read(cx).composing()
        {
            if !event.is_held {
                if self.cancel.is_focused(w) {
                    self.dismiss(w, cx);
                } else {
                    self.submit(view, w, cx);
                }
            }
        } else {
            return;
        }
        w.prevent_default();
        cx.stop_propagation();
    }

    pub(super) fn overlay(self: &Rc<Self>, view: Rc<View>, cx: &App) -> AnyElement {
        let count = self.state.selection().len();
        let heading = if count == 1 {
            "Move row".to_owned()
        } else {
            format!("Move {count} rows")
        };
        let draft = self.draft(cx);
        let hint = match draft {
            Draft::Invalid => format!("Enter a whole number from 1 to {}.", self.range.max_start),
            Draft::Unchanged => format!("Current position. Choose 1 to {}.", self.range.max_start),
            _ => format!("Starting position from 1 to {}", self.range.max_start),
        };
        let panel = self.panel.clone();
        let cancel = GlassButton::new("cancel", "Cancel", move |w, cx| panel.dismiss(w, cx))
            .track_focus(&self.cancel);
        let editor = self.clone();
        let submit = view.clone();
        let confirm = GlassButton::new("move", "Move", move |w, cx| editor.submit(&submit, w, cx))
            .track_focus(&self.confirm)
            .disabled(!matches!(draft, Draft::Move(_)))
            .prominent(true);
        let keys = self.clone();
        self.panel.overlay("table-position", || {
            div()
                .id("position-controls")
                .size_full()
                .p(px(16.))
                .flex()
                .flex_col()
                .justify_between()
                .capture_key_down(move |e, w, cx| keys.key(e, &view, w, cx))
                .child(
                    div()
                        .font_weight(FontWeight::SEMIBOLD)
                        .text_size(px(16.))
                        .line_height(px(20.))
                        .child(GlassText::new("title", heading)),
                )
                .child(
                    div()
                        .text_size(px(13.))
                        .line_height(px(18.))
                        .child(GlassText::new("range", hint)),
                )
                .child(self.field.clone())
                .child(
                    div()
                        .flex()
                        .justify_end()
                        .gap(px(6.))
                        .child(cancel.in_touch_target(size(px(90.), px(44.))))
                        .child(confirm.in_touch_target(size(px(82.), px(44.)))),
                )
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn draft_validates_the_final_start_and_rejects_lossy_input() {
        let range = GlassTablePosition {
            parent: Some(44),
            current: Some(2),
            max_start: 12,
        };
        assert_eq!(range.classify("  "), Draft::Empty);
        assert_eq!(range.classify("02"), Draft::Unchanged);
        assert_eq!(range.classify(" 1\n"), Draft::Move(1));
        assert_eq!(range.classify("12"), Draft::Move(12));
        for bad in ["0", "-1", "+1", "1.0", "1 2", "13", "18446744073709551616"] {
            assert_eq!(range.classify(bad), Draft::Invalid, "{bad}");
        }
        // A non-contiguous selection can still be gathered at its first row.
        let scattered = GlassTablePosition {
            current: None,
            ..range
        };
        assert_eq!(scattered.classify("2"), Draft::Move(2));
    }
}

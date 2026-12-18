//! Shared numeric entry for table positions and fitted column widths.
//! Only a valid submission may edit the snapshot used to open the panel.
use super::*;
use crate::{GlassButton, GlassPopover, GlassText, GlassTextField};
use gpui::{AnyElement, Focusable, Subscription};

gpui::actions!(glassloom, [EditTablePosition]);

pub(super) struct TableEditor {
    data: GlassTableData,
    state: GlassTableState,
    target: TargetEdit,
    panel: GlassPopover,
    field: Entity<GlassTextField>,
    input: FocusHandle,
    cancel: FocusHandle,
    confirm: FocusHandle,
    _observe: Subscription,
}

enum TargetEdit {
    Position(GlassTablePosition),
    Width {
        slots: Rc<Vec<Slot>>,
        index: usize,
        range: GlassTableWidthRange,
    },
}

#[derive(Debug, PartialEq)]
enum Draft {
    Empty,
    Invalid,
    Unchanged,
    Move(usize),
    Resize(Pixels),
}

impl Draft {
    fn ready(&self) -> bool {
        matches!(self, Self::Move(_) | Self::Resize(_))
    }
}

impl GlassTableWidthRange {
    // A keyboard or an IME may supply either decimal separator. Reject
    // scientific notation, grouping, signed values and non-finite numbers.
    fn classify(self, text: &str) -> Draft {
        let digits = text.trim();
        if digits.is_empty() {
            return Draft::Empty;
        }
        let normalized = digits.replace(',', ".");
        if !normalized.bytes().all(|b| b.is_ascii_digit() || b == b'.') || normalized.ends_with('.')
        {
            return Draft::Invalid;
        }
        match normalized.parse::<f32>().map(px) {
            Ok(n) if n == self.current => Draft::Unchanged,
            Ok(n) if self.accepts(n) => Draft::Resize(n),
            _ => Draft::Invalid,
        }
    }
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
        self.open_editor(TargetEdit::Position(range), live.focus.clone(), w, cx);
        true
    }

    pub(super) fn open_width(&self, index: usize, w: &mut Window, cx: &mut App) -> bool {
        let live = self.live.read(cx);
        if !self.width_editor || live.drag.is_some() || live.editor.is_some() {
            return false;
        }
        let Some(range) = Slot::width_range(&self.slots, index) else {
            return false;
        };
        if range.min >= range.max {
            return false;
        }
        let column = &self.data.columns()[self.slots[index].index];
        let Some(handle) = live.headers.get(&column.key).cloned() else {
            return false;
        };
        self.open_editor(
            TargetEdit::Width {
                slots: self.slots.clone(),
                index,
                range,
            },
            handle,
            w,
            cx,
        );
        true
    }

    fn open_editor(&self, target: TargetEdit, opener: FocusHandle, w: &mut Window, cx: &mut App) {
        let state = self.live.read(cx).state.clone();
        let (label, field_label, initial) = match &target {
            TargetEdit::Position(range) => (
                "Move to position".to_string(),
                format!("Starting position, 1 to {}", range.max_start),
                range.current.map(|pos| pos.to_string()),
            ),
            TargetEdit::Width {
                index,
                range,
                slots,
            } => {
                let title = &self.data.columns()[slots[*index].index].title;
                (
                    format!("Resize {title}"),
                    format!(
                        "{title} width, {} to {} points",
                        f32::from(range.min),
                        f32::from(range.max)
                    ),
                    Some(f32::from(range.current).to_string()),
                )
            }
        };
        let panel = GlassPopover::new(size(px(300.), px(182.)))
            .label(label)
            .content_backing(0.85);
        let field = cx.new(|cx| {
            let mut field = GlassTextField::new(field_label, w, cx).height(px(44.));
            if let Some(value) = initial {
                field.set_text(&value, cx);
                field.select_all(cx);
            }
            field
        });
        let input = field.focus_handle(cx);
        panel.present(&opener, &input, w, cx);
        self.live.update(cx, |live, cx| {
            live.taps.cancel();
            let observe = cx.observe_in(&field, w, |_, _, w, _| w.refresh());
            live.editor = Some(Rc::new(TableEditor {
                data: self.data.clone(),
                state,
                target,
                panel,
                field,
                input,
                cancel: cx.focus_handle().tab_stop(true),
                confirm: cx.focus_handle().tab_stop(true),
                _observe: observe,
            }));
        });
    }
}

impl TableEditor {
    pub(super) fn available(&self, position: bool, width: bool, slots: &[Slot]) -> bool {
        match &self.target {
            TargetEdit::Position(_) => position,
            TargetEdit::Width { slots: initial, .. } => width && initial.as_slice() == slots,
        }
    }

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
        let text = self.field.read(cx).text();
        match &self.target {
            TargetEdit::Position(range) => range.classify(text),
            TargetEdit::Width { range, .. } => range.classify(text),
        }
    }

    fn submit(&self, view: &View, w: &mut Window, cx: &mut App) {
        let live = view.live.read(cx);
        if !self.valid(&view.data, &live.state)
            || self.field.read(cx).composing()
            || !self.available(view.position_editor, view.width_editor, &view.slots)
        {
            return;
        }
        match (&self.target, self.draft(cx)) {
            (TargetEdit::Position(_), Draft::Move(position)) => {
                let Some(handler) = &view.on_move else { return };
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
            (TargetEdit::Width { slots, index, .. }, Draft::Resize(width)) => {
                self.dismiss(w, cx);
                view.edit(w, cx, |live| {
                    live.editor = None;
                    live.state.resize_exact(&view.data, slots, *index, width);
                });
            }
            _ => self.field.update(cx, |f, cx| f.select_all(cx)),
        }
    }

    // GlassTextField consumes Tab itself. Capture it before the field
    // so the panel's three controls form one local traversal ring.
    fn key(&self, event: &KeyDownEvent, view: &View, w: &mut Window, cx: &mut App) {
        let key = &event.keystroke;
        let mods = key.modifiers;
        if key.key == "tab" && !mods.control && !mods.platform && !mods.alt {
            let valid = self.draft(cx).ready();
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
        let draft = self.draft(cx);
        let (heading, hint, action) = match &self.target {
            TargetEdit::Position(range) => {
                let count = self.state.selection().len();
                let heading = if count == 1 {
                    "Move row".to_owned()
                } else {
                    format!("Move {count} rows")
                };
                let hint = match draft {
                    Draft::Invalid => {
                        format!("Enter a whole number from 1 to {}.", range.max_start)
                    }
                    Draft::Unchanged => {
                        format!("Current position. Choose 1 to {}.", range.max_start)
                    }
                    _ => format!("Starting position from 1 to {}", range.max_start),
                };
                (heading, hint, "Move")
            }
            TargetEdit::Width {
                index,
                range,
                slots,
            } => {
                let title = &self.data.columns()[slots[*index].index].title;
                let (min, max) = (f32::from(range.min), f32::from(range.max));
                let hint = match draft {
                    Draft::Invalid => format!("Enter {min} to {max} points."),
                    _ => format!("Width in points, {min} to {max}"),
                };
                (format!("Resize {title}"), hint, "Apply")
            }
        };
        let panel = self.panel.clone();
        let cancel = GlassButton::new("cancel", "Cancel", move |w, cx| panel.dismiss(w, cx))
            .track_focus(&self.cancel);
        let editor = self.clone();
        let submit = view.clone();
        let confirm = GlassButton::new("confirm", action, move |w, cx| {
            editor.submit(&submit, w, cx)
        })
        .track_focus(&self.confirm)
        .disabled(!draft.ready() || self.field.read(cx).composing())
        .prominent(true);
        let keys = self.clone();
        self.panel.overlay("table-editor", || {
            div()
                .id("table-editor-controls")
                .size_full()
                .p(px(16.))
                .flex()
                .flex_col()
                .justify_between()
                .capture_key_down(move |e, w, cx| keys.key(e, &view, w, cx))
                .child(
                    div()
                        .font_weight(FontWeight::SEMIBOLD)
                        .truncate()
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
    fn width_draft_accepts_decimal_keyboards_and_rejects_partial_input() {
        let range = GlassTableWidthRange {
            min: px(95.25),
            current: px(120.),
            max: px(164.),
        };
        assert_eq!(range.classify("  "), Draft::Empty);
        assert_eq!(range.classify("120.00"), Draft::Unchanged);
        assert_eq!(range.classify(" 95,25 "), Draft::Resize(px(95.25)));
        assert_eq!(range.classify("110.5"), Draft::Resize(px(110.5)));
        assert_eq!(range.classify("164"), Draft::Resize(px(164.)));
        for bad in [
            "95", "164.1", "1e2", "-110", "NaN", "110.", "110.0,0", "12 1", "110pt",
        ] {
            assert_eq!(range.classify(bad), Draft::Invalid, "{bad}");
        }
    }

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

//! Reveal a row using the bounds from the actual flex layout. A row scope
//! catches custom descendants too, without giving the label a tab stop.
use crate::GlassScrollReader;
use gpui::{App, Div, FocusHandle, Pixels, WeakFocusHandle, Window, prelude::*, px};
use std::{cell::RefCell, rc::Rc};

#[derive(Clone, Copy, PartialEq)]
struct Span {
    top: Pixels,
    bottom: Pixels,
}

// A stacked value can hold several editors. The row sees only the outer
// value box. Retain the focused editor's own bounds, without asking GPUI
// to scroll any unrelated enclosing view.
#[derive(Default)]
struct EditorBounds(RefCell<Option<(WeakFocusHandle, Span)>>);
impl gpui::Global for EditorBounds {}

pub(crate) fn measure_editor(bounds: gpui::Bounds<Pixels>, w: &Window, cx: &App) {
    if let Some(slot) = cx.try_global::<EditorBounds>()
        && let Some(focus) = w.focused(cx)
    {
        slot.0.replace(Some((
            focus.downgrade(),
            Span {
                top: bounds.top(),
                bottom: bounds.bottom(),
            },
        )));
    }
}

impl Span {
    fn reveal(whole: Span, control: Span, height: Pixels, origin: Pixels) -> Self {
        // Prefer the control if its wrapped label would push it out of view.
        let span = if whole.bottom - whole.top <= height {
            whole
        } else {
            control
        };
        let pad = ((height - (span.bottom - span.top)) * 0.5).clamp(px(0.), px(5.));
        Self {
            top: (span.top - origin).round() - pad,
            bottom: (span.bottom - origin).round() + pad,
        }
    }

    fn offset(self, current: Pixels, height: Pixels) -> Pixels {
        if self.top < current || self.bottom - self.top > height {
            self.top
        } else {
            current.max(self.bottom - height)
        }
    }
}

struct Row {
    scope: FocusHandle,
    bounds: Option<(Span, Span)>,
}

#[derive(PartialEq)]
struct Target {
    focus: WeakFocusHandle,
    span: Span,
    height: Pixels,
}

#[derive(Default)]
struct State {
    rows: Vec<Row>,
    last: Option<Target>,
    editor: Option<(WeakFocusHandle, Span)>,
}

impl State {
    fn target(&self, w: &Window, cx: &App, height: Pixels, origin: Pixels) -> Option<Target> {
        let focus = w.focused(cx)?;
        let row = self.rows.iter().find(|row| row.scope.contains(&focus, w))?;
        let (whole, control) = row.bounds?;
        let control = if control.bottom - control.top > height {
            self.editor
                .as_ref()
                .filter(|(owner, span)| {
                    *owner == focus && span.top >= control.top && span.bottom <= control.bottom
                })
                .map_or(control, |(_, span)| *span)
        } else {
            control
        };
        Some(Target {
            focus: focus.downgrade(),
            span: Span::reveal(whole, control, height, origin),
            height,
        })
    }
}

pub(super) struct Rows {
    reader: GlassScrollReader,
    state: Rc<RefCell<State>>,
    count: usize,
}

impl Rows {
    pub(super) fn new(reader: GlassScrollReader, w: &mut Window, cx: &mut App) -> Self {
        if !cx.has_global::<EditorBounds>() {
            cx.set_global(EditorBounds::default());
        }
        let state = w.use_keyed_state("form-rows", cx, |_, _| {
            Rc::new(RefCell::new(State::default()))
        });
        Self {
            reader,
            state: state.read(cx).clone(),
            count: 0,
        }
    }

    pub(super) fn track(&mut self, row: Div, cx: &mut App) -> Div {
        let index = self.count;
        self.count += 1;
        let mut state = self.state.borrow_mut();
        if index == state.rows.len() {
            state.rows.push(Row {
                scope: cx.focus_handle().tab_stop(false),
                bounds: None,
            });
        }
        state.rows[index].bounds = None;
        let measure = self.state.clone();
        row.track_focus(&state.rows[index].scope)
            .on_children_prepainted(move |children, _, _| {
                if let [label, value] = children.as_slice() {
                    let whole = Span {
                        top: label.top().min(value.top()),
                        bottom: label.bottom().max(value.bottom()),
                    };
                    let control = Span {
                        top: value.top(),
                        bottom: value.bottom(),
                    };
                    measure.borrow_mut().rows[index].bounds = Some((whole, control));
                }
            })
    }

    pub(super) fn attach(self, form: Div, w: &Window) -> Div {
        let Self {
            reader,
            state,
            count,
        } = self;
        state.borrow_mut().rows.truncate(count);
        let view = w.current_view();
        let page = reader.clone();
        form.on_key_down(move |event, _, cx| {
            if event.keystroke.modifiers != Default::default() {
                return;
            }
            let height = page.viewport().size.height;
            let delta = match event.keystroke.key.as_str() {
                "pageup" => -height,
                "pagedown" => height,
                _ => return,
            };
            if page.move_vertical(page.vertical_offset() + delta) {
                cx.notify(view);
                cx.stop_propagation();
            }
        })
        .on_children_prepainted(move |_, w, cx| {
            // Capture content coordinates *during* layout. Input can change the
            // offset before the completed focus tree is available in defer().
            // Snapshot during this window’s prepaint. Another window can
            // render before the deferred focus tree lookup.
            state.borrow_mut().editor = cx.global::<EditorBounds>().0.borrow().clone();
            let viewport = reader.viewport();
            let offset = reader.vertical_offset();
            let origin = viewport.top() - offset;
            let height = viewport.size.height;
            let state = state.clone();
            let reader = reader.clone();
            w.defer(cx, move |w, cx| {
                if height <= px(0.) || reader.vertical_offset() != offset {
                    return;
                }
                let mut state = state.borrow_mut();
                let target = state.target(w, cx, height, origin);
                // A wheel or page movement alone must never reveal again.
                if state.last == target {
                    return;
                }
                state.last = target;
                if let Some(t) = &state.last {
                    if reader.move_vertical(t.span.offset(offset, height)) {
                        cx.notify(view);
                    }
                }
            });
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn span(top: f32, bottom: f32) -> Span {
        Span {
            top: px(top),
            bottom: px(bottom),
        }
    }

    #[test]
    fn keep_label_and_ring_when_possible_then_prioritize_the_control() {
        let row = span(60., 142.);
        let control = span(118., 142.);
        // A viewport with room for the row and just two points on each side.
        let full = Span::reveal(row, control, px(86.), px(-40.));
        assert_eq!(full.offset(px(0.), px(86.)), px(98.));
        assert_eq!(full.offset(px(150.), px(86.)), px(98.));
        let short = Span::reveal(row, control, px(48.), px(-40.));
        assert_eq!(short.offset(px(0.), px(48.)), px(139.));
        assert_eq!(short.offset(px(145.), px(48.)), px(145.));
        assert_eq!(short.offset(px(185.), px(48.)), px(153.));
        let clipped = Span::reveal(row, control, px(16.), px(-40.));
        assert_eq!(clipped.offset(px(0.), px(16.)), px(158.));
        assert_eq!(clipped.offset(px(158.), px(16.)), px(158.));
    }
}

//! Only a stationary hold takes ownership. Until then an ordinary swipe
//! remains available to the document and its enclosing scroll views.
use super::{Editor, Layout};
#[cfg(gpui_accesskit)]
use gpui::ScrollEvent as Wheel;
#[cfg(not(gpui_accesskit))]
use gpui::ScrollWheelEvent as Wheel;
use gpui::{
    Bounds, HitboxBehavior, KeyDownEvent, LongPressEvent, MouseDownEvent, MouseUpEvent, Pixels,
    Point, TouchDragEvent, TouchPhase, WeakEntity, canvas, prelude::*, px,
};
use gpui::{Focusable, Window};
use std::{cell::Cell, rc::Rc};

pub(crate) trait TextTarget: Focusable + Sized + 'static {
    const MASKED: bool;
    fn parts(&mut self) -> (&mut Editor, &Layout);
    fn begin_selection(&mut self, w: &mut Window, cx: &mut Context<Self>);

    fn touch_select(
        &mut self,
        at: Point<Pixels>,
        clicks: usize,
        w: &mut Window,
        cx: &mut Context<Self>,
    ) -> bool {
        let (editor, layout) = self.parts();
        if editor.marked.is_some() {
            return false;
        }
        let Some(index) = editor.pointer_index(layout, at, Self::MASKED) else {
            return false;
        };
        self.begin_selection(w, cx);
        self.parts().0.pointer(index, clicks, false, Self::MASKED);
        cx.notify();
        true
    }
}

impl Editor {
    pub(crate) fn pointer_index(
        &self,
        layout: &Layout,
        at: Point<Pixels>,
        masked: bool,
    ) -> Option<usize> {
        if let Some(doc) = &self.document {
            doc.pointer(&self.text, at)
        } else {
            self.index(layout, at, masked)
        }
    }
}

#[derive(Clone, Copy)]
struct Hold {
    before: (usize, usize),
    word: (usize, usize),
    last: Point<Pixels>,
}

#[derive(Clone, Copy)]
struct Contact {
    bounds: Bounds<Pixels>,
    origin: Point<Pixels>,
    held: Option<Hold>,
}

/// No text is retained here, even when the field is a password input.
#[derive(Default, Clone)]
pub(crate) struct Selection(Rc<Cell<Option<Contact>>>);

impl Selection {
    pub(crate) fn interrupt(&self) {
        self.0.set(None);
    }

    pub(crate) fn layer<T: TextTarget>(&self, owner: WeakEntity<T>) -> impl IntoElement + use<T> {
        let selection = self.clone();
        canvas(
            |bounds, w, _| w.insert_hitbox(bounds, HitboxBehavior::Normal),
            move |bounds, hit, w, _| {
                let inside = move |at: Point<Pixels>, w: &Window| {
                    bounds.contains(&at)
                        && at.x < bounds.right()
                        && at.y < bounds.bottom()
                        && hit.is_hovered_at(at, w)
                };
                let first = selection.clone();
                let start = inside.clone();
                w.on_mouse_event(move |e: &TouchDragEvent, phase, w, _| {
                    if phase.capture() && matches!(e.phase, TouchPhase::Started) {
                        first.0.set(
                            (e.position == e.start_position && start(e.position, w)).then_some(
                                Contact {
                                    bounds,
                                    origin: e.position,
                                    held: None,
                                },
                            ),
                        );
                    }
                });
                let key = selection.clone();
                w.on_key_event(move |_: &KeyDownEvent, phase, _, _| {
                    if phase.capture() {
                        key.interrupt();
                    }
                });
                let scroll = selection.clone();
                w.on_mouse_event(move |_: &Wheel, phase, _, _| {
                    if phase.capture() {
                        scroll.interrupt();
                    }
                });
                let mouse = selection.clone();
                let down = inside.clone();
                w.on_mouse_event(move |e: &MouseDownEvent, phase, w, cx| {
                    if phase.capture() && !w.is_touch_tap() {
                        mouse.interrupt();
                    } else if phase.bubble() && w.is_touch_tap() && down(e.position, w) {
                        // Defer focus and caret placement until the release is
                        // known to be inside the original, unchanged field.
                        w.prevent_default();
                        cx.stop_propagation();
                    }
                });
                let tap = selection.clone();
                let target = owner.clone();
                let up = inside.clone();
                w.on_mouse_event(move |e: &MouseUpEvent, phase, w, cx| {
                    if phase.bubble() && w.is_touch_tap() && up(e.position, w) {
                        if let Some(contact) = tap.0.take()
                            && contact.bounds == bounds
                            && contact.held.is_none()
                            && w.is_window_active()
                            && up(contact.origin, w)
                        {
                            let _ = target.update(cx, |field, cx| {
                                field.touch_select(e.position, 1, w, cx);
                            });
                        }
                        cx.stop_propagation();
                    }
                });
                w.on_mouse_event(move |e: &LongPressEvent, phase, w, cx| {
                    if !phase.bubble() {
                        return;
                    }
                    let Some(mut contact) = selection.0.get() else {
                        return;
                    };
                    if contact.origin != e.start_position || contact.bounds != bounds {
                        selection.interrupt();
                        return;
                    }
                    if matches!(e.phase, TouchPhase::Started) {
                        if !w.is_window_active() || !inside(contact.origin, w) {
                            return;
                        }
                        let _ = owner.update(cx, |field, cx| {
                            let (editor, _) = field.parts();
                            let before = (editor.anchor, editor.head);
                            if field.touch_select(contact.origin, 2, w, cx) {
                                let (editor, _) = field.parts();
                                contact.held = Some(Hold {
                                    before,
                                    word: (editor.anchor, editor.head),
                                    last: contact.origin,
                                });
                                selection.0.set(Some(contact));
                            }
                        });
                        w.prevent_default();
                    } else if let Some(mut hold) = contact.held {
                        if matches!(e.phase, TouchPhase::Ended | TouchPhase::Cancelled) {
                            selection.interrupt();
                        }
                        let _ = owner.update(cx, |field, cx| {
                            let focused = field.focus_handle(cx).is_focused(w);
                            let (editor, layout) = field.parts();
                            if !focused || editor.marked.is_some() {
                                selection.interrupt();
                                return;
                            }
                            if matches!(e.phase, TouchPhase::Cancelled) {
                                (editor.anchor, editor.head) = hold.before;
                                if let Some(doc) = &editor.document {
                                    doc.reveal();
                                }
                                cx.notify();
                            } else if !T::MASKED && e.position != hold.last {
                                let delta = e.position - contact.origin;
                                if hold.last == contact.origin
                                    && delta.x.abs().max(delta.y.abs()) < px(8.)
                                {
                                    return;
                                }
                                if let Some(index) = editor.pointer_index(layout, e.position, false)
                                {
                                    let (left, right) = hold.word;
                                    (editor.anchor, editor.head) = if index < left {
                                        (right, index)
                                    } else {
                                        (left, index.max(right))
                                    };
                                    hold.last = e.position;
                                    if matches!(e.phase, TouchPhase::Moved) {
                                        contact.held = Some(hold);
                                        selection.0.set(Some(contact));
                                    }
                                    cx.notify();
                                }
                            }
                        });
                    } else {
                        return;
                    }
                    cx.stop_propagation();
                });
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }
}

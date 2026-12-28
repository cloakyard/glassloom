//! A stationary hold selects a word. Only a visible selection handle can
//! claim a fresh contact immediately, leaving ordinary swipes to scrolling.
mod handles;
use super::{Editor, Layout};
#[cfg(gpui_accesskit)]
use gpui::ScrollEvent as Wheel;
#[cfg(not(gpui_accesskit))]
use gpui::ScrollWheelEvent as Wheel;
use gpui::{
    Bounds, HitboxBehavior, LongPressEvent, MouseDownEvent, MouseUpEvent, Pixels, Point,
    TouchDragEvent, TouchPhase, WeakEntity, canvas, prelude::*, px,
};
use gpui::{Focusable, Window};
use handles::Handle;
use std::time::Instant;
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
        &mut self,
        layout: &Layout,
        at: Point<Pixels>,
        masked: bool,
    ) -> Option<usize> {
        let index = if let Some(doc) = &self.document {
            doc.pointer(&self.text, at)?
        } else {
            self.index(layout, at, masked)?
        };
        self.remember_edge(layout, index, at.x);
        Some(index)
    }

    fn remember_edge(&mut self, layout: &Layout, index: usize, x: Pixels) {
        let trailing = if let Some(doc) = &self.document {
            doc.nearer_trailing(index, x)
        } else {
            layout.borrow().as_ref().is_some_and(|painted| {
                matches!(&painted.line,super::Line::Text(line)
                    if line.nearer_trailing(index,x-painted.bounds.left()))
            })
        };
        self.caret_end = trailing.then_some(index);
    }
}

/// Speed in logical points per second. A short viewport always keeps its
/// middle half neutral. At a scroll limit the frame loop can go idle.
pub(super) fn edge_speed(
    position: Pixels,
    extent: Pixels,
    offset: Pixels,
    limit: Pixels,
    band: Pixels,
    maximum: f32,
) -> f32 {
    let band = band.min(extent * 0.25);
    if band <= px(0.) {
        return 0.;
    }
    let distance = if position < band && offset > px(0.) {
        position - band
    } else if position > extent - band && offset < limit {
        position - extent + band
    } else {
        return 0.;
    };
    (f32::from(distance) / f32::from(band)).clamp(-1., 1.) * maximum
}

#[derive(Clone, Copy)]
enum Bookmark {
    Document(super::document::Bookmark),
    Field(Pixels),
}

impl Editor {
    fn edge_speed(&self, layout: &Layout, at: Point<Pixels>) -> f32 {
        if let Some(doc) = &self.document {
            return doc.edge_speed(at);
        }
        let layout = layout.borrow();
        let Some(line) = layout.as_ref() else {
            return 0.;
        };
        let width = line.viewport.size.width;
        edge_speed(
            at.x - line.viewport.left(),
            width,
            line.offset(),
            line.line.scroll_limit(width),
            px(22.),
            360.,
        )
    }

    fn scroll_drag(&self, layout: &Layout, delta: Pixels) -> bool {
        if let Some(doc) = &self.document {
            return doc.scroll(-delta);
        }
        let mut layout = layout.borrow_mut();
        let Some(line) = layout.as_mut() else {
            return false;
        };
        let limit = line.line.scroll_limit(line.viewport.size.width);
        let before = line.offset();
        line.position((before + delta).clamp(px(0.), limit), self.head);
        line.offset() != before
    }
}

#[derive(Clone, Copy)]
struct Drag {
    before: (usize, usize, Option<usize>),
    bookmark: Bookmark,
    visible_before: bool,
    // A word stays selected when reversing. For a handle this is the
    // single fixed byte at the opposite end of the range.
    fixed: (usize, usize),
    handle_offset: Option<Point<Pixels>>,
    last: Option<Point<Pixels>>,
    clock: Option<Instant>,
}

impl Drag {
    fn new(
        editor: &Editor,
        layout: &Layout,
        visible: bool,
        handle: Option<Handle>,
        origin: Point<Pixels>,
    ) -> Self {
        Self {
            before: (editor.anchor, editor.head, editor.caret_end),
            bookmark: match &editor.document {
                Some(doc) => Bookmark::Document(doc.bookmark()),
                None => Bookmark::Field(
                    layout
                        .borrow()
                        .as_ref()
                        .map_or(px(0.), |line| line.offset()),
                ),
            },
            visible_before: visible,
            fixed: handle.map_or((0, 0), |h| (h.fixed, h.fixed)),
            handle_offset: handle.map(|h| h.caret - origin),
            last: None,
            clock: None,
        }
    }

    fn extend(&mut self, editor: &mut Editor, layout: &Layout, at: Point<Pixels>) {
        let index = if let Some(doc) = &editor.document {
            doc.drag_index(&editor.text, at)
        } else {
            let viewport = layout.borrow().as_ref().map(|line| line.viewport);
            let Some(viewport) = viewport.filter(|v| !v.is_empty()) else {
                return;
            };
            let mut local = at;
            local.x = local.x.clamp(viewport.left(), viewport.right());
            editor.index(layout, local, false)
        };
        let Some(index) = index else { return };
        editor.remember_edge(layout, index, at.x);
        let (left, right) = self.fixed;
        (editor.anchor, editor.head) = if index < left {
            (right, index)
        } else {
            (left, index.max(right))
        };
        self.last = Some(at);
        if let Some(doc) = &editor.document {
            doc.track_head(editor.head);
        } else if let Some(line) = layout.borrow_mut().as_mut() {
            line.head = editor.head;
        }
        if editor.edge_speed(layout, at) == 0. {
            self.clock = None;
        } else {
            self.clock.get_or_insert_with(Instant::now);
        }
    }
}

#[derive(Clone, Copy)]
struct Contact {
    bounds: Bounds<Pixels>,
    origin: Point<Pixels>,
    drag: Option<Drag>,
}

/// No text is retained here, even when the field is a password input.
#[derive(Default, Clone)]
pub(crate) struct Selection {
    current: Rc<Cell<Option<Contact>>>,
    handles: Rc<Cell<bool>>,
}

impl Selection {
    pub(crate) fn interrupt(&self) {
        self.current.set(None);
        self.handles.set(false);
    }

    fn track<T: TextTarget>(
        &self,
        field: &mut T,
        phase: TouchPhase,
        at: Point<Pixels>,
        w: &Window,
        cx: &mut Context<T>,
    ) {
        let Some(mut contact) = self.current.get() else {
            return;
        };
        let Some(mut drag) = contact.drag else { return };
        let focused = field.focus_handle(cx).is_focused(w);
        let (editor, layout) = field.parts();
        if !focused || editor.marked.is_some() {
            self.interrupt();
            return;
        }
        if matches!(phase, TouchPhase::Cancelled) {
            (editor.anchor, editor.head, editor.caret_end) = drag.before;
            match (&editor.document, drag.bookmark) {
                (Some(doc), Bookmark::Document(saved)) => doc.restore(saved, editor.head),
                (None, Bookmark::Field(offset)) => {
                    if let Some(line) = layout.borrow_mut().as_mut() {
                        line.position(offset, editor.head);
                    }
                }
                _ => {}
            }
            self.handles.set(drag.visible_before);
            self.current.set(None);
            cx.notify();
            return;
        }
        let delta = at - contact.origin;
        let slop = if drag.handle_offset.is_some() {
            px(3.)
        } else {
            px(8.)
        };
        let target = at + drag.handle_offset.unwrap_or_default();
        if !T::MASKED
            && drag.last != Some(target)
            && (drag.last.is_some() || delta.x.abs().max(delta.y.abs()) >= slop)
        {
            drag.extend(editor, layout, target);
            cx.notify();
        }
        if matches!(phase, TouchPhase::Ended) {
            self.current.set(None);
            self.handles.set(!T::MASKED && editor.anchor != editor.head);
        } else {
            contact.drag = Some(drag);
            self.current.set(Some(contact));
        }
    }

    // Schedule from paint, so removing a field also stops the clock. Re-read
    // the live drag in the callback. A lift, edit or new contact wins over
    // any frame the previous gesture already requested.
    fn schedule<T: TextTarget>(&self, owner: &WeakEntity<T>, bounds: Bounds<Pixels>, w: &Window) {
        let Some(contact) = self.current.get() else {
            return;
        };
        if contact.bounds != bounds || !w.is_window_active() {
            self.interrupt();
            return;
        }
        let Some(last) = contact.drag.and_then(|d| d.clock) else {
            return;
        };
        let owner = owner.clone();
        let selection = self.clone();
        w.on_next_frame(move |w, cx| {
            let Some(mut contact) = selection.current.get() else {
                return;
            };
            let Some(mut drag) = contact.drag else { return };
            let Some(at) = drag.last else { return };
            if drag.clock != Some(last) {
                return;
            }
            let _ = owner.update(cx, |field, cx| {
                let focused = field.focus_handle(cx).is_focused(w);
                let (editor, layout) = field.parts();
                if !w.is_window_active() || !focused || editor.marked.is_some() {
                    selection.interrupt();
                    return;
                }
                let now = Instant::now();
                // Preserve the requested speed through dropped frames. After
                // a stall, advance by at most 45 pt or 1.75 document rows.
                let dt = now.saturating_duration_since(last).as_secs_f32().min(0.125);
                if editor.scroll_drag(layout, px(editor.edge_speed(layout, at) * dt)) {
                    drag.clock = Some(now);
                    drag.extend(editor, layout, at);
                    cx.notify();
                } else {
                    drag.clock = None;
                }
                contact.drag = Some(drag);
                selection.current.set(Some(contact));
            });
        });
    }

    pub(crate) fn layer<T: TextTarget>(
        &self,
        owner: WeakEntity<T>,
        editor: &Editor,
        layout: &Layout,
        active: bool,
    ) -> impl IntoElement + use<T> {
        let selection = self.clone();
        let paint = Handle::pair(editor, layout, active && !T::MASKED && self.handles.get());
        canvas(
            move |bounds, w, cx| {
                if active {
                    crate::form::measure_editor(bounds, w, cx);
                }
                w.insert_hitbox(bounds, HitboxBehavior::Normal)
            },
            move |bounds, hit, w, _| {
                selection.schedule(&owner, bounds, w);
                let handles = paint(bounds, w);
                let inside = move |at: Point<Pixels>, w: &Window| {
                    bounds.contains(&at)
                        && at.x < bounds.right()
                        && at.y < bounds.bottom()
                        && hit.is_hovered_at(at, w)
                };
                let first = selection.clone();
                let start = inside.clone();
                let target = owner.clone();
                w.on_mouse_event(move |e: &TouchDragEvent, phase, w, cx| {
                    if !phase.bubble() {
                        return;
                    }
                    if matches!(e.phase, TouchPhase::Started) {
                        if e.position != e.start_position || !start(e.position, w) {
                            first.current.set(None);
                            return;
                        }
                        let mut contact = Contact {
                            bounds,
                            origin: e.position,
                            drag: None,
                        };
                        if first.handles.get()
                            && w.is_window_active()
                            && let Some(handle) = Handle::hit(&handles, e.position)
                        {
                            let _ = target.update(cx, |field, cx| {
                                if !field.focus_handle(cx).is_focused(w) {
                                    return;
                                }
                                let (editor, layout) = field.parts();
                                if editor.marked.is_none() {
                                    contact.drag = Some(Drag::new(
                                        editor,
                                        layout,
                                        true,
                                        Some(handle),
                                        e.position,
                                    ));
                                    w.prevent_default();
                                    cx.stop_propagation();
                                }
                            });
                        }
                        first.current.set(Some(contact));
                    } else if first.current.get().is_some_and(|c| {
                        c.origin == e.start_position
                            && c.drag.is_some_and(|d| d.handle_offset.is_some())
                    }) {
                        let _ = target.update(cx, |field, cx| {
                            first.track(field, e.phase, e.position, w, cx);
                        });
                        cx.stop_propagation();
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
                        if let Some(contact) = tap.current.take()
                            && contact.bounds == bounds
                            && contact.drag.is_none()
                            && w.is_window_active()
                            && up(contact.origin, w)
                        {
                            let _ = target.update(cx, |field, cx| {
                                if field.touch_select(e.position, 1, w, cx) {
                                    tap.handles.set(false);
                                }
                            });
                        }
                        cx.stop_propagation();
                    }
                });
                w.on_mouse_event(move |e: &LongPressEvent, phase, w, cx| {
                    if !phase.bubble() {
                        return;
                    }
                    let Some(mut contact) = selection.current.get() else {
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
                            let (editor, layout) = field.parts();
                            let mut drag = Drag::new(
                                editor,
                                layout,
                                selection.handles.get(),
                                None,
                                contact.origin,
                            );
                            if field.touch_select(contact.origin, 2, w, cx) {
                                let (editor, _) = field.parts();
                                drag.fixed = (editor.anchor, editor.head);
                                contact.drag = Some(drag);
                                selection.handles.set(!T::MASKED);
                                selection.current.set(Some(contact));
                            }
                        });
                        w.prevent_default();
                    } else if contact.drag.is_some() {
                        let _ = owner.update(cx, |field, cx| {
                            selection.track(field, e.phase, e.position, w, cx);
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

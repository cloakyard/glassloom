//! Column moves use the original fitted slots for hit testing. Never
//! reflow a row or send a host edit while the pointer is still down.
use super::*;
use gpui::{Bounds, TouchDragEvent, TouchPhase, fill, rgba};

pub(super) struct HeaderDrag {
    pub(super) touch: bool,
    data: GlassTableData,
    slots: Rc<Vec<Slot>>,
    source: usize,
    origin: Point<Pixels>,
    pointer: Option<Point<Pixels>>,
}

impl HeaderDrag {
    pub(super) fn valid(&self, data: &GlassTableData, slots: &[Slot]) -> bool {
        self.data.same_snapshot(data) && self.slots.as_slice() == slots
    }

    fn track(&mut self, at: Point<Pixels>) {
        if self.pointer.is_some()
            || (at.x - self.origin.x).abs() >= px(4.)
            || (at.y - self.origin.y).abs() >= px(4.)
        {
            self.pointer = Some(at);
        }
    }

    fn left(&self, index: usize) -> Pixels {
        self.slots[..index]
            .iter()
            .fold(px(LEFT), |x, s| x + s.width)
    }

    // A boundary is between two original slots. The destination is the
    // one-based position after removing the source, including a final append.
    fn destination(&self, bounds: Bounds<Pixels>, height: Pixels) -> Option<(usize, Pixels)> {
        let at = self.pointer? - bounds.origin;
        if at.x < px(0.) || at.x > bounds.size.width || at.y < px(0.) || at.y > height {
            return None;
        }
        let mut x = px(LEFT);
        let mut boundary = 0;
        for slot in self.slots.iter() {
            if at.x < x + slot.width / 2. {
                break;
            }
            x += slot.width;
            boundary += 1;
        }
        let position = if boundary > self.source {
            boundary
        } else {
            boundary + 1
        };
        (position != self.source + 1).then_some((position, x))
    }

    pub(super) fn paint(&self, bounds: Bounds<Pixels>, height: Pixels, w: &mut Window) {
        if self.pointer.is_none() {
            return;
        }
        let left = self.left(self.source);
        w.paint_quad(fill(
            Bounds::new(
                bounds.origin + point(left, px(0.)),
                size(self.slots[self.source].width, height),
            ),
            rgba(0x007aff24),
        ));
        if let Some((_, x)) = self.destination(bounds, height) {
            w.paint_quad(fill(
                Bounds::new(
                    bounds.origin + point(x - px(1.), px(1.)),
                    size(px(2.), height - px(2.)),
                ),
                rgb(0x007aff),
            ));
        }
    }
}

impl View {
    pub(super) fn begin_header(
        &self,
        index: usize,
        origin: Point<Pixels>,
        touch: bool,
        w: &mut Window,
        cx: &mut App,
    ) {
        self.focus(w, cx);
        self.taps.cancel();
        self.live.update(cx, |live, _| {
            if live.drag.is_none() {
                live.drag = Some(Drag::Header(HeaderDrag {
                    source: index,
                    touch,
                    data: self.data.clone(),
                    slots: self.slots.clone(),
                    origin,
                    pointer: None,
                }));
            }
        });
    }

    pub(super) fn touch_header(
        self: &Rc<Self>,
        index: usize,
        target: Target,
    ) -> impl IntoElement + use<> {
        let view = self.clone();
        canvas(
            |bounds, w, _| w.insert_hitbox(bounds, gpui::HitboxBehavior::Normal),
            move |bounds, hit, w, _| {
                w.on_mouse_event(move |e: &TouchDragEvent, phase, w, cx| {
                    if phase.bubble()
                        && matches!(e.phase, TouchPhase::Started)
                        && view.live.read(cx).drag.is_none()
                        && hit.is_hovered_at(e.start_position, w)
                        && view.taps.began_on(target.clone(), bounds, e.start_position)
                        && w.claim_touch_drag_along(e, gpui::Axis::Horizontal)
                    {
                        view.begin_header(index, e.start_position, true, w, cx);
                        cx.stop_propagation();
                    }
                });
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }

    pub(super) fn track_header(
        &self,
        pos: Point<Pixels>,
        bounds: Bounds<Pixels>,
        end: bool,
        w: &mut Window,
        cx: &mut App,
    ) {
        let released = self.live.update(cx, |live, _| {
            let Some(Drag::Header(grab)) = &mut live.drag else {
                return None;
            };
            grab.track(pos);
            if !end {
                return None;
            }
            let Some(Drag::Header(grab)) = live.drag.take() else {
                unreachable!()
            };
            Some(grab)
        });
        if let Some(grab) = released {
            let column = &self.data.columns()[grab.slots[grab.source].index];
            if let Some((position, _)) = grab.destination(bounds, px(self.layout.header)) {
                self.edit(w, cx, |live| {
                    self.data
                        .move_column(&mut live.state, &column.key, position);
                });
            } else if !grab.touch && grab.pointer.is_none() && column.sortable {
                let local = pos - bounds.origin;
                let left = grab.left(grab.source);
                if local.x >= left
                    && local.x < left + grab.slots[grab.source].width
                    && local.y >= px(0.)
                    && local.y < px(self.layout.header)
                {
                    self.sort(&column.key, w, cx);
                }
            }
        }
        w.refresh();
    }

    pub(super) fn header_key(&self, e: &KeyDownEvent, w: &mut Window, cx: &mut App) -> bool {
        let key = e.keystroke.key.as_str();
        let mods = e.keystroke.modifiers;
        let live = self.live.read(cx);
        if live.headers.is_empty() {
            return false;
        }
        let current = live.headers.iter().find(|(_, handle)| handle.is_focused(w));
        let focus = |key: &SharedString| live.headers.get(key).cloned();
        if current.is_none() {
            if key != "f6" || mods != Modifiers::default() {
                return false;
            }
            let sorted = live
                .state
                .sort()
                .and_then(|(k, _)| live.headers.get(k))
                .cloned();
            let target = sorted.or_else(|| focus(&self.data.columns()[self.slots[0].index].key));
            if !e.is_held
                && let Some(handle) = target
            {
                focus::focus(&handle, w, cx);
            }
            return true;
        }
        let (column, _) = current.unwrap();
        let unmodified = mods == Modifiers::default();
        if unmodified && matches!(key, "escape" | "down" | "f6") {
            if !e.is_held {
                self.focus(w, cx);
            }
            return true;
        }
        if self.width_editor && unmodified && key == "f2" {
            if !e.is_held
                && let Some(index) = self
                    .slots
                    .iter()
                    .position(|s| self.data.columns()[s.index].key == *column)
            {
                self.open_width(index, w, cx);
            }
            return true;
        }
        if !matches!(key, "left" | "right" | "home" | "end" | "space" | "enter") {
            return false;
        }
        let columns = self.data.columns();
        // Resolve the host's latest order for repeated keys between paints.
        let order = self.data.column_order(&live.state);
        let visible: Vec<_> = order
            .iter()
            .filter(|k| live.state.column_visible(k))
            .collect();
        let Some(at) = visible.iter().position(|k| *k == column) else {
            return false;
        };
        if key == "space" || key == "enter" {
            if unmodified && !e.is_held && columns.iter().any(|c| c.key == *column && c.sortable) {
                let column = column.clone();
                self.toggle_sort(&column, w, cx);
            }
            return unmodified;
        }
        let next = match key {
            "left" => at.saturating_sub(1),
            "right" => (at + 1).min(visible.len() - 1),
            "home" => 0,
            _ => visible.len() - 1,
        };
        if self.reorderable && mods == Modifiers::alt() {
            let column = column.clone();
            self.edit(w, cx, |live| {
                self.data.move_column(&mut live.state, &column, next + 1);
            });
        } else if unmodified {
            if let Some(handle) = focus(visible[next]) {
                focus::focus(&handle, w, cx);
            }
        } else {
            return false;
        }
        true
    }
}

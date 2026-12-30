//! A single gesture owns pointer capture. Never commit a release against
//! a replacement snapshot or a newly sorted/expanded projection.
use super::*;
use gpui::{Bounds, fill};
use std::time::Instant;

pub(super) struct Resize {
    pub(super) data: GlassTableData,
    pub(super) original: std::collections::BTreeMap<SharedString, Pixels>,
    pub(super) x: Pixels,
    pub(super) index: usize,
    pub(super) slots: Rc<Vec<Slot>>,
}

/// Only the rendered widths change during a direct drag. Original slots
/// stay in host state until release. Dropping this grab discards the preview.
pub(super) struct TouchResize {
    data: GlassTableData,
    slots: Rc<Vec<Slot>>,
    index: usize,
    origin: Pixels,
    at: Pixels,
}

impl Interaction {
    fn pressed_separator(&self, index: usize) -> bool {
        self.pending_resize
            .as_ref()
            .is_some_and(|g| g.index == index)
    }
}

impl TouchResize {
    pub(super) fn valid(&self, data: &GlassTableData, slots: &[Slot]) -> bool {
        self.data.same_snapshot(data) && self.slots.as_slice() == slots
    }

    pub(super) fn preview(&self) -> Rc<Vec<Slot>> {
        Rc::new(Slot::resized(
            &self.slots,
            self.index,
            self.at - self.origin,
        ))
    }
}

pub(super) struct ThumbDrag {
    pub(super) y: Pixels,
    pub(super) offset: Pixels,
    pub(super) travel: Pixels,
    pub(super) limit: Pixels,
}

impl ThumbDrag {
    fn offset_at(&self, y: Pixels) -> Pixels {
        let delta = f32::from(y - self.y) / f32::from(self.travel);
        (self.offset + self.limit * delta).clamp(px(0.), self.limit)
    }
}

enum Moving {
    One,
    Group(Box<model::GroupDrag>),
    // A mixed selection can still become a click, never a partial drag.
    Blocked,
}

pub(super) struct RowDrag {
    moving: Moving,
    touch: bool,
    layout: Layout,
    pub(super) data: GlassTableData,
    pub(super) ids: Rc<Vec<usize>>,
    source: std::ops::Range<usize>,
    pub(super) start: Pixels,
    pub(super) origin: Pixels,
    pub(super) pointer: Option<Point<Pixels>>,
    edge: Option<(f32, Instant)>,
}

pub(super) enum Drag {
    Header(columns::HeaderDrag),
    Column(Resize),
    TouchColumn(TouchResize),
    Scroll(ThumbDrag),
    Row(RowDrag),
}

impl Drag {
    // A fresh left press supersedes a mouse grab even when the old mouse-up
    // and every intervening move were lost. Only real pointer input takes
    // over an active direct contact.
    fn superseded_by(&self, button: MouseButton, tap: bool) -> bool {
        if self.is_touch() {
            !tap
        } else {
            button == MouseButton::Left
        }
    }

    fn is_touch(&self) -> bool {
        matches!(self, Self::Header(grab) if grab.touch)
            || matches!(
                self,
                Self::TouchColumn(_) | Self::Row(RowDrag { touch: true, .. })
            )
    }

    pub(super) fn valid(
        &self,
        data: &GlassTableData,
        ids: &Rc<Vec<usize>>,
        slots: &[Slot],
        movable: bool,
    ) -> bool {
        match self {
            Self::Header(g) => g.valid(data, slots),
            Self::Column(g) => {
                g.data.same_snapshot(data)
                    && g.slots.len() == slots.len()
                    && g.slots.iter().zip(slots).all(|(a, b)| a.index == b.index)
            }
            Self::TouchColumn(g) => g.valid(data, slots),
            Self::Scroll(_) => true,
            // Another view can replace the cached projection between frames.
            // Rc equality keeps the fast path for an unchanged allocation and
            // compares IDs when the same order was computed again.
            Self::Row(g) => movable && g.data.same_snapshot(data) && &g.ids == ids,
        }
    }
}

impl RowDrag {
    pub(super) fn new(
        data: GlassTableData,
        ids: Rc<Vec<usize>>,
        index: usize,
        layout: Layout,
        start: Pixels,
        origin: Pixels,
    ) -> Self {
        let end = Self::after_subtree(&data, &ids, index);
        Self {
            moving: Moving::One,
            touch: false,
            layout,
            data,
            ids,
            source: index..end,
            start,
            origin,
            pointer: None,
            edge: None,
        }
    }

    pub(super) fn grouped(&self) -> bool {
        !matches!(self.moving, Moving::One)
    }

    fn with_selection(&mut self, state: &GlassTableState) {
        self.moving = match self.data.group_drag(state) {
            Some(group) => Moving::Group(Box::new(group)),
            None => Moving::Blocked,
        };
    }

    fn after_subtree(data: &GlassTableData, ids: &[usize], index: usize) -> usize {
        let depth = data.item(ids[index]).depth;
        let mut end = index + 1;
        while end < ids.len() && data.item(ids[end]).depth > depth {
            end += 1;
        }
        end
    }

    // Keep the scroll clock independent of OS pointer repeat. The edge bands
    // stay inside the body, never under the column headers or scrollbar.
    fn track(&mut self, pos: Point<Pixels>, bounds: Bounds<Pixels>, now: Instant) {
        if self.pointer.is_none() && (pos.y - self.start).abs() < px(4.) {
            return;
        }
        self.pointer = Some(pos);
        if matches!(self.moving, Moving::Blocked) {
            return;
        }
        self.edge = self.local(pos, bounds).and_then(|y| {
            let height = f32::from(bounds.size.height) - self.layout.header;
            let band = self.layout.row.min(height / 2.);
            let distance = y.min(height - y);
            if distance >= band {
                return None;
            }
            let velocity = self.layout.row * 16. * (1. - distance / band);
            let velocity = if y < band { -velocity } else { velocity };
            let last = self
                .edge
                .filter(|(v, _)| v.signum() == velocity.signum())
                .map_or(now, |(_, t)| t);
            Some((velocity, last))
        });
    }

    fn local(&self, pos: Point<Pixels>, bounds: Bounds<Pixels>) -> Option<f32> {
        let local = pos - bounds.origin;
        (bounds.contains(&pos)
            && local.x >= px(LEFT)
            && local.x < bounds.size.width - px(RIGHT)
            && local.y >= px(self.layout.header)
            && local.y < bounds.size.height)
            .then(|| f32::from(local.y) - self.layout.header)
    }

    /// Apply elapsed motion before the scroll view chooses which rows to build.
    /// Stop requesting frames once an endpoint has been presented.
    pub(super) fn advance(
        &mut self,
        reader: &GlassScrollReader,
        body: Pixels,
        now: Instant,
    ) -> bool {
        let Some((speed, last)) = &mut self.edge else {
            return false;
        };
        let limit = self.layout.limit(self.ids.len(), body);
        let dt = now.saturating_duration_since(*last).as_secs_f32().min(0.05);
        *last = now;
        let offset = (reader.vertical_offset() + px(*speed * dt)).clamp(px(0.), limit);
        reader.set_vertical_offset(offset);
        let more = if *speed > 0. {
            offset < limit
        } else {
            offset > px(0.)
        };
        if !more {
            self.edge = None;
        }
        more
    }

    fn destination(
        &self,
        pos: Point<Pixels>,
        bounds: Bounds<Pixels>,
        offset: Pixels,
    ) -> Option<(GlassTableMove, Pixels)> {
        if self.pointer.is_none() && (pos.y - self.start).abs() < px(4.) {
            return None;
        }
        let origin = px(self.layout.header + TOP) - offset;
        let y = self.local(pos, bounds)? - TOP + f32::from(offset);
        let extent = self.ids.len() as f32 * self.layout.row;
        if y < -TOP || y >= extent + END {
            return None;
        }
        // A hold at either limit can end inside the table's outer insets.
        let i = ((y.max(0.) / self.layout.row) as usize).min(self.ids.len().checked_sub(1)?);
        let target = self.ids[i];
        let after = y >= (i as f32 + 0.5) * self.layout.row;
        // The projection is in manual order and contains every sibling
        // of a visible row. Resolve the gap directly from that projection,
        // without searching the full sibling list on every animation frame.
        let row = self.ids[self.source.start];
        let parent = self.data.item(row).parent;
        if self.data.item(target).parent != parent {
            return None;
        }
        let line = if after {
            Self::after_subtree(&self.data, &self.ids, i)
        } else {
            i
        };
        let before = self
            .ids
            .get(line)
            .copied()
            .filter(|id| self.data.item(*id).parent == parent);
        let before = match &self.moving {
            Moving::One if (self.source.start..=self.source.end).contains(&line) => return None,
            Moving::One => before,
            Moving::Group(group) => group.anchor(before)?,
            Moving::Blocked => return None,
        };
        let request = GlassTableMove {
            row,
            parent,
            before,
        };
        let marker = origin + px(self.layout.row * line as f32);
        Some((
            request,
            marker.clamp(px(self.layout.header + 1.), bounds.size.height - px(1.)),
        ))
    }

    fn release(
        &self,
        pos: Point<Pixels>,
        bounds: Bounds<Pixels>,
        offset: Pixels,
    ) -> Option<GlassTableGroupMove> {
        let (request, _) = self.destination(pos, bounds, offset)?;
        match &self.moving {
            Moving::Group(group) => Some(GlassTableGroupMove {
                rows: group.rows.clone(),
                parent: request.parent,
                before: request.before,
            }),
            Moving::One => Some(request.into()),
            Moving::Blocked => None,
        }
    }
}

impl View {
    pub(super) fn begin_move(&self, id: usize, index: usize, y: Pixels, touch: bool, cx: &mut App) {
        self.live.update(cx, |live, _| {
            let ids = self.data.visible_rows(&live.state);
            if ids.get(index) != Some(&id) || live.state.sort().is_some() {
                return;
            }
            let mut grab = RowDrag::new(
                self.data.clone(),
                ids,
                index,
                self.layout,
                y,
                live.reader.vertical_offset(),
            );
            grab.touch = touch;
            if self.moves_selection(&live.state, id) {
                grab.with_selection(&live.state);
            }
            live.drag = Some(Drag::Row(grab));
        });
    }

    pub(super) fn grip(
        self: &Rc<Self>,
        id: usize,
        index: usize,
        selected: bool,
    ) -> impl IntoElement + use<> {
        let view = self.clone();
        canvas(
            move |bounds, w, _| {
                let side = bounds.size.height;
                let area =
                    Bounds::new(point(bounds.right() - side, bounds.top()), size(side, side));
                w.insert_hitbox(area, gpui::HitboxBehavior::Normal)
            },
            move |bounds, hit, w, _| {
                let center = hit.bounds.center();
                let color = rgb(if selected {
                    0xffffff
                } else if view.dark {
                    0xababab
                } else {
                    0x767676
                });
                for y in [-5., -1., 3.] {
                    w.paint_quad(fill(
                        Bounds::new(center + point(px(-8.), px(y)), size(px(16.), px(2.))),
                        color,
                    ));
                }
                w.on_mouse_event(move |e: &gpui::TouchDragEvent, phase, w, cx| {
                    if phase.bubble()
                        && matches!(e.phase, gpui::TouchPhase::Started)
                        && view.live.read(cx).drag.is_none()
                        && hit.is_hovered_at(e.start_position, w)
                        && view
                            .taps
                            .began_on(Target::Row(id), bounds, e.start_position)
                        && w.claim_touch_drag_along(e, gpui::Axis::Vertical)
                    {
                        view.focus(w, cx);
                        view.begin_move(id, index, e.start_position.y, true, cx);
                        cx.stop_propagation();
                    }
                });
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }

    pub(super) fn touch_separator(self: &Rc<Self>, index: usize) -> impl IntoElement + use<> {
        use crate::touch::{self, Capture, Drag as Motion};
        let view = self.clone();
        // Allow a little more room to find the separator by touch while
        // leaving the mouse cursor and ordinary header taps unchanged.
        let left = (self.slots[index].width / 2.).min(px(12.));
        let right = (self.slots[index + 1].width / 2.).min(px(12.));
        canvas(
            move |bounds, w, _| {
                let area = Bounds::new(
                    point(bounds.center().x - left, bounds.top()),
                    size(left + right, bounds.size.height),
                );
                w.insert_hitbox(area, gpui::HitboxBehavior::Normal)
            },
            move |_, hit, w, _| {
                // The extended grip overlaps sortable headers. Remember the
                // original divider without taking the tap away from the header.
                let targets = [hit];
                let down = view.clone();
                touch::drag_offer(w, &targets, move |at, _, cx| {
                    if at.is_some() || down.live.read(cx).pressed_separator(index) {
                        down.live.update(cx, |live, _| {
                            live.pending_resize = at.map(|p| TouchResize {
                                data: down.data.clone(),
                                slots: down.slots.clone(),
                                index,
                                origin: p.x,
                                at: p.x,
                            });
                        });
                    }
                });
                touch::on_drag(
                    w,
                    gpui::Axis::Horizontal,
                    targets,
                    view.live.clone(),
                    move |live| match &live.drag {
                        None if live.pressed_separator(index) => Capture::Available,
                        Some(Drag::TouchColumn(g)) if g.index == index => Capture::Tracking,
                        _ => Capture::Blocked,
                    },
                    move |target, event, w, cx| {
                        match event {
                            Motion::Start { at, .. } => {
                                view.focus(w, cx);
                                target.update(cx, |live, _| {
                                    if let Some(mut grab) = live.pending_resize.take() {
                                        grab.at = at;
                                        live.drag = Some(Drag::TouchColumn(grab));
                                    }
                                });
                            }
                            Motion::Move(at) => target.update(cx, |live, _| {
                                if let Some(Drag::TouchColumn(g)) = &mut live.drag {
                                    g.at = at;
                                }
                            }),
                            Motion::End(at) => view.edit(w, cx, |live| {
                                if let Some(Drag::TouchColumn(mut g)) = live.drag.take() {
                                    g.at = at;
                                    if g.preview() != g.slots {
                                        live.state.resize(&g.data, &g.slots, index, at - g.origin);
                                    }
                                }
                            }),
                            Motion::Cancel => target.update(cx, |live, _| live.drag = None),
                        }
                        w.refresh();
                    },
                );
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }

    pub(super) fn cancel_drag(&self, w: &mut Window, cx: &mut App) {
        self.edit(w, cx, |live| {
            if let Some(grab) = live.interrupt_drag() {
                *live.state.widths_mut() = grab.original;
            }
        });
        w.refresh();
    }

    fn drag(
        &self,
        pos: Point<Pixels>,
        bounds: Bounds<Pixels>,
        end: bool,
        w: &mut Window,
        cx: &mut App,
    ) {
        let Some(drag) = &self.live.read(cx).drag else {
            return;
        };
        if matches!(drag, Drag::Header(_)) {
            return self.track_header(pos, bounds, end, w, cx);
        }
        if matches!(drag, Drag::TouchColumn(_)) {
            return;
        }
        if matches!(drag, Drag::Column(_)) {
            self.edit(w, cx, |live| {
                if let Some(Drag::Column(grab)) = &live.drag {
                    if pos.x == grab.x {
                        live.state.widths_mut().clone_from(&grab.original);
                    } else {
                        live.state
                            .resize(&self.data, &grab.slots, grab.index, pos.x - grab.x);
                    }
                }
                if end {
                    live.drag = None;
                }
            });
            return;
        }
        let (request, click) = self.live.update(cx, |live, _| {
            let mut request = None;
            let mut click = None;
            match &mut live.drag {
                Some(Drag::Scroll(g)) => live.reader.set_vertical_offset(g.offset_at(pos.y)),
                Some(Drag::Row(g)) => {
                    if end {
                        let offset = live.reader.vertical_offset();
                        request = g.release(pos, bounds, offset);
                        if g.grouped()
                            && !g.touch
                            && g.pointer.is_none()
                            && (pos.y - g.start).abs() < px(4.)
                            && g.local(pos, bounds).is_some_and(|y| {
                                let top =
                                    TOP + g.layout.row * g.source.start as f32 - f32::from(offset);
                                (top..top + g.layout.row).contains(&y)
                            })
                        {
                            click = Some(g.ids[g.source.start]);
                        }
                    } else {
                        g.track(pos, bounds, Instant::now());
                    }
                }
                _ => {}
            }
            if end {
                if let Some(op) = &request {
                    if let Some(Drag::Row(grab)) = live.drag.take() {
                        live.expect_move(&self.data, op, Some(grab.origin));
                    }
                } else {
                    live.interrupt_drag();
                }
            }
            (request, click)
        });
        if let (Some(handler), Some(op)) = (&self.on_move, request) {
            (handler.submit)(op, w, cx);
        } else if let Some(id) = click {
            self.select(id, Modifiers::default(), w, cx);
        }
        w.refresh();
    }

    pub(super) fn tracking(self: &Rc<Self>) -> impl IntoElement + use<> {
        let tracking = self.clone();
        canvas(
            |_, _, _| (),
            move |bounds, _, w, cx| {
                // This overlay stays fixed while the rows scroll. If the
                // table itself moves, the old pointer coordinates no longer
                // describe the same row, divider or scrollbar.
                if tracking.live.read(cx).bounds != bounds {
                    tracking.live.update(cx, |live, cx| {
                        live.bounds = bounds;
                        live.taps.cancel();
                        live.pending_resize = None;
                        if live.drag.is_some() {
                            live.interrupt_drag();
                            // Rows and column previews already painted this frame.
                            w.defer(cx, |w, _| w.refresh());
                        }
                    });
                }
                let live = tracking.live.read(cx);
                if let Some(Drag::Header(grab)) = &live.drag {
                    grab.paint(bounds, px(tracking.layout.header), w);
                }
                if let Some(Drag::Row(grab)) = &live.drag
                    && let Some(pos) = grab.pointer
                    && let Some((_, y)) =
                        grab.destination(pos, bounds, live.reader.vertical_offset())
                {
                    let at = bounds.origin + point(px(LEFT), y - px(1.));
                    w.paint_quad(fill(
                        Bounds::new(at, size(bounds.size.width - px(LEFT + RIGHT), px(2.))),
                        rgb(0x007aff),
                    ));
                }
                // The original grip may leave the virtual viewport during
                // edge scrolling. Only the table owns motion and release.
                let touch = tracking.clone();
                w.on_mouse_event(move |e: &gpui::TouchDragEvent, phase, w, cx| {
                    use gpui::TouchPhase;
                    let drag = &touch.live.read(cx).drag;
                    if !phase.bubble()
                        || !(matches!(drag, Some(Drag::Row(g)) if g.touch)
                            || matches!(drag, Some(Drag::Header(g)) if g.touch))
                    {
                        return;
                    }
                    match e.phase {
                        TouchPhase::Started => return,
                        TouchPhase::Moved | TouchPhase::Ended => {
                            touch.drag(
                                e.position,
                                bounds,
                                matches!(e.phase, TouchPhase::Ended),
                                w,
                                cx,
                            );
                        }
                        TouchPhase::Cancelled => touch.cancel_drag(w, cx),
                    }
                    cx.stop_propagation();
                });
                let pointer = tracking.clone();
                w.on_mouse_event(move |e: &gpui::MouseDownEvent, phase, w, cx| {
                    if !phase.capture() {
                        return;
                    }
                    if pointer.live.read(cx).pending_resize.is_some() {
                        pointer
                            .live
                            .update(cx, |live, _| live.pending_resize = None);
                    }
                    if pointer
                        .live
                        .read(cx)
                        .drag
                        .as_ref()
                        .is_some_and(|drag| drag.superseded_by(e.button, w.is_touch_tap()))
                    {
                        pointer.cancel_drag(w, cx);
                    }
                });
                let moving = tracking.clone();
                w.on_mouse_event(move |e: &MouseMoveEvent, phase, w, cx| {
                    if phase.capture()
                        && moving
                            .live
                            .read(cx)
                            .drag
                            .as_ref()
                            .is_some_and(|d| !d.is_touch())
                    {
                        if e.pressed_button == Some(MouseButton::Left) {
                            moving.drag(e.position, bounds, false, w, cx);
                        } else {
                            moving.cancel_drag(w, cx);
                        }
                    }
                });
                w.on_mouse_event(move |e: &MouseUpEvent, phase, w, cx| {
                    if phase.capture()
                        && e.button == MouseButton::Left
                        && !w.is_touch_tap()
                        && !tracking
                            .live
                            .read(cx)
                            .drag
                            .as_ref()
                            .is_some_and(Drag::is_touch)
                    {
                        tracking.drag(e.position, bounds, true, w, cx);
                    }
                });
            },
        )
        .absolute()
        .size_full()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    fn table() -> Bounds<Pixels> {
        Bounds::new(point(px(20.), px(64.)), size(px(560.), px(264.)))
    }

    #[test]
    fn a_new_press_cannot_drop_the_previous_row_or_steal_a_direct_tap() {
        let data = GlassTableData::new(
            [GlassTableColumn::new("t", "Title", px(200.))],
            (1..=7).map(GlassTableRow::new),
        );
        let ids = data.visible_rows(&GlassTableState::default());
        let mut row = RowDrag::new(
            data,
            ids,
            0,
            Layout::new(GlassRowSize::Desktop, px(264.)),
            px(109.),
            px(0.),
        );
        let at = point(px(90.), px(203.));
        row.track(at, table(), Instant::now());
        // This location would otherwise commit a move on the next release.
        assert!(row.release(at, table(), px(0.)).is_some());
        let mut drag = Drag::Row(row);
        assert!(drag.superseded_by(MouseButton::Left, false));
        assert!(drag.superseded_by(MouseButton::Left, true));
        assert!(!drag.superseded_by(MouseButton::Right, false));
        let Drag::Row(row) = &mut drag else {
            unreachable!()
        };
        row.touch = true;
        assert!(!drag.superseded_by(MouseButton::Left, true));
        assert!(drag.superseded_by(MouseButton::Left, false));
    }

    #[test]
    fn divider_uses_the_same_snapshot_before_and_after_claiming_motion() {
        let table = || {
            GlassTableData::new(
                [
                    GlassTableColumn::new("t", "Title", px(160.)),
                    GlassTableColumn::new("n", "Count", px(100.)),
                ],
                [GlassTableRow::new(1)],
            )
        };
        let data = table();
        let state = GlassTableState::default();
        let slots = Rc::new(data.fit(&state, px(260.)));
        let grip = TouchResize {
            data: data.clone(),
            slots: slots.clone(),
            index: 0,
            origin: px(170.),
            at: px(200.),
        };
        let changed = grip.preview();
        let ids = data.visible_rows(&state);
        let replacement = table();
        assert!(grip.valid(&data, &slots));
        assert!(!grip.valid(&replacement, &slots));
        assert!(!grip.valid(&data, &changed));
        let drag = Drag::TouchColumn(grip);
        assert!(drag.valid(&data, &ids, &slots, false));
        assert!(!drag.valid(&replacement, &ids, &slots, false));
        assert!(!drag.valid(&data, &ids, &changed, false));
    }

    #[test]
    fn a_stationary_drag_advances_with_time_and_stops_outside_the_edge_or_at_a_limit() {
        let data = GlassTableData::new(
            [GlassTableColumn::new("t", "Title", px(200.))],
            (1..=13).map(GlassTableRow::new),
        );
        let ids = data.visible_rows(&GlassTableState::default());
        let mut grab = RowDrag::new(
            data,
            ids,
            0,
            Layout::new(GlassRowSize::Desktop, px(264.)),
            px(109.),
            px(0.),
        );
        let reader = GlassScrollReader::new();
        let body = px(231.);
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let bottom = point(px(120.), px(325.));
        grab.track(bottom, table(), start);
        // A stream of input at the same position must not reset the clock.
        grab.track(bottom, table(), at(20));
        assert!(grab.advance(&reader, body, at(30)));
        let offset = reader.vertical_offset();
        assert!(offset > px(9.) && offset < px(11.));
        // A slow frame cannot jump the whole viewport.
        assert!(grab.advance(&reader, body, at(1030)));
        assert!(reader.vertical_offset() - offset < px(ROW));
        let paused = reader.vertical_offset();
        for pos in [
            point(px(120.), px(190.)),
            point(px(120.), px(85.)),
            point(px(574.), px(325.)),
        ] {
            grab.track(pos, table(), at(1040));
            assert!(!grab.advance(&reader, body, at(1050)));
            assert_eq!(reader.vertical_offset(), paused);
        }
        grab.track(bottom, table(), at(1100));
        for ms in (1150..=1600).step_by(50) {
            grab.advance(&reader, body, at(ms));
        }
        assert_eq!(reader.vertical_offset(), px(91.));
        assert!(!grab.advance(&reader, body, at(1700)));
        let (request, marker) = grab
            .destination(bottom, table(), reader.vertical_offset())
            .unwrap();
        assert_eq!((request.before, marker), (None, px(254.)));
        let top = point(px(120.), px(94.));
        grab.track(top, table(), at(1800));
        for ms in (1850..=2300).step_by(50) {
            grab.advance(&reader, body, at(ms));
        }
        assert_eq!(reader.vertical_offset(), px(0.));
        assert!(!grab.advance(&reader, body, at(2400)));
        assert!(grab.destination(top, table(), px(0.)).is_none());
    }

    #[test]
    fn gaps_skip_open_subtrees_and_never_cross_a_parent_boundary() {
        let row = GlassTableRow::new;
        let folder = GlassDisclosureTableRow::new(row(1), [row(2), row(3)]);
        let data = GlassTableData::new(
            [GlassTableColumn::new("t", "Title", px(200.))],
            [folder.into(), row(4), row(5)],
        );
        let mut state = GlassTableState::default();
        state.set_expanded(1, true);
        let ids = data.visible_rows(&state);
        let grab = |index| {
            RowDrag::new(
                data.clone(),
                ids.clone(),
                index,
                Layout::new(GlassRowSize::Desktop, px(264.)),
                px(109. + ROW * index as f32),
                px(0.),
            )
        };
        let drop_at = |index, y| grab(index).destination(point(px(120.), px(y)), table(), px(0.));
        let (op, line) = drop_at(4, 115.).unwrap();
        assert_eq!((op.before, op.parent, line), (Some(4), None, px(105.)));
        let (op, _) = drop_at(1, 160.).unwrap();
        assert_eq!((op.before, op.parent), (None, Some(1)));
        assert!(drop_at(1, 181.).is_none());
        assert!(drop_at(0, 174.).is_none());
        assert!(drop_at(3, 115.).is_none());
        assert!(drop_at(4, 207.).is_none());
    }
}

//! Single-axis scrolling and fixed-cell collections. Persistent item state belongs to the host view.
use crate::GlassLayoutDirection;
mod bar;
mod grid_layout;
mod intrinsic;
pub use intrinsic::GlassIntrinsicGrid;
pub(crate) mod tap;
pub use bar::{GlassSafeAreaBar, GlassScrollEdgeStyle};
#[cfg(gpui_accesskit)]
use gpui::ScrollEvent as Wheel;
#[cfg(not(gpui_accesskit))]
use gpui::ScrollWheelEvent as Wheel;
use gpui::{
    Along, AnyElement, App, AvailableSpace, Axis, DispatchPhase, Div, ElementId, GlobalElementId,
    Pixels, ScrollHandle, Size, Stateful, StyleRefinement, Window, canvas, div, point, prelude::*,
    px, size,
};
use std::{
    cell::{Cell, OnceCell},
    ops::Range,
    rc::Rc,
};

/// Row spacing for lists and tables. This is a layout choice, so a change
/// between keyboard, mouse and touch never moves a row under the pointer.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum GlassRowSize {
    /// Preserve the standard 32 pt list and 24 pt table rows.
    #[default]
    Desktop,
    /// Reserve 44 pt rows and a wider disclosure control.
    Touch,
}

impl GlassRowSize {
    pub(crate) fn extent(self, desktop: f32) -> f32 {
        match self {
            Self::Desktop => desktop,
            Self::Touch => 44.,
        }
    }
}

// The opaque sidebar and the table share SwiftUI's solid selection fills.
pub(crate) fn opaque_selection(dark: bool, focused: bool) -> u32 {
    match (dark, focused) {
        (true, true) => 0x0059d1,
        (false, true) => 0x0064e1,
        (true, false) => 0x464646,
        (false, false) => 0xdcdcdc,
    }
}

/// Align an item within the scrolling axis, clamped at the two content edges.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassScrollAnchor {
    Start,
    Center,
    End,
}

// Window-local because two windows can dispatch input with the same coordinates.
// The counter lets a viewport tell whether an off-axis child passed this wheel
// event while GPUI was traversing its descendants.
#[derive(Clone, Default)]
struct WheelHandoffs(Rc<Cell<u64>>);

/// Keep one reader per scroll view. Clones share the position and next jump.
#[derive(Clone, Default)]
pub struct GlassScrollReader {
    handle: ScrollHandle,
    state: Rc<ReaderState>,
}

#[derive(Default)]
struct ReaderState {
    pending: Cell<Option<(usize, GlassScrollAnchor)>>,
    mirrored: Cell<bool>,
}

impl GlassScrollReader {
    pub fn new() -> Self {
        Self::default()
    }

    pub(crate) fn viewport(&self) -> gpui::Bounds<Pixels> {
        self.handle.bounds()
    }

    pub(crate) fn move_vertical(&self, offset: Pixels) -> bool {
        let next = offset.clamp(px(0.), self.handle.max_offset().along(Axis::Vertical));
        if next == self.vertical_offset() {
            return false;
        }
        self.set_vertical_offset(next);
        true
    }

    pub(crate) fn vertical_offset(&self) -> Pixels {
        -self.handle.offset().y
    }

    pub(crate) fn set_vertical_offset(&self, offset: Pixels) {
        self.state.pending.take();
        self.handle
            .set_offset(point(self.handle.offset().x, -offset));
    }

    // GPUI scrolls from the physical left. Keep that offset through a
    // change of bar widths, except when pinned to the logical start.
    // Eager content has no measured width yet. GPUI clamps the sentinel
    // to its real scroll range in prepaint, before laying out children.
    fn horizontal_offset(&self, mirrored: bool) -> f32 {
        let was_mirrored = self.state.mirrored.replace(mirrored);
        let left = -f32::from(self.handle.offset().x);
        if !mirrored && !was_mirrored {
            return left;
        }
        let limit = f32::from(self.handle.max_offset().along(Axis::Horizontal));
        let pinned = if was_mirrored {
            left >= limit
        } else {
            left <= 0.
        };
        if mirrored && pinned {
            f32::MAX
        } else if mirrored == was_mirrored {
            left
        } else {
            (limit - left).max(0.)
        }
    }

    /// Preserve the first visible row and the fraction scrolled through it.
    pub(crate) fn rescale_rows(&self, old: f32, new: f32) {
        if old != new && self.state.pending.get().is_none() {
            self.set_vertical_offset(self.vertical_offset() * (new / old));
        }
    }

    /// Use the nearest edge for both keyboard and assistive navigation.
    pub(crate) fn reveal_row(&self, index: usize, row: Pixels, viewport: Pixels) {
        let top = self.vertical_offset();
        let y = row * index as f32;
        if y < top {
            self.scroll_to(index, GlassScrollAnchor::Start);
        } else if y + row > top + viewport {
            self.scroll_to(index, GlassScrollAnchor::End);
        }
    }

    /// Request a jump on the next render. Notify the host after calling.
    /// The last request wins. Removed items clamp to the last available item.
    pub fn scroll_to(&self, index: usize, anchor: GlassScrollAnchor) {
        self.state.pending.set(Some((index, anchor)));
    }
}

#[derive(Clone, Copy)]
struct Tracks {
    count: usize,
    lanes: usize,
    cell: f32,
    gap: f32,
}

impl Tracks {
    fn stride(self) -> f32 {
        self.cell + self.gap
    }
    fn extent(self) -> f32 {
        (self.count.div_ceil(self.lanes) as f32 * self.stride() - self.gap).max(0.)
    }
    fn offset(
        self,
        length: f32,
        current: f32,
        jump: Option<(usize, GlassScrollAnchor)>,
        end_inset: f32,
    ) -> f32 {
        let offset = if let Some((index, anchor)) = jump {
            let track = index.min(self.count.saturating_sub(1)) / self.lanes;
            let fraction = match anchor {
                GlassScrollAnchor::Start => 0.,
                GlassScrollAnchor::Center => 0.5,
                GlassScrollAnchor::End => 1.,
            };
            let last = track + 1 == self.count.div_ceil(self.lanes);
            let inset = if last && anchor == GlassScrollAnchor::End {
                end_inset
            } else {
                0.
            };
            track as f32 * self.stride() - fraction * (length - self.cell) + inset
        } else {
            current
        };
        offset.clamp(0., (self.extent() + end_inset - length).max(0.))
    }
    fn visible(self, start: f32, end: f32) -> Range<usize> {
        if end <= start || end <= 0. || start >= self.extent() {
            return 0..0;
        }
        let first = ((start + self.gap) / self.stride()).floor() as usize;
        let last = (end / self.stride()).ceil() as usize;
        let index = |track: usize| track.saturating_mul(self.lanes).min(self.count);
        index(first)..index(last)
    }
}

fn dimension(p: Pixels, min: f32) -> f32 {
    let v = f32::from(p);
    if v.is_finite() { v.max(min) } else { min }
}

/// Single-axis scroll view for a content subtree or virtualized equal-sized cells.
/// The viewport length is in logical pixels. Content specifies its cross size. Fixed cells use the lane count.
pub struct GlassScrollView {
    id: ElementId,
    reader: GlassScrollReader,
    axis: Axis,
    length: f32,
    bars: bar::Bars,
    lanes: usize,
    gap: f32,
}

impl GlassScrollView {
    pub fn vertical(id: impl Into<ElementId>, reader: &GlassScrollReader, height: Pixels) -> Self {
        Self {
            id: id.into(),
            reader: reader.clone(),
            axis: Axis::Vertical,
            length: dimension(height, 0.),
            bars: bar::Bars::default(),
            lanes: 1,
            gap: 0.,
        }
    }

    pub fn horizontal(id: impl Into<ElementId>, reader: &GlassScrollReader, width: Pixels) -> Self {
        Self {
            axis: Axis::Horizontal,
            ..Self::vertical(id, reader, width)
        }
    }

    /// Mirror horizontal tracks, jumps and pinned bars, and the lanes of
    /// vertical grids. Custom subtrees passed to [Self::content] still own
    /// their internal child order.
    pub fn layout_direction(mut self, direction: GlassLayoutDirection) -> Self {
        self.bars.direction = direction;
        self
    }

    /// Reserve space for a pinned top or leading bar. Its inset scrolls away
    /// with the first item. An oversized start bar takes precedence.
    pub fn start_bar(mut self, bar: GlassSafeAreaBar) -> Self {
        self.bars.start = Some(bar);
        self
    }

    /// Reserve space for a pinned bottom or trailing bar. End-aligned items
    /// stop at its inner edge, including a partially filled grid track.
    pub fn end_bar(mut self, bar: GlassSafeAreaBar) -> Self {
        self.bars.end = Some(bar);
        self
    }

    /// Columns for a vertical grid or rows for a horizontal grid. One lane is a stack.
    pub fn lanes(mut self, count: usize) -> Self {
        self.lanes = count.max(1);
        self
    }

    /// Separation along both axes, without outer padding.
    pub fn gap(mut self, gap: Pixels) -> Self {
        self.gap = dimension(gap, 0.);
        self
    }

    fn viewport(&self, width: Pixels, height: Pixels) -> Stateful<Div> {
        div()
            .id(self.id.clone())
            .flex_none()
            .w(width)
            .h(height)
            .overflow_hidden()
            .track_scroll(&self.reader.handle)
    }

    // Use the same clamped, single-consumer route for a lazy canvas and an
    // ordinary subtree. GPUI's automatic overflow scrolling would additionally
    // move the parent and can translate an off-axis swipe into a row scroll.
    fn route_scroll(&self, viewport: Stateful<Div>) -> Stateful<Div> {
        let axis = self.axis;
        let handle = self.reader.handle.clone();
        let route = Rc::new(OnceCell::new());
        let measured = route.clone();
        // Mouse listeners bubble in reverse paint order. The last child samples
        // the window counter before descendant listeners run. It has no hitbox.
        let end = canvas(
            |_, _, _| (),
            move |_, (), window, _| {
                let handoffs = window.with_element_state(
                    &GlobalElementId::default(),
                    |state: Option<WheelHandoffs>, _| {
                        let count = state.unwrap_or_default();
                        (count.clone(), count)
                    },
                );
                let start = Rc::new(Cell::new(0));
                let _ = measured.set((
                    window.current_view(),
                    window.line_height(),
                    handoffs.clone(),
                    start.clone(),
                ));
                window.on_mouse_event(move |_: &Wheel, phase, _, _| {
                    if phase == DispatchPhase::Bubble {
                        start.set(handoffs.0.get());
                    }
                });
            },
        )
        .absolute()
        .w(px(0.))
        .h(px(0.));

        let scroll = move |event: &Wheel, window: &mut Window, cx: &mut App| {
            let Some((view, line_height, handoffs, start)) = route.get() else {
                return;
            };
            let delta = event.delta.pixel_delta(*line_height);
            if delta == gpui::Point::default() {
                return;
            }
            let diagonal = event.delta.precise() && delta.x != px(0.) && delta.y != px(0.);
            let dominant = if delta.x.abs() > delta.y.abs() {
                Axis::Horizontal
            } else {
                Axis::Vertical
            };
            if dominant != axis {
                window.report_touch_scroll(false);
                if diagonal {
                    handoffs.0.set(handoffs.0.get().wrapping_add(1));
                }
                return;
            }
            let mut step = delta.along(axis);
            if diagonal && start.get() != handoffs.0.get() {
                // SwiftUI applies the dominant pixel component twice when a
                // perpendicular child hands a diagonal to the scrolling parent.
                step += step;
            }
            let old = handle.offset();
            let limit = handle.max_offset().along(axis);
            let next = old.apply_along(axis, |p| (p + step).clamp(-limit, px(0.)));
            window.report_touch_scroll(next != old);
            if next != old {
                handle.set_offset(next);
                cx.notify(*view);
                // A partial step belongs to this viewport. At the edge the next
                // wheel event can bubble to an enclosing view.
                cx.stop_propagation();
            }
        };
        let viewport = viewport.child(end);
        #[cfg(gpui_accesskit)]
        let viewport = viewport.on_scroll(scroll);
        #[cfg(not(gpui_accesskit))]
        let viewport = viewport.on_scroll_wheel(scroll);
        viewport
    }

    /// Scroll an ordinary GPUI subtree. Children can have different sizes.
    /// The cross-axis extent is fixed and the content determines the scroll range.
    /// Grid lanes, cell gaps and index jumps apply only to `items`.
    pub fn content(self, cross_extent: Pixels, content: impl IntoElement) -> impl IntoElement {
        let cross = px(dimension(cross_extent, 0.));
        let length = px(self.length);
        self.reader.state.pending.take();
        let axis = self.axis;
        let (width, height) = match axis {
            Axis::Horizontal => (length, cross),
            Axis::Vertical => (cross, length),
        };
        let (start, end) = self.bars.insets(self.length);
        let child = div().flex_none().overflow_hidden().flex();
        let (viewport, child) = match axis {
            Axis::Horizontal => {
                let direction = self.bars.direction;
                let (left, right) = direction.edges(start, end);
                let offset = self.reader.horizontal_offset(direction.is_rtl());
                self.reader.handle.set_offset(point(px(-offset), px(0.)));
                let child = child
                    .h(cross)
                    .flex_row()
                    .pl(px(left))
                    .pr(px(right))
                    .when(direction.is_rtl(), |d| d.min_w(width).justify_end());
                (self.viewport(width, height).flex_row(), child)
            }
            Axis::Vertical => (
                self.viewport(width, height).flex_col(),
                child.w(cross).flex_col().pt(px(start)).pb(px(end)),
            ),
        };
        let viewport = self.route_scroll(viewport.flex().child(child.child(content)));
        self.bars
            .wrap(viewport, axis, width, height, &self.reader.handle)
    }

    /// Build only visible cells, including partially visible edges. The callback
    /// receives the source index, never the recycled position within the viewport.
    pub fn items<E: IntoElement>(
        self,
        count: usize,
        cell: Size<Pixels>,
        build: impl FnMut(usize, &mut Window, &mut App) -> E + 'static,
    ) -> impl IntoElement {
        self.items_with_end_inset(count, cell, px(0.), build)
    }

    pub(crate) fn items_with_end_inset<E: IntoElement>(
        self,
        count: usize,
        cell: Size<Pixels>,
        end_inset: Pixels,
        build: impl FnMut(usize, &mut Window, &mut App) -> E + 'static,
    ) -> impl IntoElement {
        self.keyed_items(count, cell, (px(0.), end_inset), |index| index, build)
    }

    // Preserve the GPUI element path and its accessibility peer when a
    // sorted item moves to a different viewport slot.
    pub(crate) fn keyed_items<E: IntoElement>(
        self,
        count: usize,
        cell: Size<Pixels>,
        (start_inset, end_inset): (Pixels, Pixels),
        key: impl Fn(usize) -> usize + 'static,
        mut build: impl FnMut(usize, &mut Window, &mut App) -> E + 'static,
    ) -> impl IntoElement {
        let horizontal = self.axis == Axis::Horizontal;
        let (main, cross) = if horizontal {
            (cell.width, cell.height)
        } else {
            (cell.height, cell.width)
        };
        let tracks = Tracks {
            count,
            lanes: self.lanes,
            cell: dimension(main, 1.),
            gap: self.gap,
        };
        let breadth = dimension(cross, 1.);
        let across = (breadth + tracks.gap) * tracks.lanes as f32 - tracks.gap;
        let xy = move |a, b| {
            if horizontal {
                (px(a), px(b))
            } else {
                (px(b), px(a))
            }
        };
        let (w, h) = xy(self.length, across);
        let (cw, ch) = xy(tracks.cell, breadth);
        // The leading padding scrolls with the content, so the outgoing row
        // can pass underneath a pinned header. Keep jump math in row space.
        let (start_bar, end_bar) = self.bars.insets(self.length);
        let leading = (start_bar + dimension(start_inset, 0.)).min(self.length - end_bar);
        // Keep the bar inset separate from the last-row breathing room
        // used by lists. Every jump must respect both fixed edges.
        let available = (self.length - leading - end_bar).max(0.);
        // A list that already fits can reveal every row without scrolling.
        let end_inset = if tracks.extent() > available {
            dimension(end_inset, 0.)
        } else {
            0.
        };
        let rtl = self.bars.direction.is_rtl();
        let mirrored = horizontal && rtl;
        let total = leading + tracks.extent() + end_inset + end_bar;
        let (full_w, full_h) = xy(
            if mirrored {
                total.max(self.length)
            } else {
                total
            },
            across,
        );
        let handle = &self.reader.handle;
        let current = if horizontal {
            self.reader.horizontal_offset(mirrored)
        } else {
            -f32::from(handle.offset().y)
        };
        let jump = self.reader.state.pending.take();
        let mut offset = tracks.offset(available, current, jump, end_inset);
        if mirrored && jump.is_some() {
            offset = (total - self.length - offset).max(0.);
        }
        let (x, y) = xy(-offset, 0.);
        handle.set_offset(point(x, y));

        let viewport = self.viewport(w, h);
        // Use the live content mask during prepaint. Wheel motion and parent clips
        // can both change the range after the host view has rendered.
        let viewport = viewport.child(
            canvas(
                move |bounds, window, cx| {
                    let mask = window.content_mask().bounds;
                    let (start, end) = if mirrored {
                        (bounds.right() - mask.right(), bounds.right() - mask.left())
                    } else if horizontal {
                        (mask.left() - bounds.left(), mask.right() - bounds.left())
                    } else {
                        (mask.top() - bounds.top(), mask.bottom() - bounds.top())
                    };
                    // A parent may clip the viewport across its lanes as well.
                    let cross = Tracks {
                        count: tracks.lanes,
                        lanes: 1,
                        cell: breadth,
                        gap: tracks.gap,
                    };
                    let lanes = if horizontal {
                        cross.visible(
                            (mask.top() - bounds.top()).into(),
                            (mask.bottom() - bounds.top()).into(),
                        )
                    } else if rtl {
                        cross.visible(
                            (bounds.right() - mask.right()).into(),
                            (bounds.right() - mask.left()).into(),
                        )
                    } else {
                        cross.visible(
                            (mask.left() - bounds.left()).into(),
                            (mask.right() - bounds.left()).into(),
                        )
                    };
                    let mut visible = Vec::<AnyElement>::new();
                    for index in
                        tracks.visible(f32::from(start) - leading, f32::from(end) - leading)
                    {
                        if !lanes.contains(&(index % tracks.lanes)) {
                            continue;
                        }
                        let (mut dx, dy) = xy(
                            leading + (index / tracks.lanes) as f32 * tracks.stride(),
                            (index % tracks.lanes) as f32 * (breadth + tracks.gap),
                        );
                        if rtl {
                            dx = bounds.size.width - dx - cw;
                        }
                        let mut item = div()
                            .id(key(index))
                            .w(cw)
                            .h(ch)
                            .child(build(index, window, cx))
                            .into_any_element();
                        item.prepaint_as_root(
                            bounds.origin + point(dx, dy),
                            size(AvailableSpace::Definite(cw), AvailableSpace::Definite(ch)),
                            window,
                            cx,
                        );
                        visible.push(item);
                    }
                    visible
                },
                |_, items, window, cx| {
                    for mut item in items {
                        item.paint(window, cx);
                    }
                },
            )
            .flex_none()
            .w(full_w)
            .h(full_h),
        );
        let viewport = self.route_scroll(viewport);
        self.bars.wrap(viewport, self.axis, w, h, handle)
    }
}

/// One explicit row. Missing trailing cells stay empty.
#[derive(Default)]
pub struct GlassGridRow {
    key: Option<ElementId>,
    cells: Vec<(grid_layout::Cell, AnyElement)>,
}

impl GlassGridRow {
    pub fn new() -> Self {
        Self::default()
    }
    pub fn cell(self, content: impl IntoElement) -> Self {
        self.span(1, content)
    }
    pub fn span(mut self, columns: u16, content: impl IntoElement) -> Self {
        self.cells.push((
            grid_layout::Cell {
                span: u32::from(columns.max(1)),
                ..Default::default()
            },
            content.into_any_element(),
        ));
        self
    }

    /// Keep local element state attached to this row across intrinsic grid edits.
    pub fn key(mut self, id: impl Into<ElementId>) -> Self {
        self.key = Some(id.into());
        self
    }

    /// Place a cell by its first baseline measured from its top edge.
    pub fn baseline(mut self, guide: Pixels, content: impl IntoElement) -> Self {
        self.cells.push((
            grid_layout::Cell {
                span: 1,
                guide: guide.into(),
                flags: grid_layout::BASELINE,
                ..Default::default()
            },
            content.into_any_element(),
        ));
        self
    }

    /// Fill the resolved track on one axis without contributing to its size.
    pub fn unsized_axis(mut self, axis: Axis, columns: u16, content: impl IntoElement) -> Self {
        let flags = match axis {
            Axis::Horizontal => grid_layout::FILL_WIDTH,
            Axis::Vertical => grid_layout::FILL_HEIGHT,
        };
        self.cells.push((
            grid_layout::Cell {
                span: u32::from(columns.max(1)),
                flags,
                ..Default::default()
            },
            content.into_any_element(),
        ));
        self
    }
}

/// An eager grid with equal-width columns and content-sized rows.
/// Use a scroll view with multiple lanes for long collections.
pub struct GlassGrid {
    inner: Div,
    columns: u16,
    rows: i16,
}

impl GlassGrid {
    pub fn new(columns: u16) -> Self {
        let columns = columns.max(1);
        Self {
            inner: div().grid().grid_cols(columns),
            columns,
            rows: 0,
        }
    }

    /// A row must fit in the declared column count.
    pub fn row(mut self, row: GlassGridRow) -> Self {
        self.rows = self.rows.checked_add(1).expect("too many grid rows");
        let mut remaining = self.columns;
        for (spec, content) in row.cells {
            assert!(
                spec.flags == 0,
                "baseline and unsized cells require GlassGrid::intrinsic"
            );
            let span = spec.span as u16;
            remaining = remaining
                .checked_sub(span)
                .expect("grid row exceeds column count");
            self.inner = self.inner.child(
                div()
                    .row_start(self.rows)
                    .col_span(span)
                    .min_w_0()
                    .flex()
                    .items_center()
                    .justify_center()
                    .child(content),
            );
        }
        self
    }
}

impl Styled for GlassGrid {
    fn style(&mut self) -> &mut StyleRefinement {
        self.inner.style()
    }
}

impl IntoElement for GlassGrid {
    type Element = Div;
    fn into_element(self) -> Div {
        self.inner
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use GlassScrollAnchor::*;

    const GRID: Tracks = Tracks {
        count: 1250,
        lanes: 3,
        cell: 40.,
        gap: 8.,
    };

    #[test]
    fn partial_edges_gaps_and_incomplete_last_row() {
        assert_eq!(GRID.visible(0., 256.), 0..18);
        assert_eq!(GRID.visible(40., 48.), 3..3);
        assert_eq!(GRID.visible(39., 49.), 0..6);
        assert_eq!(GRID.visible(-10., 0.), 0..0);
        assert_eq!(
            GRID.visible(GRID.extent() - 40., GRID.extent() + 30.),
            1248..1250
        );
    }

    #[test]
    fn anchors_and_content_shrink() {
        assert_eq!(GRID.offset(256., 0., Some((61, Center)), 0.), 852.);
        assert_eq!(GRID.offset(256., 0., Some((12, Start)), 0.), 192.);
        assert_eq!(
            GRID.offset(256., 0., Some((usize::MAX, End)), 0.),
            GRID.extent() - 256.
        );
        let small = Tracks { count: 2, ..GRID };
        assert_eq!(small.offset(256., 1000., None, 0.), 0.);
        let empty = Tracks { count: 0, ..GRID };
        assert_eq!(empty.offset(256., 60., Some((0, End)), 0.), 0.);
        assert_eq!(empty.visible(0., 100.), 0..0);
    }

    #[test]
    fn sidebar_end_inset_only_moves_the_last_row() {
        let rows = Tracks {
            count: 8,
            lanes: 1,
            cell: 32.,
            gap: 0.,
        };
        assert_eq!(rows.offset(192., 0., Some((6, End)), 10.), 32.);
        assert_eq!(rows.offset(192., 32., Some((7, End)), 10.), 74.);
        assert_eq!(rows.offset(192., 74., None, 10.), 74.);
        assert_eq!(rows.offset(192., 74., Some((2, Start)), 10.), 64.);
        assert!(rows.visible(256., 266.).is_empty());
    }

    #[test]
    fn large_collections_only_visit_intersecting_tracks() {
        let many = Tracks {
            count: 100_000,
            ..GRID
        };
        let start = many.offset(256., 0., Some((60_001, Center)), 0.);
        assert_eq!(many.visible(start, start + 256.), 59_991..60_012);
        let reader = GlassScrollReader::new();
        reader.scroll_to(7, Start);
        reader.clone().scroll_to(99, End);
        assert_eq!(reader.state.pending.take(), Some((99, End)));
        assert_eq!(reader.state.pending.get(), None);
    }

    #[test]
    #[should_panic(expected = "grid row exceeds column count")]
    fn oversize_row_is_not_silently_reflowed() {
        GlassGrid::new(2).row(GlassGridRow::new().cell("A").span(2, "B"));
    }
}

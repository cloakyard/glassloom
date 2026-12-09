//! Single-axis scrolling and fixed-cell collections. Persistent item state belongs to the host view.
#[cfg(gpui_accesskit)]
use gpui::ScrollEvent as Wheel;
#[cfg(not(gpui_accesskit))]
use gpui::ScrollWheelEvent as Wheel;
use gpui::{
    Along, AnyElement, App, AvailableSpace, Axis, Div, ElementId, Pixels, ScrollHandle, Size,
    Stateful, StyleRefinement, Window, canvas, div, point, prelude::*, px, size,
};
use std::{cell::Cell, ops::Range, rc::Rc};

/// Align an item within the scrolling axis, clamped at the two content edges.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassScrollAnchor {
    Start,
    Center,
    End,
}

/// Keep one reader per scroll view. Clones share the position and next jump.
#[derive(Clone, Default)]
pub struct GlassScrollReader {
    handle: ScrollHandle,
    pending: Rc<Cell<Option<(usize, GlassScrollAnchor)>>>,
}

impl GlassScrollReader {
    pub fn new() -> Self {
        Self::default()
    }

    pub(crate) fn vertical_offset(&self) -> Pixels {
        -self.handle.offset().y
    }

    /// Request a jump on the next render. Notify the host after calling.
    /// The last request wins. Removed items clamp to the last available item.
    pub fn scroll_to(&self, index: usize, anchor: GlassScrollAnchor) {
        self.pending.set(Some((index, anchor)));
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
    fn offset(self, length: f32, current: f32, jump: Option<(usize, GlassScrollAnchor)>) -> f32 {
        let offset = if let Some((index, anchor)) = jump {
            let track = index.min(self.count.saturating_sub(1)) / self.lanes;
            let fraction = match anchor {
                GlassScrollAnchor::Start => 0.,
                GlassScrollAnchor::Center => 0.5,
                GlassScrollAnchor::End => 1.,
            };
            track as f32 * self.stride() - fraction * (length - self.cell)
        } else {
            current
        };
        offset.clamp(0., (self.extent() - length).max(0.))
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

    /// Scroll an ordinary GPUI subtree. Children can have different sizes.
    /// The cross-axis extent is fixed and the content determines the scroll range.
    /// Grid lanes, cell gaps and index jumps apply only to `items`.
    pub fn content(self, cross_extent: Pixels, content: impl IntoElement) -> impl IntoElement {
        let cross = px(dimension(cross_extent, 0.));
        let length = px(self.length);
        self.reader.pending.take();
        let axis = self.axis;
        let handle = self.reader.handle.clone();
        let (width, height) = match axis {
            Axis::Horizontal => (length, cross),
            Axis::Vertical => (cross, length),
        };
        let child = div().flex_none().overflow_hidden().flex();
        let (viewport, child) = match axis {
            Axis::Horizontal => (
                self.viewport(width, height).flex_row(),
                child.h(cross).flex_row(),
            ),
            Axis::Vertical => (
                self.viewport(width, height).flex_col(),
                child.w(cross).flex_col(),
            ),
        };
        // Resolve line-based wheel units in the viewport's typography and
        // invalidate its owning view, as GPUI does for a scrolling div.
        let owner = Rc::new(Cell::new(None));
        let measured = owner.clone();
        let child = child.on_children_prepainted(move |_, window, _| {
            measured.set(Some((window.current_view(), window.line_height())));
        });
        let scroll = move |event: &Wheel, _: &mut Window, cx: &mut App| {
            let Some((view, line_height)) = owner.get() else {
                return;
            };
            let delta = event.delta.pixel_delta(line_height);
            let dominant = if delta.x.abs() > delta.y.abs() {
                Axis::Horizontal
            } else {
                Axis::Vertical
            };
            if dominant != axis {
                return;
            }
            let old = handle.offset();
            let limit = handle.max_offset().along(axis);
            let next = old.apply_along(axis, |p| (p + delta.along(axis)).clamp(-limit, px(0.)));
            if next != old {
                handle.set_offset(next);
                cx.notify(view);
                // A partial step belongs to this viewport. At the edge the next
                // wheel event can bubble to an enclosing view.
                cx.stop_propagation();
            }
        };
        let viewport = viewport.flex().child(child.child(content));
        #[cfg(gpui_accesskit)]
        let viewport = viewport.on_scroll(scroll);
        #[cfg(not(gpui_accesskit))]
        let viewport = viewport.on_scroll_wheel(scroll);
        viewport
    }

    /// Build only visible cells, including partially visible edges. The callback
    /// receives the source index, never the recycled position within the viewport.
    pub fn items<E: IntoElement>(
        self,
        count: usize,
        cell: Size<Pixels>,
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
        let (full_w, full_h) = xy(tracks.extent(), across);
        let handle = &self.reader.handle;
        let current = handle.offset();
        let offset = tracks.offset(
            self.length,
            -f32::from(if horizontal { current.x } else { current.y }),
            self.reader.pending.take(),
        );
        let (x, y) = xy(-offset, 0.);
        handle.set_offset(point(x, y));

        let viewport = self.viewport(w, h);
        let viewport = if horizontal {
            viewport.overflow_x_scroll()
        } else {
            viewport.overflow_y_scroll()
        };
        // Use the live content mask during prepaint. Wheel motion and parent clips
        // can both change the range after the host view has rendered.
        viewport.child(
            canvas(
                move |bounds, window, cx| {
                    let mask = window.content_mask().bounds;
                    let (start, end) = if horizontal {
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
                    } else {
                        cross.visible(
                            (mask.left() - bounds.left()).into(),
                            (mask.right() - bounds.left()).into(),
                        )
                    };
                    let mut visible = Vec::<AnyElement>::new();
                    for index in tracks.visible(start.into(), end.into()) {
                        if !lanes.contains(&(index % tracks.lanes)) {
                            continue;
                        }
                        let (dx, dy) = xy(
                            (index / tracks.lanes) as f32 * tracks.stride(),
                            (index % tracks.lanes) as f32 * (breadth + tracks.gap),
                        );
                        let mut item = div()
                            .id(index)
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
        )
    }
}

/// One explicit row. Missing trailing cells stay empty.
#[derive(Default)]
pub struct GlassGridRow(Vec<(u16, AnyElement)>);

impl GlassGridRow {
    pub fn new() -> Self {
        Self::default()
    }
    pub fn cell(self, content: impl IntoElement) -> Self {
        self.span(1, content)
    }
    pub fn span(mut self, columns: u16, content: impl IntoElement) -> Self {
        self.0.push((columns.max(1), content.into_any_element()));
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
        for (span, content) in row.0 {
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
        assert_eq!(GRID.offset(256., 0., Some((61, Center))), 852.);
        assert_eq!(GRID.offset(256., 0., Some((12, Start))), 192.);
        assert_eq!(
            GRID.offset(256., 0., Some((usize::MAX, End))),
            GRID.extent() - 256.
        );
        let small = Tracks { count: 2, ..GRID };
        assert_eq!(small.offset(256., 1000., None), 0.);
        let empty = Tracks { count: 0, ..GRID };
        assert_eq!(empty.offset(256., 60., Some((0, End))), 0.);
        assert_eq!(empty.visible(0., 100.), 0..0);
    }

    #[test]
    fn large_collections_only_visit_intersecting_tracks() {
        let many = Tracks {
            count: 100_000,
            ..GRID
        };
        let start = many.offset(256., 0., Some((60_001, Center)));
        assert_eq!(many.visible(start, start + 256.), 59_991..60_012);
        let reader = GlassScrollReader::new();
        reader.scroll_to(7, Start);
        reader.clone().scroll_to(99, End);
        assert_eq!(reader.pending.take(), Some((99, End)));
        assert_eq!(reader.pending.get(), None);
    }

    #[test]
    #[should_panic(expected = "grid row exceeds column count")]
    fn oversize_row_is_not_silently_reflowed() {
        GlassGrid::new(2).row(GlassGridRow::new().cell("A").span(2, "B"));
    }
}

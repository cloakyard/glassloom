//! Single-axis scrolling and virtualized collections. Persistent item state belongs to the host view.
use crate::GlassLayoutDirection;
mod bar;
mod edge;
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
    time::Instant,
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
    /// Reveal a clipped track with the smallest movement. Stay put if the
    /// entire track is visible or it already fills the unobscured viewport.
    Nearest,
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
    edge: edge::Edge,
    mirrored: Cell<bool>,
    motion: Cell<Option<ScrollMotion>>,
}

#[derive(Clone, Copy)]
struct ScrollMotion {
    jump: (usize, GlassScrollAnchor),
    started: Instant,
    from: Option<f32>,
}

impl ScrollMotion {
    fn sample(&mut self, now: Instant, current: f32, target: f32) -> Option<f32> {
        let from = *self.from.get_or_insert(current);
        let spring = crate::GlassSpring::smooth(crate::GlassSpring::SMOOTH_RESPONSE);
        let elapsed = now.saturating_duration_since(self.started);
        let value = spring.sample(from.into(), target.into(), 0., elapsed).value as f32;
        ((value - target).abs() >= 0.25).then_some(value)
    }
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
        self.state.edge.clear();
        self.state.motion.take();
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
        self.state.edge.clear();
        self.state.motion.take();
        self.state.pending.set(Some((index, anchor)));
    }

    /// Reveal a track with SwiftUI's smooth 350 ms response. Call once and
    /// notify the view. Direct input, a replacement jump or [Self::stop]
    /// cancels the motion. Reduce Motion at launch selects an immediate jump.
    pub fn scroll_to_animated(&self, index: usize, anchor: GlassScrollAnchor, cx: &App) {
        if crate::pair_motion::reduced_motion(cx) {
            self.scroll_to(index, anchor);
            return;
        }
        self.state.edge.clear();
        self.state.pending.take();
        self.state.motion.set(Some(ScrollMotion {
            jump: (index, anchor),
            started: Instant::now(),
            from: None,
        }));
    }

    /// Interrupt a smooth jump at the last rendered offset.
    pub fn stop(&self) {
        self.state.edge.clear();
        self.state.motion.take();
    }
}

/// The heights of rows in a vertical collection, or widths of columns
/// in a horizontal one. In a stack, each item occupies its own track.
///
/// Keep this index in the host and share it across renders. Rebuild it when
/// measurements change. Gaps, viewport length and bars are independent.
/// Jumps use direct lookup and scrolling uses two binary searches.
#[derive(Clone)]
pub struct GlassTrackSizes(Rc<[f64]>);

impl GlassTrackSizes {
    /// Supply one length per track in logical pixels, excluding gaps.
    /// Like uniform cells, nonfinite or subpixel lengths default to 1 pt.
    pub fn new(sizes: impl IntoIterator<Item = Pixels>) -> Self {
        // Sum in f64 so a long list of fractional lengths does not drift.
        let mut sum = 0.;
        let ends = sizes.into_iter().map(|v| {
            sum += f64::from(dimension(v, 1.));
            sum
        });
        Self(ends.collect())
    }

    pub fn len(&self) -> usize {
        self.0.len()
    }

    pub fn is_empty(&self) -> bool {
        self.0.is_empty()
    }

    fn boundary(&self, before: impl Fn(usize) -> bool) -> usize {
        let (mut left, mut right) = (0, self.len());
        while left < right {
            let mid = left + (right - left) / 2;
            if before(mid) {
                left = mid + 1;
            } else {
                right = mid;
            }
        }
        left
    }

    fn prefix(&self, track: usize) -> f64 {
        if track == 0 { 0. } else { self.0[track - 1] }
    }

    fn start(&self, track: usize, gap: f32) -> f64 {
        self.prefix(track) + track as f64 * f64::from(gap)
    }

    fn end(&self, track: usize, gap: f32) -> f64 {
        self.0[track] + track as f64 * f64::from(gap)
    }
}

#[derive(Clone)]
struct Tracks {
    count: usize,
    lanes: usize,
    cell: f32,
    gap: f32,
    sizes: Option<GlassTrackSizes>,
}

impl Tracks {
    fn stride(&self) -> f32 {
        self.cell + self.gap
    }
    fn extent(&self) -> f32 {
        if let Some(sizes) = &self.sizes {
            return if sizes.is_empty() {
                0.
            } else {
                sizes.end(sizes.len() - 1, self.gap) as f32
            };
        }
        (self.count.div_ceil(self.lanes) as f32 * self.stride() - self.gap).max(0.)
    }
    fn position(&self, track: usize) -> (f32, f32) {
        if let Some(sizes) = &self.sizes {
            // Derive the length before rounding the absolute position. At
            // 2^24 pt, neighboring 1 pt edges can map to the same f32.
            let size = sizes.0[track] - sizes.prefix(track);
            (sizes.start(track, self.gap) as f32, size as f32)
        } else {
            (track as f32 * self.stride(), self.cell)
        }
    }
    fn offset(
        &self,
        length: f32,
        current: f32,
        jump: Option<(usize, GlassScrollAnchor)>,
        end_inset: f32,
    ) -> f32 {
        if self.count == 0 {
            return 0.;
        }
        let offset = if let Some((index, anchor)) = jump {
            let track = index.min(self.count - 1) / self.lanes;
            let (start, size) = self.position(track);
            let end = start - (length - size);
            match anchor {
                GlassScrollAnchor::Start => start,
                GlassScrollAnchor::Center => start - (length - size) * 0.5,
                GlassScrollAnchor::End if track + 1 == self.count.div_ceil(self.lanes) => {
                    end + end_inset
                }
                GlassScrollAnchor::End => end,
                GlassScrollAnchor::Nearest => current.clamp(start.min(end), start.max(end)),
            }
        } else {
            current
        };
        offset.clamp(0., (self.extent() + end_inset - length).max(0.))
    }
    fn visible(&self, start: f32, end: f32) -> Range<usize> {
        if end <= start || end <= 0. {
            return 0..0;
        }
        let (first, last) = if let Some(sizes) = &self.sizes {
            (
                sizes.boundary(|i| sizes.end(i, self.gap) <= f64::from(start)),
                sizes.boundary(|i| sizes.start(i, self.gap) < f64::from(end)),
            )
        } else {
            if start >= self.extent() {
                return 0..0;
            }
            (
                ((start + self.gap) / self.stride()).floor() as usize,
                (end / self.stride()).ceil() as usize,
            )
        };
        let index = |track: usize| track.saturating_mul(self.lanes).min(self.count);
        index(first)..index(last)
    }
}

fn dimension(p: Pixels, min: f32) -> f32 {
    let v = f32::from(p);
    if v.is_finite() { v.max(min) } else { min }
}

/// Single-axis scroll view for a content subtree or virtualized tracks.
/// The viewport length is in logical pixels. Content specifies its cross size. Fixed cells use the lane count.
pub struct GlassScrollView {
    id: ElementId,
    reader: GlassScrollReader,
    axis: Axis,
    length: f32,
    bounce: bool,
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
            bounce: true,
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

    /// Allow a precise gesture to stretch and spring back at the outer
    /// scroll limits. Enabled by default. Reduce Motion disables the effect.
    pub fn scroll_bounce(mut self, enabled: bool) -> Self {
        self.bounce = enabled;
        self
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
    fn route_scroll(&self, viewport: Stateful<Div>, content: impl IntoElement) -> Stateful<Div> {
        let viewport = viewport.child(edge::Content {
            child: content.into_any_element(),
            axis: self.axis,
            reader: self.reader.clone(),
            bounce: self.bounce,
        });
        let axis = self.axis;
        let handle = self.reader.handle.clone();
        let wheel = self.reader.state.clone();
        let route = Rc::new(OnceCell::new());
        let measured = route.clone();
        let reader = self.reader.clone();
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
                let view = window.current_view();
                window.on_mouse_event(move |event: &Wheel, phase, window, cx| {
                    use gpui::TouchPhase;
                    let edge = &reader.state.edge;
                    if phase == DispatchPhase::Capture {
                        let bounds = reader.handle.bounds();
                        let length = bounds.size.along(axis).into();
                        if matches!(event.touch_phase, TouchPhase::Started)
                            && event.delta.precise()
                            && bounds.contains(&event.position)
                            && !crate::pair_motion::reduced_motion(cx)
                        {
                            edge.begin(length, Instant::now());
                        } else if matches!(
                            event.touch_phase,
                            TouchPhase::Ended | TouchPhase::Cancelled
                        ) && edge.finish(event.touch_phase, length, Instant::now())
                        {
                            cx.notify(view);
                            crate::request_glass_frame(window);
                        }
                    }
                    if phase == DispatchPhase::Bubble {
                        start.set(handoffs.0.get());
                    }
                });
            },
        )
        .absolute()
        .w(px(0.))
        .h(px(0.));

        let length = self.length;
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
            wheel.motion.set(None);
            let mut step = delta.along(axis);
            if diagonal && start.get() != handoffs.0.get() {
                // SwiftUI applies the dominant pixel component twice when a
                // perpendicular child hands a diagonal to the scrolling parent.
                step += step;
            }
            #[cfg(target_os = "macos")]
            if event.delta.precise() {
                unsafe extern "C" {
                    fn gpg_scroll_momentum() -> bool;
                }
                // Read the current AppKit event synchronously on the UI thread.
                // SwiftUI advanced about 43% of the raw distance after lift.
                if unsafe { gpg_scroll_momentum() } {
                    step *= edge::COAST_SCALE;
                }
            }
            let old = handle.offset();
            let limit = handle.max_offset().along(axis);
            if !event.delta.precise() {
                wheel.edge.clear();
            }
            let (position, stretched) = wheel.edge.step(
                old.along(axis).into(),
                step.into(),
                limit.into(),
                length,
                Instant::now(),
            );
            let next = old.apply_along(axis, |_| px(position));
            window.report_touch_scroll(next != old);
            if next != old || stretched {
                handle.set_offset(next);
                cx.notify(*view);
                crate::request_glass_frame(window);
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
    /// Grid lanes, cell gaps and index jumps apply only to `items` and `variable_items`.
    pub fn content(self, cross_extent: Pixels, content: impl IntoElement) -> impl IntoElement {
        let cross = px(dimension(cross_extent, 0.));
        let length = px(self.length);
        self.reader.state.motion.take();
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
        let viewport = self.route_scroll(viewport.flex(), child.child(content));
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

    /// Virtualize rows of varying heights or columns of varying widths.
    /// `cross` is one lane's width in a vertical view or height in a horizontal view.
    /// For example, a seven-item grid with three lanes needs three track sizes.
    /// Keep item state in the host, just as with [Self::items].
    ///
    /// # Panics
    /// Panics if the number of sizes does not equal the number of tracks.
    pub fn variable_items<E: IntoElement>(
        self,
        count: usize,
        cross: Pixels,
        sizes: GlassTrackSizes,
        build: impl FnMut(usize, &mut Window, &mut App) -> E + 'static,
    ) -> impl IntoElement {
        assert_eq!(
            sizes.len(),
            count.div_ceil(self.lanes),
            "expected one size per track"
        );
        let tracks = Tracks {
            count,
            lanes: self.lanes,
            cell: 0.,
            gap: self.gap,
            sizes: Some(sizes),
        };
        self.draw_tracks(tracks, cross, (px(0.), px(0.)), |index| index, build)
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
        build: impl FnMut(usize, &mut Window, &mut App) -> E + 'static,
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
            sizes: None,
        };
        self.draw_tracks(tracks, cross, (start_inset, end_inset), key, build)
    }

    fn draw_tracks<E: IntoElement>(
        self,
        tracks: Tracks,
        cross: Pixels,
        (start_inset, end_inset): (Pixels, Pixels),
        key: impl Fn(usize) -> usize + 'static,
        mut build: impl FnMut(usize, &mut Window, &mut App) -> E + 'static,
    ) -> impl IntoElement {
        let horizontal = self.axis == Axis::Horizontal;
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
        let motion = self.reader.state.motion.take();
        let jump = self
            .reader
            .state
            .pending
            .take()
            .or_else(|| motion.map(|m| m.jump));
        // Anchors, including a nearest-edge reveal, use logical coordinates.
        let current = if mirrored && jump.is_some() {
            (total - self.length - current).max(0.)
        } else {
            current
        };
        let mut offset = tracks.offset(available, current, jump, end_inset);
        if let Some(mut motion) = motion {
            let limit = (total - self.length).max(0.);
            if let Some(value) = motion.sample(Instant::now(), current.clamp(0., limit), offset) {
                self.reader.state.motion.set(Some(motion));
                offset = value.clamp(0., limit);
            }
        }
        if mirrored && jump.is_some() {
            offset = (total - self.length - offset).max(0.);
        }
        let (x, y) = xy(-offset, 0.);
        handle.set_offset(point(x, y));

        // A jump can be requested after this frame is built, then interrupted
        // before the next draw. The last painted handlers own that input.
        let pointer = self.reader.state.clone();
        let keyboard = self.reader.state.clone();
        let touch = self.reader.state.clone();
        let viewport = self
            .viewport(w, h)
            .capture_any_mouse_down(move |_, _, _| pointer.motion.set(None))
            .capture_key_down(move |_, _, _| keyboard.motion.set(None));
        let animating = self.reader.state.motion.get().is_some();
        // Use the live content mask during prepaint. Wheel motion and parent clips
        // can both change the range after the host view has rendered.
        let viewport = self.route_scroll(
            viewport,
            canvas(
                move |bounds, window, cx| {
                    if animating {
                        window.request_animation_frame();
                    }
                    let mask = window.content_mask().bounds;
                    // Touch can start before the first animation frame. The
                    // mask stays at the clipped viewport as the tracks move.
                    let hit = window.insert_hitbox(mask, gpui::HitboxBehavior::Normal);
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
                        sizes: None,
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
                    let indices =
                        tracks.visible(f32::from(start) - leading, f32::from(end) - leading);
                    let mut visible = Vec::<AnyElement>::new();
                    if lanes.is_empty() {
                        return (hit, visible);
                    }
                    // Jump straight to the clipped lanes instead of walking an
                    // arbitrarily wide grid and rejecting offscreen columns.
                    for base in indices.step_by(tracks.lanes) {
                        let (position, length) = tracks.position(base / tracks.lanes);
                        let (cw, ch) = xy(length, breadth);
                        for lane in lanes.start..lanes.end.min(tracks.count - base) {
                            let index = base + lane;
                            let (mut dx, dy) =
                                xy(leading + position, lane as f32 * (breadth + tracks.gap));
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
                    }
                    (hit, visible)
                },
                move |_, (hit, items), window, cx| {
                    // A tap becomes a mouse press only on lift. Stop on the
                    // initial contact without claiming its later tap or pan.
                    window.on_mouse_event(move |event: &gpui::TouchDragEvent, phase, w, _| {
                        if phase.capture()
                            && matches!(event.phase, gpui::TouchPhase::Started)
                            && event.position == event.start_position
                            && touch.motion.get().is_some()
                            && hit.is_hovered_at(event.position, w)
                        {
                            touch.motion.set(None);
                        }
                    });
                    for mut item in items {
                        item.paint(window, cx);
                    }
                },
            )
            .flex_none()
            .w(full_w)
            .h(full_h),
        );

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
        sizes: None,
    };

    fn varied(count: usize, lanes: usize) -> Tracks {
        let sizes = GlassTrackSizes::new(
            (0..count.div_ceil(lanes)).map(|i| px([48., 72., 56., 80.][i % 4])),
        );
        Tracks {
            count,
            lanes,
            cell: 0.,
            gap: 8.,
            sizes: Some(sizes),
        }
    }

    #[test]
    fn measured_stacks_reveal_only_the_clipped_interval() {
        let tracks = varied(16, 1);
        assert_eq!(tracks.extent(), 1144.);
        assert_eq!(tracks.offset(240., 0., Some((5, Center)), 0.), 260.);
        assert_eq!(tracks.offset(240., 0., Some((15, End)), 0.), 904.);
        assert_eq!(tracks.offset(240., 904., Some((10, Start)), 0.), 712.);
        assert_eq!(tracks.offset(240., 712., Some((8, Nearest)), 0.), 576.);
        assert_eq!(tracks.offset(240., 576., Some((10, Nearest)), 0.), 576.);
        assert_eq!(tracks.offset(240., 0., Some((10, Nearest)), 0.), 528.);
        // A 72 pt track already covers this 32 pt viewport.
        assert_eq!(tracks.offset(32., 80., Some((1, Nearest)), 0.), 80.);
        assert_eq!(tracks.visible(48., 56.), 1..1);
        assert_eq!(tracks.visible(47.9, 56.1), 0..2);
        let empty = varied(0, 1);
        assert_eq!(empty.visible(0., 100.), 0..0);
        assert_eq!(empty.offset(240., 92., Some((15, End)), 0.), 0.);
    }

    #[test]
    fn tiny_tracks_keep_their_length_beyond_the_single_precision_integer_range() {
        let origin = 16_777_216.;
        let mut tracks = varied(5, 1);
        tracks.gap = 0.;
        tracks.sizes = Some(GlassTrackSizes::new([origin, 1., 1., 1.25, 1.25].map(px)));
        assert_eq!(tracks.visible(origin, origin + 2.), 1..3);
        for (index, length) in [(1, 1.), (2, 1.), (3, 1.25), (4, 1.25)] {
            assert_eq!(tracks.position(index).1, length);
        }
        // Even the very last item can straddle an otherwise rounded edge.
        tracks.sizes = Some(GlassTrackSizes::new([origin, 1.].map(px)));
        tracks.count = 2;
        assert_eq!(tracks.visible(origin, origin + 2.), 1..2);
        tracks.gap = 0.125;
        assert_eq!(tracks.position(1).1, 1.);
    }

    #[test]
    fn binary_search_agrees_with_each_intersection_in_ragged_grids() {
        for lanes in [1, 2, 3, 4, 8] {
            let tracks = varied(31, lanes);
            for width in [1., 8., 21.5, 240.] {
                for origin in -90..(tracks.extent() as i32 + 2) {
                    let from = origin as f32;
                    let to = from + width;
                    let wanted = (0..31).filter(|i| {
                        let (start, length) = tracks.position(i / lanes);
                        start < to && from < start + length
                    });
                    assert!(tracks.visible(from, to).eq(wanted));
                }
            }
        }
    }

    #[test]
    fn dimensions_and_gap_changes_keep_the_shared_index_valid() {
        let sizes = GlassTrackSizes::new([f32::INFINITY, f32::NAN, -20., 0., 8.25].map(px));
        let mut tracks = varied(5, 1);
        tracks.sizes = Some(sizes);
        assert_eq!(tracks.extent(), 44.25);
        tracks.gap = 1.5;
        assert_eq!(tracks.position(4), (10., 8.25));
        assert_eq!(tracks.visible(3.5, 5.), 2..2);
        assert_eq!(tracks.visible(10., 11.), 4..5);
        let hits = Cell::new(0);
        let many = GlassTrackSizes::new((0..100_000).map(|_| px(2.3)));
        assert_eq!(
            many.boundary(|i| {
                hits.set(hits.get() + 1);
                i < 98_000
            }),
            98_000
        );
        assert!(hits.get() <= 17);
        assert_eq!(many.end(99_999, 0.) as f32, 230_000.);
    }

    #[test]
    #[should_panic(expected = "expected one size per track")]
    fn invalid_track_index_fails_before_requesting_cells() {
        let reader = GlassScrollReader::new();
        let wrong = GlassTrackSizes::new([px(10.), px(20.)]);
        let _ = GlassScrollView::vertical("sample", &reader, px(240.))
            .lanes(3)
            .variable_items(7, px(88.), wrong, |_, _, _| div());
    }

    #[test]
    fn jump_animation_uses_the_launch_offset_and_sleeps_at_rest() {
        use std::time::Duration;
        let started = Instant::now();
        let mut motion = ScrollMotion {
            jump: (5, Center),
            started,
            from: None,
        };
        assert_eq!(motion.sample(started, 0., 260.), Some(0.));
        for hz in [60, 120] {
            let mut current = 0.;
            for frame in 1..=hz {
                let now = started + Duration::from_secs_f64(frame as f64 / hz as f64);
                let next = motion.sample(now, current, 260.).unwrap_or(260.);
                assert!(next >= current && next <= 260.);
                current = next;
            }
            assert_eq!(current, 260.);
        }
        assert_eq!(
            motion.sample(started + Duration::from_secs(1), 0., 260.),
            None
        );
        let reader = GlassScrollReader::new();
        reader.state.motion.set(Some(motion));
        reader.clone().scroll_to(3, Start);
        assert!(reader.state.motion.get().is_none());
        assert_eq!(reader.state.pending.get(), Some((3, Start)));
    }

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
            sizes: None,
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

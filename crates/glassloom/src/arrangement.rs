//! Two live children in a bounded slot. Reflow changes frames, never identity.
use crate::GlassGeometryReader;
use gpui::{AnyElement, App, Axis, Bounds, Pixels, Size, Window, div, point, prelude::*, px, size};

/// Where the secondary view sits relative to the primary view.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassArrangementPlacement {
    /// Only the primary child is mounted.
    PrimaryOnly,
    Beside,
    Below,
    OverlayTrailing,
    OverlayBottom,
}

/// Positions in the local coordinate system of a GlassArrangementView.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassArrangementFrames {
    pub primary: Bounds<Pixels>,
    pub secondary: Bounds<Pixels>,
    pub placement: GlassArrangementPlacement,
}

/// Choose a split if both children fit their minimum sizes. In landscape try
/// columns first, in portrait try rows first. If neither fits, place the second
/// child over the trailing or bottom edge. The overlay intercepts pointer input
/// inside its frame. The host controls whether that child should be shown.
#[derive(IntoElement)]
pub struct GlassArrangementView {
    primary: AnyElement,
    secondary: AnyElement,
    primary_min: Size<Pixels>,
    secondary_min: Size<Pixels>,
    fraction: f32,
    gap: Pixels,
    rtl: bool,
    overlay: bool,
    axis: Option<Axis>,
    compact: bool,
}

fn extent(n: Pixels) -> Pixels {
    if f32::from(n).is_finite() {
        n.max(px(0.))
    } else {
        px(0.)
    }
}

impl GlassArrangementView {
    pub fn new(primary: impl IntoElement, secondary: impl IntoElement) -> Self {
        Self {
            primary: primary.into_any_element(),
            secondary: secondary.into_any_element(),
            primary_min: size(px(280.), px(160.)),
            secondary_min: size(px(160.), px(96.)),
            fraction: 1. / 3.,
            gap: px(0.),
            rtl: false,
            overlay: false,
            axis: None,
            compact: false,
        }
    }

    pub fn minimum_sizes(mut self, primary: Size<Pixels>, secondary: Size<Pixels>) -> Self {
        self.primary_min = primary.map(extent);
        self.secondary_min = secondary.map(extent);
        self
    }

    /// Fraction of the usable split axis after subtracting the gap. Minimum
    /// sizes take precedence. In an overlay, the primary gets the full frame.
    pub fn secondary_fraction(mut self, fraction: f32) -> Self {
        if fraction.is_finite() {
            self.fraction = fraction.clamp(0., 1.);
        }
        self
    }

    pub fn gap(mut self, gap: Pixels) -> Self {
        self.gap = extent(gap);
        self
    }

    pub fn right_to_left(mut self, rtl: bool) -> Self {
        self.rtl = rtl;
        self
    }

    /// Force overlay placement even if a split fits.
    pub fn overlay(mut self, overlay: bool) -> Self {
        self.overlay = overlay;
        self
    }

    /// Restrict the split and any fallback overlay to one axis. By default
    /// the proposed size and both children's minima determine the axis.
    pub fn axis(mut self, axis: Axis) -> Self {
        self.axis = Some(axis);
        self
    }

    /// Use a host's compact size class. Hide the secondary child completely,
    /// including its input and accessibility elements, until regular again.
    pub fn compact(mut self, compact: bool) -> Self {
        self.compact = compact;
        self
    }

    pub fn frames(&self, available: Size<Pixels>) -> GlassArrangementFrames {
        use GlassArrangementPlacement::*;
        let available = available.map(extent);
        if self.compact {
            return GlassArrangementFrames {
                primary: Bounds::new(point(px(0.), px(0.)), available),
                secondary: Bounds::default(),
                placement: PrimaryOnly,
            };
        }
        let (w, h) = (available.width, available.height);
        let (a, b) = (self.primary_min, self.secondary_min);
        let columns = w >= a.width + b.width + self.gap && h >= a.height.max(b.height);
        let rows = h >= a.height + b.height + self.gap && w >= a.width.max(b.width);
        let horizontal = match self.axis {
            Some(Axis::Horizontal) => true,
            Some(Axis::Vertical) => false,
            None if self.overlay || columns == rows => w >= h,
            None => columns,
        };
        let overlay = self.overlay || !(if horizontal { columns } else { rows });
        let axis = |s: Size<Pixels>| if horizontal { s.width } else { s.height };
        let length = axis(available);
        let usable = if overlay { length } else { length - self.gap };
        let max = if overlay {
            length
        } else {
            (usable - axis(a)).max(px(0.))
        };
        let share = (usable * self.fraction).max(axis(b)).min(max);
        let rest = if overlay {
            length
        } else {
            (usable - share).max(px(0.))
        };
        let mirrored = horizontal && self.rtl;
        let frame = |start, span| {
            if horizontal {
                Bounds::new(point(start, px(0.)), size(span, h))
            } else {
                Bounds::new(point(px(0.), start), size(w, span))
            }
        };
        GlassArrangementFrames {
            primary: frame(if mirrored { length - rest } else { px(0.) }, rest),
            secondary: frame(if mirrored { px(0.) } else { length - share }, share),
            placement: match (horizontal, overlay) {
                (true, false) => Beside,
                (false, false) => Below,
                (true, true) => OverlayTrailing,
                (false, true) => OverlayBottom,
            },
        }
    }
}

impl RenderOnce for GlassArrangementView {
    fn render(self, _: &mut Window, _: &mut App) -> impl IntoElement {
        GlassGeometryReader::new(move |geometry| {
            let layout = self.frames(geometry.frame.size);
            let pane = |id: &'static str, frame: Bounds<Pixels>| {
                div()
                    .id(id)
                    .absolute()
                    .left(frame.left())
                    .top(frame.top())
                    .w(frame.size.width)
                    .h(frame.size.height)
                    .overflow_hidden()
            };
            div()
                .relative()
                .size_full()
                .child(pane("primary", layout.primary).child(self.primary))
                .when(!self.compact, |view| {
                    view.child(
                        pane("secondary", layout.secondary)
                            .occlude()
                            .child(self.secondary),
                    )
                })
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use GlassArrangementPlacement::*;

    fn layout() -> GlassArrangementView {
        GlassArrangementView::new(div(), div())
            .minimum_sizes(size(px(300.), px(158.)), size(px(160.), px(92.)))
            .gap(px(12.))
    }

    #[test]
    fn compact_size_class_returns_to_the_same_fixed_split() {
        let view = layout()
            .minimum_sizes(size(px(0.), px(0.)), size(px(0.), px(0.)))
            .secondary_fraction(0.5)
            .gap(px(0.))
            .axis(Axis::Horizontal);
        let slot = size(px(310.), px(240.));
        let regular = view.frames(slot);
        assert_eq!(regular.primary.right(), px(155.));
        assert_eq!(regular.secondary.left(), px(155.));
        let view = view.compact(true);
        let single = view.frames(slot);
        assert_eq!(single.placement, PrimaryOnly);
        assert_eq!(single.primary.size, slot);
        assert_eq!(single.secondary, Bounds::default());
        assert_eq!(view.compact(false).frames(slot), regular);
    }

    #[test]
    fn pinned_axis_never_silently_switches_orientation() {
        let slot = size(px(310.), px(450.));
        let vertical = layout().axis(Axis::Vertical);
        assert_eq!(vertical.frames(slot).placement, Below);
        assert_eq!(
            vertical
                .overlay(true)
                .frames(size(px(800.), px(450.)))
                .placement,
            OverlayBottom
        );
        let fit = layout()
            .right_to_left(true)
            .axis(Axis::Horizontal)
            .frames(slot);
        assert_eq!(fit.placement, OverlayTrailing);
        assert_eq!(fit.secondary.left(), px(0.));
        assert_eq!(fit.primary.size, slot);
    }

    #[test]
    fn exact_fit_reserves_both_minima_before_applying_the_fraction() {
        let view = layout().secondary_fraction(0.9);
        let fit = view.frames(size(px(472.), px(282.)));
        assert_eq!(fit.placement, Beside);
        assert_eq!(fit.primary.right(), px(300.));
        assert_eq!(fit.secondary.left(), px(312.));
        assert_eq!(fit.secondary.right(), px(472.));

        let rows = view.frames(size(px(471.75), px(262.)));
        assert_eq!(rows.placement, Below);
        assert_eq!(rows.primary.bottom(), px(158.));
        assert_eq!(rows.secondary.top(), px(170.));
        assert_eq!(rows.secondary.right(), px(471.75));
        let compact = view.frames(size(px(471.75), px(261.75)));
        assert_eq!(compact.placement, OverlayTrailing);
        assert_eq!(compact.primary.right(), compact.secondary.right());
    }

    #[test]
    fn mirrored_split_and_forced_overlay_keep_local_edges() {
        let view = layout().secondary_fraction(0.).right_to_left(true);
        let wide = size(px(640.), px(400.));
        let split = view.frames(wide);
        assert_eq!(split.secondary.left(), px(0.));
        assert_eq!(split.secondary.right(), px(160.));
        assert_eq!(split.primary.left(), px(172.));
        assert_eq!(split.primary.right(), wide.width);
        let view = view.overlay(true);
        let cover = view.frames(wide);
        assert_eq!(cover.secondary, split.secondary);
        assert_eq!(cover.primary, Bounds::new(point(px(0.), px(0.)), wide));
        let bottom = view.frames(size(px(300.), px(400.)));
        assert_eq!(bottom.placement, OverlayBottom);
        assert_eq!(bottom.secondary.top(), px(308.));
        assert_eq!(bottom.secondary.bottom(), bottom.primary.bottom());
    }

    #[test]
    fn invalid_space_and_a_slot_smaller_than_either_child_stay_bounded() {
        let view = layout().gap(px(f32::INFINITY)).secondary_fraction(f32::NAN);
        let tiny = view.frames(size(px(-1.), px(40.)));
        assert_eq!(tiny.primary.size, size(px(0.), px(40.)));
        assert_eq!(tiny.primary, tiny.secondary);
        let tall = view.frames(size(px(480.), px(600.)));
        assert_eq!(tall.placement, Below);
        assert_eq!(tall.primary.bottom(), tall.secondary.top());
        assert_eq!(tall.secondary.size.height, px(200.));
    }
}

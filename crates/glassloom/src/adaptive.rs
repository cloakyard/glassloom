//! Proposal-dependent layout inside a bounded parent.
use gpui::{
    AnyElement, App, AvailableSpace, Bounds, Pixels, Size, Window, canvas, div, point, prelude::*,
    px, size,
};

#[derive(Clone, Copy)]
enum Fit {
    Horizontal,
    Vertical,
    Both,
}

impl Fit {
    fn ideal(self, bounds: Size<Pixels>) -> Size<AvailableSpace> {
        use AvailableSpace::{Definite, MaxContent};
        match self {
            Self::Horizontal => size(MaxContent, Definite(bounds.height)),
            Self::Vertical => size(Definite(bounds.width), MaxContent),
            Self::Both => size(MaxContent, MaxContent),
        }
    }

    fn accepts(self, child: Size<Pixels>, bounds: Size<Pixels>) -> bool {
        (matches!(self, Self::Vertical) || child.width <= bounds.width)
            && (matches!(self, Self::Horizontal) || child.height <= bounds.height)
    }
}

/// Fill a bounded slot with the first child whose ideal size fits on the
/// selected axes. The last child is always eligible, even when it overflows.
/// Give alternatives intrinsic or explicit sizes on the axes being tested.
/// Only the chosen child is prepainted and receives pointer input.
#[derive(IntoElement)]
pub struct GlassViewThatFits {
    axes: Fit,
    children: Vec<Alternative>,
}

enum Alternative {
    Measured(AnyElement),
    Fixed(Size<Pixels>, Box<dyn FnOnce() -> AnyElement>),
}

impl GlassViewThatFits {
    pub fn horizontal() -> Self {
        Self {
            axes: Fit::Horizontal,
            children: Vec::new(),
        }
    }
    pub fn vertical() -> Self {
        Self {
            axes: Fit::Vertical,
            children: Vec::new(),
        }
    }
    pub fn both() -> Self {
        Self {
            axes: Fit::Both,
            children: Vec::new(),
        }
    }

    /// Test a known size without building or measuring rejected alternatives.
    /// Only the selected builder runs, once per element instance. It receives
    /// a fixed frame centered in the slot. Use `.size_full()` on the child to
    /// fill that frame. As with `child`, the final option may overflow.
    ///
    /// Use `child` for intrinsic sizes such as translated labels. Keep stateful
    /// controls in the parent and pass the same entities to each builder.
    ///
    /// # Panics
    ///
    /// Panics if either dimension is negative or nonfinite.
    pub fn fixed<E: IntoElement>(
        mut self,
        extent: Size<Pixels>,
        build: impl FnOnce() -> E + 'static,
    ) -> Self {
        assert!(
            [extent.width, extent.height]
                .into_iter()
                .all(|v| f32::from(v).is_finite() && v >= px(0.)),
            "Expected finite, nonnegative dimensions"
        );
        self.children.push(Alternative::Fixed(
            extent,
            Box::new(move || {
                div()
                    .w(extent.width)
                    .h(extent.height)
                    .child(build())
                    .into_any_element()
            }),
        ));
        self
    }
}

impl ParentElement for GlassViewThatFits {
    fn extend(&mut self, children: impl IntoIterator<Item = AnyElement>) {
        self.children
            .extend(children.into_iter().map(Alternative::Measured));
    }
}

// Parent layout snaps half pixels in opposite directions on different
// backends. Break ties at the final absolute origin without adding a
// second systematic bias toward either edge.
fn center(origin: Pixels, slot: Pixels, child: Pixels, scale: f32) -> Pixels {
    let position = origin + (slot - child) * 0.5;
    px((f32::from(position) * scale).round_ties_even() / scale)
}

impl RenderOnce for GlassViewThatFits {
    fn render(self, _: &mut Window, _: &mut App) -> impl IntoElement {
        canvas(
            move |bounds, w, cx| {
                let mut options = self.children.into_iter().enumerate().peekable();
                while let Some((index, candidate)) = options.next() {
                    let last = options.peek().is_none();
                    // Reject fixed alternatives before entering their ID scope.
                    let (mut child, measure) = match candidate {
                        Alternative::Fixed(extent, build) => {
                            if !last && !self.axes.accepts(extent, bounds.size) {
                                continue;
                            }
                            (build(), false)
                        }
                        Alternative::Measured(child) => (child, !last),
                    };
                    let selected = w.with_id(("fit", index), |w| {
                        if measure {
                            let ideal = child.layout_as_root(self.axes.ideal(bounds.size), w, cx);
                            if !self.axes.accepts(ideal, bounds.size) {
                                return false;
                            }
                        }
                        let actual =
                            child.layout_as_root(bounds.size.map(AvailableSpace::Definite), w, cx);
                        let scale = w.scale_factor();
                        let origin = point(
                            center(bounds.origin.x, bounds.size.width, actual.width, scale),
                            center(bounds.origin.y, bounds.size.height, actual.height, scale),
                        );
                        child.prepaint_at(origin, w, cx);
                        true
                    });
                    if selected {
                        return Some((index, child));
                    }
                }
                None
            },
            |_, selected, w, cx| {
                if let Some((index, mut child)) = selected {
                    w.with_id(("fit", index), |w| child.paint(w, cx));
                }
            },
        )
        .size_full()
    }
}

/// A single layout pass, in logical pixels relative to the window's content.
#[derive(Clone, Copy, Debug)]
pub struct GlassGeometry {
    pub frame: Bounds<Pixels>,
    pub scale_factor: f32,
}

impl GlassGeometry {
    /// The reader's bounds with the origin reset to zero.
    pub fn local(self) -> Bounds<Pixels> {
        Bounds::new(Default::default(), self.frame.size)
    }

    /// Translate to another reader's origin in the same window and frame.
    pub fn relative_to(self, ancestor: Self) -> Bounds<Pixels> {
        Bounds::new(self.frame.origin - ancestor.frame.origin, self.frame.size)
    }
}

/// Build content at the top left of a bounded slot using its resolved geometry.
/// Reading geometry never feeds a second size request back into the parent.
#[derive(IntoElement)]
pub struct GlassGeometryReader(Box<dyn FnOnce(GlassGeometry) -> AnyElement>);

impl GlassGeometryReader {
    pub fn new<E: IntoElement>(build: impl FnOnce(GlassGeometry) -> E + 'static) -> Self {
        Self(Box::new(move |geometry| build(geometry).into_any_element()))
    }
}

impl RenderOnce for GlassGeometryReader {
    fn render(self, _: &mut Window, _: &mut App) -> impl IntoElement {
        canvas(
            move |bounds, w, cx| {
                let mut child = (self.0)(GlassGeometry {
                    frame: bounds,
                    scale_factor: w.scale_factor(),
                });
                child.prepaint_as_root(
                    bounds.origin,
                    bounds.size.map(AvailableSpace::Definite),
                    w,
                    cx,
                );
                child
            },
            |_, mut child, w, cx| child.paint(w, cx),
        )
        .size_full()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn declaring_an_alternative_does_not_construct_its_contents() {
        let option = GlassViewThatFits::both().fixed(size(px(0.), px(12.5)), || -> gpui::Div {
            panic!("builder ran without a proposal")
        });
        assert_eq!(option.children.len(), 1);
    }

    #[test]
    #[should_panic(expected = "finite, nonnegative")]
    fn fixed_rejects_negative_width() {
        GlassViewThatFits::horizontal().fixed(size(px(-1.), px(12.)), div);
    }

    #[test]
    #[should_panic(expected = "finite, nonnegative")]
    fn fixed_rejects_nonfinite_height_even_when_testing_width() {
        GlassViewThatFits::horizontal().fixed(size(px(1.), px(f32::NAN)), div);
    }

    #[test]
    fn center_snaps_the_final_origin_at_device_scale() {
        assert_eq!(center(px(172.), px(239.), px(144.), 1.), px(220.));
        assert_eq!(center(px(173.), px(239.), px(144.), 1.), px(220.));
        assert_eq!(center(px(172.5), px(239.), px(144.), 2.), px(220.));
        assert_eq!(center(px(10.), px(20.), px(25.), 2.), px(7.5));
    }

    #[test]
    fn fit_is_inclusive_and_only_checks_requested_axes() {
        let wide = size(px(240.), px(52.));
        let narrow = size(px(239.5), px(52.));
        let short = size(px(240.), px(51.5));
        assert!(Fit::Both.accepts(wide, wide));
        assert!(!Fit::Both.accepts(wide, narrow));
        assert!(!Fit::Both.accepts(wide, short));
        assert!(Fit::Horizontal.accepts(wide, short));
        assert!(!Fit::Horizontal.accepts(wide, narrow));
        assert!(Fit::Vertical.accepts(wide, narrow));
        assert!(!Fit::Vertical.accepts(wide, short));
    }

    #[test]
    fn coordinates_preserve_negative_offsets_and_fractional_sizes() {
        let reader = |x, y| GlassGeometry {
            frame: Bounds::new(point(px(x), px(y)), size(px(120.5), px(80.))),
            scale_factor: 2.,
        };
        let inner = reader(20.5, 90.);
        assert_eq!(inner.local().origin, point(px(0.), px(0.)));
        let relative = inner.relative_to(reader(32., 16.));
        assert_eq!(relative.origin, point(px(-11.5), px(74.)));
        assert_eq!(relative.size, inner.frame.size);
    }
}

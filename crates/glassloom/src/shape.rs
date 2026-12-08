//! Geometry shared by decorative fills, inside strokes, glass and host pointer tests.
use crate::{GlassMaterial, GlassSurface};
use gpui::{
    Bounds, Canvas, Corners, Hsla, PathBuilder, Pixels, Point, Styled, Window, canvas, fill, point,
    px, size,
};

/// Shapes use circular corners. The circle fits the shorter axis, the ellipse fills both.
/// Uneven corners are in physical clockwise order starting at the top left.
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum GlassShape {
    Rectangle,
    RoundedRectangle(Pixels),
    UnevenRoundedRectangle {
        top_left: Pixels,
        top_right: Pixels,
        bottom_right: Pixels,
        bottom_left: Pixels,
    },
    Circle,
    Ellipse,
    Capsule,
}

struct Outline {
    bounds: Bounds<Pixels>,
    corners: Corners<Pixels>,
    ellipse: bool,
}

impl GlassShape {
    /// Reverse leading and trailing radii for a right-to-left layout.
    pub fn mirrored(self) -> Self {
        match self {
            Self::UnevenRoundedRectangle {
                top_left,
                top_right,
                bottom_right,
                bottom_left,
            } => Self::UnevenRoundedRectangle {
                top_left: top_right,
                top_right: top_left,
                bottom_left: bottom_right,
                bottom_right: bottom_left,
            },
            _ => self,
        }
    }

    fn resolve(self, mut bounds: Bounds<Pixels>) -> Option<Outline> {
        let (w, h) = (bounds.size.width, bounds.size.height);
        if ![w, h]
            .into_iter()
            .all(|v| v > px(0.) && f32::from(v).is_finite())
        {
            return None;
        }
        let d = w.min(h);
        let limit = |r: Pixels| px(f32::from(r).max(0.)).min(d * 0.5);
        let radii = match self {
            Self::Circle => {
                bounds = Bounds::centered_at(bounds.center(), size(d, d));
                [d * 0.5; 4]
            }
            Self::Capsule => [d * 0.5; 4],
            Self::Rectangle | Self::Ellipse => [px(0.); 4],
            Self::RoundedRectangle(r) => [limit(r); 4],
            Self::UnevenRoundedRectangle {
                top_left,
                top_right,
                bottom_right,
                bottom_left,
            } => [top_left, top_right, bottom_right, bottom_left].map(limit),
        };
        let [top_left, top_right, bottom_right, bottom_left] = radii;
        Some(Outline {
            bounds,
            corners: Corners {
                top_left,
                top_right,
                bottom_right,
                bottom_left,
            },
            ellipse: self == Self::Ellipse,
        })
    }

    /// Test the filled contour in the coordinate system of the supplied frame.
    /// The host still owns gestures, focus, clipping and accessibility.
    pub fn contains(self, frame: Bounds<Pixels>, position: Point<Pixels>) -> bool {
        let Some(Outline {
            bounds,
            corners,
            ellipse,
        }) = self.resolve(frame)
        else {
            return false;
        };
        if !bounds.contains(&position) {
            return false;
        }
        let p = position - bounds.center();
        let (x, y) = (f32::from(p.x), f32::from(p.y));
        let (a, b) = (
            f32::from(bounds.size.width) * 0.5,
            f32::from(bounds.size.height) * 0.5,
        );
        if ellipse {
            return (x / a).powi(2) + (y / b).powi(2) <= 1.;
        }
        let r = f32::from(match (x < 0., y < 0.) {
            (true, true) => corners.top_left,
            (false, true) => corners.top_right,
            (false, false) => corners.bottom_right,
            (true, false) => corners.bottom_left,
        });
        (x.abs() - a + r).max(0.).powi(2) + (y.abs() - b + r).max(0.).powi(2) <= r * r
    }

    /// Fill a sized host. For a custom frame, style the returned canvas.
    pub fn fill(self, color: impl Into<Hsla>) -> Canvas<()> {
        self.draw(color.into(), None)
    }

    /// Paint a border entirely inside the shape. Nonpositive widths paint nothing.
    pub fn stroke_border(self, color: impl Into<Hsla>, width: Pixels) -> Canvas<()> {
        self.draw(color.into(), Some(width))
    }

    fn draw(self, color: Hsla, stroke: Option<Pixels>) -> Canvas<()> {
        canvas(
            |_, _, _| (),
            move |bounds, _, w, _| {
                let Some(outline) = self.resolve(bounds) else {
                    return;
                };
                if stroke.is_some_and(|v| v <= px(0.) || !f32::from(v).is_finite()) {
                    return;
                }
                outline.paint(color, stroke, w);
            },
        )
        .size_full()
    }

    /// Use a live single-radius glass surface. Nonuniform radii and ellipses
    /// cannot be represented by this shader and return None.
    pub fn glass(self, material: GlassMaterial) -> Option<Canvas<()>> {
        match self {
            Self::Ellipse | Self::UnevenRoundedRectangle { .. } => None,
            _ => Some(
                canvas(
                    |_, _, _| (),
                    move |bounds, _, w, _| {
                        if let Some(outline) = self.resolve(bounds) {
                            GlassSurface::new(material, outline.corners.top_left)
                                .paint(outline.bounds, w);
                        }
                    },
                )
                .size_full(),
            ),
        }
    }
}

impl GlassSurface {
    /// Approximate SwiftUI's implicit continuous glass capsule with a circular capsule.
    /// As with a regular surface, place this before the foreground in a relative host.
    pub fn default_shape(material: GlassMaterial) -> Self {
        Self::new(material, px(f32::MAX))
    }
}

impl Outline {
    fn paint(self, color: Hsla, stroke: Option<Pixels>, w: &mut Window) {
        let diameter = self.bounds.size.width.min(self.bounds.size.height);
        let stroke = stroke.filter(|v| *v < diameter * 0.5);
        if self.ellipse {
            // A centered stroke on the inset ellipse follows SwiftUI strokeBorder.
            let inset = stroke.unwrap_or_default() * 0.5;
            let mut path = stroke.map_or_else(PathBuilder::fill, PathBuilder::stroke);
            let center = self.bounds.center();
            let a = self.bounds.size.width * 0.5 - inset;
            let b = self.bounds.size.height * 0.5 - inset;
            let p = |x: f32, y: f32| center + point(a * x, b * y);
            // Cubic approximation of each quarter turn, 4/3 tan(pi/8).
            let k = 0.552_284_8;
            path.move_to(p(1., 0.));
            path.cubic_bezier_to(p(0., 1.), p(1., k), p(k, 1.));
            path.cubic_bezier_to(p(-1., 0.), p(-k, 1.), p(-1., k));
            path.cubic_bezier_to(p(0., -1.), p(-1., -k), p(-k, -1.));
            path.cubic_bezier_to(p(1., 0.), p(k, -1.), p(1., -k));
            path.close();
            if let Ok(path) = path.build() {
                w.paint_path(path, color);
            }
        } else {
            let mut quad = fill(
                self.bounds,
                if stroke.is_some() {
                    Hsla::default()
                } else {
                    color
                },
            )
            .corner_radii(self.corners);
            if let Some(width) = stroke {
                quad = quad.border_widths(width).border_color(color);
            }
            w.paint_quad(quad);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn frame() -> Bounds<Pixels> {
        Bounds::new(point(px(14.), px(7.)), size(px(128.), px(64.)))
    }
    #[test]
    fn contours_distinguish_the_same_frame() {
        let p = |x, y| point(px(x), px(y));
        assert!(!GlassShape::Circle.contains(frame(), p(23., 39.)));
        assert!(GlassShape::Ellipse.contains(frame(), p(23., 39.)));
        assert!(!GlassShape::Ellipse.contains(frame(), p(26., 17.)));
        assert!(GlassShape::Capsule.contains(frame(), p(26., 17.)));
        assert!(!GlassShape::Capsule.contains(frame(), p(16., 9.)));
        assert!(GlassShape::Rectangle.contains(frame(), p(16., 9.)));
    }
    #[test]
    fn mirror_swaps_only_the_horizontal_axis() {
        let s = GlassShape::UnevenRoundedRectangle {
            top_left: px(30.),
            top_right: px(0.),
            bottom_left: px(0.),
            bottom_right: px(14.),
        };
        assert_eq!(s.mirrored().mirrored(), s);
        for (x, y, hit) in [
            (16., 9., false),
            (140., 9., true),
            (16., 69., true),
            (140., 69., false),
        ] {
            assert_eq!(s.contains(frame(), point(px(x), px(y))), hit);
            assert_eq!(
                s.mirrored().contains(frame(), point(px(156. - x), px(y))),
                hit
            );
        }
        assert!(s.glass(GlassMaterial::Regular).is_none());
    }
    #[test]
    fn empty_frames_and_invalid_radii() {
        for width in [0., -1., f32::NAN, f32::INFINITY] {
            let mut f = frame();
            f.size.width = px(width);
            assert!(!GlassShape::Circle.contains(f, f.origin));
        }
        let r = |v| {
            GlassShape::RoundedRectangle(px(v))
                .resolve(frame())
                .unwrap()
                .corners
                .top_left
        };
        assert_eq!(r(f32::NAN), px(0.));
        assert_eq!(r(-1.), px(0.));
        assert_eq!(r(98.), px(32.));
        assert!(GlassShape::Ellipse.glass(GlassMaterial::Regular).is_none());
    }
}

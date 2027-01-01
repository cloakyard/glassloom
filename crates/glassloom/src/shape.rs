//! Geometry shared by decorative fills, inside strokes, glass and host pointer tests.
use crate::{GlassMaterial, GlassSurface};
use gpui::{
    Bounds, Canvas, Corners, Hsla, PathBuilder, Pixels, Point, Styled, Window, canvas, fill, point,
    px, size,
};

/// The circle fits the shorter axis, the ellipse fills both.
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
    /// Four continuous corners, clockwise from the physical top left.
    ContinuousRoundedRectangle([Pixels; 4]),
    Circle,
    Ellipse,
    Capsule,
}

#[derive(Clone, Copy)]
pub(super) struct Outline {
    bounds: Bounds<Pixels>,
    corners: Corners<Pixels>,
    ellipse: bool,
    continuous: bool,
    wide: bool,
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
            Self::ContinuousRoundedRectangle([a, b, c, d]) => {
                Self::ContinuousRoundedRectangle([b, a, d, c])
            }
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
        let mut wide = false;
        let continuous = matches!(self, Self::ContinuousRoundedRectangle(_));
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
            } => {
                // A circular arc can extend past the midpoint if all four
                // neighbours leave room. Collisions clamp each corner alone.
                let raw = [top_left, top_right, bottom_right, bottom_left]
                    .map(|r| px(f32::from(r).max(0.)));
                let [a, b, c, d] = raw;
                wide = raw.iter().any(|&r| r > w.min(h) * 0.5)
                    && a + b <= w
                    && c + d <= w
                    && a + d <= h
                    && b + c <= h;
                if wide { raw } else { raw.map(limit) }
            }
            Self::ContinuousRoundedRectangle(radii) => radii.map(limit),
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
            continuous,
            wide,
        })
    }

    /// Test the filled contour in the coordinate system of the supplied frame.
    /// The host still owns gestures, focus, clipping and accessibility.
    pub fn contains(self, frame: Bounds<Pixels>, position: Point<Pixels>) -> bool {
        let Some(Outline {
            bounds,
            corners,
            ellipse,
            continuous,
            wide,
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
        if wide {
            return [
                (a + x, b + y, corners.top_left),
                (a - x, b + y, corners.top_right),
                (a - x, b - y, corners.bottom_right),
                (a + x, b - y, corners.bottom_left),
            ]
            .into_iter()
            .all(|(dx, dy, r)| {
                let r = f32::from(r);
                dx >= r || dy >= r || (r - dx).powi(2) + (r - dy).powi(2) <= r * r
            });
        }
        let r = f32::from(match (x < 0., y < 0.) {
            (true, true) => corners.top_left,
            (false, true) => corners.top_right,
            (false, false) => corners.bottom_right,
            (true, false) => corners.bottom_left,
        });
        if continuous && r > 0. {
            return inside_continuous(a - x.abs(), b - y.abs(), a, b, r);
        }
        (x.abs() - a + r).max(0.).powi(2) + (y.abs() - b + r).max(0.).powi(2) <= r * r
    }

    /// Fill a resolved contour from a canvas paint callback.
    pub fn paint_fill(self, bounds: Bounds<Pixels>, color: impl Into<Hsla>, w: &mut Window) {
        if let Some(outline) = self.resolve(bounds) {
            outline.paint(color.into(), None, w);
        }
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

    /// Paint a live lens with this contour, or its solid equivalent if
    /// transparency is reduced. The parent supplies the frame and input.
    pub fn glass(self, material: GlassMaterial) -> Canvas<()> {
        canvas(
            |_, _, _| (),
            move |bounds, _, w, cx| {
                self.paint_glass(
                    bounds,
                    material,
                    w,
                    crate::GlassCalibration::for_window(w, cx),
                );
            },
        )
        .size_full()
    }

    /// Draw in an existing canvas, using the same bounds as `contains`.
    /// Returns true when the renderer sampled the backdrop.
    pub fn paint_glass(
        self,
        bounds: Bounds<Pixels>,
        material: GlassMaterial,
        w: &mut Window,
        profile: &crate::GlassCalibration,
    ) -> bool {
        let Some(outline) = self.resolve(bounds) else {
            return false;
        };
        let shaped = matches!(
            self,
            Self::Ellipse
                | Self::UnevenRoundedRectangle { .. }
                | Self::ContinuousRoundedRectangle(_)
        );
        let radius = if outline.ellipse {
            bounds.size.width.min(bounds.size.height) * 0.5
        } else {
            let c = outline.corners;
            c.top_left
                .max(c.top_right)
                .max(c.bottom_left)
                .max(c.bottom_right)
        };
        GlassSurface::new(material, radius)
            .continuous_corners(outline.continuous)
            .paint_contour(
                outline.bounds,
                crate::Lens::Surface,
                w,
                profile,
                shaped.then_some(&outline),
            )
    }
}

// Test only the corner nearest the pointer. Fold the two shoulders around
// the diagonal, then invert the monotone cubic in the same units as WGSL.
fn inside_continuous(dx: f32, dy: f32, w: f32, h: f32, r: f32) -> bool {
    let (dx, dy, side) = if dx < dy { (dy, dx, h) } else { (dx, dy, w) };
    let room = (side / r - 1.).clamp(0., 0.528665);
    let (x, y) = (1. - dx / r, 1. - dy / r);
    if x <= -room || y <= 0.30 {
        return true;
    }
    if x > 0.71 {
        return false;
    }
    let (xs, ys) = if x <= 0.368506 {
        (
            [
                -room,
                0.04 - 0.24307 * room,
                0.18 - 0.09154 * room,
                0.368506,
            ],
            [1., 1., 1., 0.925089],
        )
    } else {
        (
            [0.368506, 0.627176, 0.83094, 0.925089],
            [0.925089, 0.83094, 0.627176, 0.368506],
        )
    };
    let at = |[a, b, c, d]: [f32; 4], t: f32| {
        let u = 1. - t;
        u * u * (u * a + 3. * t * b) + t * t * (3. * u * c + t * d)
    };
    let (mut low, mut high) = (0., 1.);
    for _ in 0..14 {
        let mid = (low + high) * 0.5;
        if at(xs, mid) < x {
            low = mid
        } else {
            high = mid
        }
    }
    y <= at(ys, (low + high) * 0.5)
}

impl GlassSurface {
    /// Fit a continuous glass capsule to the host, like SwiftUI’s implicit glass shape.
    /// As with a regular surface, place this before the foreground in a relative host.
    pub fn default_shape(material: GlassMaterial) -> Self {
        Self::default_shape_at_strength(material.strength())
    }

    /// Fit the default continuous capsule at any strength from Clear (0) to Frosted (1).
    pub fn default_shape_at_strength(strength: f32) -> Self {
        Self::at_strength(strength, px(f32::MAX)).continuous_corners(true)
    }

    /// Use SwiftUI-style continuous corners for a single surface. The radius
    /// stays in points. Joined groups keep their circular member geometry.
    pub fn continuous_corners(mut self, enabled: bool) -> Self {
        self.continuous = enabled;
        self
    }

    pub(super) fn join_spacing(self, menu_diffusion: f32) -> Pixels {
        // One lens has no join. Reserve negative spacing for continuous
        // corners and 0…1 pt for the active menu's detail blend. Never
        // interpret a collapsed group's original spacing as menu diffusion.
        if self.members != 1 {
            self.spacing
        } else if self.continuous {
            px(-1.)
        } else {
            px(menu_diffusion)
        }
    }
}

// Match the shader's three cubic segments in the opaque path, including
// the shrinking shoulder on short edges. Each iteration rotates 90 degrees.
fn continuous_path(bounds: Bounds<Pixels>, r: Pixels) -> PathBuilder {
    rounded_path(bounds, [r; 4], true, None)
}

fn rounded_path(
    bounds: Bounds<Pixels>,
    radii: [Pixels; 4],
    continuous: bool,
    stroke: Option<Pixels>,
) -> PathBuilder {
    let mut path = stroke.map_or_else(PathBuilder::fill, PathBuilder::stroke);
    let mut first = true;
    trace_rounded(bounds, radii, continuous, stroke, |to, curve| {
        if let Some([_from, a, b]) = curve {
            #[cfg(not(gpui_accesskit))]
            path.cubic_bezier_to(to, a, b);
            #[cfg(gpui_accesskit)]
            quadratics::<4>([_from, a, b, to], |end, ctrl| path.curve_to(end, ctrl));
        } else if first {
            path.move_to(to);
            first = false;
        } else {
            path.line_to(to);
        }
    });
    path.close();
    path
}

// Emit the same shoulder for strokes, analytic fills and tessellated paths.
fn trace_rounded(
    bounds: Bounds<Pixels>,
    radii: [Pixels; 4],
    continuous: bool,
    stroke: Option<Pixels>,
    mut emit: impl FnMut(Point<Pixels>, Option<[Point<Pixels>; 3]>),
) {
    let inset = stroke.unwrap_or_default() * 0.5;
    let center = bounds.center();
    let half = [
        bounds.size.width * 0.5 - inset,
        bounds.size.height * 0.5 - inset,
    ];
    for i in 0..4 {
        let r = (radii[(i + 1) % 4] - inset).max(Pixels::ZERO);
        let room = half.map(|v| {
            if continuous && r > Pixels::ZERO {
                (f32::from(v) / f32::from(r) - 1.).clamp(0., 0.528665)
            } else {
                0.
            }
        });
        let u = i % 2;
        let v = 1 - u;
        let p = |x: f32, y: f32| {
            let a = half[u] - r + r * x;
            let b = half[v] - r + r * y;
            center
                + match i {
                    0 => point(a, -b),
                    1 => point(b, a),
                    2 => point(-a, b),
                    _ => point(-b, -a),
                }
        };
        let start = p(-room[u], 1.);
        emit(start, None);
        if r == Pixels::ZERO {
            continue;
        }
        let mut from = start;
        let mut cubic = |to, a, b| {
            emit(to, Some([from, a, b]));
            from = to;
        };
        if !continuous {
            const K: f32 = 0.552_284_8;
            cubic(p(1., 0.), p(K, 1.), p(1., K));
            continue;
        }
        cubic(
            p(0.368506, 0.925089),
            p(0.04 - 0.24307 * room[u], 1.),
            p(0.18 - 0.09154 * room[u], 1.),
        );
        cubic(
            p(0.925089, 0.368506),
            p(0.627176, 0.83094),
            p(0.83094, 0.627176),
        );
        cubic(
            p(1., -room[v]),
            p(1., 0.18 - 0.09154 * room[v]),
            p(1., 0.04 - 0.24307 * room[v]),
        );
    }
}

// Match the midpoint of each subinterval. Keep the joins on the original
// cubic so rasterization never accumulates drift around the perimeter.
#[cfg(any(gpui_accesskit, target_os = "macos", target_os = "windows"))]
fn quadratics<const N: usize>(
    [from, a, b, to]: [Point<Pixels>; 4],
    mut emit: impl FnMut(Point<Pixels>, Point<Pixels>),
) {
    let at = |t: f32| {
        let u = 1. - t;
        from + (a - from) * (3. * u * u * t)
            + (b - from) * (3. * u * t * t)
            + (to - from) * (t * t * t)
    };
    let mut prev = from;
    for j in 0..N {
        let mid = at((j as f32 + 0.5) / N as f32);
        let next = at((j + 1) as f32 / N as f32);
        let mut ctrl = mid + (mid - prev) * 0.5 + (mid - next) * 0.5;
        // Near the shoulder a quadratic fit can bend back past a tangent.
        // Monotonic controls keep the fan inside even a compressed corner.
        ctrl.x = ctrl.x.clamp(prev.x.min(next.x), prev.x.max(next.x));
        ctrl.y = ctrl.y.clamp(prev.y.min(next.y), prev.y.max(next.y));
        emit(next, ctrl);
        prev = next;
    }
}

// The corner samples form a convex polygon. GPUI can fill its fan and shade the
// quadratic edges directly without flattening the outline on the CPU.
#[cfg(all(not(gpui_accesskit), any(target_os = "macos", target_os = "windows")))]
fn continuous_fill(bounds: Bounds<Pixels>, radii: [Pixels; 4]) -> gpui::Path<Pixels> {
    let mut path: Option<gpui::Path<Pixels>> = None;
    trace_rounded(bounds, radii, true, None, |to, curve| {
        let Some(path) = path.as_mut() else {
            // Two interior triangles, plus six edges per rounded
            // corner with one interior and one curve triangle each.
            let rounded = radii.iter().filter(|&&r| r > Pixels::ZERO).count();
            path = Some(gpui::Path::with_capacity(to, 6 + 36 * rounded));
            return;
        };
        if let Some([from, a, b]) = curve {
            quadratics::<2>([from, a, b, to], |end, ctrl| path.curve_to(end, ctrl));
        } else {
            path.line_to(to);
        }
    });
    path.expect("a rectangle always has four corners")
}

/// The outside of a solid menu has a continuous shoulder. Draw the rim
/// first, then its inset face so no gap can expose the backdrop between them.
pub(super) fn paint_menu_panel(
    bounds: Bounds<Pixels>,
    radius: Pixels,
    face: gpui::Rgba,
    rim: gpui::Rgba,
    inner: gpui::Rgba,
    w: &mut Window,
) {
    let width = px(1.);
    let diameter = bounds.size.width.min(bounds.size.height);
    if diameter <= width * 4. {
        w.paint_quad(fill(bounds, face).corner_radii(radius));
        return;
    }
    let outer = radius > Pixels::ZERO && paint_continuous(bounds, radius, rim, None, w);
    if !outer {
        w.paint_quad(fill(bounds, rim).corner_radii(radius));
    }
    w.paint_quad(
        fill(bounds.dilate(-width), face)
            .corner_radii((radius - width).max(Pixels::ZERO))
            .border_widths(width)
            .border_color(inner),
    );
}

pub(super) fn paint_continuous(
    bounds: Bounds<Pixels>,
    r: Pixels,
    color: gpui::Rgba,
    rim: Option<(Pixels, gpui::Rgba)>,
    w: &mut Window,
) -> bool {
    let Ok(path) = continuous_path(bounds, r).build() else {
        return false;
    };
    if let Some((width, ink)) = rim {
        // Only ink and clip change between the three passes. Reuse the
        // tessellation within this paint, including during a resize.
        w.paint_path(path.clone(), color);
        for (y, edge) in [
            (bounds.top(), path.clone()),
            (bounds.bottom() - width, path),
        ] {
            let strip = Bounds::new(point(bounds.left(), y), size(bounds.size.width, width));
            w.with_content_mask(Some(gpui::ContentMask { bounds: strip }), |w| {
                w.paint_path(edge, ink);
            });
        }
    } else {
        w.paint_path(path, color);
    }
    true
}

impl Outline {
    pub(super) fn radii(&self) -> Option<[Pixels; 4]> {
        let c = self.corners;
        (!self.ellipse).then_some([c.top_left, c.top_right, c.bottom_right, c.bottom_left])
    }

    pub(super) fn paint(self, color: Hsla, stroke: Option<Pixels>, w: &mut Window) {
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
        } else if self.wide || self.continuous {
            #[cfg(all(not(gpui_accesskit), any(target_os = "macos", target_os = "windows")))]
            if self.continuous && stroke.is_none() {
                w.paint_path(continuous_fill(self.bounds, self.radii().unwrap()), color);
                return;
            }
            if let Ok(path) =
                rounded_path(self.bounds, self.radii().unwrap(), self.continuous, stroke).build()
            {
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
    #[cfg(any(gpui_accesskit, target_os = "macos", target_os = "windows"))]
    #[test]
    fn analytic_edges_stay_inside_compressed_and_asymmetric_corners() {
        fn check<const N: usize>(bounds: Bounds<Pixels>, radii: [Pixels; 4]) {
            let mut edges = 0;
            trace_rounded(bounds, radii, true, None, |end, curve| {
                let Some([from, a, b]) = curve else { return };
                let mut prev = from;
                quadratics::<N>([from, a, b, end], |to, ctrl| {
                    assert!((prev.x.min(to.x)..=prev.x.max(to.x)).contains(&ctrl.x));
                    assert!((prev.y.min(to.y)..=prev.y.max(to.y)).contains(&ctrl.y));
                    for v in [ctrl, to] {
                        assert!((bounds.left()..=bounds.right()).contains(&v.x));
                        assert!((bounds.top()..=bounds.bottom()).contains(&v.y));
                    }
                    edges += 1;
                    prev = to;
                });
                assert_eq!(prev, end);
            });
            assert_eq!(edges, radii.iter().filter(|&&r| r > px(0.)).count() * 3 * N);
        }
        for w in [64., 65., 95., 124.] {
            let bounds = Bounds::new(p(8., 8.), size(px(w), px(64.)));
            for radii in [[px(32.); 4], [px(0.), px(32.), px(21.), px(4.)]] {
                check::<2>(bounds, radii);
                check::<4>(bounds, radii);
            }
        }
    }

    #[test]
    fn continuous_corners_are_scoped_to_single_surfaces() {
        let surface = GlassSurface::default_shape(GlassMaterial::Regular);
        assert!(surface.join_spacing(0.) < px(0.));
        assert_eq!(surface.continuous_corners(false).join_spacing(0.5), px(0.5));
        assert_eq!(
            surface
                .continuous_corners(false)
                .horizontal_group(1, px(8.), px(32.))
                .join_spacing(0.),
            px(0.)
        );
        assert_eq!(surface.continuous_corners(false).join_spacing(0.), px(0.));
        assert_eq!(
            surface.horizontal_pair(px(4.), px(12.)).join_spacing(0.),
            px(12.)
        );
        assert_eq!(
            surface.vertical_group(3, px(2.), px(-5.)).join_spacing(0.),
            px(0.)
        );
        assert_eq!(
            GlassSurface::new(GlassMaterial::Regular, px(32.)).join_spacing(0.),
            px(0.)
        );
        for (x, y) in [(64., 64.), (64., 88.), (128., 64.), (1., 40.), (101., 33.)] {
            let bounds = Bounds::new(point(px(5.), px(9.)), size(px(x), px(y)));
            for r in [px(x.min(y) * 0.5), px(x.min(y) * 0.12)] {
                assert!(continuous_path(bounds, r).build().is_ok());
            }
        }
    }

    fn p(x: f32, y: f32) -> Point<Pixels> {
        point(px(x), px(y))
    }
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
    }
    #[test]
    fn non_colliding_corner_can_cover_both_halves() {
        let bounds = Bounds::new(p(0., 0.), size(px(120.), px(120.)));
        let shape = |tr| GlassShape::UnevenRoundedRectangle {
            top_left: px(90.),
            top_right: px(tr),
            bottom_right: px(65.),
            bottom_left: px(3.),
        };
        assert!(!shape(4.).contains(bounds, p(62., 1.)));
        assert!(shape(4.).contains(bounds, p(90., 1.)));
        assert!(shape(50.).contains(bounds, p(62., 1.)));
        assert!(!shape(4.).mirrored().contains(bounds, p(58., 1.)));
    }
    #[test]
    fn continuous_corner_has_a_longer_shoulder_than_circular() {
        let bounds = Bounds::new(p(0., 0.), size(px(120.), px(120.)));
        let shape = GlassShape::ContinuousRoundedRectangle([px(32.), px(0.), px(4.), px(12.)]);
        assert!(GlassShape::RoundedRectangle(px(32.)).contains(bounds, p(32., 0.1)));
        assert!(!shape.contains(bounds, p(32., 0.1)));
        assert!(shape.contains(bounds, p(119., 0.1)));
        assert_eq!(shape.mirrored().mirrored(), shape);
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
    }
}

//! Small vector drawings in local logical pixels. No offscreen bitmap is required.
use crate::{GlassGeometry, GlassShape};
use gpui::{
    App, Bounds, Canvas, ContentMask, FillRule, Hsla, PathBuilder, PathStyle, Pixels, Point, Rgba,
    Size, Window, canvas, fill, point, prelude::*, px,
};

type Position = Point<Pixels>;

fn finite(p: Position) -> bool {
    f32::from(p.x).is_finite() && f32::from(p.y).is_finite()
}

#[derive(Clone, Copy, Debug)]
enum Command {
    Move(Position),
    Line(Position),
    Quad(Position, Position),
    Cubic(Position, Position, Position),
    Close,
}

/// A reusable outline in local coordinates. Start each contour with `move_to`.
/// Coordinates grow down and to the right. Nonfinite commands are ignored.
#[derive(Clone, Default, Debug)]
pub struct GlassPath {
    commands: Vec<Command>,
}

impl GlassPath {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn rect(bounds: Bounds<Pixels>) -> Self {
        let mut p = Self::new();
        p.move_to(bounds.origin);
        p.line_to(point(bounds.right(), bounds.top()));
        p.line_to(bounds.bottom_right());
        p.line_to(point(bounds.left(), bounds.bottom()));
        p.close();
        p
    }

    pub fn move_to(&mut self, to: Position) {
        if finite(to) {
            self.commands.push(Command::Move(to));
        }
    }
    pub fn line_to(&mut self, to: Position) {
        if finite(to) && !self.commands.is_empty() {
            self.commands.push(Command::Line(to));
        }
    }
    pub fn quad_to(&mut self, control: Position, to: Position) {
        if finite(control) && finite(to) && !self.commands.is_empty() {
            self.commands.push(Command::Quad(control, to));
        }
    }
    pub fn cubic_to(&mut self, a: Position, b: Position, to: Position) {
        if finite(a) && finite(b) && finite(to) && !self.commands.is_empty() {
            self.commands.push(Command::Cubic(a, b, to));
        }
    }
    pub fn close(&mut self) {
        if matches!(
            self.commands.last(),
            Some(Command::Line(_) | Command::Quad(..) | Command::Cubic(..))
        ) {
            self.commands.push(Command::Close);
        }
    }

    /// Return an affine copy, preserving quadratic and cubic segments. The
    /// coefficients map (x, y) to (a*x + c*y + tx, b*x + d*y + ty).
    pub fn transformed(&self, [a, b, c, d, tx, ty]: [f32; 6]) -> Option<Self> {
        if ![a, b, c, d, tx, ty].into_iter().all(f32::is_finite) {
            return None;
        }
        let map = |p: Position| {
            let (x, y) = (f32::from(p.x), f32::from(p.y));
            let output = point(px(a * x + c * y + tx), px(b * x + d * y + ty));
            finite(output).then_some(output)
        };
        let mut commands = Vec::with_capacity(self.commands.len());
        for &command in &self.commands {
            commands.push(match command {
                Command::Move(to) => Command::Move(map(to)?),
                Command::Line(to) => Command::Line(map(to)?),
                Command::Quad(c, to) => Command::Quad(map(c)?, map(to)?),
                Command::Cubic(a, b, to) => Command::Cubic(map(a)?, map(b)?, map(to)?),
                Command::Close => Command::Close,
            })
        }
        Some(Self { commands })
    }

    /// Split a stroke into reusable dashes measured along the path in points.
    /// Each subpath starts at the given phase. An odd pattern repeats twice.
    /// Curves are flattened to 1/16 pt tolerance. Returns None for invalid
    /// lengths, nonfinite phase, or more than 32,768 output commands.
    pub fn dashed(&self, pattern: &[Pixels], phase: Pixels) -> Option<Self> {
        if !f32::from(phase).is_finite()
            || pattern
                .iter()
                .any(|&v| !f32::from(v).is_finite() || v <= px(0.))
        {
            return None;
        }
        if pattern.is_empty() {
            return Some(self.clone());
        }
        let length = |i: usize| f64::from(f32::from(pattern[i % pattern.len()]));
        let cycle = (0..pattern.len()).map(length).sum::<f64>()
            * if pattern.len() % 2 == 1 { 2. } else { 1. };
        let mut offset = f64::from(f32::from(phase)).rem_euclid(cycle);
        let mut initial = 0;
        while offset >= length(initial) {
            offset -= length(initial);
            initial += 1;
        }
        let mut result = Self::new();
        let mut first = Position::default();
        let mut last = first;
        let reset = (initial, length(initial) - offset, false);
        let (mut index, mut remaining, mut drawing) = reset;
        for &cmd in &self.commands {
            if let Command::Move(to) = cmd {
                first = to;
                last = to;
                (index, remaining, drawing) = reset;
                continue;
            }
            let mut valid = true;
            let mut emit = |a: Position, b: Position| {
                let delta = b - a;
                let span = f64::from(f32::from(delta.x)).hypot(f64::from(f32::from(delta.y)));
                if !span.is_finite() {
                    valid = false;
                    return;
                }
                let mut pos = 0.;
                while pos < span {
                    let end = (pos + remaining).min(span);
                    if end <= pos || result.commands.len() >= 32768 {
                        valid = false;
                        return;
                    }
                    if index % 2 == 0 {
                        if !drawing {
                            result.move_to(a + delta * ((pos / span) as f32));
                            drawing = true;
                        }
                        result.line_to(a + delta * ((end / span) as f32));
                    }
                    if end == pos + remaining {
                        index += 1;
                        remaining = length(index);
                        drawing = false;
                    } else {
                        remaining -= end - pos;
                    }
                    pos = end;
                }
            };
            last = match cmd {
                Command::Move(_) => unreachable!(),
                Command::Line(to) => {
                    emit(last, to);
                    to
                }
                Command::Quad(c, to) => {
                    flatten(
                        [
                            last,
                            last + (c - last) * (2. / 3.),
                            to + (c - to) * (2. / 3.),
                            to,
                        ],
                        0,
                        None,
                        &mut emit,
                    );
                    to
                }
                Command::Cubic(a, b, to) => {
                    flatten([last, a, b, to], 0, None, &mut emit);
                    to
                }
                Command::Close => {
                    emit(last, first);
                    first
                }
            };
            if !valid || result.commands.len() > 32768 {
                return None;
            }
        }
        Some(result)
    }

    fn paint(&self, mut builder: PathBuilder, origin: Position, color: Hsla, window: &mut Window) {
        if self.commands.is_empty() || !finite(origin) {
            return;
        }
        for &command in &self.commands {
            match command {
                Command::Move(to) => builder.move_to(origin + to),
                Command::Line(to) => builder.line_to(origin + to),
                Command::Quad(c, to) => builder.curve_to(origin + to, origin + c),
                Command::Cubic(a, b, to) => {
                    builder.cubic_bezier_to(origin + to, origin + a, origin + b)
                }
                Command::Close => builder.close(),
            }
        }
        if let Ok(path) = builder.build() {
            window.paint_path(path, color);
        }
    }

    /// Test a point in path coordinates. Open subpaths are implicitly closed
    /// for filling. The host owns pointer dispatch and accessibility.
    pub fn contains(&self, p: Position, rule: FillRule) -> bool {
        if !finite(p) {
            return false;
        }
        let mut winding = 0i64;
        let mut edge = |a: Position, b: Position| {
            // Half-open vertical intervals count a shared vertex only once.
            if (a.y > p.y) != (b.y > p.y) {
                let t = f32::from(p.y - a.y) / f32::from(b.y - a.y);
                if a.x + (b.x - a.x) * t > p.x {
                    winding += if b.y > a.y { 1 } else { -1 };
                }
            }
        };
        let mut start = Position::default();
        let mut last = start;
        for &command in &self.commands {
            match command {
                Command::Move(to) => {
                    edge(last, start);
                    start = to;
                    last = to;
                }
                Command::Line(to) => {
                    edge(last, to);
                    last = to;
                }
                Command::Quad(c, to) => {
                    // Degree elevation preserves the quadratic exactly.
                    flatten(
                        [
                            last,
                            last + (c - last) * (2. / 3.),
                            to + (c - to) * (2. / 3.),
                            to,
                        ],
                        0,
                        Some(p.y),
                        &mut edge,
                    );
                    last = to;
                }
                Command::Cubic(a, b, to) => {
                    flatten([last, a, b, to], 0, Some(p.y), &mut edge);
                    last = to;
                }
                Command::Close => {
                    edge(last, start);
                    last = start;
                }
            }
        }
        edge(last, start);
        match rule {
            FillRule::EvenOdd => winding % 2 != 0,
            FillRule::NonZero => winding != 0,
        }
    }
}

// Subdivide only curves near which the control polygon departs from the chord.
// The depth limit bounds work even for pathological coordinates.
fn flatten(
    [a, b, c, d]: [Position; 4],
    depth: u8,
    scan: Option<Pixels>,
    emit: &mut impl FnMut(Position, Position),
) {
    // A Bézier stays inside its control hull. When every control is on
    // the same side of the hit ray, no descendant chord can cross it.
    // Use the same half-open test as the winding counter. Dashes need
    // the complete arc, so they never supply a scan line.
    if let Some(y) = scan {
        let above = a.y > y;
        if (b.y > y) == above && (c.y > y) == above && (d.y > y) == above {
            return;
        }
    }
    let flat = |v: Position| v.x.abs().max(v.y.abs()) <= px(0.0625);
    if depth >= 12 || (flat(b - a - (d - a) * (1. / 3.)) && flat(c - a - (d - a) * (2. / 3.))) {
        emit(a, d);
        return;
    }
    let mid = |p: Position, q: Position| p * 0.5 + q * 0.5;
    let (ab, bc, cd) = (mid(a, b), mid(b, c), mid(c, d));
    let (abc, bcd) = (mid(ab, bc), mid(bc, cd));
    let center = mid(abc, bcd);
    flatten([a, ab, abc, center], depth + 1, scan, emit);
    flatten([center, bcd, cd, d], depth + 1, scan, emit);
}

/// Draw into a bounded parent in insertion order, clipped to the canvas.
#[derive(IntoElement)]
pub struct GlassCanvas<F: FnOnce(&mut GlassDrawing<'_>, Size<Pixels>) + 'static>(F);

impl<F: FnOnce(&mut GlassDrawing<'_>, Size<Pixels>) + 'static> GlassCanvas<F> {
    pub fn new(draw: F) -> Self {
        Self(draw)
    }
}

impl<F: FnOnce(&mut GlassDrawing<'_>, Size<Pixels>) + 'static> RenderOnce for GlassCanvas<F> {
    fn render(self, _: &mut Window, _: &mut App) -> impl IntoElement {
        canvas(
            |_, _, _| (),
            move |bounds, _, window, _| {
                window.with_content_mask(Some(ContentMask { bounds }), |window| {
                    (self.0)(
                        &mut GlassDrawing {
                            window,
                            origin: bounds.origin,
                        },
                        bounds.size,
                    );
                });
            },
        )
        .size_full()
    }
}

/// Local drawing context. Clip and translation scopes leave siblings unchanged.
pub struct GlassDrawing<'a> {
    window: &'a mut Window,
    origin: Position,
}

impl GlassDrawing<'_> {
    pub fn fill(&mut self, path: &GlassPath, color: impl Into<Hsla>, rule: FillRule) {
        let mut builder = PathBuilder::fill();
        if let PathStyle::Fill(options) = &mut builder.style {
            options.fill_rule = rule;
            #[cfg(not(gpui_accesskit))]
            {
                options.tolerance = 0.05;
            }
        }
        path.paint(builder, self.origin, color.into(), self.window);
    }

    /// Center a solid stroke on the path.
    pub fn stroke(&mut self, path: &GlassPath, color: impl Into<Hsla>, width: Pixels) {
        if width > px(0.) && f32::from(width).is_finite() {
            let builder = PathBuilder::stroke(width);
            #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
            let builder = {
                let mut builder = builder;
                if let PathStyle::Stroke(options) = &mut builder.style {
                    // Keep chord error below a fraction of the MSAA sample spacing.
                    options.tolerance = 0.01 / self.window.scale_factor();
                }
                builder
            };
            path.paint(builder, self.origin, color.into(), self.window);
        }
    }

    pub fn translated(&mut self, offset: Position, draw: impl FnOnce(&mut GlassDrawing<'_>)) {
        if finite(offset) {
            draw(&mut GlassDrawing {
                window: self.window,
                origin: self.origin + offset,
            });
        }
    }

    pub fn clipped(
        &mut self,
        mut bounds: Bounds<Pixels>,
        draw: impl FnOnce(&mut GlassDrawing<'_>),
    ) {
        if !finite(bounds.origin)
            || !finite(bounds.bottom_right())
            || bounds.size.width <= px(0.)
            || bounds.size.height <= px(0.)
        {
            return;
        }
        bounds.origin += self.origin;
        let origin = self.origin;
        self.window
            .with_content_mask(Some(ContentMask { bounds }), |window| {
                draw(&mut GlassDrawing { window, origin });
            });
    }
}

/// A circular rounded-rectangle container captured during the current layout.
/// Pass the nearest container to descendants and resolve against each child frame.
#[derive(Clone, Copy, Debug)]
pub struct GlassContainerShape {
    mirrored: bool,
    frame: Bounds<Pixels>,
    radius: Pixels,
}

impl GlassContainerShape {
    pub fn new(container: GlassGeometry, radius: Pixels) -> Self {
        let frame = container.frame;
        let limit = frame.size.width.min(frame.size.height) * 0.5;
        Self {
            frame,
            radius: radius.min(limit).max(px(0.)),
            mirrored: false,
        }
    }

    /// Reverse leading and trailing corners for right-to-left layouts.
    /// Both frames still use physical coordinates in the same window.
    pub fn mirrored(mut self) -> Self {
        self.mirrored = !self.mirrored;
        self
    }

    /// Resolve a uniform inset from actual window coordinates. Uneven layouts
    /// use the smallest edge gap and still produce one radius.
    pub fn radius_in(self, child: Bounds<Pixels>) -> Pixels {
        let gap = (child.left() - self.frame.left())
            .min(child.top() - self.frame.top())
            .min(self.frame.right() - child.right())
            .min(self.frame.bottom() - child.bottom())
            .max(px(0.));
        (self.radius - gap)
            .min(child.size.width.min(child.size.height) * 0.5)
            .max(px(0.))
    }

    /// Inherit the circular corner profile of this container.
    pub fn relative(self, color: impl Into<Rgba>) -> Canvas<()> {
        self.draw(color.into(), false)
    }

    /// Resolve the four physical corners from the current child frame.
    /// Each corner follows the larger adjacent inset, with an optional floor.
    /// Pass the result to `glass`, `fill` or `contains` for the same contour.
    pub fn concentric_shape(self, child: Bounds<Pixels>, minimum: Pixels) -> GlassShape {
        let left = child.left() - self.frame.left();
        let right = self.frame.right() - child.right();
        let top = child.top() - self.frame.top();
        let bottom = self.frame.bottom() - child.bottom();
        let limit = child.size.width.min(child.size.height) * 0.5;
        let corners = [
            left.max(top),
            right.max(top),
            right.max(bottom),
            left.max(bottom),
        ]
        .map(|gap| {
            (self.radius - gap.max(Pixels::ZERO))
                .max(minimum)
                .min(limit)
                .max(Pixels::ZERO)
        });
        let shape = GlassShape::ContinuousRoundedRectangle(corners);
        if self.mirrored {
            shape.mirrored()
        } else {
            shape
        }
    }

    /// Resolve a nested live lens at paint time, including during layout changes.
    pub fn concentric_glass(self, material: crate::GlassMaterial, minimum: Pixels) -> Canvas<()> {
        canvas(
            |_, _, _| (),
            move |bounds, _, w, cx| {
                self.concentric_shape(bounds, minimum).paint_glass(
                    bounds,
                    material,
                    w,
                    crate::GlassCalibration::for_window(w, cx),
                );
            },
        )
        .size_full()
    }

    /// Use continuous corners with independent inset-adjusted radii.
    pub fn concentric(self, color: impl Into<Rgba>) -> Canvas<()> {
        self.draw(color.into(), true)
    }

    fn draw(self, color: Rgba, continuous: bool) -> Canvas<()> {
        canvas(
            |_, _, _| (),
            move |bounds, _, w, _| {
                if continuous {
                    self.concentric_shape(bounds, px(0.))
                        .paint_fill(bounds, color, w);
                } else {
                    w.paint_quad(fill(bounds, color).corner_radii(self.radius_in(bounds)));
                }
            },
        )
        .size_full()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use gpui::size;

    fn p(x: f32, y: f32) -> Position {
        point(px(x), px(y))
    }
    fn square(x: f32, y: f32, side: f32) -> Bounds<Pixels> {
        Bounds::new(p(x, y), size(px(side), px(side)))
    }

    #[test]
    fn transform_moves_controls_and_hits_together() {
        let mut path = GlassPath::new();
        path.move_to(p(0., 20.));
        path.cubic_to(p(0., 0.), p(40., 0.), p(40., 20.));
        path.quad_to(p(20., 60.), p(0., 20.));
        path.close();
        let rotated = path.transformed([0., 1., -1., 0., 80., 4.]).unwrap();
        assert!(
            matches!(rotated.commands[1],Command::Cubic(a,b,c) if a==p(80.,4.) && b==p(80.,44.) && c==p(60.,44.))
        );
        for y in [4., 6., 20., 39., 41.] {
            assert_eq!(
                path.contains(p(20., y), FillRule::EvenOdd),
                rotated.contains(p(80. - y, 24.), FillRule::EvenOdd)
            );
        }
        assert!(
            path.transformed([1., 0., 0., f32::INFINITY, 0., 0.])
                .is_none()
        );
        assert!(path.transformed([f32::MAX, 0., 0., 1., 0., 0.]).is_none());
    }

    #[test]
    fn odd_dashes_and_signed_phase_restart_at_each_subpath() {
        let mut path = GlassPath::new();
        for y in [0., 9.] {
            path.move_to(p(0., y));
            path.line_to(p(12., y));
        }
        for phase in [-1., 5., 11.] {
            let dashed = path.dashed(&[px(3.)], px(phase)).unwrap();
            assert_eq!(dashed.commands.len(), 8);
            for (i, command) in dashed.commands.iter().enumerate() {
                let y = if i < 4 { 0. } else { 9. };
                let at = p([1., 4., 7., 10.][i % 4], y);
                assert!(match *command {
                    Command::Move(q) => i % 2 == 0 && q == at,
                    Command::Line(q) => i % 2 == 1 && q == at,
                    _ => false,
                });
            }
        }
    }

    #[test]
    fn dashes_join_at_vertices_and_include_closing_edge() {
        let path = GlassPath::rect(square(0., 0., 8.));
        let dashed = path.dashed(&[px(12.), px(16.)], px(0.)).unwrap();
        assert_eq!(dashed.commands.len(), 5);
        assert!(matches!(dashed.commands[1],Command::Line(q) if q==p(8.,0.)));
        assert!(matches!(dashed.commands[2],Command::Line(q) if q==p(8.,4.)));
        assert!(matches!(dashed.commands[3],Command::Move(q) if q==p(0.,4.)));
        assert!(matches!(dashed.commands[4],Command::Line(q) if q==p(0.,0.)));
    }

    #[test]
    fn invalid_and_excessive_dashes_are_bounded() {
        let path = GlassPath::rect(square(0., 0., 8.));
        for invalid in [0., -1., f32::INFINITY, f32::NAN, 1e-20] {
            assert!(path.dashed(&[px(invalid)], px(0.)).is_none());
        }
        assert!(path.dashed(&[], px(f32::NAN)).is_none());
        assert_eq!(
            path.dashed(&[], px(0.)).unwrap().commands.len(),
            path.commands.len()
        );
    }

    #[test]
    fn winding_counts_direction_and_even_odd_counts_crossings() {
        for reverse in [false, true] {
            let mut path = GlassPath::rect(square(0., 0., 40.));
            let (a, b) = if reverse { (30., 10.) } else { (10., 30.) };
            path.move_to(p(a, 10.));
            path.line_to(p(b, 10.));
            path.line_to(p(b, 30.));
            path.line_to(p(a, 30.));
            // The final contour stays open. Fill must implicitly close it.
            assert_eq!(path.contains(p(20., 20.), FillRule::NonZero), !reverse);
            assert!(!path.contains(p(20., 20.), FillRule::EvenOdd));
            assert!(path.contains(p(4., 10.), FillRule::EvenOdd));
            assert!(!path.contains(p(-1., 10.), FillRule::NonZero));
        }
    }

    #[test]
    fn pruned_curve_keeps_crossings_at_shared_vertices_and_tangents() {
        let curve = [p(0., 0.), p(24., 120.), p(80., -120.), p(120., 0.)];
        let crossings = |y: Pixels, scan| {
            let mut edges = Vec::new();
            flatten(curve, 0, scan, &mut |a, b| {
                if (a.y > y) != (b.y > y) {
                    edges.push((a, b));
                }
            });
            edges
        };
        for i in -160..=160 {
            let y = px(i as f32 * 0.25);
            assert_eq!(crossings(y, Some(y)), crossings(y, None));
        }
        let mut visited = 0;
        flatten(curve, 0, Some(px(120.)), &mut |_, _| visited += 1);
        assert_eq!(visited, 0);
    }

    #[test]
    fn curves_and_shared_vertices_follow_the_drawn_contour() {
        let mut path = GlassPath::new();
        path.move_to(p(0., 20.));
        path.cubic_to(p(0., 0.), p(40., 0.), p(40., 20.));
        path.quad_to(p(20., 60.), p(0., 20.));
        path.close();
        for rule in [FillRule::EvenOdd, FillRule::NonZero] {
            for y in [6., 20., 39.] {
                assert!(path.contains(p(20., y), rule));
            }
            for y in [4., 41.] {
                assert!(!path.contains(p(20., y), rule));
            }
            assert!(!path.contains(p(-1., 20.), rule));
            assert!(!path.contains(p(1., 7.), rule));
        }
    }

    #[test]
    fn empty_and_nonfinite_points_are_ignored() {
        let mut path = GlassPath::new();
        path.close();
        path.move_to(p(f32::NAN, 4.));
        path.line_to(p(20., 10.));
        assert!(!path.contains(p(0., 0.), FillRule::NonZero));
        let mut path = GlassPath::rect(square(5., 5., 10.));
        path.quad_to(p(f32::INFINITY, 0.), p(100., 100.));
        assert!(path.contains(p(10., 10.), FillRule::EvenOdd));
        assert!(!path.contains(p(f32::NAN, 10.), FillRule::EvenOdd));
    }

    #[test]
    fn corner_radius_follows_the_nearest_frame_and_clamps_to_the_child() {
        let parent = GlassContainerShape::new(
            GlassGeometry {
                frame: square(20., 40., 128.),
                scale_factor: 2.,
            },
            px(38.),
        );
        let child = square(28., 48., 112.);
        assert_eq!(parent.radius_in(child), px(30.));
        assert_eq!(
            parent.concentric_shape(child, px(8.)),
            GlassShape::ContinuousRoundedRectangle([px(30.); 4])
        );
        assert_eq!(
            parent.concentric_shape(square(28., 48., 88.), px(8.)),
            GlassShape::ContinuousRoundedRectangle([px(30.), px(8.), px(8.), px(8.)])
        );

        assert_eq!(parent.radius_in(square(60., 80., 48.)), px(0.));
        assert_eq!(parent.radius_in(square(22., 42., 16.)), px(8.));
        let nested = GlassContainerShape::new(
            GlassGeometry {
                frame: square(28., 48., 112.),
                scale_factor: 1.,
            },
            px(26.),
        );
        assert_eq!(nested.radius_in(square(34., 54., 100.)), px(20.));
    }
}

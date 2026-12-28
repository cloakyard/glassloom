use gpui::{Bounds, Path, PathBuilder, Pixels, point, px};
use std::cell::RefCell;

// The Linux pin stores logical curves. The desktop pin stores typed vertices.
#[cfg(gpui_accesskit)]
type Arrow = Path;
#[cfg(not(gpui_accesskit))]
type Arrow = Path<Pixels>;
type Pair = [Option<Arrow>; 2];
type Transform = (f32, f32, f32);

struct Geometry {
    bounds: Bounds<Pixels>,
    transform: Transform,
    paths: Pair,
}

#[derive(Default)]
pub(super) struct Arrows(RefCell<Option<Box<Geometry>>>);

impl Arrows {
    // The paint API consumes its paths. Retain one pair only when the
    // layout repeats. A moving control builds directly without cloning.
    pub(super) fn paths(
        &self,
        bounds: Bounds<Pixels>,
        transform: Transform,
        stationary: bool,
    ) -> Pair {
        if !stationary {
            return build(bounds, transform);
        }
        let mut cache = self.0.borrow_mut();
        if let Some(entry) = cache.as_ref()
            && entry.bounds == bounds
            && entry.transform == transform
        {
            return entry.paths.clone();
        }
        let paths = build(bounds, transform);
        if paths.iter().any(Option::is_none) {
            return paths;
        }
        *cache = Some(Box::new(Geometry {
            bounds,
            transform,
            paths: paths.clone(),
        }));
        paths
    }
}

pub(super) fn build(bounds: Bounds<Pixels>, (glyph_scale, dx, dy): Transform) -> Pair {
    [-1., 1.].map(|sign| {
        let center = bounds.center() + point(px(0.), bounds.size.height * 0.25 * sign);
        // Rounded caps and apex, mirrored about the horizontal seam.
        let p = |x: f32, y: f32| {
            center + point(px(dx + x * glyph_scale), px(dy + y * glyph_scale * sign))
        };
        let mut path = PathBuilder::fill();
        path.move_to(p(-5.35, -1.8));
        path.line_to(p(-0.66, 3.0));
        path.curve_to(p(0.66, 3.0), p(0., 3.65));
        path.line_to(p(5.35, -1.8));
        path.curve_to(p(5.35, -3.1), p(6., -2.45));
        path.curve_to(p(4.05, -3.1), p(4.7, -3.75));
        path.line_to(p(0., 1.03));
        path.line_to(p(-4.05, -3.1));
        path.curve_to(p(-5.35, -3.1), p(-4.7, -3.75));
        path.curve_to(p(-5.35, -1.8), p(-6., -2.45));
        path.close();
        path.build().ok()
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use gpui::size;

    #[test]
    fn only_repeated_layouts_retain_paths_and_each_transform_invalidates_them() {
        let arrows = Arrows::default();
        let at = |x| Bounds::new(point(px(x), px(16.)), size(px(20.), px(24.)));
        let regular = (1., 0.2, 0.2);
        let compact = (0.82, 0.05, 0.35);
        for x in [0., 5., 15.] {
            assert!(
                arrows
                    .paths(at(x), regular, false)
                    .iter()
                    .all(Option::is_some)
            );
            assert!(arrows.0.borrow().is_none());
        }
        for (bounds, transform) in [(at(15.), regular), (at(15.), compact), (at(16.), compact)] {
            for _ in 0..2 {
                let pair = arrows.paths(bounds, transform, true);
                assert!(pair.iter().all(Option::is_some));
                let cache = arrows.0.borrow();
                let entry = cache.as_ref().unwrap();
                assert_eq!((entry.bounds, entry.transform), (bounds, transform));
            }
        }
    }
}

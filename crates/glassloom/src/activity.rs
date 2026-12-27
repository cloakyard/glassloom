//! Indeterminate progress. Both styles sample elapsed time, so a skipped
//! presentation advances to the current pose without replaying missed frames.
use gpui::{
    App, Bounds, Hsla, PathBuilder, Pixels, Window, fill, linear_color_stop, linear_gradient,
    outline, point, px, size,
};
use std::{
    f32::consts::{PI, TAU},
    time::Instant,
};

#[derive(Clone, Copy, Default)]
pub(crate) enum Activity {
    #[default]
    Known,
    Timed(crate::progress_timer::Timer),
    Waiting {
        reduced: bool,
    },
}

impl Activity {
    pub fn busy(self) -> bool {
        matches!(self, Self::Waiting { .. })
    }
}

pub(crate) fn paint(
    w: &mut Window,
    cx: &mut App,
    bounds: Bounds<Pixels>,
    circular: bool,
    tint: Hsla,
    ink: Hsla,
    dark: bool,
    reduced: bool,
) {
    if bounds.intersect(&w.content_mask().bounds).is_empty() {
        return;
    }
    let ms = if reduced || crate::pair_motion::reduced_motion(cx) {
        // A recognizable still with both edges inside the track.
        280.
    } else {
        let start = w.use_keyed_state("activity-clock", cx, |_, _| Instant::now());
        w.request_animation_frame();
        // The first native frame is already partway into the first pose.
        // Advance only the moving state, leaving the reduced pose unchanged.
        let phase = if circular { 75. } else { 20. };
        let period = if circular { 800 } else { 1900 };
        (start.read(cx).elapsed().as_millis() % period) as f32 + phase
    };
    if circular {
        spinner(w, bounds, ink, ms);
    } else {
        sweep(w, bounds, tint, ink, dark, ms);
    }
}

// Normalized trailing and leading positions, their opacities, and the point
// at which the gradient reaches its leading opacity. 50 ms samples from the
// 240 pt SwiftUI reference, mirrored on the return trip.
const SWEEP: [[f32; 5]; 20] = [
    [0., 0., 1., 1., 1.],
    [0., 0.26, 1., 1., 1.],
    [0., 0.46, 0.96, 1., 0.6],
    [0., 0.64, 0.75, 1., 0.54],
    [0., 0.78, 0.51, 1., 0.53],
    [0.03, 0.86, 0.26, 1., 0.64],
    [0.13, 0.95, 0.06, 1., 0.60],
    [0.25, 1., 0.06, 1., 0.62],
    [0.37, 1., 0.06, 1., 0.79],
    [0.49, 1., 0.06, 1., 0.98],
    [0.59, 1., 0.12, 0.84, 1.],
    [0.70, 1., 0.30, 0.74, 1.],
    [0.79, 1., 0.55, 0.74, 1.],
    [0.86, 1., 0.74, 0.79, 1.],
    [0.92, 1., 0.94, 0.95, 1.],
    [0.96, 1., 1., 1., 1.],
    [0.98, 1., 1., 1., 1.],
    [1., 1., 1., 1., 1.],
    [1., 1., 1., 1., 1.],
    [1., 1., 1., 1., 1.],
];

fn pose(ms: f32) -> ([f32; 5], bool) {
    let at = (ms % 950.) / 50.;
    let i = (at.floor() as usize).min(SWEEP.len() - 2);
    let v = std::array::from_fn(|j| SWEEP[i][j] + (SWEEP[i + 1][j] - SWEEP[i][j]) * at.fract());
    (v, ms % 1900. >= 950.)
}

fn sweep(w: &mut Window, b: Bounds<Pixels>, tint: Hsla, ink: Hsla, dark: bool, ms: f32) {
    let width = b.size.width;
    let h = px(8.).min(b.size.height).min(width);
    let radius = h / 2.;
    let track = Bounds::new(point(b.origin.x, b.center().y - radius), size(width, h));
    w.paint_quad(fill(track, ink.opacity(if dark { 0.08 } else { 0.065 })).corner_radii(radius));
    w.paint_quad(
        outline(track, ink.opacity(0.06), Default::default())
            .border_widths(px(0.5))
            .corner_radii(radius),
    );
    let ([tail, head, low, high, stop], reverse) = pose(ms);
    let left = (width * tail).min(width - radius);
    let right = (width * head).max(left + radius).min(width);
    let x = if reverse { width - right } else { left };
    let visible = Bounds::new(track.origin + point(x, px(0.)), size(right - left, h));
    let face_width = (right - left).max(h);
    let origin = x.min(width - face_width);
    let face = Bounds::new(track.origin + point(origin, px(0.)), size(face_width, h));
    let gradient = linear_gradient(
        if reverse { 270. } else { 90. },
        linear_color_stop(tint.opacity(low), 0.),
        linear_color_stop(tint.opacity(high), stop),
    );
    w.with_content_mask(Some(gpui::ContentMask { bounds: visible }), |w| {
        w.paint_quad(fill(face, gradient).corner_radii(radius));
    });
}

fn spoke_alpha(ms: f32, index: usize) -> f32 {
    let age = (ms - index as f32 * 100.).rem_euclid(800.);
    // A short rise and long decay give the illusion of clockwise rotation.
    let gain = if age < 40. {
        age / 40.
    } else {
        (800. - age) / 760.
    };
    0.06 + gain * 0.5
}

// Keep logical paths only while this indicator is painted in the same
// place. Wait for a repeated key so scrolling or a stream of new values
// can pass a freshly built path straight to GPUI without cloning it.
struct Geometry<K, P> {
    key: K,
    paths: Option<Box<P>>,
}

impl<K: PartialEq, P: Clone> Geometry<K, P> {
    fn sample(previous: Option<Self>, key: K, build: impl FnOnce() -> P) -> (P, Self) {
        let Some(mut geometry) = previous.filter(|entry| entry.key == key) else {
            return (build(), Self { key, paths: None });
        };
        if let Some(paths) = geometry.paths.as_deref() {
            return (paths.clone(), geometry);
        }
        // The clone retains just the live vertices, without the builder's
        // spare capacity. Moving controls keep only the key in their slot.
        let paths = build();
        geometry.paths = Some(Box::new(paths.clone()));
        (paths, geometry)
    }
}

pub(super) fn paths<K: PartialEq + 'static, P: Clone + 'static>(
    w: &mut Window,
    key: K,
    build: impl FnOnce() -> P,
) -> P {
    w.with_global_id("indicator-paths".into(), |id, w| {
        w.with_element_state(id, |state, _| Geometry::sample(state, key, build))
    })
}

fn spinner(w: &mut Window, b: Bounds<Pixels>, ink: Hsla, ms: f32) {
    let center = b.center();
    let unit = b.size.width.min(b.size.height) / 32.;
    let spokes: [_; 8] = paths(w, b, || {
        std::array::from_fn(|i| {
            let angle = i as f32 * TAU / 8.;
            let at = |distance: f32, theta: f32| {
                center
                    + point(
                        unit * (distance * angle.sin() + 2. * theta.sin()),
                        -unit * (distance * angle.cos() + 2. * theta.cos()),
                    )
            };
            // One filled capsule per spoke avoids overlapping translucent end caps.
            let mut path = PathBuilder::fill();
            path.move_to(at(14., angle - PI / 2.));
            for j in 1..=8 {
                path.line_to(at(14., angle - PI / 2. + PI * j as f32 / 8.));
            }
            for j in 0..=8 {
                path.line_to(at(8., angle + PI / 2. + PI * j as f32 / 8.));
            }
            path.close();
            path.build().ok()
        })
    });
    for (i, spoke) in spokes.into_iter().enumerate() {
        if let Some(path) = spoke {
            w.paint_path(path, ink.opacity(spoke_alpha(ms, i)));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_repeated_geometry_retains_a_path_and_paint_gets_its_own_copy() {
        let bounds = |x, side| Bounds::new(point(px(x), px(30.)), size(px(side), px(side)));
        let mut previous = None;
        let mut builds = 0;
        for key in [
            (bounds(10., 32.), 0.5f32, 5.),
            (bounds(10.25, 32.), 0.5, 5.),
            (bounds(10.25, 58.), 0.5, 5.),
            (bounds(10.25, 58.), 0.5 + f32::EPSILON, 5.),
            (bounds(10.25, 58.), 0.5 + f32::EPSILON, 5.5),
        ] {
            let before = builds;
            for tick in 0..4 {
                let (mut painted, entry) = Geometry::sample(previous, key, || {
                    builds += 1;
                    vec![key]
                });
                assert_eq!(painted, [key]);
                painted.clear();
                assert_eq!(entry.paths.is_some(), tick != 0);
                assert_eq!(builds - before, (tick + 1).min(2));
                previous = Some(entry);
            }
        }
    }

    #[test]
    fn scrolling_does_not_clone_or_keep_transient_paths() {
        struct Path;
        impl Clone for Path {
            fn clone(&self) -> Self {
                panic!("unexpected clone while scrolling")
            }
        }
        let mut prior = None;
        for y in 0..120 {
            let (_, next) = Geometry::sample(prior, px(y as f32), || Path);
            assert!(next.paths.is_none());
            prior = Some(next);
        }
    }

    #[test]
    fn bar_mirrors_at_both_ends_and_wraps_at_1900_ms() {
        for time in 0..950 {
            let (out, reverse) = pose(time as f32);
            let (back, returning) = pose(time as f32 + 950.);
            assert!(!reverse && returning);
            assert_eq!(out, back);
            assert!(0. <= out[0] && out[0] <= out[1] && out[1] <= 1.);
            assert_eq!(pose(time as f32 + 1900.).0, out);
        }
    }
    #[test]
    fn brightest_spoke_moves_one_step_per_hundred_ms() {
        for i in 0..16 {
            let alpha = |j| spoke_alpha(40. + 100. * i as f32, j);
            assert_eq!(
                (0..8).max_by(|a, b| alpha(*a).total_cmp(&alpha(*b))),
                Some(i % 8)
            );
        }
    }
}

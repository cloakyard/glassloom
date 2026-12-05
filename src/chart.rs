use gpui::{Bounds, PathBuilder, Pixels, Window, fill, point, px, rgb, rgba, size};

// Bathymetric contours are actual GPUI path and quad primitives. Shifting the
// survey changes only the scene below the stationary material.
pub(crate) fn draw_chart(
    bounds: Bounds<Pixels>,
    shifted: bool,
    neutral: bool,
    window: &mut Window,
) {
    let width = f32::from(bounds.size.width);
    let height = f32::from(bounds.size.height);
    let offset = if shifted { 39.0 } else { 0.0 };
    let at = |x: f32, y: f32| bounds.origin + point(px(x), px(y));
    if neutral {
        // Held out of the material fit: abrupt light/dark transitions and flat color.
        let steps = [0x101218, 0x45474a, 0xbfc1c0, 0xf1f2ed, 0xd6948d, 0x5e6083];
        for column in 0..=(width / 43.) as usize {
            window.paint_quad(fill(
                Bounds::new(
                    at(column as f32 * 43., 0.),
                    size(px(43.), bounds.size.height),
                ),
                rgb(steps[column % steps.len()]),
            ));
        }
        return;
    }
    let contour = |x: f32, band: i32| {
        let t = x + offset;
        height * 0.37
            + band as f32 * 8.5
            + (t / 87.0 + band as f32 * 0.048).sin() * 32.0
            + (t / 156.0 - band as f32 * 0.036).cos() * 43.0
            - (t - width / 2.0) * 0.25
    };
    let fills = [
        0xbedccd, 0x8acac1, 0x58afa9, 0x359491, 0x227e80, 0x16696e, 0x10555f, 0x0c4651,
    ];
    window.paint_quad(fill(bounds, rgb(fills[0])));
    for band in -30..60 {
        let filled = (band + 12) % 6 == 0 && (-12..=24).contains(&band);
        let mut path = if filled {
            PathBuilder::fill()
        } else {
            PathBuilder::stroke(px(0.9))
        };
        path.move_to(at(0., contour(0., band)));
        let steps = (width / 6.).ceil() as usize;
        for step in 1..=steps {
            let x = (6. * step as f32).min(width);
            path.line_to(at(x, contour(x, band)));
        }
        if filled {
            path.line_to(at(width, height + 600.));
            path.line_to(at(0., height + 600.));
            path.close();
        }
        let color = if filled {
            rgb(fills[((band + 12) / 6 + 1) as usize])
        } else {
            rgba(0xf0ffe8a0)
        };
        window.paint_path(path.build().unwrap(), color);
    }
    // A broad contrasting survey transect survives strong frosting.
    let track = |stroke, color| {
        let mut path = PathBuilder::stroke(px(stroke));
        path.move_to(at(width * 0.39 + offset, -12.));
        path.cubic_bezier_to(
            at(width * 0.64 + offset, height + 12.),
            at(width * 0.43 + offset, height * 0.38),
            at(width * 0.64 + offset, height * 0.53),
        );
        (path.build().unwrap(), rgb(color))
    };
    for (stroke, color) in [(22., 0xb76e48), (18., 0xf9bb87), (1.5, 0xffe8c3)] {
        let (path, color) = track(stroke, color);
        window.paint_path(path, color);
    }
    // Narrow survey lines make edge displacement and blur measurable.
    for column in 0..=(width as usize / 48) {
        let origin = at(column as f32 * 48. + offset, 0.);
        window.paint_quad(fill(
            Bounds::new(origin, size(px(1.5), bounds.size.height)),
            rgba(0xf7ffecb0),
        ));
    }
}

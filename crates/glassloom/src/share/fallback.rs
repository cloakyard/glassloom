use gpui::{Bounds, PathBuilder, canvas, fill, point, prelude::*, px, rgb, size};

// The iOS and iPadOS share headers keep the same 64 pt slot in either
// appearance. The compass has an inset plate. Draw both marks as geometry
// so the installed fonts and the current writing direction cannot change them.
pub(super) fn marker(web: bool) -> impl IntoElement {
    canvas(
        |_, _, _| (),
        move |bounds, _, window, _| {
            let white = rgb(0xffffff);
            let ink = rgb(0x8a8a8e);
            let plate = if web { bounds.dilate(px(-3.)) } else { bounds };
            let radius = plate.size.width * 0.25;
            if !crate::shape::paint_continuous(plate, radius, white, None, window) {
                window.paint_quad(fill(plate, white).corner_radii(radius));
            }
            let center = bounds.center();
            let at = |x, y| center + point(px(x), px(y));
            let mut glyph = PathBuilder::fill();
            if web {
                let ring = Bounds::centered_at(center, size(px(28.), px(28.)));
                window.paint_quad(
                    fill(ring, white)
                        .corner_radii(px(14.))
                        .border_widths(px(2.25))
                        .border_color(ink),
                );
                glyph.move_to(at(-6.8, 5.8));
                glyph.line_to(at(-3., -1.7));
                glyph.curve_to(at(-1.7, -3.), at(-2.5, -2.5));
                glyph.line_to(at(5.8, -6.8));
                glyph.curve_to(at(6.8, -5.8), at(7.8, -7.8));
                glyph.line_to(at(3., 1.7));
                glyph.curve_to(at(1.7, 3.), at(2.5, 2.5));
                glyph.line_to(at(-5.8, 6.8));
                glyph.curve_to(at(-6.8, 5.8), at(-7.8, 7.8));
            } else {
                // Rounded A and the insertion cursor beside it.
                glyph.move_to(at(-13.4, 8.6));
                glyph.line_to(at(-6.9, -8.3));
                glyph.curve_to(at(-3.7, -8.3), at(-5.3, -11.3));
                glyph.line_to(at(2.8, 8.6));
                glyph.curve_to(at(0.6, 9.4), at(2.7, 10.9));
                glyph.line_to(at(-5.3, -6.7));
                glyph.line_to(at(-11.2, 9.4));
                glyph.curve_to(at(-13.4, 8.6), at(-13.3, 10.9));
                for (x, y, width, height) in [
                    (-10.4, 2.5, 10.2, 2.),
                    (8., -13.5, 1.6, 27.),
                    (4., -14.2, 9.6, 1.6),
                    (4., 12.6, 9.6, 1.6),
                ] {
                    let bar = Bounds::new(at(x, y), size(px(width), px(height)));
                    window.paint_quad(fill(bar, ink).corner_radii(px(0.8)));
                }
            }
            glyph.close();
            if let Ok(path) = glyph.build() {
                window.paint_path(path, ink);
                if web {
                    let pivot = Bounds::centered_at(center, size(px(3.4), px(3.4)));
                    window.paint_quad(fill(pivot, white).corner_radii(px(1.7)));
                }
            }
        },
    )
    .size(px(64.))
    .flex_none()
}

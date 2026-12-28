//! Small stroke symbols drawn in logical points on every renderer.
use glassloom::gpui::{Hsla, PathBuilder, canvas, point, prelude::*, px};
use std::f32::consts::TAU;

#[derive(Clone, Copy)]
pub enum Symbol {
    Iris,
    Reset,
    Adjust,
    Play,
    Pause,
    Circle,
    Tile,
    Capsule,
}

pub fn icon(symbol: Symbol, diameter: f32, ink: impl Into<Hsla>) -> impl IntoElement {
    let color = ink.into();
    canvas(
        |_, _, _| (),
        move |bounds, _, w, _| {
            use Symbol::*;
            let unit = bounds.size.width / 24.;
            let at = |x: f32, y: f32| bounds.origin + point(unit * x, unit * y);
            let mut p = if matches!(symbol, Play | Pause) {
                PathBuilder::fill()
            } else {
                PathBuilder::stroke(unit * 1.85)
            };
            let arc = |path: &mut PathBuilder, x: f32, y: f32, r: f32, start: f32, end: f32| {
                for i in 0..=40 {
                    let angle = (start + (end - start) * i as f32 / 40.) * TAU;
                    let pos = at(x + r * angle.cos(), y + r * angle.sin());
                    if i == 0 {
                        path.move_to(pos);
                    } else {
                        path.line_to(pos);
                    }
                }
            };
            match symbol {
                Play => {
                    p.move_to(at(6., 3.));
                    p.line_to(at(21., 12.));
                    p.line_to(at(6., 21.));
                    p.close();
                }
                Pause => {
                    for x in [5., 14.] {
                        p.move_to(at(x, 4.));
                        p.line_to(at(x + 5., 4.));
                        p.line_to(at(x + 5., 20.));
                        p.line_to(at(x, 20.));
                        p.close();
                    }
                }
                Iris | Circle => {
                    arc(&mut p, 12., 12., 9.75, 0., 1.);
                    if matches!(symbol, Iris) {
                        for i in 0..6 {
                            let angle = i as f32 * TAU / 6.;
                            p.move_to(at(12. + 9.75 * angle.cos(), 12. + 9.75 * angle.sin()));
                            p.line_to(at(
                                12. + 4.5 * (angle + 1.5).cos(),
                                12. + 4.5 * (angle + 1.5).sin(),
                            ));
                        }
                    }
                }
                Reset => {
                    arc(&mut p, 12., 12.5, 8.6, -0.391, 0.49);
                    p.move_to(at(5., 1.));
                    p.line_to(at(5., 7.5));
                    p.line_to(at(11.5, 7.5));
                }
                Adjust => {
                    for (x, y) in [(15., 5.), (8., 12.), (15., 19.)] {
                        p.move_to(at(2., y));
                        p.line_to(at(x - 2.5, y));
                        arc(&mut p, x, y, 2.5, 0., 1.);
                        p.move_to(at(x + 2.5, y));
                        p.line_to(at(22., y));
                    }
                }
                Tile | Capsule => {
                    let (a, b, r) = if matches!(symbol, Tile) {
                        (4., 4., 5.)
                    } else {
                        (5., 0., 6.)
                    };
                    for (x, y, turn) in [(-a, -b, 0.5), (a, -b, 0.75), (a, b, 0.), (-a, b, 0.25)] {
                        arc(&mut p, 12. + x, 12. + y, r, turn, turn + 0.25);
                    }
                    for sign in [-1., 1.] {
                        p.move_to(at(12. - a, 12. + sign * (b + r)));
                        p.line_to(at(12. + a, 12. + sign * (b + r)));
                        p.move_to(at(12. + sign * (a + r), 12. - b));
                        p.line_to(at(12. + sign * (a + r), 12. + b));
                    }
                }
            }
            if let Ok(path) = p.build() {
                w.paint_path(path, color);
            }
        },
    )
    .size(px(diameter))
    .flex_none()
}

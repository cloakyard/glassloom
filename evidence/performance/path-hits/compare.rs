// Lightweight equivalent of the two f32 coordinates for a CPU-only probe.
use std::{
    hint::black_box,
    ops::{Add, Mul, Sub},
    time::Instant,
};
type Pixels = f32;
fn px(n: f32) -> Pixels {
    n
}

#[derive(Clone, Copy, Default, Debug)]
pub struct Position {
    x: Pixels,
    y: Pixels,
}
fn p(x: f32, y: f32) -> Position {
    Position { x, y }
}
impl Add for Position {
    type Output = Self;
    fn add(self, r: Self) -> Self {
        p(self.x + r.x, self.y + r.y)
    }
}
impl Sub for Position {
    type Output = Self;
    fn sub(self, r: Self) -> Self {
        p(self.x - r.x, self.y - r.y)
    }
}
impl Mul<f32> for Position {
    type Output = Self;
    fn mul(self, r: f32) -> Self {
        p(self.x * r, self.y * r)
    }
}
#[derive(Clone, Copy)]
pub enum FillRule {
    EvenOdd,
    NonZero,
}

include!("methods.rs");

fn shapes() -> [GlassPath; 3] {
    use Command::*;
    let contour = GlassPath {
        commands: vec![
            Move(p(12., 68.)),
            Cubic(p(12., 0.), p(148., 0.), p(148., 68.)),
            Quad(p(142., 120.), p(80., 120.)),
            Quad(p(18., 120.), p(12., 68.)),
            Close,
            Move(p(54., 46.)),
            Line(p(106., 46.)),
            Line(p(106., 90.)),
            Line(p(54., 90.)),
            Close,
        ],
    };
    let mut waves = Vec::new();
    for i in 0..8 {
        let y = 4. + i as f32 * 16.;
        waves.extend([
            Move(p(0., y)),
            Cubic(p(30., y - 16.), p(70., y + 16.), p(96., y)),
            Quad(p(124., y + 18.), p(160., y)),
            Line(p(160., y + 12.)),
            Line(p(0., y + 12.)),
            Close,
        ]);
    }
    let square = GlassPath {
        commands: vec![
            Move(p(0., 0.)),
            Line(p(44., 0.)),
            Line(p(44., 32.)),
            Line(p(0., 32.)),
            Close,
        ],
    };
    [contour, GlassPath { commands: waves }, square]
}

fn timed(
    path: &GlassPath,
    f: fn(&GlassPath, Position, FillRule) -> bool,
    points: &[Position],
) -> u128 {
    let start = Instant::now();
    for &v in points {
        black_box(f(black_box(path), black_box(v), FillRule::EvenOdd));
    }
    start.elapsed().as_nanos()
}

fn main() {
    let points: Vec<_> = (0..4096)
        .map(|i| p((i * 47 % 161) as f32 + 0.19, (i * 89 % 137) as f32 + 0.41))
        .collect();
    println!("shape,round,checked,count,before_ns,after_ns");
    for (name, path) in ["contour", "waves", "square"].into_iter().zip(shapes()) {
        let mut checked = 0;
        for rule in [FillRule::EvenOdd, FillRule::NonZero] {
            for y in -1..=137 {
                for x in -1..=161 {
                    for d in [0., 0.373] {
                        let point = p(x as f32 + d, y as f32 + d);
                        assert_eq!(path.baseline(point, rule), path.contains(point, rule));
                        checked += 1;
                    }
                }
            }
        }
        for round in 0..12 {
            let before = || timed(&path, GlassPath::baseline, &points);
            let after = || timed(&path, GlassPath::contains, &points);
            let (a, b) = if round % 2 == 0 {
                (before(), after())
            } else {
                let b = after();
                (before(), b)
            };
            println!("{name},{round},{checked},{},{a},{b}", points.len());
        }
    }
}

// Place this file in examples/ with the production arrow module alongside.
#[path = "stepper_arrows.inc"]
mod arrows;
use gpui::{Bounds, point, px, size};
use std::{hint::black_box, time::Instant};

fn run(cached: bool, stride: usize, n: usize) -> f64 {
    let cache = arrows::Arrows::default();
    let start = Instant::now();
    let mut last = None;
    for i in 0..n {
        let y = if stride == 0 { 0 } else { i / stride % 80 };
        let rect = black_box(Bounds::new(
            point(px(170.), px(88. + y as f32)),
            size(px(20.), px(24.)),
        ));
        let transform = black_box((0.82, 0.05, 0.35));
        let paths = if cached {
            cache.paths(rect, transform, last == Some(rect))
        } else {
            arrows::build(rect, transform)
        };
        last = Some(rect);
        for p in paths {
            black_box(p.unwrap());
        }
    }
    start.elapsed().as_nanos() as f64 / n as f64
}

fn main() {
    println!("layout,round,build_ns,cached_ns");
    for (name, stride) in [("fixed", 0), ("every_fourth", 4), ("moving", 1)] {
        for round in 0..=12 {
            let order = round % 2 == 0;
            let a = run(order, stride, 20000);
            let b = run(!order, stride, 20000);
            let (plain, cached) = if order { (b, a) } else { (a, b) };
            if round != 0 {
                println!("{name},{round},{plain:.2},{cached:.2}");
            }
        }
    }
}

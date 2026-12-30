#![allow(dead_code)]
use std::{hint::black_box, time::Instant};
include!("impl.rs");

fn main() {
    println!("case,round,calls,before_ns,after_ns");
    for name in ["dark", "bright", "crossing", "near", "invalid", "byte"] {
        let mut previous = baseline::GlassMaterialHistory::default();
        let mut current = GlassMaterialHistory::default();
        let rows: Vec<[Rgba; 64]> = (0..64)
            .map(|step| {
                std::array::from_fn(|i| {
                    let x = (i as f32 + 0.37) / 64.;
                    let t = step as f32 / 63.;
                    let v = match name {
                        "dark" => 0.04 + 0.11 * x + 0.07 * t,
                        "bright" | "invalid" => 0.52 + 0.27 * x + 0.16 * t,
                        "near" => 0.345 + 0.003 * x + 0.007 * t,
                        "crossing" => 0.07 + 0.10 * x + 0.76 * t,
                        _ => return rgb(((step + i * 3) as u32) * 0x010101),
                    };
                    Rgba {
                        r: v,
                        g: v,
                        b: v - 0.008 * x,
                        a: if name == "invalid" && i == 63 {
                            0.99
                        } else {
                            1.
                        },
                    }
                })
            })
            .collect();
        for row in rows.iter().chain(rows.iter().rev()) {
            assert_eq!(previous.resolve(true, row), current.resolve(true, row));
        }
        let timed = |resolve: &mut dyn FnMut(&[Rgba]) -> Option<bool>| {
            let start = Instant::now();
            for _ in 0..32 {
                for row in &rows {
                    black_box(resolve(black_box(row)));
                }
            }
            start.elapsed().as_nanos()
        };
        let mut before = || timed(&mut |row| previous.resolve(true, row));
        let mut after = || timed(&mut |row| current.resolve(true, row));
        before();
        after();
        for i in 0..32 {
            let (a, b) = if i % 2 == 0 {
                (before(), after())
            } else {
                let b = after();
                (before(), b)
            };
            println!("{name},{i},2048,{a},{b}");
        }
    }
}

#![allow(dead_code)]
use std::{hint::black_box, time::Instant};
include!("impl.rs");

fn artwork() -> Vec<Vec<Rgba>> {
    include_bytes!("photo.rgb")
        .chunks_exact(64 * 3)
        .map(|crop| {
            crop.chunks_exact(3)
                .map(|p| rgb(u32::from_be_bytes([0, p[0], p[1], p[2]])))
                .collect()
        })
        .collect()
}

type Pair = fn(&GlassCalibration, &[Rgba], Rgba, f32, SurfaceLight) -> Option<(Rgba, f32)>;

fn main() {
    let photos = artwork();
    // Compare histories, including the first good sample after any failure.
    let mut previous = baseline::GlassMaterialHistory::default();
    let mut next = GlassMaterialHistory::default();
    let mut seed = 2345u32;
    let mut random = || {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        seed
    };
    let mut row = Vec::with_capacity(64);
    let checks = 65536;
    for i in 0..checks {
        row.clear();
        for _ in 0..i % 65 {
            let c = rgb(random());
            let channel = match i % 5 {
                0 => c.g,
                1 => c.g.next_up(),
                2 => c.g.next_down(),
                3 => random() as f32 / u32::MAX as f32,
                _ => 0.1,
            };
            row.push(Rgba { g: channel, ..c });
        }
        if i % 7 == 0 {
            row.clone_from(&photos[i % 24]);
        }
        if i % 11 == 0 {
            row.fill(rgb([0x565b54, 0x575a5b, 0x5a5b54, 0x545a58][i % 4]));
        }
        if let Some(last) = row.last_mut() {
            if i % 13 == 0 {
                last.a = 0.99;
            }
            if i % 17 == 0 {
                last.r = f32::NAN;
            }
            if i % 23 == 0 {
                last.b = f32::INFINITY;
            }
        }
        assert_eq!(
            previous.resolve(i % 29 != 0, &row),
            next.resolve(i % 29 != 0, &row),
            "step {i}"
        );
    }
    println!("case,round,checks,calls,before_ns,after_ns");
    for name in [
        "single", "split", "photo", "gradient", "mixed", "uniform", "invalid", "paired",
    ] {
        let mut samples = photos.clone();
        for row in &mut samples {
            match name {
                "single" => row.truncate(1),
                "split" => row.truncate(2),
                "uniform" => {
                    let first = row[0];
                    row.fill(first);
                }
                "invalid" => row[63].a = 0.99,
                "gradient" | "mixed" => {
                    for (i, c) in row.iter_mut().enumerate() {
                        if name == "gradient" || i % 3 == 0 {
                            c.r *= 0.817;
                            c.g *= 0.522;
                            c.b *= 0.823;
                        }
                    }
                }
                _ => {}
            }
        }
        let count = match name {
            "single" | "split" => 160,
            "paired" => 24,
            _ => 60,
        };
        let timed = |solve: &mut dyn FnMut(&[Rgba]) -> Option<bool>, pair: Pair| {
            let started = Instant::now();
            for _ in 0..count {
                for (i, row) in samples.iter().enumerate() {
                    let tone = black_box(solve(black_box(row)));
                    if name == "paired" {
                        let dark = tone.unwrap();
                        let light = SurfaceLight {
                            dark,
                            active: true,
                            contrast: false,
                            adaptive: true,
                        };
                        let base = Rgba {
                            a: 0.,
                            ..rgb(if dark { 0x171719 } else { 0xf8f8fa })
                        };
                        black_box(pair(
                            &GlassCalibration::default(),
                            row,
                            base,
                            i as f32 / 23.,
                            light,
                        ));
                    }
                }
            }
            started.elapsed().as_nanos()
        };
        let mut before = || {
            timed(
                &mut |row| previous.resolve(true, row),
                GlassCalibration::baseline,
            )
        };
        let mut after = || {
            timed(
                &mut |row| next.resolve(true, row),
                GlassCalibration::surface_pair_in,
            )
        };
        before();
        after();
        for n in 0..16 {
            let (a, b) = if n % 2 == 0 {
                (before(), after())
            } else {
                let b = after();
                (before(), b)
            };
            println!("{name},{n},{checks},{},{a},{b}", count * samples.len());
        }
    }
}

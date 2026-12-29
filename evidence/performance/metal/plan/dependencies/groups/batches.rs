// Compare planners beside their own version of the optical rules.
#![allow(dead_code)]
#[path = "after/glass_region.rs"]
mod after;
#[path = "before/glass_region.rs"]
mod before;
use std::{hint::black_box, time::Instant};

const CALLS: usize = 3072;
type Input = ([u32; 2], Vec<([f32; 28], bool)>);
fn series(sizes: &[usize], motion: &str) -> Vec<Input> {
    (0..48)
        .flat_map(|frame| {
            sizes.iter().enumerate().map(move |(slot, &size)| {
                let viewport = if motion == "resize" && frame % 2 == 1 {
                    [1918, 1078]
                } else {
                    [1920, 1080]
                };
                let row = (0..size)
                    .map(|k| {
                        let mut p = [0.; 28];
                        let dx = match motion {
                            "first" if k == 0 => frame as f32 * 0.25,
                            "one" if k == size / 2 => frame as f32 * 0.25,
                            "all" => frame as f32,
                            _ => 0.,
                        };
                        let radius = 36. + 4. * slot as f32;
                        p[..9].copy_from_slice(&[
                            180. + 128. * (k % 8) as f32 + dx + 40. * slot as f32,
                            100. + 136. * (k / 8) as f32 + 200. * slot as f32,
                            radius,
                            radius,
                            radius,
                            2.,
                            90.,
                            16.,
                            0.5,
                        ]);
                        p[15] = 1.;
                        (p, true)
                    })
                    .collect();
                (viewport, row)
            })
        })
        .collect()
}

macro_rules! run {
    ($name:ident,$planner:ident) => {
        mod $name {
            use super::*;
            use $planner::{Lens, PlanCache, plan_tagged};
            type Frame = ([u32; 2], Vec<(Lens, bool)>);
            pub fn inputs(rows: &[Input]) -> Vec<Frame> {
                rows.iter()
                    .map(|(view, profiles)| {
                        (
                            *view,
                            profiles
                                .iter()
                                .map(|(p, tag)| (Lens::from(p), *tag))
                                .collect(),
                        )
                    })
                    .collect()
            }
            pub fn check(rows: &[Frame]) -> Vec<Vec<([u32; 4], [u32; 4], u32, u32)>> {
                let mut cache = PlanCache::default();
                rows.iter()
                    .chain(rows.iter().rev())
                    .map(|(view, profiles)| {
                        let expected =
                            plan_tagged(*view, profiles.iter().copied()).collect::<Vec<_>>();
                        let passes = cache.prepare(*view, profiles.iter().copied());
                        assert_eq!(passes, expected);
                        passes
                            .iter()
                            .map(|p| (p.copy, p.blit, p.mask, p.mip_levels))
                            .collect()
                    })
                    .collect()
            }
            pub fn time(rows: &[Frame]) -> u128 {
                let mut cache = PlanCache::default();
                let start = Instant::now();
                for i in 0..CALLS {
                    let (view, profiles) = black_box(&rows[i % rows.len()]);
                    let mut handoff = std::mem::take(&mut cache);
                    for pass in handoff.prepare(*view, profiles.iter().copied()) {
                        black_box(pass);
                    }
                    cache = handoff;
                }
                start.elapsed().as_nanos()
            }
        }
    };
}
run!(old, before);
run!(new, after);
fn main() {
    eprintln!(
        "PlanCache bytes {} → {}",
        size_of::<before::PlanCache>(),
        size_of::<after::PlanCache>()
    );
    println!("sizes,motion,round,calls,before_ns,after_ns");
    let cases = [
        &[3, 8][..],
        &[8, 24],
        &[8, 32],
        &[24, 32],
        &[3, 8, 24],
        &[8, 8],
    ];
    let rows = [[2, 2], [3, 3], [6, 6], [12, 12], [24, 24], [32, 32]];
    let sizes = if std::env::args().nth(1).as_deref() == Some("--rows") {
        rows.each_ref().map(|pair| pair.as_slice())
    } else {
        cases
    };
    for sizes in sizes {
        for motion in ["still", "first", "one", "all", "resize"] {
            let rows = series(sizes, motion);
            let a = old::inputs(&rows);
            let b = new::inputs(&rows);
            assert_eq!(old::check(&a), new::check(&b));
            for round in 0..14 {
                let (x, y) = if round % 2 == 0 {
                    (old::time(&a), new::time(&b))
                } else {
                    let y = new::time(&b);
                    (old::time(&a), y)
                };
                if round >= 2 {
                    println!(
                        "{},{motion},{round},{CALLS},{x},{y}",
                        sizes
                            .iter()
                            .map(usize::to_string)
                            .collect::<Vec<_>>()
                            .join("+")
                    );
                }
            }
        }
    }
}

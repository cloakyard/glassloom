// Extend ../motion/bench.rs with overlap, mixed optics, column ordering,
// and group sizes either side of the dependency filter threshold.
#![allow(dead_code)]
#[path = "after/glass_region.rs"]
mod after;
#[path = "before/glass_region.rs"]
mod before;

use std::{hint::black_box, time::Instant};

const FRAMES: usize = 4096;
type Work = ([u32; 4], [u32; 4], u32, u32);

fn frames(count: usize, motion: &str) -> Vec<Vec<([f32; 28], bool)>> {
    (0..64)
        .map(|i| {
            let size = if motion == "alternating" && i % 2 == 1 {
                8
            } else {
                count
            };
            (0..size)
                .map(|k| {
                    let t = i as f32;
                    let (dx, dy) = match motion {
                        "still" | "alternating" => (0., 0.),
                        "last" => (if k + 1 == count { t * 0.25 } else { 0. }, 0.),
                        "quarter" => (t * 0.25, 0.),
                        "pixel" | "ordinary" | "mixed" | "dense" | "scatter" | "stack"
                        | "column" => (t, 0.),
                        "vertical" => (0., t),
                        "diagonal" => (t, t * 0.5),
                        "cross" => (if k % 2 == 0 { t * 2. } else { -t * 2. }, 0.),
                        _ => unreachable!(),
                    };
                    let mut p = [0.; 28];
                    p[..9].copy_from_slice(&[
                        568. + 112. * (k % 8) as f32 + dx,
                        372. + 168. * (k / 8) as f32 + dy,
                        48.,
                        48.,
                        48.,
                        2.,
                        90.,
                        16.,
                        0.5,
                    ]);
                    match motion {
                        "dense" => {
                            p[0] = 568. + 64. * (k % 8) as f32 + dx;
                            p[1] = 372. + 64. * (k / 8) as f32 + dy;
                        }
                        "scatter" => {
                            p[0] = 568. + ((6337 * k + 383) % 991) as f32 + dx;
                            p[1] = 372. + ((3371 * k + 559) % 607) as f32 + dy;
                        }
                        "stack" => {
                            p[0] = 568. + k as f32 + dx;
                            p[1] = 372. + k as f32 + dy;
                        }
                        "column" => {
                            p[0] = 568. + 168. * (k / 8) as f32 + dx;
                            p[1] = 72. + 112. * (k % 8) as f32 + dy;
                        }
                        _ => (),
                    }
                    p[15] = 1.;
                    if motion == "mixed" {
                        p[7] = [0., 2., 8., 16.][k % 4];
                        p[27] = (k % 5 == 0) as u8 as f32;
                        p[19] = if k % 11 == 0 { 3. } else { 0. };
                        p[15] = if k % 7 == 0 { 0. } else { 1. };
                    }
                    (p, motion != "ordinary" && (motion != "mixed" || k % 3 != 0))
                })
                .collect()
        })
        .collect()
}

macro_rules! runner {
    ($name:ident, $module:ident) => {
        mod $name {
            use super::*;
            use $module::{Lens, PlanCache, plan_tagged};
            type Group = Vec<(Lens, bool)>;

            pub fn inputs(count: usize, motion: &str) -> Vec<Group> {
                frames(count, motion)
                    .iter()
                    .map(|row| row.iter().map(|(p, c)| (Lens::from(p), *c)).collect())
                    .collect()
            }

            pub fn validate(rows: &[Group]) -> Vec<Vec<Work>> {
                let mut cache = PlanCache::default();
                let mut out = Vec::new();
                for view in [[1920, 1080], [1918, 1078], [3840, 2160]] {
                    for row in rows.iter().chain(rows.iter().rev()) {
                        let profiles = row.iter().copied();
                        let expected: Vec<_> = plan_tagged(view, profiles.clone()).collect();
                        assert_eq!(cache.prepare(view, profiles), expected);
                        out.push(
                            expected
                                .iter()
                                .map(|p| (p.copy, p.blit, p.mask, p.mip_levels))
                                .collect(),
                        );
                    }
                }
                out
            }

            pub fn time<const CACHE: bool>(rows: &[Group]) -> u128 {
                let mut cache = PlanCache::default();
                let start = Instant::now();
                for i in 0..FRAMES {
                    let view = black_box([1920, 1080]);
                    let profiles = black_box(rows[i % rows.len()].as_slice()).iter().copied();
                    if CACHE {
                        let mut plan = std::mem::take(&mut cache);
                        for pass in plan.prepare(view, profiles) {
                            black_box(pass);
                        }
                        cache = plan;
                    } else {
                        for pass in plan_tagged(view, profiles) {
                            black_box(&pass);
                        }
                    }
                }
                start.elapsed().as_nanos()
            }
        }
    };
}
runner!(old, before);
runner!(new, after);

fn main() {
    println!("count,motion,round,first,frames,old_ns,new_ns,fresh_ns");
    for count in [1, 3, 8, 11, 12, 16, 24, 32] {
        for motion in [
            "still",
            "last",
            "quarter",
            "pixel",
            "vertical",
            "diagonal",
            "cross",
            "ordinary",
            "dense",
            "scatter",
            "stack",
            "column",
            "mixed",
            "alternating",
        ] {
            if (count == 1 && motion != "quarter")
                || (motion == "alternating" && count != 32)
                || (count != 24
                    && !matches!(
                        motion,
                        "quarter" | "pixel" | "last" | "still" | "alternating"
                    ))
            {
                continue;
            }
            let previous = old::inputs(count, motion);
            let current = new::inputs(count, motion);
            assert_eq!(old::validate(&previous), new::validate(&current));
            for round in 0..15 {
                let mut ns = [0; 3];
                // Rotate each implementation through all three timing slots.
                for slot in 0..3 {
                    let j = (round + slot) % 3;
                    ns[j] = match j {
                        0 => old::time::<true>(&previous),
                        1 => new::time::<true>(&current),
                        _ => new::time::<false>(&current),
                    };
                }
                if round >= 3 {
                    println!(
                        "{count},{motion},{round},{},{FRAMES},{},{},{}",
                        round % 3,
                        ns[0],
                        ns[1],
                        ns[2]
                    );
                }
            }
        }
    }
}

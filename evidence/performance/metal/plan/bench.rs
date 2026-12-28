// Build with rustc -O --edition 2024. The two paths use the same optical
// planner, profiles and observation of every output pass.
#[allow(dead_code)]
#[path = "../../../../patches/glass_region.rs"]
mod region;
use region::{Lens, PlanCache, plan_tagged};
use std::{hint::black_box, time::Instant};

const FRAMES: usize = 4096;
const SIZE: [u32; 2] = [1920, 1080];
type Input = (Lens, bool);

fn grid(count: usize) -> Vec<Input> {
    (0..count)
        .map(|i| {
            let x = 520. + (i % 8) as f32 * 112.;
            let y = 324. + (i / 8) as f32 * 168.;
            (
                Lens {
                    bounds: [x, y, 96., 96.],
                    scale: 2.,
                    bend: 90.,
                    frost: 16.,
                    strength: 0.5,
                    radius: 48.,
                    flags: 0,
                    single: true,
                    standard: false,
                    inactive: false,
                    contrast: false,
                    shadow: false,
                },
                true,
            )
        })
        .collect()
}

fn run<const REUSE: bool>(profiles: &[Vec<Input>]) -> u128 {
    let mut cache = PlanCache::default();
    let start = Instant::now();
    for i in 0..FRAMES {
        let view = black_box(SIZE);
        let inputs = black_box(profiles[i % profiles.len()].as_slice())
            .iter()
            .copied();
        if REUSE {
            // Mirror the renderer's handoff, including the first cold call.
            let mut plan = std::mem::take(&mut cache);
            for pass in plan.prepare(view, inputs) {
                black_box(pass);
            }
            cache = plan;
        } else {
            for pass in plan_tagged(view, inputs) {
                black_box(&pass);
            }
        }
    }
    start.elapsed().as_nanos()
}

fn main() {
    println!("count,moving,round,first,frames,fresh_ns,reuse_ns");
    for count in [1, 3, 8, 24, 32] {
        for moving in ["none", "last", "all"] {
            if count == 1 && moving == "all" {
                continue;
            }
            let profiles: Vec<_> = (0..if moving == "none" { 1 } else { 64 })
                .map(|step| {
                    let mut row = grid(count);
                    let start = if moving == "all" { 0 } else { count - 1 };
                    for (lens, _) in &mut row[start..] {
                        lens.bounds[0] += step as f32 * 0.25;
                    }
                    row
                })
                .collect();
            let mut cache = PlanCache::default();
            for row in profiles.iter().cycle().take(128) {
                let inputs = row.iter().copied();
                let expected = plan_tagged(SIZE, inputs.clone()).collect::<Vec<_>>();
                assert_eq!(cache.prepare(SIZE, inputs), expected);
            }
            for round in 0..14 {
                let first = round % 2 == 0;
                let (fresh, reuse) = if first {
                    (run::<false>(&profiles), run::<true>(&profiles))
                } else {
                    let second = run::<true>(&profiles);
                    (run::<false>(&profiles), second)
                };
                if round >= 2 {
                    let order = if first { "fresh" } else { "reuse" };
                    println!("{count},{moving},{round},{order},{FRAMES},{fresh},{reuse}");
                }
            }
        }
    }
}

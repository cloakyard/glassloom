// Compile alongside the two planner modules as shown in README.md.
#![allow(dead_code)]
#[path = "after/glass_region.rs"]
mod after;
#[path = "before/glass_region.rs"]
mod before;

type Profile = ([f32; 28], bool);

// Reproducible mixed profiles including joined groups, shadows, buttons,
// offscreen geometry and positive and negative fractional motion.
fn group(seed: &mut u32, len: usize) -> Vec<Profile> {
    let mut next = |n| {
        *seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        (*seed >> 8) % n
    };
    (0..len)
        .map(|_| {
            let mut p = [0.; 28];
            p[0] = next(1400) as f32 - 80.;
            p[1] = next(800) as f32 - 40.;
            p[2] = 8. + next(108) as f32;
            p[3] = p[2];
            p[4] = p[2];
            p[5] = 1. + 0.5 * next(5) as f32;
            p[6] = 120.;
            p[7] = [0., 0.5, 2., 4., 8., 16.][next(6) as usize];
            p[8] = 0.5;
            p[15] = 1.;
            match next(10) {
                0 => {
                    p[2] *= 2.;
                    p[19] = 2.;
                }
                1 => {
                    p[3] *= 2.;
                    p[19] = 3.;
                }
                2 => p[27] = 1.,
                3 => p[15] = 0.,
                4 => {
                    p[15] = 3.;
                    p[8] = 1.;
                }
                5 => p[11] = 1.,
                _ => (),
            }
            (p, next(4) != 0)
        })
        .collect()
}

fn main() {
    let mut seed = 42;
    let mut count = 0;
    let mut old = before::PlanCache::default();
    let mut new = after::PlanCache::default();
    for len in 0..=before::WINDOW {
        for _ in 0..16 {
            let mut row = group(&mut seed, len);
            for view in [[1920, 1080], [1918, 1078], [640, 480], [17, 1]] {
                for frame in 0..32 {
                    for (i, (p, _)) in row.iter_mut().enumerate() {
                        let sign = if frame < 16 { 1. } else { -1. };
                        p[i % 2] += sign * ((i % 9) as f32 - 4.) * 0.25;
                    }
                    let a = row.iter().map(|(p, tag)| (before::Lens::from(p), *tag));
                    let b = row.iter().map(|(p, tag)| (after::Lens::from(p), *tag));
                    let previous = old.prepare(view, a.clone());
                    let revised = new.prepare(view, b.clone());
                    assert_eq!(before::plan_tagged(view, a).collect::<Vec<_>>(), previous);
                    assert_eq!(after::plan_tagged(view, b).collect::<Vec<_>>(), revised);
                    assert_eq!(previous.len(), revised.len(), "group {count}");
                    for (a, b) in previous.iter().zip(revised) {
                        assert_eq!(
                            (a.copy, a.blit, a.mask, a.mip_levels),
                            (b.copy, b.blit, b.mask, b.mip_levels),
                            "group {count}"
                        );
                    }
                    count += 1;
                }
            }
        }
    }
    println!("{count} groups matched");
}

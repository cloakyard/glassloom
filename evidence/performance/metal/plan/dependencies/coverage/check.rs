// Compile alongside the two staged planners as shown in README.md.
#![allow(dead_code)]
#[path = "after/glass_region.rs"]
mod after;
#[path = "before/glass_region.rs"]
mod before;

fn main() {
    let mut old = before::PlanCache::default();
    let mut new = after::PlanCache::default();
    let mut count = 0;
    for len in 1..=before::WINDOW {
        let mut group: Vec<_> = (0..len)
            .map(|i| {
                let mut profile = [0.; 28];
                profile[..9].copy_from_slice(&[
                    100. + 112. * (i % 8) as f32,
                    120. + 128. * (i / 8) as f32,
                    48.,
                    48.,
                    48.,
                    2.,
                    90.,
                    16.,
                    0.5,
                ]);
                profile[15] = 1.;
                profile
            })
            .collect();
        for (view, circular) in [
            ([1920, 1080], true),
            ([1918, 1078], true),
            ([640, 480], false),
        ] {
            for index in 0..len {
                // Move only this lens, leaving all earlier and later inputs
                // still. Cross both pixel boundaries and neighboring reads.
                for i in (0..128).chain((0..128).rev()) {
                    group[index][0] = 100. + 112. * (index % 8) as f32 + 0.25 * i as f32;
                    let a = group.iter().map(|p| (before::Lens::from(p), circular));
                    let b = group.iter().map(|p| (after::Lens::from(p), circular));
                    let previous = old.prepare(view, a.clone());
                    let revised = new.prepare(view, b.clone());
                    assert_eq!(previous, before::plan_tagged(view, a).collect::<Vec<_>>());
                    assert_eq!(revised, after::plan_tagged(view, b).collect::<Vec<_>>());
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

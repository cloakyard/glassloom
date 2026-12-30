#![allow(dead_code)]
use std::{hint::black_box, time::Instant};

include!("impl.rs");

#[derive(Clone)]
struct Case {
    samples: Vec<Rgba>,
    backing: Rgba,
    strength: f32,
    light: SurfaceLight,
    profile: GlassCalibration,
}

type Solve = fn(&GlassCalibration, &[Rgba], Rgba, f32, SurfaceLight) -> Option<(Rgba, f32)>;

#[cfg(not(held))]
const BEFORE: Solve = GlassCalibration::baseline;
#[cfg(not(held))]
const AFTER: Solve = GlassCalibration::surface_pair_in;
#[cfg(held)]
const BEFORE: Solve =
    |p, s, b, t, light| p.baseline_with_feedback(s, b, t, light, black_box(SHARED_PRESS));
#[cfg(held)]
const AFTER: Solve =
    |p, s, b, t, light| p.surface_pair_with_feedback(s, b, t, light, black_box(SHARED_PRESS));

fn run(f: Solve, c: &Case) -> Option<(Rgba, f32)> {
    f(&c.profile, &c.samples, c.backing, c.strength, c.light)
}

fn verify(c: &Case) {
    let result =
        |f: Solve| run(f, c).map(|(a, opacity)| [a.r, a.g, a.b, a.a, opacity].map(f32::to_bits));
    assert_eq!(result(BEFORE), result(AFTER));
    // The same choice of ink could conceal a change to the predicted face.
    #[cfg(check_faces)]
    for &host in &c.samples {
        if solid_host(Some(host)).is_none() {
            continue;
        }
        let SurfaceLight {
            dark,
            active,
            contrast,
            ..
        } = c.light;
        let before = c
            .profile
            .baseline_response(host, c.backing, c.strength, dark, active, contrast);
        let after = c
            .profile
            .surface_response(host, c.backing, c.strength, dark, active, contrast);
        assert_eq!(
            [before.r, before.g, before.b].map(f32::to_bits),
            [after.r, after.g, after.b].map(f32::to_bits)
        );
    }
}

fn timed(f: Solve, cases: &[Case], repeats: usize) -> u128 {
    let start = Instant::now();
    for _ in 0..repeats {
        for c in cases {
            black_box(run(f, black_box(c)));
        }
    }
    start.elapsed().as_nanos()
}

fn pair(round: usize, cases: &[Case], repeats: usize) -> (u128, u128) {
    let before = || timed(BEFORE, cases, repeats);
    let after = || timed(AFTER, cases, repeats);
    if round % 2 == 0 {
        (before(), after())
    } else {
        let b = after();
        (before(), b)
    }
}

fn bench(name: &str, cases: &[Case], checked: usize) {
    let repeats = (30000 / (cases.len() * cases[0].samples.len())).max(1);
    for round in 0..16 {
        let (a, b) = pair(round, cases, repeats);
        println!("{name},{round},{checked},{},{a},{b}", cases.len() * repeats);
    }
}

fn main() {
    // A separate process per first-use pair captures the lookup table startup cost.
    if let Some(arg) = std::env::args().nth(1) {
        let case = Case {
            samples: vec![rgb(0x193342)],
            backing: Rgba {
                a: 0.,
                ..rgb(0xf8f8fa)
            },
            strength: 0.5,
            light: SurfaceLight {
                dark: false,
                active: true,
                contrast: false,
                adaptive: true,
            },
            profile: GlassCalibration::default(),
        };
        let (a, b) = pair(arg.parse().unwrap(), std::slice::from_ref(&case), 1);
        verify(&case);
        println!("cold,{arg},1,1,{a},{b}");
        return;
    }
    let mut seed = 721_u32;
    let mut next = || {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        seed
    };
    let mut checked = 0;
    let mut check = |c: &Case| {
        verify(c);
        checked += 1;
    };
    // Reuse the split fields from reference/luminance-metal.rs.
    let pairs = [
        [0, 0xffffff],
        [0xffffff, 0],
        [0x1264de, 0xffd84d],
        [0x193342, 0x72bab1],
        [0xff0000, 0x00ff00],
        [0x757575, 0x767676],
        [0x0b1841, 0xffb41c],
        [0x00ff00, 0x0000ff],
        [0x775563, 0xaaa69c],
    ];
    let photos: Vec<Vec<Rgba>> = include_bytes!("photo.rgb")
        .chunks_exact(64 * 3)
        .map(|chunk| {
            chunk
                .chunks_exact(3)
                .map(|p| rgb(u32::from_be_bytes([0, p[0], p[1], p[2]])))
                .collect()
        })
        .collect();
    #[cfg(extended)]
    let mut stripes = Vec::new();
    let mut artwork = Vec::new();
    let mut plain = Vec::new();
    let mut mixed = Vec::new();
    let mut grid = Vec::new();
    let mut repeated = Vec::new();
    let mut occluded = Vec::new();
    for bits in 0..16 {
        let dark = bits & 1 != 0;
        let light = SurfaceLight {
            dark,
            active: bits & 2 != 0,
            contrast: bits & 4 != 0,
            adaptive: bits & 8 != 0,
        };
        for strength in [0., 0.25, 0.5, 0.75, 1.] {
            for a in [0., 0.35, 1.] {
                let base = Case {
                    samples: Vec::new(),
                    backing: Rgba {
                        a,
                        ..rgb(if dark { 0x19191c } else { 0xf8f8fa })
                    },
                    strength,
                    light,
                    profile: GlassCalibration::default(),
                };
                for tone in 0..=255 {
                    let case = Case {
                        samples: vec![rgb(tone * 0x010101)],
                        ..base.clone()
                    };
                    check(&case);
                    if a == 0. && tone % 17 == 0 {
                        plain.push(case);
                    }
                }
                for colors in pairs {
                    let case = Case {
                        samples: colors.map(rgb).to_vec(),
                        ..base.clone()
                    };
                    check(&case);
                    #[cfg(extended)]
                    if a == 0. && light.active && !light.contrast && light.adaptive {
                        let mut stripe = case.clone();
                        stripe.samples = colors.into_iter().cycle().take(64).map(rgb).collect();
                        check(&stripe);
                        stripes.push(stripe);
                    }
                    if a == 1. {
                        occluded.push(case);
                    } else {
                        mixed.push(case);
                    }
                }
                if a == 0. {
                    for photo in &photos {
                        let case = Case {
                            samples: photo.clone(),
                            ..base.clone()
                        };
                        check(&case);
                        if light.active && !light.contrast && light.adaptive {
                            artwork.push(case);
                        }
                    }
                    let case = Case {
                        samples: (0..64).map(|_| rgb(next())).collect(),
                        ..base.clone()
                    };
                    check(&case);
                    grid.push(case);
                    let case = Case {
                        samples: vec![rgb(next()); 64],
                        ..base.clone()
                    };
                    check(&case);
                    repeated.push(case);
                }
                for i in 0..1024 {
                    let mut case = Case {
                        samples: (0..i % 19).map(|_| rgb(next())).collect(),
                        strength: (next() % 1000) as f32 / 1000.,
                        ..base.clone()
                    };
                    case.profile
                        .set(Brightness, (next() % 129) as f32 - 64.)
                        .unwrap();
                    case.profile
                        .set(Saturation, (next() % 201) as f32 / 100.)
                        .unwrap();
                    if let Some(s) = case.samples.first_mut() {
                        s.g = (next() as f32) / (u32::MAX as f32);
                        if i % 17 == 0 {
                            s.r = f32::NAN;
                        }
                        if i % 43 == 0 {
                            s.b = f32::INFINITY;
                        }
                        if i % 29 == 0 {
                            s.g = 1. + f32::EPSILON;
                        }
                        if i % 13 == 0 {
                            case.samples.last_mut().unwrap().a = 0.5;
                        }
                    }
                    check(&case);
                }
            }
        }
    }
    println!("case,round,checked,calls,before_ns,after_ns");
    for (name, cases) in [
        #[cfg(extended)]
        ("stripes", stripes),
        ("single", plain),
        ("split", mixed),
        ("covered", occluded),
        ("photo", artwork),
        ("grid", grid),
        ("uniform", repeated),
    ] {
        bench(name, &cases, checked);
    }
}

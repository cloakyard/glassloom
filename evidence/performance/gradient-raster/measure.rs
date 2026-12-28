use Geometry::*;
use image::RgbaImage;
use std::{hint::black_box, time::Instant};

#[derive(Clone, Copy, Debug, PartialEq)]
struct Point<T> {
    x: T,
    y: T,
}

#[derive(Clone, Copy)]
struct Rgba {
    r: f32,
    g: f32,
    b: f32,
    a: f32,
}

struct Raster {
    logical: [f32; 2],
    width: u32,
    height: u32,
}

// PRODUCTION

fn render(raster: &Raster, geometry: Geometry, stops: &[(f32, Rgba)], revised: bool) -> RgbaImage {
    let mut pixels = RgbaImage::new(raster.width, raster.height);
    if revised {
        raster.paint_ramp(geometry, stops, &mut pixels);
    } else {
        raster.original(geometry, stops, &mut pixels);
    }
    pixels
}

fn main() {
    let p = |x, y| Point { x, y };
    let c = |r, g, b, a| Rgba { r, g, b, a };
    let (a, b, d) = (
        c(36. / 255., 84. / 255., 237. / 255., 1.),
        c(23. / 255., 190. / 255., 183. / 255., 1.),
        c(1., 96. / 255., 64. / 255., 1.),
    );
    let stops = [(0., a), (0.36, b), (1., d)];
    let alpha = [
        (0., Rgba { a: 0.2, ..a }),
        (0.36, Rgba { a: 0.85, ..b }),
        (1., Rgba { a: 0.45, ..d }),
    ];
    let hard = [(0.15, a), (0.5, b), (0.5, d), (0.85, a)];
    let one = [(0.4, a)];
    let mid = p(0.5, 0.5);
    let along = Linear(p(0., 0.5), p(1., 0.5));
    let down = Linear(p(0.3, 1.), p(0.3, 0.));
    let diagonal = Linear(p(0.15, 0.75), p(0.85, 0.25));
    let radial = Radial(mid, 20., 54.);
    let angular = Angular(mid, 45., 240.);
    let mut checked = 0u64;
    for (w, h) in [
        (1, 1),
        (1, 127),
        (121, 1),
        (160, 112),
        (320, 224),
        (215, 401),
        (2048, 16),
    ] {
        let raster = Raster {
            logical: [160., 112.],
            width: w,
            height: h,
        };
        for geometry in [
            along,
            down,
            diagonal,
            Linear(p(1., 0.5), p(0., 0.5)),
            Linear(p(1.2, -0.6), p(-0.03, -0.6)),
            Linear(mid, mid),
            Linear(p(0.2, 0.3), p(0.2, 0.3000001)),
            Linear(p(-1., 1.), p(1., 0.)),
            Linear(p(f32::NAN, 0.), p(1., 0.)),
            radial,
            Radial(mid, 50., 50.),
            Radial(mid, 100., 0.),
            angular,
            Angular(mid, 315., 360.),
            Angular(mid, 0., 0.),
            Angular(mid, 359.99997, 0.001),
            Angular(mid, 0., 360.),
            Radial(p(0.25, 0.75), 0., 76.),
        ] {
            for colors in [&stops[..], &alpha, &hard, &one] {
                let old = render(&raster, geometry, colors, false);
                let new = render(&raster, geometry, colors, true);
                assert!(old == new, "{geometry:?} {w} x {h}");
                checked += u64::from(w * h);
            }
        }
    }
    assert_eq!(checked, 15_035_904);
    eprintln!("{checked} pixels identical");
    println!("case,width,height,round,old_ns,new_ns");
    for (name, geometry) in [
        ("horizontal", along),
        ("vertical", down),
        ("diagonal", diagonal),
        ("radial", radial),
        ("angular", angular),
    ] {
        for (w, h) in [(160, 112), (320, 224), (1280, 720)] {
            let raster = Raster {
                logical: [w as f32 * 0.5, h as f32 * 0.5],
                width: w,
                height: h,
            };
            let n = (500_000 / (w * h)).max(1);
            for trial in 0..15 {
                let mut ns = [0.; 2];
                for j in 0..2 {
                    let i = (trial + j) % 2;
                    let start = Instant::now();
                    for _ in 0..n {
                        black_box(render(
                            black_box(&raster),
                            black_box(geometry),
                            black_box(&stops),
                            i == 1,
                        ));
                    }
                    ns[i] = start.elapsed().as_nanos() as f64 / f64::from(n);
                }
                if trial >= 3 {
                    println!("{name},{w},{h},{},{:.1},{:.1}", trial - 2, ns[0], ns[1]);
                }
            }
        }
    }
}

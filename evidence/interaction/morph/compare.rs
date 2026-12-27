#![allow(dead_code)]
use std::{
    hint::black_box,
    time::{Duration, Instant},
};
#[path = "spring.rs"]
mod spring;
use spring::GlassSpring;
#[path = "alternate.rs"]
mod scalar;
#[path = "morph.rs"]
mod shared;
// Darwin CLOCK_THREAD_CPUTIME_ID measures this thread, excluding descheduling.
unsafe extern "C" {
    fn clock_gettime_nsec_np(id: u32) -> u64;
}
fn cpu_ns() -> u64 {
    unsafe { clock_gettime_nsec_np(16) }
}
type Input = ([f64; 3], Instant);
type Output = ([f64; 3], bool);
trait Sampler: Default {
    fn step(&mut self, input: Input) -> Output;
}
macro_rules! wrap {
    ($kind:ident) => {
        impl Sampler for $kind::GlassMorph {
            fn step(&mut self, ([w, h, r], t): Input) -> Output {
                let s = self.sample(w, h, r, t, false).unwrap();
                ([s.width, s.height, s.radius], s.active)
            }
        }
    };
}
wrap!(shared);
wrap!(scalar);
const SHAPES: [[f64; 3]; 4] = [
    [350., 150., 75.],
    [200., 200., 100.],
    [200., 200., 48.],
    [245., 105., 52.5],
];
fn inputs(active: bool) -> Vec<Input> {
    let t = Instant::now();
    (0..240_000)
        .map(|i| {
            (
                SHAPES[if active { (i / 12) % 4 } else { 0 }],
                t + Duration::from_nanos(i as u64 * 8_333_333),
            )
        })
        .collect()
}
fn check(path: &[Input], active: bool) {
    let mut first = shared::GlassMorph::default();
    let mut second = scalar::GlassMorph::default();
    let mut max = 0_f64;
    let mut frames = 0;
    for &e in path {
        let (x, ax) = first.step(e);
        let (y, ay) = second.step(e);
        assert_eq!(ax, ay);
        frames += ax as usize;
        for i in 0..3 {
            let error = (x[i] - y[i]).abs();
            assert!(error < 1e-8);
            max = max.max(error);
        }
    }
    assert_eq!(frames, if active { path.len() - 12 } else { 0 });
    println!(
        "verified {} frames, active {}, peak abs delta {:.17}",
        path.len(),
        frames,
        max
    );
}
#[inline(never)]
fn cost<S: Sampler>(path: &[Input]) -> f64 {
    let mut s = S::default();
    for &e in &path[..12] {
        black_box(s.step(black_box(e)));
    }
    let timed = black_box(&path[12..]);
    let start = cpu_ns();
    for &event in timed {
        black_box(s.step(black_box(event)));
    }
    (cpu_ns() - start) as f64 / timed.len() as f64
}
fn main() {
    for active in [true, false] {
        let path = inputs(active);
        check(&path, active);
        let scalar = || cost::<scalar::GlassMorph>(&path);
        let shared = || cost::<shared::GlassMorph>(&path);
        scalar();
        shared();
        println!("active,scalar_ns,shared_ns");
        for i in 0..14 {
            let (a, b) = if i % 2 == 0 {
                (scalar(), shared())
            } else {
                let b = shared();
                (scalar(), b)
            };
            println!("{active},{a:.6},{b:.6}");
        }
    }
}

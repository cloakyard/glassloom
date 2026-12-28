// The implementation comes from git with a readout appended. Stand in for GPUI's
// one-f32 Pixels wrapper, motion preference and frame scheduling only.
#![allow(dead_code)]
extern crate self as gpui;
use std::{hint::black_box, time::Instant};
mod spring;
use spring::GlassSpring;
mod after;
mod before;

#[derive(Clone, Copy)]
#[repr(transparent)]
pub struct Pixels(f32);
impl From<Pixels> for f32 {
    fn from(p: Pixels) -> Self {
        p.0
    }
}
pub const fn px(x: f32) -> Pixels {
    Pixels(x)
}
pub struct App(bool);
impl App {
    pub fn reduce_motion(&self) -> bool {
        self.0
    }
}
pub struct Window;
impl Window {
    pub fn request_animation_frame(&self) {
        panic!("unexpected redraw with Reduce Motion");
    }
}

impl before::GlassPairMotion {
    fn drag(&mut self, x: Pixels) {
        self.set_target(x);
        self.finish();
    }
}
impl after::GlassPairMotion {
    fn drag(&mut self, x: Pixels) {
        self.place(x);
    }
}

const N: usize = 1024;
const BATCHES: usize = 32;
const PASSES: usize = 32;
fn measure<T>(mut motion: T, inputs: &[Pixels; N], apply: impl Fn(&mut T, Pixels)) -> f64 {
    let start = Instant::now();
    for _ in 0..PASSES {
        for &x in inputs {
            apply(black_box(&mut motion), x);
        }
    }
    black_box(&motion);
    start.elapsed().as_secs_f64() * 1e9 / (N * PASSES) as f64
}

fn median(mut times: [f64; BATCHES]) -> f64 {
    times.sort_unstable_by(f64::total_cmp);
    (times[BATCHES / 2 - 1] + times[BATCHES / 2]) / 2.
}

macro_rules! replay {
    ($version:ident, $case:expr, $inputs:expr) => {{
        use $version::GlassPairMotion;
        let mut m = GlassPairMotion::new(px(0.));
        m.set_target(px(80.));
        match $case {
            "direct" => measure(m, $inputs, GlassPairMotion::drag),
            "repeat" | "alternate" => measure(m, $inputs, GlassPairMotion::set_target),
            "reduced" => measure(m, $inputs, |m, x| {
                m.set_target(x);
                black_box(m.gap(&Window, black_box(&App(true))));
            }),
            _ => unreachable!(),
        }
    }};
}

fn main() {
    println!("case,round,first,before_ns,after_ns");
    for case in ["direct", "repeat", "alternate", "reduced"] {
        let inputs: [Pixels; N] = std::array::from_fn(|i| match case {
            "direct" => px((i % 256) as f32 * 0.25),
            "repeat" => px(80.),
            _ => px(if i % 2 == 0 { 16. } else { 80. }),
        });
        // Verify every command against both the previous code and expected logical result.
        let mut a = before::GlassPairMotion::new(px(0.));
        let mut b = after::GlassPairMotion::new(px(0.));
        a.set_target(px(80.));
        b.set_target(px(80.));
        for (i, &x) in inputs.iter().enumerate() {
            if case == "direct" {
                a.drag(x);
                b.drag(x);
            } else {
                a.set_target(x);
                b.set_target(x);
            }
            let reduced = case == "reduced";
            let micros = if case == "repeat" {
                500 * (i + 1)
            } else {
                12000 + (i % 3) * 4000
            };
            let state = a.at(micros as u64, reduced);
            assert_eq!(state, b.at(micros as u64, reduced));
            if case == "direct" || reduced {
                assert_eq!(state, (x.0.to_bits(), 0, 0));
            }
            assert_eq!(a.target().0.to_bits(), x.0.to_bits());
            assert_eq!(b.target().0.to_bits(), x.0.to_bits());
        }
        for round in -1..=12 {
            let a = || replay!(before, case, &inputs);
            let b = || replay!(after, case, &inputs);
            let mut old = [0.; BATCHES];
            let mut new = [0.; BATCHES];
            for batch in 0..BATCHES {
                if (round + batch as i32) % 2 != 0 {
                    old[batch] = a();
                    new[batch] = b();
                } else {
                    new[batch] = b();
                    old[batch] = a();
                }
            }
            if round > 0 {
                let first = if round % 2 != 0 { "before" } else { "after" };
                let (old, new) = (median(old), median(new));
                println!("{case},{round},{first},{old:.5},{new:.5}");
            }
        }
    }
}

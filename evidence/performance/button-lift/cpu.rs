#![allow(dead_code)]
mod spring;
use spring::{GlassSpring, GlassSpringSample};
use std::{
    hint::black_box,
    time::{Duration, Instant},
};
mod new;
mod old;
const N: usize = 24000;
macro_rules! bench {
    ($func:ident,$name:ident) => {
        #[inline(never)]
        fn $func(sample: &[Instant], regrip: bool) -> (u128, f64) {
            let mut total = 0.;
            let timer = Instant::now();
            for _ in 0..N {
                let ticks = black_box(sample);
                let mut load = $name::Lift::press(None, ticks[0]);
                for (i, t) in ticks.iter().enumerate() {
                    if regrip && (i == 9 || i == 15) {
                        load.release(*t, true);
                        load = $name::Lift::press(Some(&load), *t + Duration::from_micros(1200));
                    }
                    let (width, more) = load.frame(*t, true);
                    total += black_box(width) as f64;
                    if !black_box(more) {
                        break;
                    }
                }
            }
            (timer.elapsed().as_nanos(), total)
        }
    };
}
bench!(baseline, old);
bench!(candidate, new);
fn main() {
    let start = Instant::now();
    let ticks = (0..=120)
        .map(|i| start + Duration::from_nanos(i * 1_000_000_000 / 120))
        .collect::<Vec<_>>();
    for regrip in [false, true] {
        for i in 0..22 {
            let (a, b) = if i % 2 == 0 {
                (baseline(&ticks, regrip), candidate(&ticks, regrip))
            } else {
                let b = candidate(&ticks, regrip);
                (baseline(&ticks, regrip), b)
            };
            assert_eq!(a.1, b.1);
            if i > 1 {
                println!(
                    "{regrip} {:.2} {:.2} {:.6} {:.6}",
                    a.0 as f64 / N as f64,
                    b.0 as f64 / N as f64,
                    a.1,
                    b.1
                )
            }
        }
    }
}

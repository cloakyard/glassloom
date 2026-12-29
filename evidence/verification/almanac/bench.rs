#![allow(dead_code)]
mod after;
mod before;
use std::hint::black_box;
use std::time::Instant;
macro_rules! sample {
    ($version:ident,$count:expr) => {{
        use $version::{GlassDate, GlassDateRange};
        let start = GlassDate::new(2024, 1, 1).unwrap();
        let r = GlassDateRange::default()
            .excluding((0..$count).map(|offset| start.checked_add_days(offset).unwrap()));
        let t = Instant::now();
        for _ in 0..20000 {
            black_box(black_box(&r).clone());
        }
        t.elapsed().as_nanos() as f64 / 20000.
    }};
}
fn main() {
    for n in [0, 2, 32, 512] {
        let mut samples = vec![];
        for i in 0..15 {
            samples.push(if i % 2 == 0 {
                (sample!(before, n), sample!(after, n))
            } else {
                let b = sample!(after, n);
                (sample!(before, n), b)
            });
        }
        let med = |mut a: Vec<f64>| {
            a.sort_by(f64::total_cmp);
            a[7]
        };
        println!(
            "{} {:.2} {:.2} {}",
            n,
            med(samples.iter().map(|x| x.0).collect()),
            med(samples.iter().map(|x| x.1).collect()),
            samples.iter().filter(|x| x.0 > x.1).count()
        );
    }
}

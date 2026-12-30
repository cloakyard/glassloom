//! Compare two revisions of the production lift without a window toolkit.
#![allow(dead_code)]
use std::{hint::black_box, time::Instant};
mod after;
mod before;

type Input = [f32; 5];
type Response = fn(f32, f32, f32, f32, f32) -> (f32, f32);

#[inline(never)]
fn measure(data: &[Input], f: Response, rounds: usize) -> f64 {
    let start = Instant::now();
    for _ in 0..rounds {
        for &[from, to, velocity, t, duration] in data {
            black_box(f(from, to, velocity, t, duration));
        }
    }
    start.elapsed().as_secs_f64() * 1e9 / (rounds * data.len()) as f64
}

fn main() {
    let mut groups: [Vec<Input>; 4] = Default::default();
    // Switch, slider and toolbar. Vary release time across the whole
    // rise, then catch each return at 101 points along its duration.
    for (up, down, slope) in [(0.205, 0.205, 0.), (0.125, 0.125, 1.), (0.09, 0.125, 3.)] {
        for k in 0..=1000 {
            let at = k as f32 / 1000.;
            groups[0].push([0., 1., slope / up, at * up, up]);
            let speed = if slope == 3. { -3. / down } else { 0. };
            groups[1].push([1., 0., speed, at * down, down]);
            let (a, v) = before::lift(0., 1., slope / up, at * up, up);
            for j in 0..=100 {
                let t = down * (j as f32 / 100.);
                let (b, w) = before::lift(a, 0., v, t, down);
                groups[2].push([a, 0., v, t, down]);
                groups[3].push([b, 1., w, up * (k % 137) as f32 / 137., up]);
            }
        }
    }
    println!("phase,inputs,round,first,before_ns,after_ns");
    for (name, data) in ["press", "release", "interruption", "catch"]
        .into_iter()
        .zip(groups)
    {
        for &[a, b, v, t, d] in &data {
            let old = before::lift(a, b, v, t, d);
            let new = after::lift(a, b, v, t, d);
            assert_eq!(
                (old.0.to_bits(), old.1.to_bits()),
                (new.0.to_bits(), new.1.to_bits()),
                "{name} {a} {b} {v} {t} {d}"
            );
        }
        let runs = 1 + 1_000_000 / data.len();
        for round in 0..14 {
            let mut times = [0.; 2];
            let first = round % 2;
            for i in [first, 1 - first] {
                times[i] = measure(&data, [before::lift as Response, after::lift][i], runs);
            }
            if round >= 2 {
                let side = ["before", "after"][first];
                println!(
                    "{name},{},{},{side},{:.5},{:.5}",
                    data.len(),
                    round - 1,
                    times[0],
                    times[1]
                );
            }
        }
    }
}

//! Replay the production release model without a GPUI window or a Cargo build.
#[path = "../crates/glassloom/src/slider_control/momentum.rs"]
mod momentum;
#[path = "../crates/glassloom/src/spring.rs"]
mod spring;

use momentum::Tracker;
use spring::GlassSpring;
use std::{io, time::Duration};

fn ms(value: f64) -> Duration {
    Duration::from_secs_f64(value / 1000.)
}

fn main() {
    // One stroke per line: rail, lift fraction, probe times, then (time, x)
    // for the down, each independently delivered move and the lift.
    for line in io::stdin().lines() {
        let line = line.unwrap();
        let data: Vec<f64> = line
            .split_whitespace()
            .map(|s| s.parse().unwrap())
            .collect();
        let [
            rail,
            lift,
            early,
            late,
            _,
            down,
            ref moves @ ..,
            up_time,
            up,
        ] = data[..]
        else {
            panic!("missing contact data")
        };
        // Anchor the absolute rail at the exact observed lift binding.
        // SwiftUI can publish movement a packet late. Feeding those delayed
        // readings into record() would overstate the last applied distance.
        let fraction = |x: f64| (lift + (x - up) / rail).clamp(0., 1.);
        let mut t = Tracker::new(down, fraction(down));
        let (samples, remainder) = moves.as_chunks::<2>();
        assert!(remainder.is_empty() && !samples.is_empty());
        for &[time, x] in samples {
            t.record(x, fraction(x), ms(time));
        }
        let flight = t.release(up, lift, rail, ms(up_time));
        let sample = |at| flight.map_or((lift, true), |f| f.sample(ms(at)));
        let (first, done) = sample(early);
        let (last, settled) = sample(late);
        println!("{first} {} {last} {}", !done, !settled);
    }
}

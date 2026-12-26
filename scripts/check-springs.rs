//! Build the production response without linking the window toolkit.
#[path = "../crates/glassloom/src/spring.rs"]
mod spring;

use spring::GlassSpring;
use std::{io, time::Duration};

fn main() {
    let mut count = 0;
    let mut position = 0_f64;
    let mut velocity = 0_f64;
    for line in io::stdin().lines() {
        let row = line.unwrap();
        let [period, bounce, from, to, v, t, x, speed]: [f64; 8] = row
            .split_whitespace()
            .map(|s| s.parse().unwrap())
            .collect::<Vec<_>>()
            .try_into()
            .unwrap();
        let response = GlassSpring::new(Duration::from_secs_f64(period), bounce).unwrap();
        let elapsed = Duration::from_secs_f64(t);
        let point = response.sample(from, to, v, elapsed);
        if (period - std::f64::consts::TAU / 8.4_f64.hypot(9.2)).abs() < 1e-9 {
            let thumb = GlassSpring::SWITCH.sample(from, to, v, elapsed);
            assert!(
                (thumb.value - x).abs() < 1e-6 && (thumb.velocity - speed).abs() < 2e-5,
                "{row}"
            );
        }
        let dx = (point.value - x).abs();
        let dv = (point.velocity - speed).abs();
        // Rust Duration rounds the reference timestamp to nanoseconds.
        assert!(dx < 1e-6 && dv < 2e-5, "{row}: {point:?}");
        position = position.max(dx);
        velocity = velocity.max(dv);
        count += 1;
    }
    assert_eq!(count, 5 * 4 * 124);
    println!("Rust vs SwiftUI: {count} samples, max error {position:.9} pt, {velocity:.9} pt/s");
}

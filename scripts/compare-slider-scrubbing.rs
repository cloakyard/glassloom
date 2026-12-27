//! Replay four contiguous thumb drags, once with each position mapping.
//! The input contains coordinates and clocks only. Each run starts at 25%.
#[path = "../crates/glassloom/src/slider_control/momentum.rs"]
mod momentum;
#[path = "../crates/glassloom/src/slider_control/pickup.rs"]
mod pickup;
#[path = "../crates/glassloom/src/spring.rs"]
mod spring;

use momentum::Tracker;
use pickup::Pickup;
use spring::GlassSpring;
use std::{io, time::Duration};

const RAIL: f64 = 252.;

fn ms(time: f64) -> Duration {
    Duration::from_secs_f64(time / 1000.)
}

fn replay(
    samples: &[[f64; 2]],
    start: f64,
    left: f64,
    wide: bool,
    relative: bool,
    probes: &[f64],
) -> f64 {
    let point = |x: f64| f64::from(x as f32);
    let down = point(samples[0][1]);
    // The Mac resting thumb spans 20 points. Each mapping must hit its
    // own predicted thumb again, independently of the SwiftUI binding.
    let center = left as f32 + RAIL as f32 * start as f32;
    let grip = (center - 10.0..center + 10.0).contains(&(down as f32));
    let relative = relative && grip;
    print!("{grip} ");
    let mut tracker = Tracker::new(down, start);
    let mut pickup = Pickup::new(down, start, left, RAIL, wide);
    let mut dragging = false;
    let mut value = start;
    // Include the starting value and each independently delivered move
    // so the caller can compare pre- and post-dispatch observations.
    for (index, &[time, x]) in samples.iter().enumerate().skip(1) {
        print!("{value} ");
        let x = point(x);
        dragging |= (x - down).abs() > 8.;
        if dragging {
            value = if relative && index + 1 == samples.len() {
                pickup.lift(x)
            } else if relative {
                pickup.position(x, ms(time))
            } else {
                f64::from(((x as f32 - left as f32) / RAIL as f32).clamp(0., 1.))
            };
        }
        if dragging && index + 1 < samples.len() {
            tracker.record(x, value, ms(time));
        }
    }
    let &[up, x] = samples.last().unwrap();
    let flight = if grip && dragging && value != start && (!relative || pickup.engaged()) {
        tracker.release(point(x), value, RAIL, ms(up))
    } else {
        None
    };
    print!("{value}");
    for &time in probes {
        let (fraction, done) = flight.map_or((value, true), |f| f.sample(ms(time)));
        print!(" {fraction} {}", !done);
    }
    println!();
    flight.map_or(value, |f| f.target())
}

fn main() {
    let mut starts = [0.25; 2];
    // Fields: reset, width, height, two elapsed probe times, then (ms, x)
    // from down through up. The scorer checks the stroke order.
    for line in io::stdin().lines() {
        let data: Vec<f64> = line
            .unwrap()
            .split_whitespace()
            .map(|s| s.parse().unwrap())
            .collect();
        if data[0] == 1. {
            starts = [0.25; 2];
        }
        let (points, rest) = data[5..].as_chunks::<2>();
        assert!(points.len() >= 3 && rest.is_empty());
        let left = (data[1] - RAIL) / 2.;
        let wide = pickup::wide_layout(data[1], data[2]);
        for (start, relative) in starts.iter_mut().zip([false, true]) {
            *start = replay(points, *start, left, wide, relative, &data[3..5]);
        }
    }
}

//! Build the production response without linking the window toolkit.
#[path = "../crates/glassloom/src/morph.rs"]
mod morph;
#[path = "../crates/glassloom/src/button/pressure.rs"]
mod pressure;
#[path = "../crates/glassloom/src/spring.rs"]
mod spring;

use spring::{GlassSpring, GlassSpringSample};
use std::{
    io,
    time::{Duration, Instant},
};

// Replay one continuous clock per group, including contacts that interrupt
// the return before the first painted frame. Compare the f32 paint input.
fn buttons() {
    let start = Instant::now();
    let mut lift = None;
    let mut held = false;
    let mut count = 0;
    let mut peak = 0_f64;
    for line in io::stdin().lines() {
        let line = line.unwrap();
        let mut fields = line.split_whitespace();
        let event = fields.next().unwrap();
        let ms: f64 = fields.next().unwrap().parse().unwrap();
        let now = start + Duration::from_secs_f64(ms / 1000.);
        match event {
            "down" => {
                assert!(!held);
                if ms == 0. {
                    lift = None;
                }
                lift = Some(pressure::Lift::press(lift.as_ref(), now));
                held = true;
            }
            "up" => {
                assert!(held);
                lift.as_mut().unwrap().release(now, true);
                held = false;
            }
            "frame" => {
                let expected: f64 = fields.next().unwrap().parse().unwrap();
                let value = lift.as_mut().unwrap().frame(now, held).0;
                let error = 16. * (expected - f64::from(value)).abs();
                assert!(error < 0.00001, "{line}: got {value} at frame {count}");
                peak = peak.max(error);
                count += 1;
            }
            _ => panic!("Bad input: {line}"),
        }
    }
    assert!(!held && count > 0);
    println!("Rust vs Web button lift: {count} samples, max width difference {peak:.9} pt");
}

fn outlines() {
    let mut lens = morph::GlassMorph::default();
    let start = Instant::now();
    let mut count = 0;
    let mut peak = 0_f64;
    for line in io::stdin().lines() {
        let line = line.unwrap();
        let [ns, w, h, r, reduce, width, height, radius, active]: [f64; 9] = line
            .split_whitespace()
            .map(|s| s.parse().unwrap())
            .collect::<Vec<_>>()
            .try_into()
            .unwrap();
        if ns == 0. {
            lens = morph::GlassMorph::default();
        }
        let time = start + Duration::from_nanos(ns as u64);
        let frame = lens.sample(w, h, r, time, reduce == 1.).unwrap();
        assert_eq!(frame.active, active == 1., "{line}");
        assert!(frame.radius >= 0. && frame.radius <= frame.width.min(frame.height) * 0.5);
        for delta in [
            frame.width - width,
            frame.height - height,
            frame.radius - radius,
        ] {
            assert!(delta.abs() < 1e-9, "{line}: {frame:?}");
            peak = peak.max(delta.abs());
        }
        count += 1;
    }
    assert!(count > 500);
    println!("Rust vs Web outlines: {count} samples, max difference {peak:.14} pt");
}

fn main() {
    if std::env::args().nth(1).as_deref() == Some("--morph") {
        return outlines();
    }
    if std::env::args().nth(1).as_deref() == Some("--buttons") {
        return buttons();
    }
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

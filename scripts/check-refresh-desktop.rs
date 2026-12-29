//! Replay the desktop refresh response without GPUI window dispatch.
#[path = "../crates/glassloom/src/refresh/motion.rs"]
mod motion;
#[path = "../crates/glassloom/src/spring.rs"]
#[allow(dead_code)]
mod spring;

use spring::GlassSpring;
use std::{
    io,
    time::{Duration, Instant},
};

fn main() {
    let mut motion = motion::Motion::default();
    let mut calls = 0;
    let mut reduced = false;
    let start = Instant::now();
    for line in io::stdin().lines() {
        let line = line.unwrap();
        let mut parts = line.split_ascii_whitespace();
        let cmd = parts.next().unwrap();
        let time: f64 = parts.next().unwrap().parse().unwrap();
        let dy: f64 = parts.next().unwrap().parse().unwrap();
        let now = start + Duration::from_secs_f64(time / 1000.);
        let mut fraction = 0.;
        match cmd {
            "begin" => {
                assert!(!motion.returning());
                assert_eq!(motion.distance(), 0.);
                calls = 0;
                reduced = dy != 0.;
                motion.begin(360., true, Some(10.), None);
            }
            "move" | "lift" => {
                let (progress, fired) = motion.update(dy, now);
                calls += usize::from(fired);
                if cmd == "lift" {
                    motion.release();
                    if reduced {
                        motion.frame(now, true);
                    }
                } else {
                    fraction = progress;
                }
            }
            "frame" => {
                motion.frame(now, reduced);
            }
            _ => panic!("Unknown input {cmd}"),
        }
        println!(
            "{} {} {} {}",
            calls,
            fraction,
            motion.distance(),
            usize::from(motion.returning())
        );
    }
}

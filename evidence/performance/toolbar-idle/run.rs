#![allow(dead_code)]
use std::cell::Cell;
use std::hint::black_box;
#[cfg(test)]
use std::rc::Rc;
use std::time::{Duration, Instant};
type CheckState = ();
struct Subscription(Option<Box<dyn FnOnce()>>);
impl Subscription {
    fn new(f: impl FnOnce() + 'static) -> Self {
        Self(Some(Box::new(f)))
    }
}
impl Drop for Subscription {
    fn drop(&mut self) {
        self.0.take().unwrap()()
    }
}
include!("tracking.rs");
mod spring;

macro_rules! controller {
    ($module:ident) => {
        mod $module {
            use super::*;
            include!(concat!(stringify!($module), ".rs"));

            pub fn sample(
                f: &mut Feedback,
                tracking: Tracking,
                dark: bool,
                hovered: bool,
                clock: impl Fn() -> Instant + Copy,
            ) -> (u32, u32, bool) {
                let frame = f.layout(tracking, None, dark, false, clock);
                let opacity = f.opacity(hovered, clock);
                (frame.lift.to_bits(), opacity.to_bits(), frame.moving)
            }

            pub fn time(case: &str) -> u128 {
                let then = Instant::now() - Duration::from_secs(1);
                let mut f = Feedback::new(false, then);
                let down = Tracking::down(None);
                let mut tracking = Tracking::Idle;
                if case == "released" {
                    f.track(down, then);
                    f.track(Tracking::Idle, then + Duration::from_millis(100));
                } else if case == "press" {
                    tracking = down;
                    f.track(down, Instant::now());
                }
                let hover = case == "hover";
                let moving = case == "press";
                assert_eq!(
                    sample(&mut f, tracking, false, hover, Instant::now).2,
                    moving
                );
                let start = Instant::now();
                for _ in 0..65_536 {
                    black_box(sample(
                        black_box(&mut f),
                        black_box(tracking),
                        black_box(false),
                        black_box(hover),
                        Instant::now,
                    ));
                }
                let elapsed = start.elapsed().as_nanos();
                assert_eq!(
                    sample(&mut f, tracking, false, hover, Instant::now).2,
                    moving
                );
                elapsed
            }
        }
    };
}
controller!(before);
controller!(after);

fn main() {
    let start = Instant::now();
    let mut input = std::io::stdin().lines();
    let (old, new) = (Cell::new(0), Cell::new(0));
    let mut frames = 0;
    while let Some(header) = input.next() {
        let dark = header.unwrap() == "toolbar dark";
        let mut a = before::Feedback::new(dark, start);
        let mut b = after::Feedback::new(dark, start);
        let mut tracking = Tracking::Idle;
        let mut hovered = false;
        for line in input.by_ref() {
            let line = line.unwrap();
            if line == "end" {
                break;
            }
            let mut parts = line.split_whitespace();
            let now = start + Duration::from_nanos(parts.next().unwrap().parse().unwrap());
            let event = parts.next().unwrap();
            if event == "frame" {
                let previous = before::sample(&mut a, tracking, dark, hovered, || {
                    old.set(old.get() + 1);
                    now
                });
                let current = after::sample(&mut b, tracking, dark, hovered, || {
                    new.set(new.get() + 1);
                    now
                });
                assert_eq!(previous, current, "frame {frames}");
                frames += 1;
            } else {
                hovered = parts.next().unwrap() == "1";
                tracking = match event {
                    "down" => Tracking::down(None),
                    "drag" => tracking.moved(true, hovered),
                    "move" | "up" => Tracking::Idle,
                    _ => panic!("{event}"),
                };
                a.track(tracking, now);
                b.track(tracking, now);
            }
        }
    }
    assert_eq!(frames, 2674);
    assert_eq!(old.get(), 2 * frames);
    assert!(old.get() > new.get());
    println!(
        "{frames} identical frames, {} to {} clock reads",
        old.get(),
        new.get()
    );
    println!("case,round,before_ns,after_ns");
    for round in 0..14 {
        for case in ["rest", "hover", "released", "press"] {
            let (a, b) = if round % 2 == 0 {
                (before::time(case), after::time(case))
            } else {
                let b = after::time(case);
                (before::time(case), b)
            };
            if round >= 2 {
                println!("{case},{},{a},{b}", round - 1)
            }
        }
    }
}

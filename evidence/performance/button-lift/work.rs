// Replay the pressure controller, skipping ticks it did not request.
// An event dirties the next tick even when the last frame had settled.
#![allow(dead_code)]
mod pressure;
mod spring;
use pressure::Lift;
use spring::{GlassSpring, GlassSpringSample};
use std::time::{Duration, Instant};

#[derive(Clone, Copy)]
enum Event {
    Down,
    Up,
    Cancel,
}

fn run(name: &str, hz: u64, mut events: &[(u64, Event)]) {
    let start = Instant::now();
    let mut lift = Lift::press(None, start);
    let mut held = true;
    let mut due = true;
    let mut visible = 0f32;
    let mut requests = [0, 0];
    for tick in 0..=hz * 2 {
        let now = start + Duration::from_nanos(tick * 1_000_000_000 / hz);
        while let Some(&(us, event)) = events.first() {
            let at = start + Duration::from_micros(us);
            if at > now {
                break;
            }
            let before = lift.sample(at);
            match event {
                Event::Down => lift = Lift::press(Some(&lift), at),
                Event::Up | Event::Cancel => lift.release(at, matches!(event, Event::Up)),
            }
            assert_eq!(lift.sample(at), before);
            println!(
                "event {name} {us} {} {}",
                before.value.to_bits(),
                before.velocity.to_bits()
            );
            events = &events[1..];
            held = matches!(event, Event::Down);
            due = true;
        }
        if due {
            (visible, due) = lift.frame(now, held);
            requests[usize::from(!held)] += usize::from(due);
        }
        let forced = lift.sample(now);
        assert_eq!(visible.to_bits(), (forced.value as f32).to_bits());
        println!(
            "tick {name} {hz} {tick} {} {} {}",
            visible.to_bits(),
            forced.value.to_bits(),
            forced.velocity.to_bits()
        );
    }
    assert!(events.is_empty() && !held && !due && visible == 0.);
    println!("requests {name} {hz} {} {}", requests[0], requests[1]);
}

fn main() {
    use Event::*;
    // A recorded sequence starts with a down at time zero, then alternates
    // up and down. The same event clock drives both requested display rates.
    for line in std::io::stdin().lines() {
        let line = line.unwrap();
        let mut fields = line.split_whitespace();
        let name = fields.next().unwrap();
        let events: Vec<_> = fields
            .enumerate()
            .map(|(i, us)| (us.parse().unwrap(), if i % 2 == 0 { Up } else { Down }))
            .collect();
        for hz in [60, 120] {
            run(name, hz, &events);
        }
    }
    for hz in [60, 120] {
        run("hold", hz, &[(1_000_000, Up)]);
        run(
            "regrip",
            hz,
            &[(245_000, Up), (300_000, Down), (1_100_000, Up)],
        );
        run(
            "catch_rise",
            hz,
            &[(135_000, Up), (143_000, Down), (1_000_000, Up)],
        );
        run(
            "catch_compression",
            hz,
            &[(400_000, Up), (612_000, Down), (1_350_000, Cancel)],
        );
        run(
            "cancel_regrip",
            hz,
            &[(150_000, Cancel), (166_000, Down), (985_000, Cancel)],
        );
        run("brief", hz, &[(78_310, Up)]);
        // iOS 27.3 retaps/phone-light.json, third sequence, microseconds.
        run(
            "triple",
            hz,
            &[
                (75_427, Up),
                (76_636, Down),
                (125_360, Up),
                (126_729, Down),
                (191_983, Up),
            ],
        );
    }
}

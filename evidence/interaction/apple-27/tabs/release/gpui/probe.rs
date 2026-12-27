// audit.py supplies the archived controller, spring and elastic response.
// Read logical coordinates and delivered nanoseconds, with no window or renderer.
#![allow(unused)]
mod elasticity;
mod spring;

use elasticity::GlassTabElasticity;
use gpui::{Bounds, ElementId, Pixels, Point, point, px, size};
use spring::{GlassSpring, GlassSpringSample};
use std::time::{Duration, Instant};

include!("controller.rs");

fn main() {
    let mut state = Motion::default();
    let origin = Instant::now();
    let style = GlassTabLens::default();
    for input in std::io::stdin().lines() {
        let line = input.unwrap();
        let mut words = line.split_whitespace();
        let event = words.next().unwrap();
        if event == "reset" {
            state = Motion::default();
            continue;
        }
        if event == "box" {
            let mut read = || px(words.next().unwrap().parse().unwrap());
            state
                .boxes
                .push(Bounds::new(point(read(), read()), size(read(), read())));
            continue;
        }
        let now = origin + Duration::from_nanos(words.next().unwrap().parse().unwrap());
        let x = px(words.next().unwrap().parse().unwrap());
        let position = point(x, state.boxes[0].center().y);
        match event {
            "down" => {
                state.current = state.target(position).unwrap();
                state.sample(now, style);
                state.begin(state.current, position, true, now);
            }
            "move" => state.track(position, now),
            "up" => {
                let next = state.finish(Some(position), now).unwrap();
                assert_ne!(next, state.current);
                state.sync(vec![], next, now);
            }
            "sample" => {}
            _ => panic!("Unexpected input"),
        }
        println!("{}", f32::from(state.sample(now, style).rect.center().x));
    }
}

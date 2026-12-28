#![allow(unused)]
mod after;
mod before;
mod focus;
mod spring;
use gpui::{Bounds, ElementId, Pixels, Point, point, px, size};
use spring::{GlassSpring, GlassSpringSample, SpringRelease};
use std::{
    hint::black_box,
    time::{Duration, Instant},
};
// Visible row state, full precision pressure and the backing rectangle.
// Only the untimed comparison records these fields.
type Snapshot = ([u32; 9], [u64; 2], [u32; 4]);
struct Event<'a> {
    kind: &'a str,
    slots: [Bounds<Pixels>; 3],
    index: usize,
    position: Point<Pixels>,
    time: Instant,
}
fn main() {
    let start = Instant::now();
    let input = std::io::read_to_string(std::io::stdin()).unwrap();
    let events: Vec<_> = input
        .lines()
        .map(|row| {
            let mut words = row.split('#').next().unwrap().split_whitespace();
            let kind = words.next().unwrap();
            let args: Vec<f64> = words.map(|s| s.parse().unwrap()).collect();
            let v = |i: usize| px(args[i] as f32);
            let mut e = Event {
                kind,
                slots: Default::default(),
                index: 0,
                position: Default::default(),
                time: start,
            };
            if kind == "start" {
                e.index = args[0] as usize;
                e.slots =
                    [1, 5, 9].map(|i| Bounds::new(point(v(i), v(i + 1)), size(v(i + 2), v(i + 3))));
            } else {
                e.time += Duration::from_secs_f64(args[0]);
                if kind != "check" {
                    e.position = point(v(1), v(2));
                }
            }
            e
        })
        .collect();
    let mut outputs = vec![];
    let mut original = vec![];
    before::replay::<true>(&events, &mut original);
    after::replay::<true>(&events, &mut outputs);
    assert_eq!(original.len(), events.len());
    assert_eq!(outputs, original);
    eprintln!("{} frames agree", outputs.len());
    let pair = [
        before::replay::<false> as fn(&[Event], &mut Vec<Snapshot>),
        after::replay::<false>,
    ];
    for round in 0..14 {
        for order in 0..2 {
            let build = (round + order) % 2;
            let clock = Instant::now();
            for _ in 0..16 {
                pair[build](black_box(&events), &mut outputs);
            }
            let elapsed = clock.elapsed().as_nanos();
            if round >= 2 {
                println!("{round},{order},{build},{},{elapsed}", events.len() * 16);
            }
        }
    }
}

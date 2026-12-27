#![allow(unused)]
mod after;
mod before;
mod spring;
use gpui::{Bounds, ElementId, Pixels, Point, point, px, size};
use spring::{GlassSpring, GlassSpringSample, SpringRelease};
use std::{
    hint::black_box,
    time::{Duration, Instant},
};
struct Trace {
    index: usize,
    boxes: Vec<Bounds<Pixels>>,
    down: (Instant, Point<Pixels>),
    moves: Vec<(Instant, Point<Pixels>)>,
}
fn read() -> Vec<Trace> {
    let start = Instant::now();
    let mut out = vec![];
    for row in std::io::stdin().lines() {
        let row = row.unwrap();
        let mut fields = row.split('#').next().unwrap().split_whitespace();
        let tag = fields.next().unwrap();
        let a: Vec<f64> = fields.map(|s| s.parse().unwrap()).collect();
        let x = |i: usize| px(a[i] as f32);
        let event = || (start + Duration::from_secs_f64(a[0]), point(x(1), x(2)));
        match tag {
            "start" => out.push(Trace {
                index: a[0] as usize,
                boxes: [1, 5, 9]
                    .map(|i| Bounds::new(point(x(i), x(i + 1)), size(x(i + 2), x(i + 3))))
                    .to_vec(),
                down: (start, point(px(0.), px(0.))),
                moves: vec![],
            }),
            "down" => out.last_mut().unwrap().down = event(),
            "move" => out.last_mut().unwrap().moves.push(event()),
            "up" | "check" => {}
            _ => unreachable!(),
        }
    }
    out
}
fn main() {
    let traces = read();
    let mut results = vec![];
    let mut compare = vec![];
    after::run::<true, true>(&traces, &mut results);
    before::run::<true, true>(&traces, &mut compare);
    assert_eq!(results, compare);
    let moves = traces.iter().map(|t| t.moves.len()).sum::<usize>();
    eprintln!(
        "contacts {} moves {moves} checked {} words, bytes per response {:?}",
        traces.len(),
        results.len(),
        [before::bytes(), after::bytes()]
    );
    if std::env::args().any(|s| s == "--check") {
        return;
    }
    for (name, pair) in [
        (
            "input",
            [
                before::run::<false, false> as fn(&[Trace], &mut Vec<u64>),
                after::run::<false, false>,
            ],
        ),
        (
            "paired",
            [before::run::<true, false>, after::run::<true, false>],
        ),
    ] {
        for run in 0..14 {
            for order in 0..2 {
                let n = (order + run) % 2;
                let start = Instant::now();
                for _ in 0..32 {
                    pair[n](black_box(&traces), &mut results);
                }
                let ns = start.elapsed().as_nanos();
                if run >= 2 {
                    println!("{name},{run},{order},{n},{},{ns}", moves * 32);
                }
            }
        }
    }
}

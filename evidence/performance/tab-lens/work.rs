// Standalone, single-threaded replay. Only count allocation calls in key synchronization.
#![allow(unused)]
mod elasticity;
mod spring;
use elasticity::GlassTabElasticity;
use gpui::{Bounds, ElementId, Pixels, Point, point, px, size};
use spring::{GlassSpring, GlassSpringSample};
use std::{
    alloc::{GlobalAlloc, Layout, System},
    hint::black_box,
    sync::atomic::{AtomicUsize, Ordering::Relaxed},
    time::{Duration, Instant},
};
include!("controller.rs");

struct Counter;
static CALLS: AtomicUsize = AtomicUsize::new(0);
#[global_allocator]
static TRACKER: Counter = Counter;
// The allocator never logs or allocates. Forward every request unchanged.
unsafe impl GlobalAlloc for Counter {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        CALLS.fetch_add(1, Relaxed);
        unsafe { System.alloc(layout) }
    }
    unsafe fn dealloc(&self, p: *mut u8, layout: Layout) {
        unsafe { System.dealloc(p, layout) }
    }
}

fn main() {
    let start = Instant::now();
    let mut s = Motion::default();
    let mut keys = [0, 1, 2, 3, 4];
    sync(&mut s, &keys, 0, start);
    for mode in ["stable", "reorder"] {
        let before = CALLS.load(Relaxed);
        for i in 0..240 {
            if mode == "reorder" {
                keys.rotate_left(1);
            }
            sync(&mut s, black_box(&keys), i % keys.len(), start);
            assert!(
                s.keys
                    .iter()
                    .cloned()
                    .eq(keys.iter().copied().map(Into::into))
            );
        }
        println!("alloc {mode} {}", CALLS.load(Relaxed) - before);
    }
    for rate in [60, 120] {
        for forced in [false, true] {
            for case in [
                "idle",
                "hold",
                "tap",
                "release",
                "mouse",
                "retap",
                "change",
                "sweep",
                "cancel",
                "reduced",
                "switch",
                "reversal",
                "correction",
            ] {
                let mut s = Motion::default();
                let mut style = GlassTabLens::default();
                if case == "reduced" {
                    style.duration = Duration::ZERO;
                }
                let keys = [0, 1, 2];
                sync(&mut s, &keys, 0, start);
                s.layout(
                    [0., 94., 188.]
                        .into_iter()
                        .map(|x| Bounds::new(point(px(x), px(4.)), size(px(94.), px(36.)))),
                );
                let pos = s.sample(start, style).rect.center();
                let to = s.boxes[1].center();
                let touch = case != "mouse";
                let ms = |t| start + Duration::from_millis(t);
                if case != "idle" {
                    let i = usize::from(matches!(case, "change" | "switch"));
                    s.begin(i, s.boxes[i].center(), touch, start);
                    match case {
                        "hold" => {}
                        "sweep" | "reversal" => {
                            // Rounded iOS 27.3 stroke 36. The return is synthetic.
                            for (t, dx) in [
                                (86, 7.),
                                (103, 16.),
                                (120, 25.),
                                (136, 35.),
                                (153, 44.),
                                (170, 54.),
                                (186, 64.),
                                (203, 73.),
                                (220, 82.),
                                (236, 89.),
                                (253, 94.),
                            ] {
                                s.track(pos + point(px(dx), px(0.)), ms(t));
                            }
                            let (end, t) = if case == "reversal" {
                                s.track(pos + point(px(56.), px(0.)), ms(300));
                                (pos, ms(345))
                            } else {
                                (to, ms(254))
                            };
                            let index = s.finish(Some(end), t).unwrap();
                            sync(&mut s, &keys, index, t);
                        }
                        _ => {
                            let t = if matches!(case, "release" | "mouse" | "cancel" | "change") {
                                1000
                            } else {
                                40
                            };
                            s.sample(
                                ms(t),
                                if case == "reduced" {
                                    style
                                } else {
                                    s.style(None)
                                },
                            );
                            if case == "cancel" {
                                s.cancel(ms(t));
                            } else if let Some(index) = s.finish(Some(s.boxes[i].center()), ms(t)) {
                                sync(&mut s, &keys, index, ms(t));
                            }
                        }
                    }
                }
                let base = match case {
                    "release" | "mouse" | "cancel" | "change" => 1000,
                    "sweep" => 254,
                    "reversal" => 345,
                    "idle" | "hold" => 0,
                    _ => 40,
                };
                let mut requests = 0;
                let mut draws = 0;
                let mut wake = true;
                let mut last_paint = None;

                for tick in 0..=rate * 2 {
                    let now = ms(base) + Duration::from_secs_f64(tick as f64 / rate as f64);
                    if case == "retap" && (tick == rate / 4 || tick == rate / 2) {
                        if tick == rate / 4 {
                            s.begin(0, pos, true, now);
                        } else {
                            s.finish(Some(pos), now);
                        }
                        wake = true;
                    }
                    if case == "correction" && tick == rate / 3 {
                        sync(&mut s, &keys, 2, now);
                        wake = true;
                    }
                    // Replay each case both with every slot forced and with only
                    // the frame requests (plus the external inputs) driving paint.
                    if forced || wake {
                        let current = s.current;
                        sync(&mut s, &keys, current, now);
                        let moving = active(&s, now);
                        if case != "reduced" {
                            style = s.style(None);
                        }
                        let plate = s.plate(s.boxes[0], now);
                        let frame = s.sample(now, style);

                        let xywh = |r: Rect| {
                            [r.left(), r.top(), r.size.width, r.size.height]
                                .map(|v| f32::from(v).to_bits())
                        };
                        last_paint = Some((
                            xywh(frame.rect),
                            xywh(frame.optical_bounds(style)),
                            xywh(plate),
                            [frame.lift, frame.width_lift, frame.flatten, frame.strain]
                                .map(f32::to_bits),
                        ));
                        draws += usize::from(moving);
                        wake = request(&s, frame, now, style, moving);
                        requests += usize::from(wake);
                    }
                    println!(
                        "sample {case} {rate} {tick} {forced} {:?}",
                        last_paint.unwrap()
                    );
                }
                if !forced {
                    println!("work {case} {rate} {requests} {draws}");
                }
            }
        }
    }
}

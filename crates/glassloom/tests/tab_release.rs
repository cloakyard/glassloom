//! Vary contact duration by one millisecond. Compare optical bounds at
//! equal times after release so a different display phase cannot hide a jump.
use glassloom::{
    GlassTabDrag, GlassTabMotion,
    gpui::{Bounds, Pixels, point, px, size},
};
use std::time::{Duration, Instant};

#[derive(Clone, Copy, Debug)]
enum Input {
    OtherTab,
    Across,
    Drag,
    Cancel,
    Same,
}

fn path(
    input: Input,
    height: f32,
    down_ms: u64,
    hz: u32,
    profile: GlassTabMotion,
    touch: bool,
    reduced: bool,
) -> Vec<Bounds<Pixels>> {
    let slots = [(0., 66.), (66., 86.5), (152.5, 80.)]
        .map(|(x, w)| Bounds::new(point(px(x), px(0.)), size(px(w), px(height))));
    let start = Instant::now();
    let up = start + Duration::from_millis(down_ms);
    let mut d = GlassTabDrag::new(profile);
    d.sample(0, &slots, start, reduced).unwrap();
    let index = match input {
        Input::Same => 0,
        Input::OtherTab => 1,
        _ => 2,
    };
    let at = slots[index].center();
    let down = if matches!(input, Input::Drag) {
        slots[0].center()
    } else {
        at
    };
    assert!(d.press(down, touch, start));
    if matches!(input, Input::Drag) {
        // A burst of movement followed by a pause, with no intervening paint.
        d.track(at, start + Duration::from_millis(16));
    }
    if hz != 0 {
        for n in 1.. {
            let time = start + Duration::from_secs_f64(f64::from(n) / f64::from(hz));
            if time >= up {
                break;
            }
            d.sample(0, &slots, time, reduced).unwrap();
        }
    }
    let selected = if matches!(input, Input::Cancel) {
        d.cancel(up);
        0
    } else {
        assert_eq!(d.release(at, up), Some(index));
        index
    };
    assert_eq!(d.release(at, up), None);
    let mut frames = Vec::new();
    for tick in (0..=60).chain([240]) {
        let t = up + Duration::from_secs_f64(f64::from(tick) / 120.);
        let frame = d.sample(selected, &slots, t, reduced).unwrap();
        assert!(!frame.held);
        if reduced || tick == 240 {
            assert!(!frame.active);
            assert_eq!(frame.lens, slots[selected]);
            assert_eq!(frame.highlight, Some(selected));
        }
        frames.push(frame.lens);
    }
    frames
}

fn peak(a: &[Bounds<Pixels>], b: &[Bounds<Pixels>]) -> [f32; 3] {
    assert_eq!(a.len(), b.len());
    let mut max = [0f32; 3];
    for (a, b) in a.iter().zip(b) {
        for (slot, difference) in max.iter_mut().zip([
            a.center().x - b.center().x,
            a.size.width - b.size.width,
            a.size.height - b.size.height,
        ]) {
            *slot = slot.max(f32::from(difference).abs());
        }
    }
    max
}

#[test]
fn releasing_one_millisecond_later_keeps_the_same_motion() {
    let mut worst = 0f32;
    for input in [
        Input::OtherTab,
        Input::Across,
        Input::Drag,
        Input::Cancel,
        Input::Same,
    ] {
        for height in [36., 44., 54.] {
            let mut maximum = [0f32; 3];
            let mut edge = [0f32; 3];
            for hz in [0, 60, 120] {
                let trace = |ms| {
                    path(
                        input,
                        height,
                        ms,
                        hz,
                        GlassTabMotion::Automatic,
                        true,
                        false,
                    )
                };
                let mut previous = trace(160);
                for ms in 161..=300 {
                    let next = trace(ms);
                    let delta = peak(&previous, &next);
                    for axis in 0..3 {
                        maximum[axis] = maximum[axis].max(delta[axis]);
                        if ms == 228 {
                            edge[axis] = edge[axis].max(delta[axis]);
                        }
                        worst = worst.max(delta[axis]);
                    }
                    previous = next;
                }
            }
            println!("{input:?} height={height} 227→228={edge:.4?} max={maximum:.4?}");
        }
    }
    assert!(worst < 1., "adjacent releases differ by {worst} pt");
}

#[test]
fn direct_touch_and_forced_touch_share_the_return() {
    for input in [
        Input::OtherTab,
        Input::Across,
        Input::Drag,
        Input::Cancel,
        Input::Same,
    ] {
        for ms in [67, 170, 190, 227, 228, 258, 285, 600] {
            for reduced in [false, true] {
                let response = |profile, touch| path(input, 36., ms, 120, profile, touch, reduced);
                assert_eq!(
                    response(GlassTabMotion::Automatic, true),
                    response(GlassTabMotion::Touch, false)
                );
                assert_eq!(
                    response(GlassTabMotion::Automatic, false),
                    response(GlassTabMotion::Pointer, true)
                );
            }
        }
    }
}

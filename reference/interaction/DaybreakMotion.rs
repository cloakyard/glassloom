// Compiled with the production finite tracks by verify-daybreak-motion.py.
use GlassInterpolation::*;
use std::time::{Duration, Instant};

type Task<T> = T; // No GPUI timer is constructed by frame_at.
const START: [f32; 4] = [112., 158., 0.34, 0.58];

fn ms(n: u64) -> Duration {
    Duration::from_millis(n)
}

fn main() {
    let orbit = GlassKeyframeAnimator::new(START)
        .then([352., 80., 0.50, 0.36], ms(600), Smooth)
        .then([592., 158., 0.66, 0.58], ms(600), Smooth);
    let independent = GlassKeyframeAnimator::new([0.])
        .then([1.], ms(300), Linear)
        .then([1.], ms(450), Hold)
        .then([-1.], ms(450), Smooth);
    let labels = GlassPhaseAnimator::new(0, ms(450))
        .then(1, ms(450))
        .then(2, ms(300));
    let mut clock = GlassTimelineView::new(orbit.duration());
    clock.set_interval(Some(ms(50)));
    let start = Instant::now();
    clock.play(start);
    for index in 0..=1200 {
        let frame = clock.frame_at(start + ms(index));
        let t = frame.elapsed;
        assert_eq!(t, ms(index));
        assert_eq!(frame.playing, index < 1200);
        assert_eq!(frame.finished, index == 1200);
        assert_eq!(frame.next_tick, (index < 1200).then(|| ms(50 - index % 50)));
        let values = orbit.sample(t);
        let back = orbit.retarget(t, START, ms(600), Smooth);
        assert_eq!(back.sample(ms(0)), values);
        assert_eq!(back.sample(ms(600)), START);
        let (phase, fraction) = labels.sample(t);
        let [x, y, u, v] = values;
        println!(
            "{x:.12} {y:.12} {u:.12} {v:.12} {:.12} {phase} {fraction:.12}",
            independent.sample(t)[0]
        );
    }
    // A missed deadline should wake once, keeping the original cadence.
    clock.play(start + ms(1234));
    let now = start + ms(1234 + 637);
    let late = clock.frame_at(now);
    assert_eq!(late.elapsed, ms(637));
    assert_eq!(late.next_tick, Some(ms(13)));
    clock.pause(now);
    let later = now + Duration::from_secs(86400);
    assert_eq!(clock.frame_at(later).elapsed, ms(637));
    assert_eq!(clock.frame_at(later).next_tick, None);
    clock.play(later);
    assert_eq!(clock.frame_at(later + ms(551)).next_tick, Some(ms(12)));
    assert!(clock.frame_at(later + ms(563)).finished);
    let zero = GlassPhaseAnimator::new(0, ms(0))
        .then(1, ms(50))
        .then(2, ms(0));
    assert_eq!(zero.sample(ms(0)), (&1, 0.));
    assert_eq!(zero.sample(ms(50)), (&2, 1.));
}

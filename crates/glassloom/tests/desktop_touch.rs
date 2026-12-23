//! Replay the shared AppKit and Win32 recognizer without a native SDK or touchscreen.
#[path = "../../../patches/desktop_touch.rs"]
mod touch;

use touch::{Action::*, Contacts, Phase::*};

// Both backends deliver Begin as the first, stationary drag offer.
fn event(action: touch::Action) -> touch::Action {
    match action {
        Begin(at, pending) => {
            assert!(pending.0.upgrade().is_some());
            Drag(Started, at, at)
        }
        other => other,
    }
}

#[test]
fn jitter_taps_once_and_reused_ids_start_fresh() {
    let input = Contacts::default();
    let mut actions = vec![];
    for (id, phase, x) in [
        (9, Moved, 42.),
        (9, Started, 12.),
        (9, Started, 23.),
        (9, Moved, 20.),
        (7, Ended, 36.),
        (9, Ended, 15.),
        (9, Ended, 15.),
        (9, Started, 30.),
        (9, Ended, 30.),
    ] {
        input.input(id, phase, [x, 10.], |a| {
            actions.push(event(a));
            false
        });
    }
    assert!(!input.contains(9));
    assert_eq!(
        actions,
        [
            Drag(Started, [12., 10.], [12., 10.]),
            Tap([12., 10.], [15., 10.]),
            Drag(Started, [30., 10.], [30., 10.]),
            Tap([30., 10.], [30., 10.])
        ]
    );
}

#[test]
fn drag_includes_motion_coalesced_into_up_even_outside_the_client() {
    let origin = [35., 7.];
    let outside = [-19., 7.];
    let input = Contacts::default();
    let mut actions = vec![];
    input.input(1, Started, origin, |_| false);
    input.input(1, Ended, outside, |a| {
        actions.push(event(a));
        true
    });
    assert_eq!(
        actions,
        [
            Drag(Started, origin, outside),
            Drag(Moved, origin, outside),
            Drag(Ended, origin, outside),
        ]
    );
}

#[test]
fn declined_drag_scrolls_from_original_hitbox_with_no_lost_distance_or_axis_switch() {
    let origin = [50., 60.];
    let input = Contacts::default();
    let mut actions = vec![];
    for (phase, at) in [
        (Started, origin),
        (Moved, [50., 54.]),
        (Moved, [51., 48.]),
        (Moved, [420., 48.]),
        (Moved, [440., 52.]),
        (Ended, [440., 53.]),
    ] {
        input.input(4, phase, at, |a| {
            actions.push(event(a));
            false
        });
    }
    assert_eq!(
        actions,
        [
            Drag(Started, origin, origin),
            Drag(Started, origin, [51., 48.]),
            Scroll(Started, origin, [0., -12.]),
            Scroll(Moved, origin, [0., 4.]),
            Scroll(Moved, origin, [0., 1.]),
            Scroll(Ended, origin, [0., 0.]),
        ]
    );
}

#[test]
fn second_finger_cancels_once_and_neither_lift_can_commit() {
    let origin = [50., 60.];
    let preview = [79., 60.];
    for (first, last) in [(2, 3), (3, 2)] {
        let input = Contacts::default();
        let mut actions = vec![];
        for (id, phase, at) in [
            (2, Started, origin),
            (2, Moved, preview),
            (3, Started, origin),
            (first, Ended, origin),
            (last, Moved, preview),
            (last, Ended, preview),
            (last, Started, origin),
            (last, Ended, origin),
        ] {
            input.input(id, phase, at, |a| {
                actions.push(event(a));
                phase != Started
            });
        }
        assert_eq!(
            actions,
            [
                Drag(Started, origin, origin),
                Drag(Started, origin, preview),
                Drag(Moved, origin, preview),
                Drag(Cancelled, origin, preview),
                Drag(Started, origin, origin),
                Tap(origin, origin),
            ]
        );
    }
}

#[test]
fn capture_loss_aborts_the_matching_contact_and_ignores_stale_releases() {
    let input = Contacts::default();
    let origin = [7., 6.];
    input.input(1, Started, origin, |_| false);
    input.input(2, Cancelled, origin, |_| panic!());
    assert!(input.contains(1));
    let mut cancelled = Vec::new();
    input.input(1, Cancelled, origin, |action| {
        cancelled.push(action);
        false
    });
    assert_eq!(cancelled, [CancelPress]);
    input.input(1, Ended, origin, |_| panic!());
    let mut actions = vec![];
    for (phase, at) in [
        (Started, origin),
        (Moved, [17., 8.]),
        (Cancelled, [0.; 2]),
        (Ended, origin),
    ] {
        input.input(2, phase, at, |a| {
            actions.push(event(a));
            false
        });
    }
    assert_eq!(
        actions,
        [
            Drag(Started, origin, origin),
            Drag(Started, origin, [17., 8.]),
            Scroll(Started, origin, [10., 0.]),
            Scroll(Cancelled, origin, [0., 0.]),
        ]
    );
}

#[test]
fn focus_loss_inside_a_listener_cannot_leave_an_edit_alive() {
    let input = Contacts::default();
    let origin = [0., 7.];
    let preview = [20., 7.];
    let mut actions = vec![];
    input.input(1, Started, origin, |_| false);
    input.input(1, Moved, preview, |action| {
        if matches!(action, Drag(Moved, ..)) {
            input.cancel(|_| panic!("callback already borrowed"));
        }
        actions.push(action);
        true
    });
    input.input(1, Ended, preview, |_| panic!());
    assert_eq!(
        actions,
        [
            Drag(Started, origin, preview),
            Drag(Moved, origin, preview),
            Drag(Cancelled, origin, preview),
        ]
    );
}

#[test]
fn a_claimed_contact_never_converts_to_a_click_or_scroll() {
    let start = [50., 80.];
    for end in [start, [49., 82.], [52., 8.]] {
        let input = Contacts::default();
        let mut actions = vec![];
        for (phase, at) in [(Started, start), (Ended, end)] {
            input.input(7, phase, at, |a| {
                actions.push(event(a));
                true
            });
        }
        let mut expected = vec![Drag(Started, start, start)];
        if start != end {
            expected.push(Drag(Moved, start, end));
        }
        expected.push(Drag(Ended, start, end));
        assert_eq!(actions, expected);
    }
}

fn press(contacts: &Contacts, claim_drag: bool) -> touch::Press {
    let mut pending = None;
    contacts.input(1, Started, [18., 25.], |a| {
        let Begin(_, token) = a else { panic!() };
        pending = Some(token);
        claim_drag
    });
    pending.unwrap()
}

#[test]
fn a_claimed_hold_tracks_through_release_or_interruption_and_never_taps() {
    let contacts = Contacts::default();
    let start = [18., 25.];
    for cancel in [false, true] {
        let pending = press(&contacts, false);
        contacts.input(1, Moved, [21., 26.], |_| panic!());
        pending
            .0
            .upgrade()
            .unwrap()
            .store(true, std::sync::atomic::Ordering::Relaxed);
        let mut events = vec![];
        let mut record = |a| {
            events.push(a);
            false
        };
        let at = [52., 94.];
        contacts.input(1, Moved, at, &mut record);
        if cancel {
            contacts.input(2, Started, [88., 90.], &mut record);
            contacts.input(2, Ended, [88., 90.], &mut record);
        }
        // Include a final position only reported at lift on Windows.
        contacts.input(1, Ended, start, record);
        assert!(pending.0.upgrade().is_none());
        let mut expected = vec![Hold(Moved, start, at)];
        if cancel {
            expected.push(Hold(Cancelled, start, at));
        } else {
            expected.extend([Hold(Moved, start, start), Hold(Ended, start, start)]);
        }
        assert_eq!(events, expected);

        // Decline the next long press using the same contact ID.
        let unclaimed = press(&contacts, false);
        let mut follow_up = vec![];
        contacts.input(1, Ended, start, |a| {
            follow_up.push(a);
            false
        });
        assert!(unclaimed.0.upgrade().is_none());
        assert_eq!(follow_up, [Tap(start, start)]);
    }
}

#[test]
fn every_exit_from_pending_revokes_the_timer_before_a_reused_id() {
    let contacts = Contacts::default();
    assert!(press(&contacts, true).0.upgrade().is_none());
    contacts.cancel(|_| false);
    for (id, phase, claimed) in [
        (1, Moved, false),
        (1, Moved, true),
        (1, Cancelled, false),
        (2, Started, false),
    ] {
        let pending = press(&contacts, false);
        let mut actions = vec![];
        contacts.input(id, phase, [4., 31.], |action| {
            actions.push(action);
            claimed
        });
        if phase != Moved {
            assert_eq!(actions, [CancelPress]);
        }
        assert!(pending.0.upgrade().is_none());
        contacts.cancel(|_| false);
        let fresh = press(&contacts, false);
        assert!(fresh.0.upgrade().is_some() && pending.0.upgrade().is_none());
        contacts.cancel(|_| false);
    }
}

#[path = "../../../patches/touch_momentum.rs"]
mod momentum;
use momentum::Tracker;
use std::time::{Duration, Instant};

fn ms(t: u64) -> Duration {
    Duration::from_millis(t)
}

#[test]
fn coast_integrates_to_the_same_distance_at_60_and_120_hz_on_either_axis() {
    for (axis, speed) in [(0, -1200.), (1, 1200.), (1, 18000.)] {
        for hz in [60, 120] {
            let mut tracker = Tracker::default();
            let now = Instant::now();
            tracker.begin(Duration::ZERO);
            let mut delta = [0.; 2];
            delta[axis] = speed * 0.016;
            for n in 1..=4 {
                tracker.advance(ms(16 * n), delta);
            }
            let up = now + ms(72);
            let mut fling = tracker.release(ms(72), up).unwrap();
            assert!(tracker.release(ms(72), up).is_none());
            let mut total = 0.;
            let mut previous = f32::INFINITY;
            for frame in 1..=4 * hz {
                let (step, done) =
                    fling.step(up + Duration::from_secs_f64(frame as f64 / hz as f64));
                assert_eq!(step[1 - axis], 0.);
                assert!(step[axis] * speed >= 0.);
                assert!(step[axis].abs() <= previous);
                previous = step[axis].abs();
                total += step[axis];
                if done {
                    break;
                }
            }
            let expected = (speed.abs().min(8000.) - 10.) / (-1000. * 0.998_f32.ln());
            assert!((total.abs() - expected).abs() < 0.01);
            assert_eq!(fling.step(up + ms(4001)), ([0.; 2], true));
        }
    }
}

#[test]
fn a_pause_or_a_batch_with_no_measurable_time_cannot_start_a_fling() {
    let mut tracker = Tracker::default();
    let now = Instant::now();
    for (move_at, distance, up) in [(16, 100., 57), (20, 0.9, 20), (0, 90., 0), (80, 90., 81)] {
        tracker.begin(Duration::ZERO);
        tracker.advance(ms(move_at), [distance, 0.]);
        assert!(tracker.release(ms(up), now).is_none());
    }
}

#[test]
fn only_the_final_direction_coasts_and_a_suspended_window_never_jumps() {
    let mut tracker = Tracker::default();
    let now = Instant::now();
    tracker.begin(Duration::ZERO);
    tracker.advance(ms(10), [0., -65.]);
    tracker.advance(ms(20), [0., -30.]);
    tracker.advance(ms(30), [0., 4.]);
    let mut fling = tracker.release(ms(32), now + ms(32)).unwrap();
    let (step, done) = fling.step(now + ms(42));
    assert!(!done && step[1] > 3.9 && step[1] < 4.);
    assert_eq!(fling.step(now + ms(600)), ([0.; 2], true));
}

#[test]
fn native_sample_time_survives_delayed_dispatch_and_tick_rollover() {
    let mut tracker = Tracker::default();
    let frame = Instant::now();
    // A whole batch can reach the UI in one call. Its recorded sample
    // spacing, not the delay until this frame, determines the velocity.
    let epoch = ms(u32::MAX.into());
    tracker.begin(epoch - ms(20));
    tracker.advance(epoch - ms(10), [10., 0.]);
    tracker.advance(epoch, [10., 0.]);
    let mut fling = tracker.release(epoch, frame).unwrap();
    let (step, _) = fling.step(frame + ms(10));
    assert!(step[0] > 9.8 && step[0] < 10.);

    tracker.begin(epoch - ms(20));
    tracker.advance(epoch, [100., 0.]);
    assert!(tracker.release(ms(1), frame).is_none());
    tracker.begin(epoch);
    tracker.advance(ms(1), [100., 0.]);
    assert!(tracker.release(ms(2), frame).is_none());
}

#[test]
fn pen_replaces_finger_preview_ignores_palm_and_tracks_small_motion() {
    let contacts = Contacts::default();
    let mut actions = vec![];
    let mut emit = |a| {
        let accept = matches!(a, Drag(Started, ..));
        actions.push(event(a));
        accept
    };
    let a = [10., 10.];
    let b = [26., 10.];
    let c = [30., 10.];
    contacts.input(1, Started, a, &mut emit);
    contacts.input(1, Moved, b, &mut emit);
    contacts.pen_input(2, Started, b, &mut emit);
    contacts.input(1, Ended, b, &mut emit);
    contacts.input(3, Started, a, &mut emit);
    contacts.pen_input(2, Moved, c, &mut emit);
    contacts.input(3, Cancelled, a, &mut emit);
    contacts.pen_input(2, Ended, c, &mut emit);
    contacts.input(3, Ended, a, &mut emit);
    // Identical travel stays within a finger's tap tolerance.
    contacts.input(1, Started, b, &mut emit);
    contacts.input(1, Ended, c, &mut emit);
    assert_eq!(
        actions,
        [
            Drag(Started, a, a),
            Drag(Started, a, b),
            Drag(Moved, a, b),
            Drag(Cancelled, a, b),
            Drag(Started, b, b),
            Drag(Started, b, c),
            Drag(Moved, b, c),
            Drag(Ended, b, c),
            Drag(Started, b, b),
            Tap(b, c)
        ]
    );
}

#[test]
fn pen_capture_loss_during_dispatch_revokes_the_stroke_before_a_reused_id() {
    let contacts = Contacts::default();
    let at = [22., 18.];
    let mut actions = vec![];
    contacts.pen_input(7, Started, at, |action| {
        if matches!(action, Begin(..)) {
            contacts.input(7, Cancelled, at, |_| panic!("re-entered platform callback"));
        }
        actions.push(event(action));
        true
    });
    assert!(!contacts.contains(7));
    contacts.pen_input(7, Ended, at, |_| panic!("stale lift"));
    for phase in [Started, Ended] {
        contacts.pen_input(7, phase, at, |action| {
            actions.push(event(action));
            false
        });
    }
    assert_eq!(
        actions,
        [
            Drag(Started, at, at),
            Drag(Cancelled, at, at),
            Drag(Started, at, at),
            Tap(at, at)
        ]
    );
}

#[test]
fn barrel_press_rolls_back_once_and_consumes_the_remaining_stroke() {
    let contacts = Contacts::default();
    let start = [10., 10.];
    let end = [60., 10.];
    let mut actions = Vec::new();
    let mut emit = |action| {
        actions.push(event(action));
        true
    };
    contacts.pen_input(1, Started, start, &mut emit);
    contacts.interrupt_pen(2, &mut emit);
    contacts.pen_input(1, Moved, end, &mut emit);
    contacts.interrupt_pen(1, &mut emit);
    contacts.interrupt_pen(1, &mut emit);
    assert!(contacts.contains(1));
    contacts.input(2, Started, end, &mut emit);
    contacts.pen_input(1, Moved, start, &mut emit);
    contacts.pen_input(1, Ended, start, &mut emit);
    assert!(!contacts.contains(1));
    contacts.input(2, Ended, end, &mut emit);
    contacts.input(2, Started, start, &mut emit);
    contacts.input(2, Ended, start, &mut emit);
    assert_eq!(
        actions,
        [
            Drag(Started, start, start),
            Drag(Moved, start, end),
            Drag(Cancelled, start, end),
            Drag(Started, start, start),
            Drag(Ended, start, start),
        ]
    );
}

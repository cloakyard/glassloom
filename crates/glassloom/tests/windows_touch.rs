//! Replay the Windows recognizer without requiring a Windows SDK or touchscreen.
#[path = "../../../ports/windows/renderer/touch.rs"]
mod touch;

use touch::{Action::*, Contacts, Phase::*};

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
            actions.push(a);
            true
        });
    }
    assert!(!input.contains(9));
    assert_eq!(
        actions,
        [Tap([12., 10.], [15., 10.]), Tap([30., 10.], [30., 10.])]
    );
}

#[test]
fn drag_includes_motion_coalesced_into_up_even_outside_the_client() {
    let origin = [35., 7.];
    let outside = [-19., 7.];
    let input = Contacts::default();
    let mut actions = vec![];
    input.input(1, Started, origin, |_| panic!());
    input.input(1, Ended, outside, |a| {
        actions.push(a);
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
            actions.push(a);
            false
        });
    }
    assert_eq!(
        actions,
        [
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
                actions.push(a);
                true
            });
        }
        assert_eq!(
            actions,
            [
                Drag(Started, origin, preview),
                Drag(Moved, origin, preview),
                Drag(Cancelled, origin, preview),
                Tap(origin, origin),
            ]
        );
    }
}

#[test]
fn capture_loss_aborts_the_matching_contact_and_ignores_stale_releases() {
    let input = Contacts::default();
    let origin = [7., 6.];
    input.input(1, Started, origin, |_| panic!());
    input.input(2, Cancelled, origin, |_| panic!());
    assert!(input.contains(1));
    input.input(1, Cancelled, origin, |_| panic!());
    input.input(1, Ended, origin, |_| panic!());
    let mut actions = vec![];
    for (phase, at) in [
        (Started, origin),
        (Moved, [17., 8.]),
        (Cancelled, [0.; 2]),
        (Ended, origin),
    ] {
        input.input(2, phase, at, |a| {
            actions.push(a);
            false
        });
    }
    assert_eq!(
        actions,
        [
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
    input.input(1, Started, origin, |_| panic!());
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

#[path = "../renderer/contacts.rs"]
mod glass_contacts;
#[path = "support/xinput.rs"]
mod replay;
#[path = "../renderer/x11_touch.rs"]
mod x11_touch;

use gpui::{TouchPhase, point, px};
use replay::{contact, device};
use x11_touch::Touchscreens;
use x11rb::protocol::xinput as xi;

#[test]
fn only_direct_devices_with_a_successful_subscription_replace_emulation() {
    assert!(Touchscreens::new(2, 1).is_none());
    let mut input = Touchscreens::new(2, 2).unwrap();
    let mut disabled = device(6, xi::TouchMode::DIRECT);
    disabled.enabled = false;
    let mut master = device(2, xi::TouchMode::DIRECT);
    master.type_ = xi::DeviceType::MASTER_POINTER;
    let devices = [
        device(4, xi::TouchMode::DIRECT),
        device(5, xi::TouchMode::DEPENDENT),
        disabled,
        master,
        device(7, xi::TouchMode::DIRECT),
    ];
    let mut requested = vec![];
    input.select(12, &devices, |request| {
        requested.push(request.deviceid);
        assert_eq!(
            request.mask,
            [xi::XIEventMask::TOUCH_BEGIN
                | xi::XIEventMask::TOUCH_UPDATE
                | xi::XIEventMask::TOUCH_END]
        );
        request.deviceid != 7
    });
    assert_eq!(requested, [4, 7]);
    let mut pointer = xi::ButtonPressEvent {
        event: 12,
        detail: 1,
        flags: xi::PointerEventFlags::POINTER_EMULATED,
        ..Default::default()
    };
    for source in [2, 4, 5, 6, 7] {
        pointer.sourceid = source;
        assert_eq!(input.duplicate(&pointer), source == 4);
    }
    pointer.sourceid = 4;
    pointer.event = 13;
    assert!(!input.duplicate(&pointer));
    pointer.event = 12;
    pointer.flags = Default::default();
    assert!(!input.duplicate(&pointer));
    assert!(
        input
            .event(&contact(xi::TOUCH_BEGIN_EVENT, 12, 7, 1, 8., 9.), 1.)
            .is_none()
    );
}

#[test]
fn fractional_scale_preserves_signed_coordinates_and_the_final_sample() {
    let mut input = Touchscreens::new(2, 4).unwrap();
    input.select(1, &[device(4, xi::TouchMode::DIRECT)], |_| true);
    let event = |phase, x| contact(phase, 1, 4, u32::MAX, x, 15.375);
    let (_, first) = input
        .event(&event(xi::TOUCH_BEGIN_EVENT, 4200.), 1.5)
        .unwrap();
    assert_eq!(first.position, point(px(2800.), px(10.25)));
    let (_, end) = input
        .event(&event(xi::TOUCH_END_EVENT, -4.125), 1.5)
        .unwrap();
    assert_eq!(end.id, first.id);
    assert_eq!(end.phase, TouchPhase::Ended);
    assert_eq!(end.position, point(px(-2.75), px(10.25)));
    let (_, next) = input
        .event(&event(xi::TOUCH_BEGIN_EVENT, 13.), 1.5)
        .unwrap();
    assert_ne!(first.id, next.id);
    assert!(input.interrupt(2).is_none());
    assert_eq!(input.interrupt(1).unwrap().1.phase, TouchPhase::Cancelled);
    assert!(input.event(&event(xi::TOUCH_END_EVENT, 12.), 1.5).is_none());
}

#[test]
fn hotplug_and_window_removal_clear_only_their_contacts() {
    let mut input = Touchscreens::new(2, 4).unwrap();
    let screens = [
        device(4, xi::TouchMode::DIRECT),
        device(5, xi::TouchMode::DIRECT),
    ];
    for window in [1, 2] {
        input.select(window, &screens, |_| true);
    }
    let down = |w, id| contact(xi::TOUCH_BEGIN_EVENT, w, id, 36, 15., 54.);
    let (_, first) = input.event(&down(1, 4), 1.).unwrap();
    let (window, cancel) = input.event(&down(2, 5), 1.).unwrap();
    assert_eq!(
        (window, cancel.id, cancel.phase),
        (1, first.id, TouchPhase::Cancelled)
    );
    input.forget(2);
    assert!(input.event(&down(2, 5), 1.).is_none());
    assert!(
        input
            .event(&contact(xi::TOUCH_END_EVENT, 1, 4, 36, 15., 54.), 1.)
            .is_none()
    );
    let (_, second) = input.event(&down(1, 4), 1.).unwrap();
    let (_, cancel) = input.select(1, &screens[1..], |_| true).unwrap();
    assert_eq!(
        (cancel.id, cancel.phase),
        (second.id, TouchPhase::Cancelled)
    );
    assert!(input.event(&down(1, 4), 1.).is_none());
    assert_eq!(
        input.event(&down(1, 5), 1.).unwrap().1.phase,
        TouchPhase::Started
    );
}

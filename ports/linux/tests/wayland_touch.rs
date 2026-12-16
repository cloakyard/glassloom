#[path = "../renderer/wayland_touch.rs"]
mod wayland_touch;

use gpui::{TouchPhase, point, px};
use wayland_touch::Contacts;

#[test]
fn motion_and_release_stay_on_the_original_surface_until_slot_reuse() {
    let mut contacts = Contacts::new();
    let (_, start) = contacts.down(0, "a", 0.25, 300.).unwrap();
    assert!(contacts.motion(1, 24., 9.).is_none());
    assert!(contacts.up(1).is_none());
    let (surface, moved) = contacts.motion(0, -3.75, 21.5).unwrap();
    assert_eq!(surface, "a");
    assert_eq!(moved.id, start.id);
    assert_eq!(moved.position, point(px(-3.75), px(21.5)));
    let (surface, end) = contacts.up(0).unwrap();
    assert_eq!(surface, "a");
    assert_eq!(end.phase, TouchPhase::Ended);
    assert_eq!(end.position, moved.position);
    let (_, next) = contacts.down(0, "b", 1., 1.).unwrap();
    assert_ne!(next.id, start.id);
    let (surface, cancel) = contacts.cancel().unwrap();
    assert_eq!(surface, "b");
    assert_eq!(cancel.id, next.id);
    assert_eq!(cancel.phase, TouchPhase::Cancelled);
    assert!(contacts.up(0).is_none());
}

#[test]
fn second_surface_cancels_once_and_all_contacts_must_lift_before_another_tap() {
    let mut contacts = Contacts::new();
    let (_, first) = contacts.down(2, "a", 8., 9.).unwrap();
    let (surface, cancel) = contacts.down(3, "b", 10., 8.).unwrap();
    assert_eq!(surface, "a");
    assert_eq!(cancel.phase, TouchPhase::Cancelled);
    assert_eq!(cancel.id, first.id);
    assert!(contacts.up(3).is_none());
    assert!(contacts.motion(2, 12., 15.).is_none());
    assert!(contacts.down(4, "b", 25., 10.).is_none());
    assert!(contacts.up(2).is_none());
    assert!(contacts.up(4).is_none());
    let (_, next) = contacts.down(4, "b", 12., 15.).unwrap();
    assert_eq!(next.phase, TouchPhase::Started);
    assert_ne!(next.id, first.id);
}

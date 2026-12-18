//! GPUIView accepts direct NSTouch contacts. Indirect trackpad events keep
//! their usual responder, scrollWheel: and gesture paths.
use super::super::{
    events::read_modifiers,
    touch::{Action, Contacts, Phase},
    touch_events,
};
use super::*;
use objc::rc::StrongPtr;
use std::{cell::RefCell, time::Duration};

#[derive(Default)]
pub(super) struct DirectTouch {
    // NSTouch is a new snapshot for each phase. Its identity compares equal
    // throughout the contact, even when the object address changes.
    identities: RefCell<Vec<Option<StrongPtr>>>,
    contacts: Contacts,
}

impl DirectTouch {
    unsafe fn slot(&self, identity: id, phase: Phase) -> Option<u32> {
        let mut ids = self.identities.borrow_mut();
        let index = ids.iter().position(|entry| {
            entry.as_ref().is_some_and(|key| {
                let equal: BOOL = unsafe { msg_send![**key, isEqual: identity] };
                equal == YES
            })
        });
        let slot = match phase {
            Phase::Started if index.is_none() => {
                let index = ids.iter().position(Option::is_none).unwrap_or(ids.len());
                let key = Some(unsafe { StrongPtr::retain(identity) });
                if index == ids.len() {
                    ids.push(key);
                } else {
                    ids[index] = key;
                }
                index
            }
            Phase::Started => return None,
            Phase::Moved => index?,
            Phase::Ended | Phase::Cancelled => {
                let index = index?;
                ids[index] = None;
                index
            }
        };
        Some(slot as u32)
    }
}

fn emit(
    window: &Mutex<MacWindowState>,
    action: Action,
    sample_time: Duration,
    modifiers: Modifiers,
) -> bool {
    let Some(mut callback) = window.lock().event_callback.take() else {
        return false;
    };
    let claimed = touch_events::dispatch(action, sample_time, modifiers, &mut callback);
    window.lock().event_callback = Some(callback);
    claimed
}

pub(super) fn cancel(window: &Mutex<MacWindowState>) {
    let touch = window.lock().direct_touch.clone();
    touch.identities.borrow_mut().clear();
    touch
        .contacts
        .cancel(|action| emit(window, action, Duration::ZERO, Modifiers::default()));
}

pub(super) extern "C" fn handle(this: &Object, selector: Sel, event: id) {
    // Ask for just the changed phase. The same NSEvent can contain stationary
    // contacts and contacts belonging to another view.
    let (phase, mask): (Phase, NSUInteger) = if selector == sel!(touchesBeganWithEvent:) {
        (Phase::Started, 1)
    } else if selector == sel!(touchesMovedWithEvent:) {
        (Phase::Moved, 1 << 1)
    } else if selector == sel!(touchesEndedWithEvent:) {
        (Phase::Ended, 1 << 3)
    } else {
        (Phase::Cancelled, 1 << 4)
    };
    unsafe {
        let window = get_window_state(this);
        let touch = window.lock().direct_touch.clone();
        let changed: id = msg_send![event, touchesMatchingPhase: mask inView: this];
        let samples: id = msg_send![changed, allObjects];
        let mut direct = false;
        for sample in samples.iter() {
            let kind: NSInteger = msg_send![sample, type];
            if kind != 0 {
                // NSTouchTypeDirect
                continue;
            }
            direct = true;
            let identity: id = msg_send![sample, identity];
            if identity == nil {
                cancel(&window);
                return;
            }
            let Some(slot) = touch.slot(identity, phase) else {
                continue;
            };
            // AppKit supplies logical points in this view, with Y increasing
            // upwards. Never rescale these by the display backing factor.
            let at = if phase == Phase::Cancelled {
                [0.; 2]
            } else {
                let p: NSPoint = msg_send![sample, locationInView: this];
                let bounds: NSRect = msg_send![this, bounds];
                [
                    (p.x - bounds.origin.x) as f32,
                    (bounds.size.height + bounds.origin.y - p.y) as f32,
                ]
            };
            let seconds: f64 = msg_send![event, timestamp];
            let sample_time = Duration::try_from_secs_f64(seconds).unwrap_or_default();
            let modifiers = read_modifiers(event);
            touch.contacts.input(slot, phase, at, |action| {
                emit(&window, action, sample_time, modifiers)
            });
        }
        if !direct {
            if phase == Phase::Started {
                let _: () = msg_send![super(this, class!(NSView)), touchesBeganWithEvent: event];
            } else if phase == Phase::Moved {
                let _: () = msg_send![super(this, class!(NSView)), touchesMovedWithEvent: event];
            } else if phase == Phase::Ended {
                let _: () = msg_send![super(this, class!(NSView)), touchesEndedWithEvent: event];
            } else {
                let _: () =
                    msg_send![super(this, class!(NSView)), touchesCancelledWithEvent: event];
            }
        }
    }
}

//! Route only direct AppKit contacts through GPUI's shared touch recognizer.
//! Indirect trackpad gestures stay on the native responder and wheel paths.
use super::{MacWindowState, get_window_state};
use gpui::{PlatformInput, TouchEvent, TouchPhase, point, px};
use objc2::{
    class, msg_send,
    rc::Retained,
    runtime::{AnyObject, Bool, Sel},
    sel,
};
use objc2_app_kit::{NSEvent, NSTouchPhase, NSTouchType, NSView};
use objc2_foundation::NSRect;
use parking_lot::Mutex;
use std::time::Duration;

#[path = "glass_contacts.rs"]
mod shared;

pub(super) struct DirectTouch {
    // AppKit may return different but equal identities for successive samples.
    identities: Vec<Option<Retained<AnyObject>>>,
    contacts: shared::Contacts<(), usize>,
}

impl DirectTouch {
    pub(super) fn new() -> Self {
        Self {
            identities: Vec::new(),
            contacts: shared::Contacts::new(),
        }
    }

    fn sample(
        &mut self,
        identity: Retained<AnyObject>,
        phase: TouchPhase,
        position: [f64; 2],
        sample_time: Duration,
    ) -> Option<TouchEvent> {
        let current = self.identities.iter().position(|key| {
            key.as_ref().is_some_and(|key| {
                // SAFETY: both identities implement NSObjectProtocol.
                let equal: Bool = unsafe { msg_send![&**key, isEqual: &*identity] };
                equal.as_bool()
            })
        });
        let [x, y] = position;
        let (_, mut event) = match phase {
            TouchPhase::Started => {
                if current.is_some() {
                    return None;
                }
                let slot = match self.identities.iter().position(Option::is_none) {
                    Some(slot) => slot,
                    None => {
                        self.identities.push(None);
                        self.identities.len() - 1
                    }
                };
                self.identities[slot] = Some(identity);
                self.contacts.down(slot, (), x, y)
            }
            TouchPhase::Moved => self.contacts.motion(current?, x, y),
            TouchPhase::Ended | TouchPhase::Cancelled => {
                let slot = current?;
                self.identities[slot] = None;
                if phase == TouchPhase::Cancelled {
                    self.contacts.cancel_where(|id| id == slot)
                } else {
                    let (_, mut event) = self.contacts.up(slot)?;
                    event.position = point(px(x as f32), px(y as f32));
                    Some(((), event))
                }
            }
        }?;
        event.sample_time = sample_time;
        Some(event)
    }

    fn cancel(&mut self) -> Option<TouchEvent> {
        self.identities.clear();
        self.contacts.cancel().map(|(_, event)| event)
    }
}

fn dispatch(window: &Mutex<MacWindowState>, event: TouchEvent) {
    // The handler can re-enter AppKit. Never keep the window locked across it.
    let Some(mut callback) = window.lock().event_callback.take() else {
        return;
    };
    callback(PlatformInput::Touch(event));
    window.lock().event_callback = Some(callback);
}

pub(super) fn cancel(window: &Mutex<MacWindowState>) {
    let event = window.lock().direct_touch.cancel();
    if let Some(event) = event {
        dispatch(window, event);
    }
}

fn local_point(bounds: NSRect, flipped: bool, x: f64, y: f64) -> [f64; 2] {
    // NSView locations are in points, including on Retina displays.
    let y = y - bounds.origin.y;
    [
        x - bounds.origin.x,
        if flipped { y } else { bounds.size.height - y },
    ]
}

pub(super) extern "C" fn handle(this: &NSView, selector: Sel, event: *const NSEvent) {
    // SAFETY: AppKit provides a live NSEvent for the duration of this call.
    let Some(event) = (unsafe { event.as_ref() }) else {
        return;
    };
    let (phase, mask) = if selector == sel!(touchesBeganWithEvent:) {
        (TouchPhase::Started, NSTouchPhase::Began)
    } else if selector == sel!(touchesMovedWithEvent:) {
        (TouchPhase::Moved, NSTouchPhase::Moved)
    } else if selector == sel!(touchesEndedWithEvent:) {
        (TouchPhase::Ended, NSTouchPhase::Ended)
    } else {
        (TouchPhase::Cancelled, NSTouchPhase::Cancelled)
    };
    // SAFETY: only GPUIView registers this method and owns the state ivar.
    let window = unsafe { get_window_state(this) };
    let sample_time = Duration::try_from_secs_f64(event.timestamp()).unwrap_or_default();
    let samples = event.touchesMatchingPhase_inView(mask, Some(this));
    let mut forward = samples.is_empty();
    for sample in samples.iter() {
        if sample.r#type() != NSTouchType::Direct {
            forward = true;
            continue;
        }
        let position = if phase == TouchPhase::Cancelled {
            [0., 0.]
        } else {
            let p = sample.locationInView(Some(this));
            local_point(this.bounds(), this.isFlipped(), p.x, p.y)
        };
        let event =
            window
                .lock()
                .direct_touch
                .sample(sample.identity(), phase, position, sample_time);
        if let Some(event) = event {
            dispatch(&window, event);
        }
    }
    if forward {
        // SAFETY: send the original event to the corresponding NSView method.
        unsafe {
            match phase {
                TouchPhase::Started => {
                    msg_send![super(this, class!(NSView)), touchesBeganWithEvent: event]
                }
                TouchPhase::Moved => {
                    msg_send![super(this, class!(NSView)), touchesMovedWithEvent: event]
                }
                TouchPhase::Ended => {
                    msg_send![super(this, class!(NSView)), touchesEndedWithEvent: event]
                }
                TouchPhase::Cancelled => {
                    msg_send![super(this, class!(NSView)), touchesCancelledWithEvent: event]
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use gpui::TouchPhase::*;
    use objc2_foundation::{NSMutableString, NSPoint, NSSize};

    fn identity(key: &str) -> Retained<AnyObject> {
        // SAFETY: create distinct Objective-C objects with value equality.
        unsafe { Retained::cast_unchecked(NSMutableString::from_str(key)) }
    }

    #[test]
    fn snapshots_follow_identity_and_preserve_the_final_sample() {
        let mut input = DirectTouch::new();
        let time = Duration::from_millis(250);
        let first = input
            .sample(identity("a"), Started, [3., 8.], time)
            .unwrap();
        assert!(
            input
                .sample(identity("a"), Started, [4., 8.], time)
                .is_none()
        );
        let next = input.sample(identity("a"), Moved, [4., 8.], time).unwrap();
        assert_eq!(next.id, first.id);
        let end = input.sample(identity("a"), Ended, [-1., 9.], time).unwrap();
        assert_eq!(
            (end.phase, end.id, end.sample_time),
            (Ended, first.id, time)
        );
        assert_eq!(end.position, point(px(-1.), px(9.)));
        let second = input
            .sample(identity("a"), Started, [3., 8.], time)
            .unwrap();
        assert_ne!(second.id, first.id);
        assert_eq!(input.cancel().unwrap().phase, Cancelled);
        assert!(input.sample(identity("a"), Ended, [3., 8.], time).is_none());
    }

    #[test]
    fn extra_contacts_cancel_until_the_last_contact_leaves() {
        let mut input = DirectTouch::new();
        let mut send = |key, phase| input.sample(identity(key), phase, [2., 3.], Duration::ZERO);
        let first = send("a", Started).unwrap();
        let second = send("b", Started).unwrap();
        assert_eq!((second.id, second.phase), (first.id, Cancelled));
        assert!(send("a", Cancelled).is_none());
        assert!(send("b", Moved).is_none());
        assert!(send("b", Ended).is_none());
        assert_eq!(send("c", Started).unwrap().phase, Started);
    }

    #[test]
    fn coordinates_use_logical_view_points() {
        let bounds = NSRect::new(NSPoint::new(4., 6.), NSSize::new(300., 160.));
        assert_eq!(local_point(bounds, false, 23.5, 14.), [19.5, 152.]);
        assert_eq!(local_point(bounds, true, 23.5, 14.), [19.5, 8.]);
    }
}

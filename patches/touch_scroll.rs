//! Translate direct pans back into ordinary wheel events only at the window.
//! Trackpads already have their own momentum and must never enter this path.
use super::touch_momentum::{Fling, Tracker};
use super::{App, DispatchEventResult, Instant, PlatformInput, Window, point, px};
use crate::{ScrollDelta, ScrollWheelEvent, TouchPhase};

#[derive(Default)]
pub(super) struct Pan {
    tracker: Tracker,
    fling: Option<(Fling, ScrollWheelEvent)>,
    moved: bool,
    caught: bool,
    frame_pending: bool,
}

impl Window {
    /// A viewport consumed the current pixel delta and changed its offset.
    /// Merely blocking propagation (for example behind a modal) is insufficient.
    pub fn accept_touch_scroll(&mut self) {
        self.pan.moved = true;
    }

    pub(super) fn interrupt_pan(&mut self, cx: &mut App) {
        self.pan.tracker = Tracker::default();
        if let Some((_, mut event)) = self.pan.fling.take() {
            event.touch_phase = TouchPhase::Cancelled;
            self.dispatch_input(PlatformInput::ScrollWheel(event), cx);
        }
    }

    pub(super) fn handle_pan_input(
        &mut self,
        input: &PlatformInput,
        cx: &mut App,
    ) -> Option<DispatchEventResult> {
        let skip = || {
            Some(DispatchEventResult {
                propagate: false,
                default_prevented: false,
            })
        };
        match input {
            PlatformInput::TouchDrag(drag) if matches!(drag.phase, TouchPhase::Started) => {
                if drag.pending_press.strong_count() != 0 {
                    self.pan.caught = self.pan.fling.is_some();
                    self.interrupt_pan(cx);
                    self.pan.tracker.begin(Instant::now());
                }
                // Like the Linux recognizer, a finger catching a moving page
                // can immediately pan but cannot click, hold or grab a control.
                if self.pan.caught {
                    return skip();
                }
            }
            PlatformInput::TouchMouseDown(_) | PlatformInput::TouchMouseUp(_)
                if self.pan.caught =>
            {
                if matches!(input, PlatformInput::TouchMouseUp(_)) {
                    self.pan.caught = false;
                }
                return skip();
            }
            PlatformInput::TouchScroll(event) => {
                self.pan.caught = false;
                let now = Instant::now();
                match event.touch_phase {
                    TouchPhase::Started | TouchPhase::Moved => {
                        self.pan.moved = false;
                        let result =
                            self.dispatch_input(PlatformInput::ScrollWheel(event.clone()), cx);
                        if self.pan.moved
                            && let ScrollDelta::Pixels(d) = event.delta
                        {
                            self.pan.tracker.advance(now, [d.x.into(), d.y.into()]);
                        } else {
                            // At a limit the next delta can reach an ancestor.
                            // Don't carry any blocked distance into the fling.
                            self.pan.tracker.begin(now);
                        }
                        return Some(result);
                    }
                    TouchPhase::Ended => {
                        if let Some(fling) = self.pan.tracker.release(now)
                            && self.is_window_active()
                        {
                            self.pan.fling = Some((fling, event.clone()));
                            self.schedule_pan_frame();
                            return skip();
                        }
                    }
                    TouchPhase::Cancelled => self.interrupt_pan(cx),
                }
            }
            PlatformInput::MouseDown(_)
            | PlatformInput::KeyDown(_)
            | PlatformInput::ScrollWheel(_)
            | PlatformInput::FileDrop(_) => self.interrupt_pan(cx),
            _ => {}
        }
        None
    }

    fn schedule_pan_frame(&mut self) {
        // A queued callback is window-local. Never let a stale callback start
        // a second frame loop when another gesture replaces a fling.
        if !std::mem::replace(&mut self.pan.frame_pending, true) {
            self.on_next_frame(|w, cx| w.pan_frame(cx));
        }
    }

    fn pan_frame(&mut self, cx: &mut App) {
        self.pan.frame_pending = false;
        let Some((fling, event)) = self.pan.fling.as_mut() else {
            return;
        };
        let ([dx, dy], done) = fling.step(Instant::now());
        if dx != 0. || dy != 0. {
            let mut step = event.clone();
            step.touch_phase = TouchPhase::Moved;
            step.delta = ScrollDelta::Pixels(point(px(dx), px(dy)));
            self.pan.moved = false;
            self.dispatch_input(PlatformInput::ScrollWheel(step), cx);
        } else if !done {
            self.schedule_pan_frame();
            return;
        }
        if done || !self.pan.moved {
            if let Some((_, end)) = self.pan.fling.take() {
                self.dispatch_input(PlatformInput::ScrollWheel(end), cx);
            }
        } else if self.pan.fling.is_some() {
            self.schedule_pan_frame();
        }
    }
}

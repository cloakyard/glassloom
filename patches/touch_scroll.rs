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
    trace: bool,
    direct_input: bool,
}

impl Window {
    /// Match Linux GPUI's focus-visible input signal. Direct contacts
    /// retain keyboard and accessibility focus without painting its ring.
    pub fn last_input_was_touch(&self) -> bool {
        self.pan.direct_input
    }

    /// Report whether a scroll step moved this viewport. A blocked child
    /// still gives ancestors a chance to consume the same step.
    pub fn report_touch_scroll(&mut self, moved: bool) {
        self.pan.moved |= moved;
    }

    pub(super) fn interrupt_pan(&mut self, cx: &mut App) {
        if self.pan.trace {
            eprintln!("pan interrupted, coasting={}", self.pan.fling.is_some());
        }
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
        // Inspect the original input before a tap becomes a mouse event.
        // Do not switch back for the late lift of an interrupted gesture.
        let direct = match input {
            PlatformInput::TouchDrag(drag) if matches!(drag.phase, TouchPhase::Started) => true,
            PlatformInput::TouchMouseDown(_) => true,
            PlatformInput::MouseDown(_)
            | PlatformInput::MouseMove(_)
            | PlatformInput::KeyDown(_) => false,
            _ => self.pan.direct_input,
        };
        if direct != self.pan.direct_input {
            self.pan.direct_input = direct;
            self.refresh();
        }
        // Keep the original down time through the directional offer. A
        // winning drag clears the preview after dispatch. Otherwise the
        // immediately following pan clears it before scrolling.
        let offering_axis = matches!(input, PlatformInput::TouchDrag(drag)
            if matches!(drag.phase, TouchPhase::Started) && drag.start_position != drag.position);
        if !offering_axis && matches!(
            input,
            PlatformInput::TouchDrag(_)
                | PlatformInput::TouchMouseDown(_)
                | PlatformInput::TouchScroll(..)
                | PlatformInput::MouseDown(_)
                | PlatformInput::KeyDown(_)
                | PlatformInput::TouchPressCancelled
        ) {
            self.end_touch_preview(cx);
        }
        match input {
            PlatformInput::TouchPressCancelled => {
                self.pan.caught = false;
                self.hold_timer.take();
                return skip();
            }
            PlatformInput::TouchDrag(drag) if matches!(drag.phase, TouchPhase::Started) => {
                if drag.pending_press.strong_count() != 0 {
                    self.pan.caught = self.pan.fling.is_some();
                    self.interrupt_pan(cx);
                    self.pan.trace = cfg!(debug_assertions)
                        && std::env::var_os("GLASS_TRACE_TOUCH_SCROLL").is_some();
                    self.begin_scroll_route(drag.start_position);
                    self.pan.tracker.begin(drag.sample_time);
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
            PlatformInput::TouchScroll(event, sample_time) => {
                self.pan.caught = false;
                if !self.accepts_scroll_route(event.position) {
                    self.interrupt_pan(cx);
                    return skip();
                }
                let now = *sample_time;
                match event.touch_phase {
                    TouchPhase::Started | TouchPhase::Moved => {
                        self.pan.moved = false;
                        let result =
                            self.dispatch_input(PlatformInput::ScrollWheel(event.clone()), cx);
                        if self.pan.trace {
                            eprintln!(
                                "pan {:?} moved={} at {now:?}",
                                event.touch_phase, self.pan.moved
                            );
                        }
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
                        let release = self.pan.tracker.release(now, Instant::now());
                        if self.pan.trace {
                            eprintln!(
                                "pan release {now:?} fling={} active={}",
                                release.is_some(),
                                self.is_window_active()
                            );
                        }
                        if let Some(fling) = release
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
        if let Some((_, event)) = self.pan.fling.as_ref()
            && !self.accepts_scroll_route(event.position)
        {
            self.pan.fling.take();
            return;
        }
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
        if self.pan.trace {
            eprintln!("pan frame {dx} {dy} done={done} moved={}", self.pan.moved);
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

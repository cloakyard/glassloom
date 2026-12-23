//! One direct-touch gesture per window. Keep native units and pointer promotion
//! outside the recognizer so its entire input sequence can run on any host.
use std::{
    cell::{Cell, RefCell},
    collections::VecDeque,
    sync::{
        Arc, Weak,
        atomic::{AtomicBool, Ordering},
    },
};

pub(super) type Position = [f32; 2];

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) enum Phase {
    Started,
    Moved,
    Ended,
    Cancelled,
}

/// The window timer only has a weak reference. Leaving Pending revokes
/// the offer, even if a later contact reuses the same ID and coordinates.
#[derive(Debug)]
pub(super) struct Press(pub(super) Weak<AtomicBool>);

impl PartialEq for Press {
    fn eq(&self, other: &Self) -> bool {
        self.0.ptr_eq(&other.0)
    }
}

#[derive(Debug, PartialEq)]
pub(super) enum Action {
    Begin(Position, Press),
    CancelPress,
    Tap(Position, Position),
    Hold(Phase, Position, Position),
    Drag(Phase, Position, Position),
    Scroll(Phase, Position, Position),
}

#[derive(Default)]
pub(super) struct Contacts {
    // After a second finger interrupts an edit, wait until *both* lift.
    ids: RefCell<Vec<u32>>,
    // A pen stroke takes precedence over a resting palm. Keep its identity
    // separate so no later finger update can finish the pen's edit.
    pen: Cell<Option<u32>>,
    gesture: RefCell<Option<Gesture>>,
    pending: RefCell<VecDeque<(Phase, Position, f32)>>,
}

impl Contacts {
    #[cfg(any(target_os = "windows", test))]
    pub(super) fn contains(&self, id: u32) -> bool {
        self.pen.get() == Some(id) || self.ids.borrow().contains(&id)
    }

    pub(super) fn cancel(&self, emit: impl FnMut(Action) -> bool) {
        if self.pen.take().is_some() || !self.ids.borrow().is_empty() {
            self.ids.borrow_mut().clear();
            self.dispatch(Phase::Cancelled, [0.; 2], 0., emit);
        }
    }

    // A tool change can interrupt the edit while the tip is still down.
    // Keep consuming this stroke and suppressing palms until release.
    #[cfg(any(target_os = "windows", test))]
    pub(super) fn interrupt_pen(&self, id: u32, emit: impl FnMut(Action) -> bool) {
        if self.pen.get() == Some(id) {
            self.dispatch(Phase::Cancelled, [0.; 2], 0., emit);
        }
    }

    #[cfg(any(target_os = "windows", test))]
    pub(super) fn pen_input(
        &self,
        id: u32,
        phase: Phase,
        at: Position,
        mut emit: impl FnMut(Action) -> bool,
    ) {
        match phase {
            Phase::Started if self.pen.get() != Some(id) => {
                self.cancel(&mut emit);
                self.pen.set(Some(id));
            }
            Phase::Started => return,
            _ if self.pen.get() != Some(id) => return,
            Phase::Ended | Phase::Cancelled => self.pen.set(None),
            Phase::Moved => {}
        }
        // Two logical pixels filter tip jitter without forcing a precise
        // pointer to travel a full finger's slop before starting a drag.
        self.dispatch(phase, at, 2., emit);
    }

    pub(super) fn input(
        &self,
        id: u32,
        phase: Phase,
        at: Position,
        emit: impl FnMut(Action) -> bool,
    ) {
        if let Some(tip) = self.pen.get() {
            // Capture loss is reported with only an ID, without device info.
            if phase == Phase::Cancelled && tip == id {
                self.cancel(emit);
            }
            return;
        }
        let mut ids = self.ids.borrow_mut();
        let phase = match phase {
            Phase::Started => {
                if ids.contains(&id) {
                    return;
                }
                ids.push(id);
                if ids.len() == 1 {
                    phase
                } else {
                    Phase::Cancelled
                }
            }
            Phase::Moved if !ids.contains(&id) => return,
            Phase::Moved => phase,
            Phase::Ended | Phase::Cancelled => {
                let Some(index) = ids.iter().position(|&other| other == id) else {
                    return;
                };
                ids.swap_remove(index);
                phase
            }
        };
        drop(ids);
        self.dispatch(phase, at, 8., emit);
    }

    fn dispatch(
        &self,
        phase: Phase,
        at: Position,
        slop: f32,
        mut emit: impl FnMut(Action) -> bool,
    ) {
        // A GPUI listener can synchronously change focus or capture. Complete
        // the current dispatch and restore its input callback before cancelling.
        let Ok(mut gesture) = self.gesture.try_borrow_mut() else {
            self.pending.borrow_mut().push_back((phase, at, slop));
            return;
        };
        let mut next = Some((phase, at, slop));
        while let Some((phase, at, slop)) = next {
            match phase {
                Phase::Started => {
                    // Like Linux GPUI, let a modal surface own this contact
                    // before motion. Axis-specific controls wait for slop.
                    let claimed = Arc::new(AtomicBool::new(false));
                    let mode = if emit(Action::Begin(at, Press(Arc::downgrade(&claimed)))) {
                        Mode::Drag
                    } else {
                        Mode::Pending(claimed)
                    };
                    *gesture = Some(Gesture {
                        slop,
                        origin: at,
                        last: at,
                        mode,
                    });
                }
                Phase::Moved => {
                    if let Some(gesture) = gesture.as_mut() {
                        gesture.advance(at, &mut emit);
                    }
                }
                Phase::Ended | Phase::Cancelled => {
                    if let Some(mut gesture) = gesture.take() {
                        // Windows may coalesce the last movement into pointer up.
                        if phase == Phase::Ended {
                            gesture.advance(at, &mut emit);
                        }
                        match gesture.mode {
                            Mode::Pending(claimed) if claimed.load(Ordering::Relaxed) => {
                                emit(Action::Hold(phase, gesture.origin, gesture.last));
                            }
                            Mode::Pending(_) if phase == Phase::Cancelled => {
                                // A pending contact has no drag owner to cancel.
                                // Retire only its visual feedback.
                                emit(Action::CancelPress);
                            }
                            Mode::Pending(_) => {
                                emit(Action::Tap(gesture.origin, at));
                            }
                            Mode::Drag => {
                                emit(Action::Drag(phase, gesture.origin, gesture.last));
                            }
                            Mode::Pan(_) => {
                                emit(Action::Scroll(phase, gesture.origin, [0.; 2]));
                            }
                        }
                    }
                }
            }
            next = self.pending.borrow_mut().pop_front();
        }
    }
}

enum Mode {
    Pending(Arc<AtomicBool>),
    Drag,
    Pan(usize),
}

struct Gesture {
    slop: f32,
    origin: Position,
    last: Position,
    mode: Mode,
}

impl Gesture {
    fn advance(&mut self, at: Position, emit: &mut impl FnMut(Action) -> bool) {
        if at == self.last {
            return;
        }
        let [dx, dy] = [at[0] - self.last[0], at[1] - self.last[1]];
        let starting = matches!(self.mode, Mode::Pending(_));
        if let Mode::Pending(claimed) = &self.mode {
            // Match GPUI's logical-pixel slop and vertical tie break on Linux.
            if claimed.load(Ordering::Relaxed) {
                self.last = at;
                emit(Action::Hold(Phase::Moved, self.origin, at));
                return;
            }
            if dx.hypot(dy) <= self.slop {
                return;
            }
            self.mode = if emit(Action::Drag(Phase::Started, self.origin, at)) {
                Mode::Drag
            } else {
                Mode::Pan(usize::from(dy.abs() >= dx.abs()))
            };
        }
        match self.mode {
            Mode::Pending(_) => unreachable!(),
            Mode::Drag => {
                emit(Action::Drag(Phase::Moved, self.origin, at));
            }
            Mode::Pan(axis) => {
                let mut delta = [0.; 2];
                delta[axis] = at[axis] - self.last[axis];
                if delta[axis] != 0. {
                    let phase = if starting {
                        Phase::Started
                    } else {
                        Phase::Moved
                    };
                    emit(Action::Scroll(phase, self.origin, delta));
                }
            }
        }
        self.last = at;
    }
}

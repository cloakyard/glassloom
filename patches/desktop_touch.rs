//! One direct-touch gesture per window. Keep native units and pointer promotion
//! outside the recognizer so its entire input sequence can run on any host.
use std::{cell::RefCell, collections::VecDeque};

pub(super) type Position = [f32; 2];

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) enum Phase {
    Started,
    Moved,
    Ended,
    Cancelled,
}

#[derive(Debug, PartialEq)]
pub(super) enum Action {
    Tap(Position, Position),
    Drag(Phase, Position, Position),
    Scroll(Phase, Position, Position),
}

#[derive(Default)]
pub(super) struct Contacts {
    // After a second finger interrupts an edit, wait until *both* lift.
    ids: RefCell<Vec<u32>>,
    gesture: RefCell<Option<Gesture>>,
    pending: RefCell<VecDeque<(Phase, Position)>>,
}

impl Contacts {
    #[cfg(any(target_os = "windows", test))]
    pub(super) fn contains(&self, id: u32) -> bool {
        self.ids.borrow().contains(&id)
    }

    pub(super) fn cancel(&self, emit: impl FnMut(Action) -> bool) {
        if !self.ids.borrow().is_empty() {
            self.ids.borrow_mut().clear();
            self.dispatch(Phase::Cancelled, [0.; 2], emit);
        }
    }

    pub(super) fn input(
        &self,
        id: u32,
        phase: Phase,
        at: Position,
        emit: impl FnMut(Action) -> bool,
    ) {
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
        self.dispatch(phase, at, emit);
    }

    fn dispatch(&self, phase: Phase, at: Position, mut emit: impl FnMut(Action) -> bool) {
        // A GPUI listener can synchronously change focus or capture. Complete
        // the current dispatch and restore its input callback before cancelling.
        let Ok(mut gesture) = self.gesture.try_borrow_mut() else {
            self.pending.borrow_mut().push_back((phase, at));
            return;
        };
        let mut next = Some((phase, at));
        while let Some((phase, at)) = next {
            match phase {
                Phase::Started => {
                    // Like Linux GPUI, let a modal surface own this contact
                    // before motion. Axis-specific controls wait for slop.
                    let mut next = Gesture::new(at);
                    if emit(Action::Drag(Phase::Started, at, at)) {
                        next.mode = Mode::Drag;
                    }
                    *gesture = Some(next);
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
                            Mode::Pending if phase == Phase::Cancelled => {}
                            Mode::Pending => {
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
    Pending,
    Drag,
    Pan(usize),
}

struct Gesture {
    origin: Position,
    last: Position,
    mode: Mode,
}

impl Gesture {
    fn new(origin: Position) -> Self {
        Self {
            origin,
            last: origin,
            mode: Mode::Pending,
        }
    }

    fn advance(&mut self, at: Position, emit: &mut impl FnMut(Action) -> bool) {
        if at == self.last {
            return;
        }
        let [dx, dy] = [at[0] - self.last[0], at[1] - self.last[1]];
        let starting = matches!(self.mode, Mode::Pending);
        if starting {
            // Match GPUI's logical-pixel slop and vertical tie break on Linux.
            if dx.hypot(dy) <= 8. {
                return;
            }
            self.mode = if emit(Action::Drag(Phase::Started, self.origin, at)) {
                Mode::Drag
            } else {
                Mode::Pan(usize::from(dy.abs() >= dx.abs()))
            };
        }
        match self.mode {
            Mode::Pending => unreachable!(),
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

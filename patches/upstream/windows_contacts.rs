// Use the same per-window contact lifetime as Wayland and XInput. GPUI
// recognizes the gesture. A pen tip takes ownership until lift or cancel.
include!("glass_contacts.rs");
use std::cell::{Cell, RefCell};

pub(super) type Action = TouchEvent;
pub(super) type Phase = TouchPhase;

pub(super) struct DirectInput {
    contacts: RefCell<Contacts<(), u32>>,
    pen: Cell<Option<u32>>,
}

impl DirectInput {
    pub(super) fn new() -> Self {
        Self {
            contacts: RefCell::new(Contacts::new()),
            pen: Cell::new(None),
        }
    }

    pub(super) fn contains(&self, id: u32) -> bool {
        self.pen.get() == Some(id) || self.contacts.borrow().slots.contains(&id)
    }

    pub(super) fn cancel(&self, mut emit: impl FnMut(Action) -> bool) {
        self.pen.set(None);
        let cancelled = self.contacts.borrow_mut().cancel();
        if let Some((_, event)) = cancelled {
            emit(event);
        }
    }

    pub(super) fn interrupt_pen(&self, id: u32, mut emit: impl FnMut(Action) -> bool) {
        if self.pen.get() == Some(id) {
            let cancelled = self.contacts.borrow_mut().cancel();
            if let Some((_, event)) = cancelled {
                emit(event);
            }
        }
    }

    pub(super) fn pen_input(
        &self,
        id: u32,
        phase: Phase,
        pos: [f32; 2],
        mut emit: impl FnMut(Action) -> bool,
    ) {
        if phase == Phase::Started {
            self.cancel(&mut emit);
            self.pen.set(Some(id));
        }
        if self.pen.get() == Some(id) {
            self.forward(id, phase, pos, emit);
        }
    }

    pub(super) fn input(
        &self,
        id: u32,
        phase: Phase,
        pos: [f32; 2],
        emit: impl FnMut(Action) -> bool,
    ) {
        match self.pen.get() {
            None => self.forward(id, phase, pos, emit),
            Some(tip) if tip == id && phase == Phase::Cancelled => self.cancel(emit),
            _ => {}
        }
    }

    fn forward(
        &self,
        id: u32,
        phase: Phase,
        [x, y]: [f32; 2],
        mut emit: impl FnMut(Action) -> bool,
    ) {
        let mut contacts = self.contacts.borrow_mut();
        let next = match phase {
            Phase::Started => contacts.down(id, (), x.into(), y.into()),
            Phase::Moved => contacts.motion(id, x.into(), y.into()),
            Phase::Ended => {
                self.pen.set(None);
                contacts.motion(id, x.into(), y.into());
                contacts.up(id)
            }
            Phase::Cancelled => contacts.cancel_where(|slot| slot == id),
        };
        drop(contacts);
        if let Some((_, event)) = next {
            emit(event);
        }
    }
}

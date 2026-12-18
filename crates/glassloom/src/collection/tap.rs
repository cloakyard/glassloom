//! Listen to the first contact without claiming it. The platform recognizer
//! still owns scrolling, cancellation and competition with controls in cells.
use gpui::{
    App, Bounds, HitboxBehavior, Modifiers, MouseDownEvent, MouseUpEvent, Pixels, Point,
    SharedString, TouchDragEvent, TouchPhase, Window, canvas, prelude::*,
};
use std::{cell::RefCell, rc::Rc};

pub(crate) type RowMenu = Rc<dyn Fn(usize, Point<Pixels>, &mut Window, &mut App)>;

#[derive(Clone, PartialEq)]
pub(crate) enum Target {
    Row(usize),
    Disclosure(usize, bool),
    Column(SharedString, Option<bool>),
    Divider(SharedString),
}

struct Contact {
    target: Target,
    bounds: Bounds<Pixels>,
    origin: Point<Pixels>,
    armed: bool,
}

/// Shared by the currently visible rows of one collection, including their
/// disclosure controls. Rebuilding a virtualized slot must not transfer a tap.
#[derive(Default, Clone)]
pub(crate) struct Taps(Rc<RefCell<Option<Contact>>>);

impl Taps {
    pub(crate) fn cancel(&self) {
        self.0.borrow_mut().take();
    }

    /// An axis offer must still belong to the initial slot after a redraw.
    pub(crate) fn began_on(
        &self,
        target: Target,
        bounds: Bounds<Pixels>,
        origin: Point<Pixels>,
    ) -> bool {
        self.0
            .borrow()
            .as_ref()
            .is_some_and(|c| c.target == target && c.bounds == bounds && c.origin == origin)
    }

    /// Paint before the targets. A contact in padding or an empty slot also
    /// supersedes the last candidate, even if that gesture became a scroll.
    pub(crate) fn reset_on_input(&self) -> impl IntoElement + use<> {
        let taps = self.clone();
        canvas(
            |_, _, _| (),
            move |_, _, w, _| {
                let touch = taps.clone();
                w.on_mouse_event(move |e: &TouchDragEvent, phase, _, _| {
                    if phase.capture()
                        && matches!(e.phase, TouchPhase::Started)
                        && e.position == e.start_position
                    {
                        touch.cancel();
                    }
                });
                let keyboard = taps.clone();
                w.on_key_event(move |_: &gpui::KeyDownEvent, phase, _, _| {
                    if phase.capture() {
                        keyboard.cancel();
                    }
                });
                let scroll = taps.clone();
                w.on_mouse_event(move |_: &super::Wheel, phase, _, _| {
                    if phase.capture() {
                        scroll.cancel();
                    }
                });
                w.on_mouse_event(move |_: &MouseDownEvent, phase, w, _| {
                    if phase.capture() && !w.is_touch_tap() {
                        taps.cancel();
                    }
                });
            },
        )
        .absolute()
    }

    /// Wait for the platform's long press, then hit-test the current row.
    /// A disclosure button owns its own tap and a grip can still begin a
    /// drag after a pause. Neither should open the row's menu.
    pub(crate) fn hold(
        &self,
        id: usize,
        grip: Pixels,
        focus: gpui::FocusHandle,
        open: RowMenu,
    ) -> impl IntoElement + use<> {
        self.hold_on(Target::Row(id), grip, move |at, w, cx| {
            crate::focus::focus(&focus, w, cx);
            open(id, at, w, cx);
        })
    }

    pub(crate) fn hold_on<F: Fn(Point<Pixels>, &mut Window, &mut App) + 'static>(
        &self,
        target: Target,
        grip: Pixels,
        activate: F,
    ) -> impl IntoElement + use<F> {
        let taps = self.clone();
        canvas(
            |bounds, w, _| w.insert_hitbox(bounds, HitboxBehavior::Normal),
            move |bounds, hit, w, _| {
                w.on_mouse_event(move |event: &gpui::LongPressEvent, phase, w, cx| {
                    let at = event.start_position;
                    if phase.bubble()
                        && matches!(event.phase, TouchPhase::Started)
                        && w.is_window_active()
                        && !w.default_prevented()
                        && at.x < bounds.right() - grip
                        && hit.is_hovered_at(at, w)
                        && taps.began_on(target.clone(), bounds, at)
                    {
                        taps.cancel();
                        activate(at, w, cx);
                        w.prevent_default();
                        cx.stop_propagation();
                    }
                });
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }

    pub(crate) fn region<F: Fn(Modifiers, &mut Window, &mut App) + 'static>(
        &self,
        target: Target,
        activate: F,
    ) -> impl IntoElement + use<F> {
        let taps = self.clone();
        canvas(
            |bounds, w, _| w.insert_hitbox(bounds, HitboxBehavior::Normal),
            move |bounds, hit, w, _| {
                let inside = move |at: Point<Pixels>, w: &Window| {
                    bounds.contains(&at)
                        && at.x < bounds.right()
                        && at.y < bounds.bottom()
                        && hit.is_hovered_at(at, w)
                };
                // In capture order the last hit is the deepest target.
                let first = taps.clone();
                let start = inside.clone();
                let key = target.clone();
                w.on_mouse_event(move |e: &TouchDragEvent, phase, w, _| {
                    if phase.capture()
                        && matches!(e.phase, TouchPhase::Started)
                        && e.position == e.start_position
                        && start(e.position, w)
                    {
                        *first.0.borrow_mut() = Some(Contact {
                            target: key.clone(),
                            bounds,
                            origin: e.position,
                            armed: false,
                        });
                    }
                });
                // A resolved tap arrives as a synthetic mouse pair. Let a
                // custom cell handle it first, then arm only the original row.
                let press = taps.clone();
                let down = inside.clone();
                let key = target.clone();
                w.on_mouse_event(move |e: &MouseDownEvent, phase, w, cx| {
                    if phase.bubble() && w.is_touch_tap() && down(e.position, w) {
                        if let Some(c) = press.0.borrow_mut().as_mut() {
                            c.armed =
                                c.target == key && c.bounds == bounds && c.origin == e.position;
                        }
                        w.prevent_default();
                        cx.stop_propagation();
                    }
                });
                w.on_mouse_event(move |e: &MouseUpEvent, phase, w, cx| {
                    if phase.bubble() && w.is_touch_tap() && inside(e.position, w) {
                        let contact = taps.0.borrow_mut().take();
                        if let Some(c) = contact.filter(|c| c.armed) {
                            if c.target == target && c.bounds == bounds && w.is_window_active() {
                                activate(e.modifiers, w, cx);
                            }
                            cx.stop_propagation();
                        }
                    }
                });
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }
}

//! Directional edits share GPUI's competition with taps and scrolling.
//! The control owns the edit so a redraw can revoke it before a late up.
use gpui::{Along, App, Axis, Entity, Hitbox, Pixels, TouchDragEvent, TouchPhase, Window};

/// The stationary offer only paints feedback. Losing tap eligibility removes
/// the preview before a pan or directional edit gets its first sample.
pub(crate) fn on_press(
    w: &mut Window,
    owner: gpui::EntityId,
    hit: Hitbox,
    part: impl Fn(gpui::Point<Pixels>) -> Option<usize> + 'static,
) {
    watch_press(w, hit, move |at, w, cx| {
        if let Some(index) = part(at) {
            w.preview_touch(owner, index, cx);
        }
    });
}

/// The first switch or slider press starts a lens animation. Offer the
/// pending update to the current AppKit transaction once, before movement.
/// The regular display link still owns subsequent animation frames.
pub(crate) fn on_thumb_press(w: &mut Window, owner: gpui::EntityId, hit: Hitbox) {
    watch_press(w, hit, move |_, w, cx| {
        w.preview_touch(owner, 0, cx);
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        if w.touch_preview(owner).is_some() {
            crate::request_glass_frame(w);
        }
    });
}

fn watch_press(
    w: &mut Window,
    hit: Hitbox,
    preview: impl Fn(gpui::Point<Pixels>, &mut Window, &mut App) + 'static,
) {
    w.on_mouse_event(move |event: &TouchDragEvent, phase, w, cx| {
        let at = event.start_position;
        if phase.bubble()
            && matches!(event.phase, TouchPhase::Started)
            && event.position == at
            && hit.bounds.contains(&at)
            && at.x < hit.bounds.right()
            && at.y < hit.bounds.bottom()
            && hit.is_hovered_at(at, w)
        {
            preview(at, w, cx);
        }
    });
}

pub(crate) fn target(
    bounds: gpui::Bounds<Pixels>,
    area: Option<gpui::Size<Pixels>>,
    w: &mut Window,
) -> Hitbox {
    let hit = area.map_or(bounds, |size| {
        gpui::Bounds::new(
            bounds.center() - gpui::point(size.width / 2., size.height / 2.),
            size,
        )
    });
    w.insert_hitbox(hit, gpui::HitboxBehavior::Normal)
}

pub(crate) enum Capture {
    Available,
    Tracking,
    Blocked,
}

pub(crate) enum Drag {
    Start { origin: Pixels, at: Pixels },
    Move(Pixels),
    End(Pixels),
    Cancel,
}

pub(crate) fn on_drag<T: 'static, const N: usize>(
    w: &mut Window,
    axis: Axis,
    targets: [Hitbox; N],
    state: Entity<T>,
    capture: impl Fn(&T) -> Capture + 'static,
    handle: impl Fn(&Entity<T>, Drag, &mut Window, &mut App) + 'static,
) {
    w.on_mouse_event(move |event: &TouchDragEvent, phase, w, cx| {
        if !phase.bubble() {
            return;
        }
        let at = event.position.along(axis);
        let drag = match (capture(state.read(cx)), event.phase) {
            (Capture::Available, TouchPhase::Started) => {
                if !targets
                    .iter()
                    .any(|t| t.is_hovered_at(event.start_position, w))
                    || !w.claim_touch_drag_along(event, axis)
                {
                    return;
                }
                Drag::Start {
                    origin: event.start_position.along(axis),
                    at,
                }
            }
            (Capture::Tracking, TouchPhase::Moved) => Drag::Move(at),
            (Capture::Tracking, TouchPhase::Ended) => Drag::End(at),
            (Capture::Tracking, TouchPhase::Cancelled) => Drag::Cancel,
            _ => return,
        };
        handle(&state, drag, w, cx);
        cx.stop_propagation();
    });
}

/// Reserve layout space outside a control without expanding its mouse,
/// keyboard or accessibility geometry.
pub(crate) fn single_target(
    control: impl gpui::IntoElement,
    size: gpui::Size<Pixels>,
    action: Option<crate::button::PressAction>,
) -> impl gpui::IntoElement {
    tap_regions(control, size, Axis::Horizontal, 1, move |_, w, cx| {
        if let Some(press) = &action {
            press(w, cx);
        }
    })
}

/// Direct taps arrive as a synchronous press/release pair. Listen in front
/// of the visual control so it cannot also activate. A canceled gesture or
/// a swipe is never promoted to this pair. Each region owns both endpoints.
pub(crate) fn tap_regions(
    control: impl gpui::IntoElement,
    size: gpui::Size<Pixels>,
    axis: Axis,
    count: usize,
    activate: impl Fn(usize, &mut Window, &mut App) + 'static,
) -> impl gpui::IntoElement {
    use gpui::{HitboxBehavior, MouseDownEvent, MouseUpEvent, canvas, div, prelude::*};
    use std::{cell::Cell, rc::Rc};

    let taps = canvas(
        |bounds, w, _| w.insert_hitbox(bounds, HitboxBehavior::Normal),
        move |bounds, hit, w, _| {
            let region = move |at: gpui::Point<Pixels>, w: &Window| {
                // Half-open edges belong to only one neighboring target.
                if count == 0
                    || !bounds.contains(&at)
                    || at.x >= bounds.right()
                    || at.y >= bounds.bottom()
                    || !hit.is_hovered_at(at, w)
                {
                    return None;
                }
                let offset = (at - bounds.origin).along(axis);
                let length = bounds.size.along(axis);
                Some(
                    ((f32::from(offset) * count as f32 / f32::from(length)) as usize)
                        .min(count - 1),
                )
            };
            let armed = Rc::new(Cell::new(None));
            let down = armed.clone();
            let start = region.clone();
            w.on_mouse_event(move |event: &MouseDownEvent, phase, w, cx| {
                if phase.bubble()
                    && w.is_touch_tap()
                    && let Some(index) = start(event.position, w)
                {
                    down.set(Some(index));
                    w.prevent_default();
                    cx.stop_propagation();
                }
            });
            w.on_mouse_event(move |event: &MouseUpEvent, phase, w, cx| {
                if phase.bubble()
                    && w.is_touch_tap()
                    && let Some(index) = armed.take()
                {
                    if w.is_window_active() && region(event.position, w) == Some(index) {
                        activate(index, w, cx);
                    }
                    cx.stop_propagation();
                }
            });
        },
    )
    .absolute()
    .inset_0()
    .size_full();

    div()
        .relative()
        .flex_none()
        .flex()
        .items_center()
        .justify_center()
        .w(size.width)
        .h(size.height)
        .child(control)
        .child(taps)
}

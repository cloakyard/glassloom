//! Directional edits share GPUI's competition with taps and scrolling.
//! The control owns the edit so a redraw can revoke it before a late up.
use gpui::{Along, App, Axis, Entity, Hitbox, Pixels, TouchDragEvent, TouchPhase, Window};
use std::{cell::Cell, rc::Rc, time::Duration};

/// Application-wide defaults for controls on a desktop with touch input.
///
/// Install outside rendering, for example in the application launch callback.
/// Existing per-control overrides take priority, including explicit desktop
/// sizes, automatic tab motion and precise slider tracking. Selecting a profile
/// never depends on the last input event.
///
/// To keep a dense inspector alongside touch controls, pass
/// [Desktop](crate::GlassRowSize::Desktop) to [list](crate::GlassList::row_size)
/// or [table](crate::GlassTable::row_size) rows. To follow the device on
/// individual tabs, pass [Automatic](crate::GlassTabMotion::Automatic) to
/// [tab_motion](crate::GlassTabView::tab_motion). An explicit `false` on
/// [navigation links](crate::GlassNavigationLink::touch_target) or
/// [sliders](crate::GlassSlider::touch_pickup) also overrides this setting.
///
/// ```
/// use glassloom::{GlassControlPresentation, gpui::App};
///
/// fn set_touch_layout(cx: &mut App, touch: bool) {
///     let profile = if touch {
///         GlassControlPresentation::Touch
///     } else {
///         GlassControlPresentation::Desktop
///     };
///     profile.apply(cx);
/// }
/// ```
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum GlassControlPresentation {
    /// Keep standard row spacing, compact links and device-specific tab motion.
    #[default]
    Desktop,
    /// Reserve 44 pt rows and navigation link targets, use touch tab feedback
    /// for pointer drags and take up the initial grip on continuous touch sliders.
    /// Pinned safe-area bars also use the touch fade and hard-edge tint.
    /// Keyboard, accessibility, slider momentum and tab layout remain independent.
    Touch,
}

struct Installed(GlassControlPresentation);
impl gpui::Global for Installed {}

impl GlassControlPresentation {
    /// Set the defaults and redraw existing windows once when the profile changes.
    /// Choose this when the host changes layout, rather than on every press.
    pub fn apply(self, cx: &mut App) {
        if Self::current(cx) != self {
            cx.set_global(Installed(self));
            cx.refresh_windows();
        }
    }

    /// The current GPUI application's profile. There is no process-wide state.
    pub fn current(cx: &App) -> Self {
        cx.try_global::<Installed>()
            .map_or(Self::default(), |profile| profile.0)
    }

    /// Default row size for custom layout calculations and virtualized content.
    pub fn row_size(self) -> crate::GlassRowSize {
        match self {
            Self::Desktop => crate::GlassRowSize::Desktop,
            Self::Touch => crate::GlassRowSize::Touch,
        }
    }

    /// Default lens response for the next tab press.
    pub fn tab_motion(self) -> crate::GlassTabMotion {
        match self {
            Self::Desktop => crate::GlassTabMotion::Automatic,
            Self::Touch => crate::GlassTabMotion::Touch,
        }
    }

    pub(crate) fn resolve_rows(self, local: Option<crate::GlassRowSize>) -> crate::GlassRowSize {
        local.unwrap_or_else(|| self.row_size())
    }

    pub(crate) fn resolve_motion(
        self,
        local: Option<crate::GlassTabMotion>,
    ) -> crate::GlassTabMotion {
        local.unwrap_or_else(|| self.tab_motion())
    }

    pub(crate) fn enabled(self, local: Option<bool>) -> bool {
        local.unwrap_or(self == Self::Touch)
    }
}

// Measured at the first decisive movement, not at the eventual lift.
pub(crate) const SCROLL_HOLD: Duration = Duration::from_millis(150);

/// Mouse, touch, key and accessibility actions can arrive before the host
/// renders. Base each new action on the latest request. The next render
/// accepts or rejects the request and always paints the host's value.
pub(crate) struct Selection<T> {
    pub(crate) committed: T,
    pending: Option<T>,
}

impl<T: Copy + Eq> Selection<T> {
    pub(crate) fn new(committed: T) -> Self {
        Self {
            committed,
            pending: None,
        }
    }

    pub(crate) fn latest(&self) -> T {
        self.pending.unwrap_or(self.committed)
    }

    pub(crate) fn request(&mut self, value: T) -> bool {
        if value == self.latest() {
            return false;
        }
        self.pending = Some(value);
        true
    }

    /// An unrelated change supersedes the gesture. Acknowledging the
    /// previous action must leave a later press in control.
    pub(crate) fn sync(&mut self, value: T, tracking: bool) -> bool {
        let pending = self.pending.take();
        let changed = self.committed != value;
        self.committed = value;
        changed && !(tracking && pending == Some(value))
    }
}

#[derive(Clone, Copy, Default, PartialEq)]
struct PressBox {
    bounds: gpui::Bounds<Pixels>,
    scale: f32,
}

// GPUI snaps all four edges independently. An edge read back at a
// particular display scale is accurate to half a device pixel.
type EdgeRanges = [(Pixels, Pixels); 4];

impl PressBox {
    fn ranges(self) -> EdgeRanges {
        let b = self.bounds;
        let half = gpui::px(0.5 / self.scale);
        [b.left(), b.top(), b.right(), b.bottom()].map(|p| (p - half, p + half))
    }
}

/// Record the face before optical lift. Wayland can supply a new output
/// scale after the first touch. Only allow rounding on a scale transition
/// and retain the intersection across all scales seen by this press.
#[derive(Default)]
pub(crate) struct PressBounds {
    painted: Cell<PressBox>,
    ranges: Cell<Option<EdgeRanges>>,
}

impl PressBounds {
    pub(crate) fn painted(&self) -> gpui::Bounds<Pixels> {
        self.painted.get().bounds
    }

    pub(crate) fn relocated(
        &self,
        bounds: gpui::Bounds<Pixels>,
        scale: f32,
        pending: &PendingPress,
        tracking: bool,
    ) -> bool {
        let next = PressBox { bounds, scale };
        let previous = self.painted.replace(next);
        // A release and the next down can both arrive between paints.
        // The second press must start from the most recent scale.
        if pending.new_origin.take() {
            self.ranges.set(None);
        }
        if !tracking && pending.part().is_none() {
            self.ranges.set(None);
            return false;
        }
        if previous == next {
            return false;
        }
        if previous.scale != scale && previous.scale > 0. && scale > 0. {
            let mut ranges = self.ranges.take().unwrap_or_else(|| previous.ranges());
            for ((lo, hi), (start, end)) in ranges.iter_mut().zip(next.ranges()) {
                *lo = (*lo).max(start);
                *hi = (*hi).min(end);
            }
            if ranges.iter().all(|(lo, hi)| lo < hi) {
                self.ranges.set(Some(ranges));
                return false;
            }
        }
        self.ranges.set(None);
        pending.cancel();
        true
    }
}

/// GPUI offers a stationary down before offering the axis or synthesizing a
/// mouse pair. The pair arrives *after* GPUI clears its preview. Remember
/// the winning part on the original control so an interruption or a new
/// control at the same coordinates cannot inherit an older contact.
#[derive(Clone, Copy, Default)]
enum Press {
    #[default]
    Idle,
    Preview(usize),
    Tap,
}

#[derive(Default)]
pub(crate) struct PendingPress {
    state: Cell<Press>,
    new_origin: Cell<bool>,
}

impl PendingPress {
    /// Retire the control's copy of the down on interruption. GPUI clears
    /// the visible preview on key down, but may still promote the late lift
    /// to a click. A key can arrive before the next render or value change.
    pub(crate) fn cancel(&self) {
        self.state.set(Press::Idle);
    }

    pub(crate) fn part(&self) -> Option<usize> {
        match self.state.get() {
            Press::Preview(part) => Some(part),
            _ => None,
        }
    }

    fn remember(&self, part: Option<usize>) {
        if part.is_some() {
            self.new_origin.set(true);
        }
        self.state.set(part.map_or(Press::Idle, Press::Preview));
    }

    /// A promoted pair is dispatched as two separate mouse events. A tap
    /// outside a held control still reaches its global and outside-up hooks.
    /// Only accept that up if this control accepted its matching down.
    pub(crate) fn arm_mouse(&self, tap: bool) {
        if !tap {
            self.new_origin.set(true);
        }
        self.state.set(if tap { Press::Tap } else { Press::Idle });
    }

    pub(crate) fn owns_up(&self, tap: bool) -> bool {
        matches!(self.state.get(), Press::Tap) == tap
    }

    /// Consume a second contact on this control before it can become a
    /// click. Leave other controls free to handle their own contacts.
    pub(crate) fn protect_mouse(w: &mut Window, cx: &mut App) {
        w.prevent_default();
        cx.stop_propagation();
    }

    /// A pan or cancellation may clear a preview without a synthetic mouse
    /// pair. Forget it at the start of every new contact, even a miss.
    pub(crate) fn observe<T: 'static>(
        w: &mut Window,
        hit: Hitbox,
        state: &Entity<T>,
        pending: fn(&T) -> &Self,
        offer: impl Fn(gpui::Point<Pixels>, &mut Window, &mut App) + 'static,
    ) {
        let state = state.clone();
        w.on_mouse_event(move |event: &TouchDragEvent, phase, w, cx| {
            let at = event.start_position;
            if !matches!(event.phase, TouchPhase::Started) || event.position != at {
                return;
            }
            if phase.capture() {
                pending(state.read(cx)).cancel();
            } else if contains(&hit, at, w) {
                offer(at, w, cx);
                pending(state.read(cx)).remember(w.touch_preview(state.entity_id()));
            }
        });
    }

    pub(crate) fn offer(&self, event: &TouchDragEvent, owner: gpui::EntityId, w: &mut Window) {
        self.remember(w.touch_preview(owner));
        if self.part().is_some() {
            // GPUI on Linux needs interest registered on the stationary
            // offer to dispatch the later, directional offer.
            w.claim_touch_drag_along(event, Axis::Horizontal);
        }
    }

    pub(crate) fn accepts(&self, tap: bool, part: Option<usize>) -> bool {
        match self.state.take() {
            Press::Preview(p) => !tap || part.is_none_or(|i| i == p),
            Press::Tap => !tap || part.is_none(),
            Press::Idle => !tap,
        }
    }
}

/// A horizontal control in a scrolling parent can keep a vertical exit
/// without starting a horizontal edit. The down hit belongs to the original
/// preview, even if the lens grows or the selection changes before slop.
#[derive(Clone, Copy)]
pub(crate) enum ScrollGrip {
    Slider,
    Held(usize),
}

impl ScrollGrip {
    // GPUI stores one part number with a pending preview. Keep ordinary
    // switch states and segment indices at the low end. Rail hits count
    // down from the high end, before a pressed cap can grow over the finger.
    fn down_part(self, on_thumb: bool) -> usize {
        let index = match self {
            Self::Slider => 0,
            Self::Held(part) => part,
        };
        if on_thumb { index } else { usize::MAX - index }
    }

    pub(crate) fn began_on_thumb(self, preview: Option<usize>) -> bool {
        preview == Some(self.down_part(true))
    }

    fn active(self, preview: Option<usize>, age: Duration) -> bool {
        let thumb = self.began_on_thumb(preview);
        (thumb && matches!(self, Self::Slider))
            || ((thumb || preview == Some(self.down_part(false))) && age >= SCROLL_HOLD)
    }

    pub(crate) fn in_scroll_view(owner: gpui::EntityId, w: &Window) -> bool {
        // Win32 delivers pen strokes through the same TouchDragEvent as
        // fingers. Preserve that platform's existing axis decision for both.
        !cfg!(target_os = "windows") && w.touch_preview_can_scroll(owner)
    }

    // The delay decides whether vertical motion can still pan. A horizontal
    // drag knows its original grip even when it crosses slop before the delay.
    pub(crate) fn started_on_track(self, owner: gpui::EntityId, w: &Window) -> bool {
        Self::in_scroll_view(owner, w) && w.touch_preview(owner) == Some(self.down_part(false))
    }

    pub(crate) fn claim_vertical(
        self,
        event: &TouchDragEvent,
        owner: gpui::EntityId,
        w: &mut Window,
    ) -> bool {
        matches!(event.phase, TouchPhase::Started)
            && event.position != event.start_position
            && !w.default_prevented()
            && Self::in_scroll_view(owner, w)
            && w.touch_preview_started_at(owner)
                .is_some_and(|at| self.active(w.touch_preview(owner), at.elapsed()))
            && w.claim_touch_drag_along(event, Axis::Vertical)
    }

    pub(crate) fn on_thumb<T: 'static>(
        self,
        w: &mut Window,
        state: Entity<T>,
        pending: fn(&T) -> (&PendingPress, bool),
        (hit, thumb): (Hitbox, gpui::Bounds<Pixels>),
        remember_grip: fn(&T, Option<Pixels>),
        take: impl Fn(&mut Window, &mut App) + 'static,
    ) {
        w.on_mouse_event(move |event: &TouchDragEvent, phase, w, cx| {
            if !matches!(event.phase, TouchPhase::Started) {
                return;
            }
            let owner = state.entity_id();
            let at = event.start_position;
            let (press, mouse_held) = pending(state.read(cx));
            if event.position == at {
                if phase.capture() {
                    press.cancel();
                } else if contains(&hit, at, w) {
                    if mouse_held {
                        PendingPress::protect_mouse(w, cx);
                        return;
                    }
                    // Measure against the painted thumb before the pending
                    // press can lift or retarget it. Rail hits use absolute x.
                    let on_thumb = in_bounds(thumb, at);
                    remember_grip(state.read(cx), on_thumb.then(|| at.x - thumb.center().x));
                    preview_press(w, owner, self.down_part(on_thumb), cx);
                    pending(state.read(cx)).0.offer(event, owner, w);
                }
            } else if phase.bubble()
                && press.part().is_some()
                && hit.is_hovered_at(event.start_position, w)
                && self.claim_vertical(event, owner, w)
            {
                press.cancel();
                take(w, cx);
                cx.stop_propagation();
            }
        });
    }
}

/// Only the winning control may ask AppKit to present the first highlight.
/// Keep subsequent drag samples on the normal display link.
pub(crate) fn preview_press(w: &mut Window, owner: gpui::EntityId, part: usize, cx: &mut App) {
    w.preview_touch(owner, part, cx);
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    if w.touch_preview(owner) == Some(part) {
        crate::request_glass_frame(w);
    }
}

// GPUI includes both ends of a Bounds. Assign a shared edge to the
// surface that starts there, including where a thumb meets its rail.
fn in_bounds(bounds: gpui::Bounds<Pixels>, at: gpui::Point<Pixels>) -> bool {
    bounds.contains(&at) && at.x < bounds.right() && at.y < bounds.bottom()
}

fn contains(hit: &Hitbox, at: gpui::Point<Pixels>, w: &Window) -> bool {
    in_bounds(hit.bounds, at) && hit.is_hovered_at(at, w)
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

/// The outside area belongs to a particular presentation. GPUI can still
/// dispatch the last painted frame after the host has already reopened it.
#[derive(Clone, Default)]
pub(crate) struct Backdrop(Rc<Cell<Outside>>);

#[derive(Clone, Copy, Default)]
enum Outside {
    #[default]
    Idle,
    Down(gpui::Point<Pixels>),
    Retired,
}

impl Backdrop {
    pub(crate) fn retire(&self) {
        self.0.set(Outside::Retired);
    }

    pub(crate) fn retired(&self) -> bool {
        matches!(self.0.get(), Outside::Retired)
    }

    fn begin(&self, at: Option<gpui::Point<Pixels>>) {
        if !self.retired() {
            self.0.set(at.map_or(Outside::Idle, Outside::Down));
        }
    }

    fn take(&self) -> Option<gpui::Point<Pixels>> {
        let Outside::Down(at) = self.0.get() else {
            return None;
        };
        self.0.set(Outside::Idle);
        Some(at)
    }

    /// A direct tap is delivered as two mouse events after the finger lifts.
    /// Both endpoints must still belong to the exposed backdrop.
    pub(crate) fn taps<F: Fn(&mut Window, &mut App) + 'static>(
        &self,
        enabled: bool,
        dismiss: F,
    ) -> impl gpui::IntoElement + use<F> {
        use gpui::{HitboxBehavior, MouseUpEvent, canvas, prelude::*};
        let backdrop = self.clone();
        canvas(
            |bounds, w, _| w.insert_hitbox(bounds, HitboxBehavior::Normal),
            move |_, hit, w, _| {
                if !enabled {
                    backdrop.begin(None);
                    return;
                }
                let down = backdrop.clone();
                drag_offer(w, &[hit.clone()], move |at, _, _| down.begin(at));
                w.on_mouse_event(move |e: &MouseUpEvent, phase, w, cx| {
                    if phase.bubble()
                        && w.is_touch_tap()
                        && let Some(origin) = backdrop.take()
                        && w.is_window_active()
                        && contains(&hit, origin, w)
                        && contains(&hit, e.position, w)
                    {
                        dismiss(w, cx);
                        cx.stop_propagation();
                    }
                });
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }
}

pub(crate) enum Capture {
    Available,
    Tracking,
    Blocked,
}

/// A synthesized tap must not take over an active pointer drag, and
/// ordinary mouse moves during a direct drag must not cancel it.
#[derive(Clone, Copy, PartialEq)]
pub(crate) enum DragSource {
    Mouse,
    Direct,
}

pub(crate) enum Drag {
    Start { origin: Pixels, at: Pixels },
    Move(Pixels),
    End(Pixels),
    Cancel,
}

/// A grip can overlap buttons or scrolling content. Keep the down context
/// without requesting a highlight or taking the gesture away from them.
/// The owner can discard it on a host edit before the directional offer.
pub(crate) fn watch_drag<T: 'static, V: 'static, const N: usize>(
    w: &mut Window,
    targets: &[Hitbox; N],
    state: &Entity<T>,
    pending: fn(&mut T) -> &mut Option<V>,
    start: impl Fn(gpui::Point<Pixels>, &Window, &App) -> V + 'static,
) {
    let state = state.clone();
    drag_offer(w, targets, move |at, w, cx| {
        let down = at.map(|at| start(at, w, cx));
        state.update(cx, |s, _| *pending(s) = down);
    });
}

/// A table has several grips sharing one pending edit. A miss cancels
/// only a prior offer on that same grip.
pub(crate) fn drag_offer<const N: usize>(
    w: &mut Window,
    targets: &[Hitbox; N],
    offer: impl Fn(Option<gpui::Point<Pixels>>, &Window, &mut App) + 'static,
) {
    let targets = targets.clone();
    w.on_mouse_event(move |event: &TouchDragEvent, phase, w, cx| {
        let at = event.start_position;
        if phase.capture() && matches!(event.phase, TouchPhase::Started) && event.position == at {
            // Any new contact supersedes one that became a tap or a pan.
            let hit = w.is_window_active() && targets.iter().any(|hit| contains(hit, at, w));
            offer(hit.then_some(at), w, cx);
        }
    });
}

pub(crate) fn on_drag<T: 'static, const N: usize>(
    w: &mut Window,
    axis: Axis,
    targets: [Hitbox; N],
    state: Entity<T>,
    capture: impl Fn(&T) -> Capture + 'static,
    handle: impl Fn(&Entity<T>, Drag, &mut Window, &mut App) + 'static,
) {
    on_drag_timed(
        w,
        axis,
        targets,
        state,
        capture,
        move |s, drag, _, w, cx| handle(s, drag, w, cx),
    );
}

/// Sample times share the platform clock only within a gesture. Zero means
/// unavailable. Ignore repeated times (including the move paired with Start)
/// and discard velocity across a clock reset or a millisecond counter wrap.
pub(crate) fn on_drag_timed<T: 'static, const N: usize>(
    w: &mut Window,
    axis: Axis,
    targets: [Hitbox; N],
    state: Entity<T>,
    capture: impl Fn(&T) -> Capture + 'static,
    handle: impl Fn(&Entity<T>, Drag, Duration, &mut Window, &mut App) + 'static,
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
        handle(&state, drag, event.sample_time, w, cx);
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn presentation_preserves_the_existing_desktop_defaults() {
        let desktop = GlassControlPresentation::default();
        assert_eq!(desktop, GlassControlPresentation::Desktop);
        assert_eq!(desktop.resolve_rows(None).extent(32.), 32.);
        assert_eq!(desktop.resolve_rows(None).extent(24.), 24.);
        assert_eq!(
            desktop.resolve_motion(None),
            crate::GlassTabMotion::Automatic
        );
        assert!(!desktop.enabled(None));
        let touch = GlassControlPresentation::Touch;
        assert_eq!(touch.resolve_rows(None).extent(32.), 44.);
        assert_eq!(touch.resolve_rows(None).extent(24.), 44.);
        assert_eq!(touch.resolve_motion(None), crate::GlassTabMotion::Touch);
        assert!(touch.enabled(None));
    }

    #[test]
    fn explicit_overrides_survive_presentation_changes_in_both_directions() {
        use crate::{GlassRowSize as Row, GlassTabMotion as Motion};
        use GlassControlPresentation::{Desktop, Touch};

        for profile in [Desktop, Touch, Desktop] {
            for size in [Row::Desktop, Row::Touch] {
                assert_eq!(profile.resolve_rows(Some(size)), size);
            }
            for motion in [Motion::Automatic, Motion::Touch, Motion::Pointer] {
                assert_eq!(profile.resolve_motion(Some(motion)), motion);
            }
            assert!(profile.enabled(Some(true)));
            assert!(!profile.enabled(Some(false)));
        }
    }

    #[test]
    fn returning_to_the_original_face_does_not_restore_a_cancelled_press() {
        use gpui::{Bounds, point, px, size};
        let original = Bounds::new(point(px(40.), px(20.)), size(px(80.), px(28.)));
        let mut moved = original;
        moved.origin.y += px(32.);
        let area = PressBounds::default();
        let pending = PendingPress::default();
        assert!(!area.relocated(original, 2., &pending, false));
        pending.remember(Some(2));
        assert!(!area.relocated(original, 2., &pending, false));
        assert_eq!(pending.part(), Some(2));
        assert!(area.relocated(moved, 2., &pending, false));
        assert!(!area.relocated(original, 2., &pending, false));
        assert!(!pending.accepts(true, Some(2)));
        pending.remember(Some(2));
        assert!(pending.accepts(true, Some(2)));
        // Mouse tracking and claimed drags no longer have a pending tap.
        let resized = Bounds::new(original.origin, size(px(70.), px(28.)));
        assert!(area.relocated(resized, 2., &pending, true));
        assert!(!area.relocated(resized, 2., &pending, true));
    }

    #[test]
    fn a_late_wayland_scale_keeps_the_original_target() {
        use gpui::{Bounds, point, px, size};
        // Normalize audio at 1× and 2× on Sway. The 170 × 44 pt
        // enclosing target stays put while the check row snaps by 0.5 pt.
        let row = |y| Bounds::new(point(px(53.), px(y)), size(px(128.), px(21.)));
        let area = PressBounds::default();
        let pending = PendingPress::default();
        for (a, b, first, second) in [(75., 75.5, 1., 2.), (75.5, 75., 2., 1.)] {
            assert!(!area.relocated(row(a), first, &pending, false));
            pending.remember(Some(0));
            assert!(!area.relocated(row(b), second, &pending, false));
            assert!(pending.accepts(true, Some(0)));
        }
        assert!(!area.relocated(row(75.), 1., &pending, false));
        pending.remember(Some(0));
        assert!(!area.relocated(row(75.5), 2., &pending, false));
        assert!(area.relocated(row(76.), 1., &pending, false));
        assert!(!pending.accepts(true, Some(0)));
        assert!(area.relocated(row(75.), 2., &pending, true));
        assert!(area.relocated(row(75.5), 2., &pending, true));

        // A second press without an intervening paint can legitimately
        // negotiate a different 1x box from the last 2x frame.
        assert!(!area.relocated(row(75.), 1., &pending, false));
        pending.remember(Some(0));
        assert!(!area.relocated(row(75.5), 2., &pending, false));
        assert!(pending.accepts(true, Some(0)));
        pending.remember(Some(0));
        assert!(!area.relocated(row(76.), 1., &pending, false));
        assert!(pending.accepts(true, Some(0)));
    }

    #[test]
    fn repeated_scale_changes_cannot_walk_the_pressed_face() {
        use gpui::{Bounds, point, px, size};
        let row = |y| Bounds::new(point(px(53.), px(y)), size(px(128.), px(21.)));
        let area = PressBounds::default();
        let pending = PendingPress::default();
        assert!(!area.relocated(row(75.), 1., &pending, false));
        pending.remember(Some(0));
        assert!(!area.relocated(row(75.5), 2., &pending, false));
        assert!(!area.relocated(row(75.), 1., &pending, false));
        assert!(area.relocated(row(74.5), 2., &pending, false));
        assert!(!pending.accepts(true, Some(0)));
    }

    #[test]
    fn rescaling_does_not_mask_a_moving_edge() {
        use gpui::{Bounds, point, px, size};
        let original = Bounds::new(point(px(20.), px(40.)), size(px(80.), px(28.)));
        let area = PressBounds::default();
        let pending = PendingPress::default();
        for edge in [0, 1, 2, 3] {
            let mut moved = original;
            match edge {
                0 => {
                    moved.origin.x += px(1.);
                    moved.size.width -= px(1.);
                }
                1 => {
                    moved.origin.y += px(1.);
                    moved.size.height -= px(1.);
                }
                2 => moved.size.width += px(1.),
                _ => moved.size.height += px(1.),
            }
            assert!(!area.relocated(original, 1., &pending, false));
            pending.remember(Some(1));
            assert!(area.relocated(moved, 2., &pending, false));
            assert!(!pending.accepts(true, Some(1)));
        }
    }

    #[test]
    fn thumb_and_rail_do_not_share_the_trailing_edge() {
        use gpui::{Bounds, point, px, size};
        let thumb = Bounds::centered_at(point(px(180.), px(100.)), size(px(20.), px(20.)));
        let grip = |x, y| in_bounds(thumb, point(px(x), px(y)));
        assert!(grip(170., 90.));
        assert!(grip(189.5, 109.5));
        assert!(!grip(190., 100.));
        assert!(!grip(180., 110.));
        assert!(!grip(169.5, 100.));
    }

    #[test]
    fn a_promoted_release_cannot_end_a_real_mouse_press() {
        let press = PendingPress::default();
        // A real mouse can take over before a pending tap is promoted.
        press.remember(Some(2));
        press.arm_mouse(false);
        assert!(press.owns_up(false));
        assert!(!press.owns_up(true));
        assert!(!press.accepts(true, Some(2)));
        // A fresh tap owns its own pair. Retiring it revokes the up.
        press.remember(Some(2));
        assert!(press.accepts(true, Some(2)));
        press.arm_mouse(true);
        assert!(press.owns_up(true));
        assert!(!press.owns_up(false));
        assert_eq!(press.part(), None);
        press.cancel();
        assert!(!press.owns_up(true));
    }

    #[test]
    fn a_button_requires_its_own_down_even_when_temporarily_disabled() {
        let mut original = crate::button::DirectAction::new(None);
        original.pending.remember(Some(0));
        // An ordinary button can suspend and resume its own press.
        original.sync(None, false);
        assert!(original.accepts(true));
        assert!(!original.accepts(true));
        original.pending.remember(Some(0));
        original.sync(None, true); // A presented sheet blocks the opener.
        original.sync(None, false);
        assert!(!original.accepts(true));

        let mut replacement = crate::button::DirectAction::new(None);
        assert!(!replacement.accepts(true));
        assert!(replacement.accepts(false)); // Mouse tracking is independent.
    }

    #[test]
    fn acknowledging_an_earlier_toggle_preserves_only_the_new_press() {
        use crate::CheckState::*;
        for start in [Off, Mixed, On] {
            let mut action = crate::button::DirectAction::new(Some(start));
            action.pending.remember(Some(0));
            assert!(action.accepts(true));
            let accepted = Some(start.next_value().into());
            action.pending.remember(Some(0));
            action.sync(accepted, false);
            assert!(action.accepts(true));
            action.sync(Some(start), false);

            // The same change without an outstanding request is external.
            action.pending.remember(Some(0));
            action.sync(accepted, false);
            action.sync(Some(start), false);
            assert!(!action.accepts(true));
            action.pending.remember(Some(0));
            assert!(action.accepts(true));
        }
    }

    #[test]
    fn a_closed_backdrop_can_neither_dismiss_nor_rearm_before_repaint() {
        let session = Backdrop::default();
        let painted = session.clone();
        let down = gpui::point(gpui::px(24.), gpui::px(40.));
        painted.begin(Some(down));
        session.retire();
        assert!(painted.retired());
        assert!(painted.take().is_none());
        painted.begin(Some(down));
        assert!(painted.take().is_none());

        let next = Backdrop::default();
        assert!(next.take().is_none());
        next.begin(Some(down));
        next.begin(None);
        assert!(next.take().is_none());
        next.begin(Some(down));
        assert_eq!(next.take(), Some(down));
        assert!(next.take().is_none());
    }

    #[test]
    fn interrupted_preview_cannot_turn_into_a_tap_on_a_replacement() {
        let original = PendingPress::default();
        original.remember(Some(1));
        original.cancel();
        assert!(!original.accepts(true, Some(1)));
        assert!(!PendingPress::default().accepts(true, None));
        assert!(original.accepts(false, Some(1))); // A real mouse needs no preview.

        // Re-gripping arms exactly one new pair, on the original part.
        original.remember(Some(1));
        assert!(!original.accepts(true, Some(0)));
        assert!(!original.accepts(true, Some(1)));
        original.remember(Some(1));
        assert!(original.accepts(true, Some(1)));
        assert!(!original.accepts(true, Some(1)));

        // The rail and the thumb are both valid origins for the same control.
        for part in [0, usize::MAX] {
            let held = PendingPress::default();
            held.remember(Some(part));
            assert!(held.accepts(true, None));
            assert!(held.part().is_none());
        }
    }

    #[test]
    fn pending_selection_expires_on_acceptance_rejection_and_host_takeover() {
        let mut selection = Selection::new(0);
        let changes: Vec<_> = [1, 1, 0]
            .into_iter()
            .filter(|&i| selection.request(i))
            .collect();
        assert_eq!(changes, [1, 0]);
        assert!(!selection.sync(0, false));
        assert!(selection.request(1));
        assert_eq!(selection.committed, 0);
        assert!(!selection.sync(0, false)); // Rejected, allow retry.
        assert!(selection.request(1));
        assert!(!selection.sync(1, true)); // A second direct drag stays active.
        assert!(selection.sync(0, true)); // Later host edits always win.
        assert!(selection.request(1));
        assert!(selection.sync(2, true)); // Different destination.
        assert_eq!(selection.latest(), 2);
        assert!(selection.request(1));
        assert!(selection.sync(1, false)); // Desktop input still resets.
    }

    #[test]
    fn vertical_exit_uses_the_original_grip_and_the_age_at_first_movement() {
        // At 10 pt of travel the 80 and 100 ms XCTest holds measured about
        // 133 and 167 ms. Both ended far later. Only the former scrolled.
        let ms = Duration::from_millis;
        for (grip, thumb) in [
            (ScrollGrip::Held(0), true),
            (ScrollGrip::Held(0), false),
            (ScrollGrip::Held(1), true),
            (ScrollGrip::Held(2), false),
            (ScrollGrip::Slider, false),
        ] {
            let part = grip.down_part(thumb);
            for t in [0, 80, 133, 149] {
                assert!(!grip.active(Some(part), ms(t)));
            }
            for t in [150, 167, 350, 720] {
                assert!(grip.active(Some(part), ms(t)));
            }
            assert!(!grip.active(None, ms(720)));
        }
    }

    #[test]
    fn original_subtarget_identifies_a_grip_even_after_the_lens_grows() {
        for index in 0..4 {
            let grip = ScrollGrip::Held(index);
            let track = grip.down_part(false);
            let thumb = grip.down_part(true);
            assert_eq!(thumb, index);
            assert_ne!(track, thumb);
            for part in [track, thumb] {
                assert!(grip.active(Some(part), SCROLL_HOLD));
                assert!(!ScrollGrip::Held(index + 1).active(Some(part), SCROLL_HOLD));
            }
        }
    }

    #[test]
    fn slider_thumb_alone_can_immediately_reserve_the_vertical_axis() {
        use gpui::{Bounds, point, px, size};
        let grip = ScrollGrip::Slider;
        let center = point(px(136.), px(13.));
        let rest = Bounds::centered_at(center, size(px(20.), px(16.)));
        let held = Bounds::centered_at(center, size(px(27.), px(22.)));
        let down = |p| Some(grip.down_part(rest.contains(&p)));
        assert!(grip.active(down(center), Duration::ZERO));
        for offset in [-12., 12.] {
            let rail = center + point(px(offset), px(0.));
            assert!(held.contains(&rail));
            assert!(!grip.active(down(rail), Duration::from_millis(133)));
            assert!(grip.active(down(rail), Duration::from_millis(167)));
        }
    }
}

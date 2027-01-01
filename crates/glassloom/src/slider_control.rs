//! A controlled horizontal slider. The lens changes shape independently of the hit area.
mod momentum;
mod pickup;

use crate::{
    GlassSliderThumb, GlassSurface, GlassValueRange, focus,
    pair_motion::reduced_motion,
    value_range::{Adjust, Input},
};
use gpui::{
    App, Bounds, Context, ElementId, FocusHandle, Hsla, KeyDownEvent, MouseButton, MouseDownEvent,
    MouseMoveEvent, MouseUpEvent, Pixels, SharedString, Window, WindowAppearance, canvas, div,
    fill, point, prelude::*, px, rgb, rgba, size,
};
use std::{
    cell::Cell,
    rc::Rc,
    time::{Duration, Instant},
};

type Change = Rc<dyn Fn(f64, &mut Window, &mut App)>;
type Editing = Rc<dyn Fn(bool, &mut Window, &mut App)>;

impl GlassValueRange {
    fn at(self, bounds: Bounds<Pixels>, x: Pixels) -> f64 {
        let rail = Rail::new(bounds);
        let fraction = (x - rail.start) / rail.travel;
        self.snap(self.min + f64::from(fraction.clamp(0., 1.)) * self.span())
    }
}

// Keep pointer mapping, tracking, the cap and the tick marks in one
// coordinate system. Lifting the cap never changes the available travel.
struct Rail {
    start: Pixels,
    travel: Pixels,
    overhang: Pixels,
    tick_padding: Pixels,
}

impl Rail {
    fn new(bounds: Bounds<Pixels>) -> Self {
        // SwiftUI 27 on Mac paints edge to edge. The resting 20 pt cap
        // stays inside the control, even on a continuous slider. Keep the
        // existing spacing on hosts with different recorded geometry.
        let flush = cfg!(target_os = "macos") && !crate::control_style::macos_26();
        let inset = px(if flush { 10. } else { 15. });
        Self {
            start: bounds.left() + inset,
            travel: (bounds.size.width - inset * 2.).max(px(1.)),
            overhang: if flush { inset } else { px(0.) },
            tick_padding: px(if flush { 0. } else { 1. }),
        }
    }

    fn center(&self, fraction: f32) -> Pixels {
        self.start + self.travel * fraction.clamp(0., 1.)
    }
}

// The active rail changes on contact, independently of the spring, value
// and thumb position. SwiftUI 26.7.3 keeps the unfilled rail unchanged.
fn rail_accent(base: Hsla, dark: bool, pressed: bool) -> Hsla {
    if !pressed {
        return base;
    }
    let mut color = gpui::Rgba::from(base);
    let target = if dark { 1. } else { 0. };
    for channel in [&mut color.r, &mut color.g, &mut color.b] {
        *channel += (target - *channel) * 0.096;
    }
    color.into()
}

// The dots follow the stops, including both ends of a non-divisible
// range. Reject dense or unrepresentably large counts before iterating.
fn tick_positions(scale: GlassValueRange, length: Pixels) -> impl Iterator<Item = Pixels> {
    let step = scale.step_size().unwrap_or(0.);
    let intervals = if step > 0. { scale.intervals(step) } else { 0. };
    let fits = intervals > 0. && intervals <= f64::from(f32::from(length)) / 5.;
    let count = if fits { intervals as u32 + 1 } else { 0 };
    (0..count).filter_map(move |i| {
        if i + 1 == count {
            return Some(length);
        }
        let at = length * ((f64::from(i) * step / scale.span()) as f32);
        (length - at >= px(4.)).then_some(at)
    })
}

// A short visual response to a continuous edit. Store fractions so a resize
// scales both ends together. The app and accessibility always get the real value.
#[derive(Clone, Copy)]
struct Follow {
    from: f32,
    to: f32,
    moved: Instant,
}

impl Follow {
    // Retarget from the presentation at the input time, even when the
    // previous edit has not reached a display callback yet.
    fn retarget(
        previous: Option<Self>,
        from: f32,
        to: f32,
        length: Pixels,
        moved: Instant,
    ) -> Self {
        let from = previous.map_or(from, |tracking| {
            (tracking.offset(length * from, length, moved) / length).clamp(0., 1.)
        });
        Self { from, to, moved }
    }

    fn offset(self, target: Pixels, length: Pixels, now: Instant) -> Pixels {
        // Ignore a host correction larger than the rounding of a rendered pixel.
        if (target - length * self.to).abs() > px(0.5) {
            return target;
        }
        let age = now.saturating_duration_since(self.moved).as_secs_f32();
        if age >= 0.04 {
            return target;
        }
        // Native moves show about 60% of a step on the first frame. Bound
        // the initial gap before decay so a large jump also settles quickly.
        let gap = ((length * self.from - target) * 0.42).clamp(px(-6.), px(6.));
        target + gap * (-age / 0.010).exp()
    }
}

struct TouchEdit {
    original: f64,
    restore: Change,
    scrub: Option<Box<Scrub>>,
}

// Only a thumb grip with an opt-in behavior needs this state. Capture the
// pickup profile once so a window size-class change cannot remap a drag.
struct Scrub {
    pickup: Option<pickup::Pickup>,
    tracker: Option<momentum::Tracker>,
}

fn points(x: Pixels) -> f64 {
    f64::from(f32::from(x))
}

impl TouchEdit {
    // Only undo a preview still owned by this gesture. In particular a
    // corrected host value must survive a layout change in the same frame.
    fn rollback(self, value: &mut f64, last: Option<f64>) -> Option<(Change, f64)> {
        if *value == self.original || last != Some(*value) {
            return None;
        }
        *value = self.original;
        Some((self.restore, self.original))
    }

    fn position(
        &mut self,
        scale: GlassValueRange,
        bounds: Bounds<Pixels>,
        x: Pixels,
        at: Option<Duration>,
    ) -> f64 {
        let Some(scrub) = &mut self.scrub else {
            return scale.at(bounds, x);
        };
        let next = if let Some(pickup) = &mut scrub.pickup {
            let f = match at {
                Some(at) => pickup.position(points(x), at),
                None => pickup.lift(points(x)),
            };
            if f == (self.original - scale.min) / scale.span() {
                self.original
            } else if f >= 1. {
                scale.max
            } else {
                scale.snap(scale.min + f * scale.span())
            }
        } else {
            scale.at(bounds, x)
        };
        if let (Some(tracker), Some(at)) = (&mut scrub.tracker, at) {
            tracker.record(points(x), (next - scale.min) / scale.span(), at);
        }
        next
    }
}

// Allocate only for a moving release. A queued callback holds a weak reference
// to this specific flight so it cannot move a later grip on the same slider.
struct Coast {
    original: f64,
    flight: momentum::Flight,
    start: Instant,
    lift: f64,
    due: Cell<bool>,
}

impl Coast {
    fn request_sample(self: &Rc<Self>, owner: gpui::EntityId, w: &Window) {
        // GPUI runs these callbacks before dirty views render. A host may
        // already have reset the binding, disabled or removed the control.
        // Invalidate only. The next paint checks ownership and geometry.
        let pending = Rc::downgrade(self);
        w.on_next_frame(move |_, cx| {
            if let Some(coast) = pending.upgrade() {
                coast.due.set(true);
                cx.notify(owner);
            }
        });
    }
}

fn mouse_edit(thumb: &GlassSliderThumb, touch: Option<&TouchEdit>) -> bool {
    thumb.is_pressed() && touch.is_none()
}

// A render can change or remove the listener while a drag is active.
// Pair the end with the listener that received the begin. Only a live,
// observed edit needs a subscription for removal from the window.
#[derive(Default)]
struct EditObserver {
    next: Option<Editing>,
    active: Option<(Editing, gpui::Subscription)>,
}

impl EditObserver {
    fn begin(&mut self, on_remove: impl FnOnce() -> gpui::Subscription) -> Option<&Editing> {
        let owner = self.next.clone()?;
        let (owner, _) = self.active.insert((owner, on_remove()));
        Some(owner)
    }

    fn finish(&mut self) -> Option<Editing> {
        self.active.take().map(|(owner, _)| owner)
    }
}

struct State {
    follow: Option<Follow>,
    focus: FocusHandle,
    press_focus: focus::PressFocus,
    pointer_focus: bool,
    thumb: GlassSliderThumb,
    bounds: Bounds<Pixels>,
    scale: GlassValueRange,
    last_pointer_value: Option<f64>,
    value: f64,
    editing: EditObserver,
    pending: crate::touch::PendingPress,
    touch: Option<TouchEdit>,
    coast: Option<Rc<Coast>>,
}

impl State {
    fn fraction(&self) -> f64 {
        (self.value - self.scale.min) / self.scale.span()
    }

    fn stop_coast(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        if self.coast.take().is_some() {
            if let Some(edit) = self.editing.finish() {
                edit(false, w, cx);
            }
            cx.notify();
        }
    }

    fn sample_coast(
        owner: &gpui::Entity<Self>,
        bounds: Bounds<Pixels>,
        now: Instant,
        adjust: &Adjust,
        w: &mut Window,
        cx: &mut App,
    ) -> Option<f64> {
        let s = owner.read(cx);
        let coast = s.coast.as_ref()?;
        if s.bounds != bounds || !coast.due.replace(false) {
            return None;
        }
        let (fraction, done) = coast.flight.sample(now.duration_since(coast.start));
        let scale = s.scale;
        let value = if done && fraction == (coast.lift - scale.min) / scale.span() {
            // Recoil returns the exact binding, including on non-unit ranges.
            coast.lift
        } else if fraction >= 1. {
            scale.max
        } else {
            scale.snap(scale.min + fraction * scale.span())
        };
        if !done {
            coast.request_sample(owner.entity_id(), w);
        }

        // Show the sample in this frame, then send the same value through
        // the current host listener outside paint. A new grip invalidates
        // both outstanding callbacks even if it uses the same slider ID.
        let pending = Rc::downgrade(coast);
        let state = owner.downgrade();
        let publish = adjust.clone();
        w.defer(cx, move |w, cx| {
            let (Some(coast), Some(state)) = (pending.upgrade(), state.upgrade()) else {
                return;
            };
            publish(Input::Pointer(value), w, cx);
            if done {
                state.update(cx, |s, cx| {
                    if s.coast
                        .as_ref()
                        .is_some_and(|active| Rc::ptr_eq(active, &coast))
                    {
                        s.stop_coast(w, cx);
                    }
                });
            }
        });
        Some(value)
    }

    fn transferred(&self, w: &Window) -> bool {
        self.press_focus.transferred(&self.focus, w)
    }

    fn keep_mouse_on_blur(&self, w: &Window) -> bool {
        // A tap elsewhere can move focus without releasing a physical
        // mouse. Its own up, deactivation or a lost button still ends it.
        w.last_input_was_touch() && mouse_edit(&self.thumb, self.touch.as_ref())
    }

    fn begin_edit(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        // A press can take focus and lose it again before the first paint.
        self.press_focus.update(self.focus.is_focused(w));
        self.stop_coast(w, cx);
        self.pending.cancel();
        self.follow = None;
        self.last_pointer_value = None;
        let observer = self.editing.begin(|| {
            cx.on_release_in(w, |s, w, cx| {
                // Removal ends observation. The absent control can no
                // longer verify ownership of a touch preview to undo it.
                if let Some(edit) = s.editing.finish() {
                    edit(false, w, cx);
                }
            })
        });
        if let Some(edit) = observer {
            edit(true, w, cx);
        }
        cx.notify();
    }

    fn rollback(&mut self) -> Option<(Change, f64)> {
        self.touch
            .take()?
            .rollback(&mut self.value, self.last_pointer_value)
    }

    fn relocate(&mut self, bounds: Bounds<Pixels>, w: &mut Window, cx: &mut Context<Self>) -> bool {
        self.bounds = bounds;
        self.pending.cancel();
        if !self.thumb.is_pressed() && !self.thumb.previewing_touch() && self.coast.is_none() {
            return false;
        }
        // Layout is first known during paint. Disarm and lower the cap in
        // this frame. Defer only the host callbacks, never a future grip.
        self.thumb = GlassSliderThumb::default();
        self.coast = None;
        self.follow = None;
        let rollback = self.rollback();
        let edit = self.editing.finish();
        if rollback.is_some() || edit.is_some() {
            w.defer(cx, move |w, cx| {
                if let Some((restore, value)) = rollback {
                    restore(value, w, cx);
                }
                if let Some(edit) = edit {
                    edit(false, w, cx);
                }
            });
        }
        true
    }

    fn end(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        self.stop_coast(w, cx);
        self.pending.cancel();
        if self.thumb.is_pressed() {
            self.follow = None;
            self.thumb.release();
            // A successful release clears the touch before ending the edit.
            // Interruptions undo only the preview still owned by this gesture.
            if let Some((restore, value)) = self.rollback() {
                restore(value, w, cx);
            }
            cx.notify();
            if let Some(edit) = self.editing.finish() {
                edit(false, w, cx);
            }
        }
    }
}

/// A horizontal slider with a host-owned value. Give each slider a stable ID.
/// The range must be finite and increasing. Pointer edits are continuous unless
/// a step is supplied. The host should publish each requested value and redraw.
/// On macOS, drag edits also wake the window's display queue automatically.
#[derive(IntoElement)]
pub struct GlassSlider {
    id: ElementId,
    label: SharedString,
    scale: GlassValueRange,
    value: f64,
    change: Change,
    editing: Option<Editing>,
    focus: Option<FocusHandle>,
    disabled: bool,
    ticks: bool,
    smooth_tracking: bool,
    touch_momentum: bool,
    touch_pickup: Option<bool>,
    strength: f32,
    opaque: bool,
    reduce_motion: bool,
    accent: Option<Hsla>,
    track: Option<Hsla>,
}

impl GlassSlider {
    /// Horizontal center of the settled thumb in the control's bounds.
    /// Pass the value range's normalized fraction. This excludes transient
    /// tracking lag, so a pointer can target a stop even during animation.
    pub fn thumb_center(bounds: Bounds<Pixels>, fraction: f32) -> Pixels {
        Rail::new(bounds).center(fraction)
    }

    /// Use this control's accessible name as the visible form label too.
    pub fn labeled(self) -> crate::GlassLabeledContent {
        crate::GlassLabeledContent::new(self.label.clone(), self).centered()
    }

    pub fn new(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        range: impl Into<GlassValueRange>,
        value: f64,
        on_change: impl Fn(f64, &mut Window, &mut App) + 'static,
    ) -> Self {
        Self {
            id: id.into(),
            label: label.into(),
            scale: range.into(),
            value,
            change: Rc::new(on_change),
            editing: None,
            focus: None,
            disabled: false,
            ticks: cfg!(target_os = "macos"),
            smooth_tracking: false,
            touch_momentum: false,
            touch_pickup: None,
            strength: 0.,
            opaque: false,
            reduce_motion: false,
            accent: None,
            track: None,
        }
    }
    /// Snap to multiples of a positive step measured from the lower limit.
    pub fn step(mut self, step: f64) -> Self {
        self.scale = self.scale.step(step);
        self
    }
    /// Show tick marks below stepped values when there is space for them.
    /// On macOS the system style shows them by default.
    pub fn ticks(mut self, show: bool) -> Self {
        self.ticks = show;
        self
    }
    /// Notify the host on pointer down and once on release or interruption.
    /// With touch momentum the edit stays open until the coast finishes or
    /// another interaction takes over.
    /// The listener that receives the start also receives the end, including
    /// when the slider is removed from a still-open window. Replacing the
    /// listener during a drag affects the next edit.
    /// Moving or resizing the track cancels a touch preview and keeps the
    /// last live mouse value. A key or accessibility action takes over from
    /// the displayed value, even when it is already at an end stop.
    pub fn on_editing_change(mut self, f: impl Fn(bool, &mut Window, &mut App) + 'static) -> Self {
        self.editing = Some(Rc::new(f));
        self
    }
    pub fn disabled(mut self, disabled: bool) -> Self {
        self.disabled = disabled;
        self
    }
    pub fn track_focus(mut self, focus: &FocusHandle) -> Self {
        self.focus = Some(focus.clone());
        self
    }
    pub fn strength(mut self, value: f32) -> Self {
        self.strength = value;
        self
    }
    pub fn opaque(mut self, opaque: bool) -> Self {
        self.opaque = opaque;
        self
    }
    pub fn reduce_motion(mut self, reduce: bool) -> Self {
        self.reduce_motion = reduce;
        self
    }
    /// Ease the thumb and track together during a pointer drag. A stepped slider
    /// still publishes each snapped value immediately. The visual response runs
    /// on desktop frame callbacks. Reduce Motion uses direct tracking.
    pub fn smooth_tracking(mut self, enabled: bool) -> Self {
        self.smooth_tracking = enabled;
        self
    }
    /// Start a continuous thumb drag relative to the value at touch-down.
    ///
    /// Small finger movements take up the grip before the value changes.
    /// Wider windows can absorb one additional outward sample. Once engaged,
    /// the value eases through the original grip on a reversal. Independent
    /// of [touch momentum](Self::touch_momentum) and visual smoothing.
    /// Rail presses, mouse input and stepped ranges keep direct tracking.
    /// Set false to keep direct pickup under the touch presentation.
    pub fn touch_pickup(mut self, enabled: bool) -> Self {
        self.touch_pickup = Some(enabled);
        self
    }
    /// Continue a continuous slider's value after a direct thumb drag lifts.
    ///
    /// Opt in for scrubbing where a small glide is useful. The default is
    /// precise release. Stepped ranges, mouse and keyboard edits, and Reduce
    /// Motion keep precise release. A new grip starts at the current value.
    /// Publish each requested value unchanged. A host correction, resize,
    /// deactivation or interruption ends any remaining travel. Escape
    /// during the glide restores the value from before the drag.
    pub fn touch_momentum(mut self, enabled: bool) -> Self {
        self.touch_momentum = enabled;
        self
    }
    pub fn accent(mut self, color: impl Into<Hsla>) -> Self {
        self.accent = Some(color.into());
        self
    }
    pub fn track_color(mut self, color: impl Into<Hsla>) -> Self {
        self.track = Some(color.into());
        self
    }
}

impl RenderOnce for GlassSlider {
    fn render(mut self, window: &mut Window, cx: &mut App) -> impl IntoElement {
        self.opaque |= crate::reduced_transparency(window);
        let scale = self.scale;
        let value = scale.snap(self.value);
        let disabled = self.disabled;
        let state = window.use_keyed_state(self.id.clone(), cx, |w, cx| {
            let focus = self
                .focus
                .unwrap_or_else(|| cx.focus_handle())
                .tab_stop(true);
            cx.on_blur(&focus, w, |s: &mut State, w, cx| {
                s.pointer_focus = false;
                if !s.keep_mouse_on_blur(w) {
                    s.end(w, cx);
                }
            })
            .detach();
            cx.observe_window_activation(w, |s: &mut State, w, cx| {
                if !w.is_window_active() {
                    s.end(w, cx);
                }
            })
            .detach();
            State {
                follow: None,
                focus,
                press_focus: Default::default(),
                pointer_focus: false,
                thumb: Default::default(),
                bounds: Default::default(),
                scale,
                last_pointer_value: None,
                value,
                editing: EditObserver::default(),
                pending: Default::default(),
                touch: None,
                coast: None,
            }
        });
        let focus = state.read(cx).focus.clone();
        if disabled {
            crate::focus::leave_disabled(&focus, window, cx);
        }
        let reduced = self.reduce_motion || reduced_motion(cx);
        let smooth = self.smooth_tracking && !reduced && !disabled;
        let pickup = scale.step_size().is_none()
            && crate::GlassControlPresentation::current(cx).enabled(self.touch_pickup);
        let momentum = self.touch_momentum && !reduced && !disabled && scale.step_size().is_none();
        let preview = window
            .touch_preview_started_at(state.entity_id())
            .filter(|_| !disabled);
        let focused = !disabled && focus.is_focused(window) && window.is_window_active();
        let (thumb, follow, interrupted) = state.update(cx, |s, cx| {
            // GPUI delivers blur after paint. Retire the contact tint and
            // pending grip now, but let blur publish any rollback outside paint.
            let interrupted = s.press_focus.update(focused) && !s.keep_mouse_on_blur(window);
            // A new range or a different stop supersedes a pointer edit.
            // Continuous mouse tracking allows a host to round each request.
            let replaced = s.scale != scale
                || (s.value != value && (s.touch.is_some() || scale.step_size().is_some()));
            if disabled || replaced || interrupted || s.value != value {
                s.pending.cancel();
            }
            if !momentum && let Some(scrub) = s.touch.as_mut().and_then(|t| t.scrub.as_mut()) {
                scrub.tracker = None;
            }
            if s.coast.is_some() && (!momentum || replaced || s.value != value || preview.is_some())
            {
                s.coast = None;
                if let Some(edit) = s.editing.finish() {
                    window.defer(cx, move |w, cx| edit(false, w, cx));
                }
            }
            if disabled || replaced {
                // A stationary preview has no editing observer yet, but its
                // raised lens is just as stale as a captured drag.
                s.touch = None;
                s.follow = None;
                s.thumb = GlassSliderThumb::default();
                if let Some(edit) = s.editing.finish() {
                    window.defer(cx, move |w, cx| edit(false, w, cx));
                }
            } else if let Some(at) = preview.filter(|_| s.pending.part().is_some()) {
                s.thumb.preview_touch(true, at);
            } else if s.thumb.previewing_touch() {
                s.thumb.preview_touch(false, Instant::now());
            }
            if reduced {
                s.thumb.settle_motion();
            }
            if !smooth {
                s.follow = None;
            }
            s.scale = scale;
            s.value = value;
            s.editing.next = self.editing;
            (s.thumb, s.follow, interrupted)
        });
        let show_ring = focused && !state.read(cx).pointer_focus;
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let version = crate::control_style::macos_version();
        let mac26 = matches!(version, Some((26, _))) && crate::button::standard_contrast(window);
        let contact = !disabled && !interrupted && (thumb.is_pressed() || thumb.previewing_touch());
        let system_disabled = disabled && self.accent.is_none() && self.track.is_none();
        let muted = system_disabled && mac26;
        // At standard contrast SwiftUI 27 keeps a white cap and draws the
        // disabled value with neutral ink over the unfilled rail.
        let neutral = system_disabled
            && matches!(version, Some((27, _)))
            && !self.opaque
            && crate::button::standard_contrast(window);
        let opacity = if disabled && !muted && !neutral {
            0.42
        } else {
            1.
        };
        let track = self.track.unwrap_or_else(|| {
            rgba(match (mac26, dark, muted) {
                (true, true, true) => 0xffffff1f,
                (true, false, true) => 0x0000001f,
                (true, true, false) => 0xffffff1a,
                (true, false, false) => 0x0000001a,
                (false, true, _) if neutral => 0xffffff19,
                (false, false, _) if neutral => 0x00000019,
                (false, true, _) => 0xffffff38,
                (false, false, _) => 0x00000024,
            })
            .into()
        });
        let accent = self.accent.unwrap_or_else(|| {
            if neutral {
                rgba(if dark { 0xffffff0d } else { 0xffffff20 }).into()
            } else if mac26 {
                crate::control_style::selection(dark)
            } else {
                rgb(if dark { 0x0a84ff } else { 0x007aff }).into()
            }
        });
        let white = if mac26 && dark { 0.85 } else { 1. };
        let fixed_thumb = mac26 && reduced && self.opaque;
        let touch_change = self.change.clone();
        let change = self.change.clone();
        let target = state.downgrade();
        let adjust: Adjust = Rc::new(move |input, w, cx| {
            if disabled {
                return;
            }
            // Repeated keys can arrive before the host renders again.
            let Some(target) = target.upgrade() else {
                return;
            };
            let next = target.update(cx, |s, cx| {
                // Keys and assistive actions take over from the displayed
                // value, even at an end stop. A late pointer release must
                // neither remap that value nor restore an old touch preview.
                if matches!(input, Input::Key(_) | Input::Set(_)) {
                    s.touch = None;
                    s.end(w, cx);
                }
                let next = input.resolve(scale, s.value, &mut s.last_pointer_value)?;
                s.follow = None;
                s.value = next;
                cx.notify();
                Some(next)
            });
            if let Some(next) = next {
                change(next, w, cx);
            }
        });
        // Resolve the lens and binding in one entity update. A duplicate
        // touch still carries a clock sample for pickup and release velocity.
        let drag = move |owner: &gpui::Entity<State>,
                         x: Pixels,
                         time: Option<Duration>,
                         w: &mut Window,
                         cx: &mut App| {
            let next = owner.update(cx, |s, cx| {
                let value = match time {
                    Some(at) => s.touch.as_mut()?.position(scale, s.bounds, x, Some(at)),
                    None => scale.at(s.bounds, x),
                };
                let next = Input::Pointer(value).resolve(scale, s.value, &mut s.last_pointer_value);
                if s.thumb.track_drag(x, reduced) || next.is_some() {
                    cx.notify();
                }
                let next = next?;
                s.follow = smooth.then(|| {
                    Follow::retarget(
                        s.follow,
                        scale.fraction(s.value),
                        scale.fraction(next),
                        Rail::new(s.bounds).travel,
                        Instant::now(),
                    )
                });
                s.value = next;
                Some(next)
            });
            if let Some(next) = next {
                (self.change)(next, w, cx);
                if smooth {
                    // The visual response uses the same curve whether or
                    // not this window accepts an early frame.
                    crate::frame::request_tracking_frame(w);
                } else {
                    // The binding has been published. Merge with any wake
                    // requested by the host during the same edit.
                    crate::request_glass_frame(w);
                }
            }
        };
        let tracking = state.clone();
        let publish = adjust.clone();
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let peer_spec = (self.label, focus.clone(), adjust.clone());
        let touch_focus = focus.clone();
        let face = canvas(
            |_bounds, _window, _| _window.insert_hitbox(_bounds, gpui::HitboxBehavior::Normal),
            move |bounds: Bounds<Pixels>, _hitbox, w, _cx| {
                let rail = Rail::new(bounds);
                let length = rail.travel;
                let x = rail.start;
                let y = bounds.center().y;
                let now = Instant::now();
                let detached = tracking.read(_cx).bounds != bounds
                    && tracking.update(_cx, |s, cx| s.relocate(bounds, w, cx));
                let contact = contact && !detached;
                let accent = rail_accent(accent, dark, contact);
                let displayed = if momentum {
                    State::sample_coast(&tracking, bounds, now, &publish, w, _cx).unwrap_or(value)
                } else {
                    value
                };
                let target = length * scale.fraction(displayed);
                let offset = follow
                    .filter(|_| !detached)
                    .map_or(target, |f| f.offset(target, length, now));
                let (frame, animating) = if fixed_thumb || detached {
                    (crate::GlassSliderThumbFrame::REST, false)
                } else {
                    thumb.geometry(now, reduced)
                };
                if animating || offset != target {
                    w.request_animation_frame();
                }
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                if !disabled && !reduced && !self.opaque && !contact && !animating {
                    w.prepare_interactive_glass(bounds);
                }
                if show_ring && !w.last_input_was_touch() {
                    w.paint_quad(
                        gpui::outline(bounds, rgba(0x2484ff98), Default::default())
                            .corner_radii(px(7.))
                            .border_widths(px(2.)),
                    );
                }
                let filled = if muted {
                    px(0.)
                } else {
                    rail.overhang + offset
                };
                for (width, color) in [(length + rail.overhang * 2., track), (filled, accent)] {
                    if width > px(0.) {
                        w.paint_quad(
                            fill(
                                Bounds::new(
                                    point(x - rail.overhang, y - px(3.)),
                                    size(width, px(6.)),
                                ),
                                color.opacity(opacity),
                            )
                            .corner_radii(px(3.)),
                        );
                    }
                }
                if self.ticks {
                    let mark = Hsla::from(rgb(if dark { 0xffffff } else { 0 }))
                        .opacity(if disabled { 0.075 } else { 0.20 });
                    let scale_factor = w.scale_factor();
                    for at in tick_positions(scale, length + rail.tick_padding * 2.) {
                        let left = x + at - rail.tick_padding - px(1.);
                        let left = (left * scale_factor).round() / scale_factor;
                        w.paint_quad(
                            fill(
                                Bounds::new(point(left, y + px(6.)), size(px(2.), px(2.))),
                                mark,
                            )
                            .corner_radii(px(1.)),
                        );
                    }
                }
                let profile = crate::GlassCalibration::for_window(w, _cx);
                let center = point(x + offset, y);
                let cap = Bounds::centered_at(center, frame.size(profile));
                frame.paint(
                    center,
                    Hsla::from(rgb(0xffffff)).opacity(white * opacity),
                    GlassSurface::at_strength(self.strength, px(16.)).opaque(self.opaque),
                    w,
                    profile,
                );
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                {
                    let (label, focus, action) = peer_spec;
                    let peer = w.use_keyed_state("glass-slider-ax", _cx, |w, cx| {
                        crate::slider_access::Peer::new(w, cx, focus, action.clone())
                    });
                    peer.update(_cx, |peer, _| {
                        if let Some(peer) = peer {
                            peer.update(
                                &label,
                                bounds.intersect(&w.content_mask().bounds),
                                scale,
                                displayed,
                                !disabled,
                                focused,
                                action,
                            );
                        }
                    });
                }
                if !disabled {
                    {
                        use crate::touch::{self, Capture, Drag};
                        let update = publish;
                        let touch_drag = drag.clone();
                        // A vertical exit belongs to the thumb immediately,
                        // or to the rail after a hold. Neither starts an edit.
                        touch::ScrollGrip::Slider.on_thumb(
                            w,
                            tracking.clone(),
                            |s| (&s.pending, mouse_edit(&s.thumb, s.touch.as_ref())),
                            (_hitbox.clone(), cap),
                            |_, _| {}, // Continuous pickup keeps the binding and contact origins.
                            |_, _| {},
                        );
                        touch::on_drag_timed(
                            w,
                            gpui::Axis::Horizontal,
                            [_hitbox],
                            tracking.clone(),
                            |s| {
                                if s.touch.is_some() {
                                    Capture::Tracking
                                } else if s.thumb.is_pressed() || s.pending.part().is_none() {
                                    Capture::Blocked
                                } else {
                                    Capture::Available
                                }
                            },
                            move |pressed, drag, time, w, cx| match drag {
                                // Do not re-focus on a late claim, publish another
                                // drag sample or start momentum after a transfer.
                                _ if pressed.read(cx).transferred(w) => {
                                    pressed.update(cx, |s, cx| s.end(w, cx));
                                }
                                Drag::Start { origin, at: x } => {
                                    let now = Instant::now();
                                    let down = w
                                        .touch_preview_started_at(pressed.entity_id())
                                        .unwrap_or(now);
                                    focus::focus(&touch_focus, w, cx);
                                    let next = pressed.update(cx, |s, cx| {
                                        s.thumb.claim_drag(origin, down, x, now);
                                        let grip = touch::ScrollGrip::Slider
                                            .began_on_thumb(s.pending.part());
                                        let scrub = (grip && (momentum || pickup)).then(|| {
                                            let from = s.fraction();
                                            let down = points(origin);
                                            Box::new(Scrub {
                                                pickup: pickup.then(|| {
                                                    let size = w.viewport_size();
                                                    pickup::Pickup::new(
                                                        down,
                                                        from,
                                                        points(rail.start),
                                                        points(length),
                                                        pickup::wide_layout(
                                                            points(size.width),
                                                            points(size.height),
                                                        ),
                                                    )
                                                }),
                                                tracker: momentum
                                                    .then(|| momentum::Tracker::new(down, from)),
                                            })
                                        });
                                        let mut edit = TouchEdit {
                                            original: s.value,
                                            restore: touch_change.clone(),
                                            scrub,
                                        };
                                        let next = edit.position(scale, bounds, x, Some(time));
                                        s.touch = Some(edit);
                                        s.begin_edit(w, cx);
                                        next
                                    });
                                    update(Input::Pointer(next), w, cx);
                                }
                                Drag::Move(x) => touch_drag(pressed, x, Some(time), w, cx),
                                Drag::End(x) => {
                                    let next = pressed.update(cx, |s, _| {
                                        Some(s.touch.as_mut()?.position(scale, bounds, x, None))
                                    });
                                    let Some(next) = next else {
                                        return;
                                    };
                                    update(Input::Pointer(next), w, cx);
                                    pressed.update(cx, |s, cx| {
                                        if let Some(touch) = s.touch.take()
                                            && s.value != touch.original
                                            && let Some(scrub) = touch.scrub
                                            && scrub.pickup.as_ref().is_none_or(|p| p.engaged())
                                            && let Some(tracker) = scrub.tracker
                                            && let Some(flight) = tracker.release(
                                                f64::from(f32::from(x)),
                                                s.fraction(),
                                                f64::from(f32::from(length)),
                                                time,
                                            )
                                        {
                                            let start = Instant::now();
                                            s.follow = None;
                                            s.thumb.release_at(start);
                                            let coast = Rc::new(Coast {
                                                original: touch.original,
                                                start,
                                                flight,
                                                lift: s.value,
                                                due: Cell::new(false),
                                            });
                                            coast.request_sample(cx.entity_id(), w);
                                            s.coast = Some(coast);
                                            cx.notify();
                                            return;
                                        }
                                        s.end(w, cx);
                                    });
                                }
                                Drag::Cancel => pressed.update(cx, |s, cx| s.end(w, cx)),
                            },
                        );
                    }
                    // A new left press anywhere supersedes a lost mouse-up.
                    // End the old edit before the new target handles the down.
                    let previous = tracking.clone();
                    w.on_mouse_event(move |e: &MouseDownEvent, phase, w, cx| {
                        if !phase.capture() || e.button != MouseButton::Left {
                            return;
                        }
                        let s = previous.read(cx);
                        if s.coast.is_some() {
                            previous.update(cx, |s, cx| s.stop_coast(w, cx));
                        } else if !w.is_touch_tap() && mouse_edit(&s.thumb, s.touch.as_ref()) {
                            previous.update(cx, |s, cx| s.end(w, cx));
                        }
                    });
                    w.on_mouse_event(move |e: &MouseMoveEvent, phase, w, cx| {
                        if !phase.capture() {
                            return;
                        }
                        let s = tracking.read(cx);
                        if !mouse_edit(&s.thumb, s.touch.as_ref()) {
                            return;
                        }
                        if e.pressed_button != Some(MouseButton::Left) || s.transferred(w) {
                            tracking.update(cx, |s, cx| s.end(w, cx));
                            return;
                        }
                        // Lost buttons and focus transfers above must still end
                        // the edit, even when only the vertical coordinate changed.
                        if !s.thumb.pointer_at(e.position.x) {
                            drag(&tracking, e.position.x, None, w, cx);
                        }
                    });
                }
            },
        )
        .size_full();
        let control = div()
            .id(self.id)
            .w_full()
            .min_w(px(32.))
            .h(px(26.))
            .child(face)
            .when(disabled, |el| {
                // Do not let a click on an unavailable input move keyboard focus
                // to the nearest focusable ancestor.
                el.on_mouse_down(MouseButton::Left, |_, w, _| w.prevent_default())
            });
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let control = {
            use crate::windows_access::{NumericRange, Role};
            let range = NumericRange {
                role: Role::Slider,
                orientation: gpui::windows_accesskit::Orientation::Horizontal,
                min: scale.min,
                max: scale.max,
                value,
                step: scale.increment(),
                disabled,
            };
            let set = adjust.clone();
            control
                .relative()
                .child(range.element(&self.label, &focus, move |n, w, cx| {
                    set(Input::Set(n), w, cx)
                }))
        };
        #[cfg(gpui_accesskit)]
        let control = control
            .role(gpui::Role::Slider)
            .aria_label(self.label)
            .aria_disabled(disabled)
            .aria_orientation(gpui::Orientation::Horizontal)
            .aria_min_numeric_value(scale.min)
            .aria_max_numeric_value(scale.max)
            .aria_numeric_value(value)
            .aria_numeric_value_step(scale.increment())
            .when(!disabled, |el| {
                let inc = adjust.clone();
                let dec = adjust.clone();
                let set = adjust.clone();
                el.on_a11y_action(gpui::AccessibleAction::Increment, move |_, w, cx| {
                    inc(Input::Key("up"), w, cx)
                })
                .on_a11y_action(gpui::AccessibleAction::Decrement, move |_, w, cx| {
                    dec(Input::Key("down"), w, cx)
                })
                .on_a11y_action(
                    gpui::AccessibleAction::SetValue,
                    move |data, w, cx| {
                        if let Some(gpui::accesskit::ActionData::NumericValue(value)) = data
                            && value.is_finite()
                        {
                            set(Input::Set(*value), w, cx);
                        }
                    },
                )
            });
        control.when(!disabled, |el| {
            let pressed = state.clone();
            let down = adjust.clone();
            let released = state.clone();
            let up = adjust.clone();
            let release = move |e: &MouseUpEvent, w: &mut Window, cx: &mut App| {
                let s = released.read(cx);
                if !mouse_edit(&s.thumb, s.touch.as_ref()) || !s.pending.owns_up(w.is_touch_tap()) {
                    return;
                }
                if !s.transferred(w) {
                    up(Input::Pointer(scale.at(s.bounds, e.position.x)), w, cx);
                }
                released.update(cx, |s, cx| s.end(w, cx));
            };
            el.track_focus(&focus)
                .tab_stop(true)
                .cursor_pointer()
                .on_mouse_down(MouseButton::Left, move |e, w, cx| {
                    let s = pressed.read(cx);
                    if !s.pending.accepts(w.is_touch_tap(), None)
                        || (w.is_touch_tap() && s.transferred(w))
                    {
                        w.prevent_default();
                        return;
                    }
                    if pressed.read(cx).thumb.is_pressed() {
                        return;
                    }
                    let at = Instant::now();
                    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                    let pointer_only = !focus::pointer_takes_focus();
                    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                    let keep_editor = pointer_only
                        && !w.last_input_was_touch()
                        && w.context_stack()
                            .iter()
                            .any(|c| c.contains(focus::EDITOR_CONTEXT));
                    #[cfg(not(all(target_os = "macos", not(gpui_accesskit))))]
                    let keep_editor = false;
                    if keep_editor {
                        // The editor retains typing and Escape. The pointer
                        // still owns the slider until mouse-up or interruption.
                        w.prevent_default();
                    } else {
                        focus::focus(&focus, w, cx);
                    }
                    pressed.update(cx, |s, cx| {
                        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                        {
                            s.pointer_focus = pointer_only && !keep_editor;
                        }
                        s.thumb.press_at(e.position.x, at);
                        s.begin_edit(w, cx);
                        s.pending.arm_mouse(w.is_touch_tap());
                    });
                    down(
                        Input::Pointer(scale.at(pressed.read(cx).bounds, e.position.x)),
                        w,
                        cx,
                    );
                    // The finger can land on the current stop, with no value
                    // callback to request a frame for the initial highlight.
                    crate::request_glass_frame(w);
                    cx.stop_propagation();
                })
                .on_mouse_up(MouseButton::Left, release.clone())
                .on_mouse_up_out(MouseButton::Left, release)
                .on_key_down(move |event: &KeyDownEvent, w, cx| {
                    state.read(cx).pending.cancel();
                    if state.read(cx).pointer_focus {
                        state.update(cx, |s, cx| {
                            s.pointer_focus = false;
                            cx.notify();
                        });
                    }
                    if event.keystroke.modifiers != Default::default() {
                        return;
                    }
                    let key = event.keystroke.key.as_str();
                    if key == "escape"
                        && let Some(coast) = &state.read(cx).coast
                    {
                        let original = coast.original;
                        adjust(Input::Pointer(original), w, cx);
                        state.update(cx, |s, cx| s.end(w, cx));
                    } else if key == "escape" && state.read(cx).thumb.is_pressed() {
                        state.update(cx, |s, cx| s.end(w, cx));
                    } else if let Some(next) = scale.key(state.read(cx).value, key) {
                        adjust(Input::Set(next), w, cx);
                    } else {
                        return;
                    }
                    cx.stop_propagation();
                })
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn discrete(min: f64, max: f64, step: f64) -> GlassValueRange {
        GlassValueRange::new(min..=max).step(step)
    }

    #[test]
    fn rollback_only_reverses_the_last_owned_slider_preview() {
        for (mut value, last, undo) in [
            (0.75, Some(0.75), true),
            (0.5, Some(0.5), false),
            (0.25, Some(0.75), false),
            (0.75, None, false),
        ] {
            let before = value;
            let edit = TouchEdit {
                original: 0.5,
                restore: Rc::new(|_, _, _| panic!("never invoke the host during paint")),
                scrub: None,
            };
            let request = edit.rollback(&mut value, last);
            assert_eq!(request.map(|(_, v)| v), undo.then_some(0.5));
            assert_eq!(value, if undo { 0.5 } else { before });
        }
    }

    #[test]
    fn a_new_press_can_retire_only_an_active_mouse_edit() {
        let mut thumb = GlassSliderThumb::default();
        let now = Instant::now();
        assert!(!mouse_edit(&thumb, None));
        thumb.preview_touch(true, now);
        assert!(!mouse_edit(&thumb, None));
        thumb.claim_drag(px(10.), now, px(40.), now);
        let touch = TouchEdit {
            original: 0.5,
            restore: Rc::new(|_, _, _| panic!("unexpected rollback")),
            scrub: None,
        };
        assert!(!mouse_edit(&thumb, Some(&touch)));
        thumb.release_at(now);
        for x in [10., 40.] {
            thumb.press_at(px(x), now);
            assert!(mouse_edit(&thumb, None));
            thumb.release_at(now);
            assert!(!mouse_edit(&thumb, None));
        }
    }

    #[test]
    fn edit_owner_survives_replacement_until_a_single_end_then_regrips() {
        use std::cell::Cell;
        let removed = Rc::new(Cell::new(0));
        let subscribe = || {
            let removed = removed.clone();
            gpui::Subscription::new(move || removed.set(removed.get() + 1))
        };
        let first: Editing = Rc::new(|_, _, _| {});
        let second: Editing = Rc::new(|_, _, _| {});
        let mut observer = EditObserver::default();
        observer.next = Some(first.clone());
        assert!(Rc::ptr_eq(observer.begin(subscribe).unwrap(), &first));
        observer.next = Some(second.clone());
        assert_eq!(removed.get(), 0);
        assert!(Rc::ptr_eq(&observer.finish().unwrap(), &first));
        assert!(observer.finish().is_none());
        assert_eq!(removed.get(), 1);
        assert!(Rc::ptr_eq(observer.begin(subscribe).unwrap(), &second));
        observer.next = None;
        assert!(Rc::ptr_eq(&observer.finish().unwrap(), &second));
        assert_eq!(removed.get(), 2);
    }

    #[test]
    fn adding_a_listener_during_an_unobserved_edit_cannot_send_an_unmatched_end() {
        let mut observer = EditObserver::default();
        assert!(
            observer
                .begin(|| panic!("unexpected subscription"))
                .is_none()
        );
        observer.next = Some(Rc::new(|_, _, _| {}));
        assert!(observer.finish().is_none());
    }

    #[test]
    fn contact_shades_the_filled_rail_without_changing_its_alpha() {
        for (dark, base, held) in [(false, 0x0077f9, 0x006be1), (true, 0x077dff, 0x1e8aff)] {
            let color = Hsla::from(rgb(base)).opacity(0.7);
            assert_eq!(rail_accent(color, dark, false), color);
            let actual = gpui::Rgba::from(rail_accent(color, dark, true));
            let expected = rgb(held);
            assert_eq!(actual.a, color.a);
            for d in [
                actual.r - expected.r,
                actual.g - expected.g,
                actual.b - expected.b,
            ] {
                assert!(d.abs() * 255. <= 1.1);
            }
        }
    }

    #[test]
    fn ticks_keep_the_endpoints_and_skip_a_crowded_last_stop() {
        let marks = |step| tick_positions(discrete(0., 100., step), px(252.)).collect::<Vec<_>>();
        let regular = marks(5.);
        assert_eq!(regular.len(), 21);
        assert_eq!(
            [regular[0], regular[10], regular[20]],
            [px(0.), px(126.), px(252.)]
        );
        let short = marks(33.);
        assert_eq!(short.len(), 4);
        assert_eq!(short[3], px(252.));
        assert!(marks(1e-20).is_empty());
        assert!(
            tick_positions(GlassValueRange::new(0.0..=1.), px(252.))
                .next()
                .is_none()
        );
    }

    #[test]
    fn rapid_drag_retargets_from_visible_track_and_honors_corrections() {
        let moved = Instant::now();
        let length = px(100.);
        let first = Follow::retarget(None, 0.4, 0.5, length, moved);
        for ms in [0, 4, 8, 16, 40] {
            let now = moved + std::time::Duration::from_millis(ms);
            let reverse = Follow::retarget(Some(first), 0.5, 0.4, length, now);
            let visible = first.offset(px(50.), length, now);
            assert!((length * reverse.from - visible).abs() < px(0.0001));
            let next = reverse.offset(px(40.), length, now);
            assert!(px(40.) <= next && next <= visible);
            let corrected = Follow::retarget(Some(first), 0.3, 0.1, length, now);
            assert!((corrected.from - 0.3).abs() < 0.0001);
        }
    }

    #[test]
    fn tracking_is_bounded_monotone_and_settles_in_both_directions() {
        use std::time::Duration;
        let moved = Instant::now();
        for (from, to, direction) in [(0., 1., 1.), (1., 0., -1.)] {
            let follow = Follow { from, to, moved };
            let error = |ms| {
                let target = px(500.) * to;
                let x = follow.offset(target, px(500.), moved + Duration::from_millis(ms));
                f32::from(target - x) * direction
            };
            assert_eq!(error(0), 6.);
            for ms in 1..=40 {
                assert!(error(ms) >= 0. && error(ms) <= error(ms - 1));
            }
            assert_eq!(error(40), 0.);
        }
    }

    #[test]
    fn tracking_uses_the_published_position_and_respects_host_corrections() {
        let moved = Instant::now();
        let follow = Follow {
            from: 0.4,
            to: 0.5,
            moved,
        };
        let x = follow.offset(px(50.), px(100.), moved);
        assert!((x - px(45.8)).abs() < px(0.001));
        // A reversal starts on the opposite side of its new destination.
        let reverse = Follow {
            from: 0.5,
            to: 0.4,
            moved,
        };
        assert!(reverse.offset(px(40.), px(100.), moved) > px(40.));
        assert_eq!(follow.offset(px(49.), px(100.), moved), px(49.));
        assert_eq!(follow.offset(px(0.), px(0.), moved), px(0.));
    }

    #[test]
    fn rounded_host_echo_does_not_repeat_a_stationary_request() {
        let scale = GlassValueRange::new(0.0..=100.);
        let mut last = None;
        let drag = Input::Pointer(37.125);
        assert_eq!(drag.resolve(scale, 50., &mut last), Some(37.125));
        for _ in 0..60 {
            assert_eq!(drag.resolve(scale, 37., &mut last), None);
        }
        // A small motion and a reversal still publish even within the same rounded bin.
        assert_eq!(
            Input::Pointer(37.25).resolve(scale, 37., &mut last),
            Some(37.25)
        );
        assert_eq!(drag.resolve(scale, 37., &mut last), Some(37.125));
        assert_eq!(
            Input::Key("right").resolve(scale, 37., &mut last),
            Some(38.)
        );
        assert_eq!(drag.resolve(scale, 38., &mut last), Some(37.125));
        assert_eq!(Input::Set(20.).resolve(scale, 37., &mut last), Some(20.));
        assert_eq!(drag.resolve(scale, 20., &mut last), Some(37.125));
    }

    #[test]
    fn cap_positions_round_trip_through_the_pointer_map_at_every_stop() {
        for width in [32., 140., 280., 408.] {
            let bounds = Bounds::new(point(px(16.), px(0.)), size(px(width), px(26.)));
            for scale in [discrete(0., 100., 5.), GlassValueRange::new(0.0..=100.)] {
                for stop in 0..=20 {
                    let value = (stop * 5) as f64;
                    let x = GlassSlider::thumb_center(bounds, scale.fraction(value));
                    assert!((scale.at(bounds, x) - value).abs() < 0.0001);
                    if cfg!(target_os = "macos") && !crate::control_style::macos_26() {
                        let expected = 26. + (width - 20.) * stop as f32 / 20.;
                        assert!((x - px(expected)).abs() < px(0.0001));
                    }
                }
            }
        }
    }

    #[test]
    fn stepped_pointer_keyboard_and_numeric_adjustments_share_the_grid() {
        let scale = discrete(-10., 10., 2.5);
        let bounds = Bounds::new(point(px(40.), px(0.)), size(px(230.), px(26.)));
        assert_eq!(scale.at(bounds, px(-50.)), -10.);
        assert_eq!(scale.at(bounds, px(400.)), 10.);
        assert_eq!(scale.at(bounds, px(155.)), 0.);
        assert_eq!(scale.at(bounds, px(176.)), scale.snap(2.1));
        assert_eq!(scale.key(0., "right"), Some(2.5));
        assert_eq!(scale.key(0., "left"), Some(-2.5));
        assert_eq!(scale.key(0., "tab"), None);
        assert_eq!(scale.key(10., "up"), Some(10.));
        assert_eq!(scale.key(-10., "down"), Some(-10.));
    }

    #[test]
    fn last_interval_can_be_shorter_than_one_step() {
        let scale = discrete(0., 100., 30.);
        assert_eq!(scale.snap(94.), 90.);
        assert_eq!(scale.snap(95.), 100.);
        assert_eq!(scale.key(100., "left"), Some(90.));
        assert_eq!(scale.key(90., "right"), Some(100.));
        // The computed final stop can be just below the declared bound.
        // Getting to the maximum must never need an extra key or repeat.
        let tenths = discrete(0., 0.9, 0.3);
        assert_eq!(tenths.key(0.6, "right"), Some(0.9));
        assert_eq!(tenths.snap(3. * 0.3), 0.9);
        assert_eq!(tenths.key(0.9, "left"), Some(0.6));
        let decimal = discrete(0.1, 0.4, 0.1);
        assert_eq!(decimal.key(0.4, "left"), Some(0.3));
    }

    #[test]
    fn decimal_stops_agree_with_host_values_without_rounding_arbitrary_ranges() {
        let tenths = discrete(0., 1., 0.1);
        // A different bit pattern also triggers an unnecessary assistive edit.
        assert_eq!(tenths.key(0.5, "right"), Some(0.6));
        assert_eq!(tenths.snap(0.55), 0.6);
        assert_eq!(Input::Set(0.6).resolve(tenths, 0.6, &mut None), None);
        let offset = discrete(-0.35, 0.58, 0.1);
        assert_eq!(offset.key(-0.05, "up"), Some(0.05));
        assert_eq!(offset.key(0.58, "down"), Some(0.55));
        let thirds = tenths.step(1. / 3.);
        assert_eq!(thirds.snap(0.7), 2. / 3.);
        let tiny = discrete(0., 1e-18, 1e-20);
        assert_eq!(tiny.snap(2e-20), 2e-20);
    }

    #[test]
    fn continuous_pointer_values_and_keyboard_limits() {
        let scale = GlassValueRange::new(0.0..=1.0);
        assert_eq!(scale.snap(0.12345), 0.12345);
        assert_eq!(scale.key(0., "pageup"), Some(0.1));
        assert_eq!(scale.key(1., "pagedown"), Some(0.9));
        assert_eq!(scale.key(0.6, "home"), Some(0.));
        assert_eq!(scale.key(0.1, "end"), Some(1.));
        assert_eq!(scale.snap(f64::NAN), 0.);
        assert_eq!(scale.snap(f64::INFINITY), 1.);
    }

    #[test]
    #[should_panic(expected = "finite increasing range")]
    fn reject_empty_range() {
        GlassValueRange::new(1.0..=1.0);
    }

    #[test]
    #[should_panic(expected = "step must be finite")]
    fn reject_invalid_step() {
        GlassSlider::new("invalid", "Invalid", 0.0..=1.0, 0., |_, _, _| {}).step(0.);
    }
}

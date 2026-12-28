//! The two halves of a macOS-style stepper share one numeric value and focus stop.
use crate::{
    GlassSurface,
    value_range::{Adjust, GlassValueRange, Input},
};
use gpui::{
    App, Bounds, Context, Corners, ElementId, FocusHandle, Hsla, KeyDownEvent, MouseButton,
    MouseDownEvent, MouseMoveEvent, MouseUpEvent, PathBuilder, Pixels, Point, SharedString,
    TouchPhase, Window, WindowAppearance, canvas, div, fill, point, prelude::*, px, rgb, rgba,
    size,
};
use std::{
    cell::Cell,
    rc::Rc,
    time::{Duration, Instant},
};

const INITIAL_DELAY: Duration = Duration::from_millis(500);
const INTERVAL: Duration = Duration::from_millis(100);

fn face_height() -> Pixels {
    px(if crate::control_style::macos_26() {
        26.
    } else {
        24.
    })
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum Half {
    Up,
    Down,
}

impl Half {
    fn at(bounds: Bounds<Pixels>, position: Point<Pixels>) -> Option<Self> {
        bounds.contains(&position).then(|| {
            if position.y < bounds.center().y {
                Self::Up
            } else {
                Self::Down
            }
        })
    }
    fn input(self) -> Input {
        Input::Key(match self {
            Self::Up => "up",
            Self::Down => "down",
        })
    }
    fn target(self, scale: GlassValueRange, value: f64) -> Option<f64> {
        self.input().resolve(scale, value, &mut None)
    }
    fn available(self, scale: GlassValueRange, value: f64) -> bool {
        self.target(scale, value).is_some()
    }
}

#[derive(Clone, Copy)]
struct Contact {
    down: Instant,
    can_scroll: bool,
}

impl Contact {
    // In a SwiftUI ScrollView the first repeat shifts by about 150 ms.
    // A pan can still win during that interval, even across the seam.
    fn armed_at(self) -> Instant {
        if self.can_scroll {
            self.down + crate::touch::SCROLL_HOLD
        } else {
            self.down
        }
    }

    fn accepts_drag(self, now: Instant, crossed: bool) -> bool {
        if self.can_scroll {
            now >= self.armed_at()
        } else {
            crossed
        }
    }
}

// The contact owns the clock. Crossing between arrows changes the
// direction, not the deadline. Mouse repeat keeps its fixed interval.
struct Hold {
    over: Option<Half>,
    next: Instant,
    touch_steps: Option<usize>,
}

impl Hold {
    fn begin(half: Half, now: Instant) -> Self {
        Self {
            over: Some(half),
            next: now + INITIAL_DELAY,
            touch_steps: None,
        }
    }

    fn touch(half: Half, armed: Instant) -> Self {
        Self {
            over: Some(half),
            next: armed + Self::interval(Some(0)),
            touch_steps: Some(0),
        }
    }

    // Rounded median intervals from the SwiftUI 27.3 binding setter.
    // Match ports/web/stepper.mjs across all three repeat speeds.
    fn interval(steps: Option<usize>) -> Duration {
        match steps {
            None => INTERVAL,
            Some(0..=4) => Duration::from_millis(502),
            Some(5..=19) => Duration::from_millis(102),
            Some(_) => Duration::from_millis(52),
        }
    }

    fn retarget(&mut self, over: Option<Half>, now: Instant) {
        if self.over.is_none() && over.is_some() && self.next <= now {
            self.next = now + Self::interval(self.touch_steps);
        }
        self.over = over;
    }

    fn tick(&mut self, now: Instant) -> Option<Half> {
        let half = self.over?;
        if now < self.next {
            return None;
        }
        if let Some(count) = &mut self.touch_steps {
            *count += 1;
        }
        self.next += Self::interval(self.touch_steps);
        if self.next <= now {
            self.next = now + Self::interval(self.touch_steps);
        }
        Some(half)
    }
}

// The arrows and the optional enlarged touch area share a center. Track
// the visible face with the same scale-rounding rules as other controls.
// A change to touch padding alone must not interrupt a physical mouse.
#[derive(Default)]
struct Targets {
    face: crate::touch::PressBounds,
    touch_size: Cell<Option<gpui::Size<Pixels>>>,
}

impl Targets {
    fn relocated(
        &self,
        bounds: Bounds<Pixels>,
        touch_size: Option<gpui::Size<Pixels>>,
        scale: f32,
        pending: &crate::touch::PendingPress,
        hold: Option<&Hold>,
        pending_touch: bool,
    ) -> bool {
        let resized = self.touch_size.replace(touch_size) != touch_size;
        self.face
            .relocated(bounds, scale, pending, hold.is_some() || pending_touch)
            || (resized
                && (pending_touch
                    || pending.part().is_some()
                    || hold.is_some_and(|h| h.touch_steps.is_some())))
    }
}

struct State {
    focus: FocusHandle,
    press_focus: crate::focus::PressFocus,
    targets: Targets,
    value: f64,
    hold: Option<Hold>,
    pending: crate::touch::PendingPress,
    pending_touch: Option<Contact>,
    repeat: Option<gpui::Task<()>>,
    adjust: Option<(GlassValueRange, Adjust)>,
}

impl State {
    fn stop(&mut self, cx: &mut Context<Self>) {
        self.pending.cancel();
        self.pending_touch = None;
        self.repeat = None;
        if self.hold.take().is_some() {
            cx.notify();
        }
    }

    fn repeating_touch(&self) -> bool {
        self.hold
            .as_ref()
            .is_some_and(|hold| hold.touch_steps.is_some())
    }

    // A stationary hold and a slide that crosses the seam before the
    // long-press deadline share the same edit once GPUI grants ownership.
    fn direct(
        &mut self,
        phase: TouchPhase,
        at: Point<Pixels>,
        bounds: Bounds<Pixels>,
        w: &Window,
        cx: &mut Context<Self>,
    ) -> Option<(f64, Adjust)> {
        let (scale, adjust) = self.adjust.clone()?;
        let over = Half::at(bounds, at).filter(|_| at.x < bounds.right() && at.y < bounds.bottom());
        let Some(half) = over else {
            self.stop(cx);
            return None;
        };
        let action = half.target(scale, self.value);
        match phase {
            TouchPhase::Started => {
                let armed = self.pending_touch.take()?.armed_at();
                self.pending.cancel();
                let mut contact = Hold::touch(half, armed);
                contact.over = action.map(|_| half);
                self.hold = Some(contact);
                if action.is_some() {
                    self.schedule(w, cx);
                }
                cx.notify();
            }
            TouchPhase::Moved => self.retarget(action.map(|_| half), w, cx),
            TouchPhase::Ended => {
                let tap = self.hold.as_ref().is_some_and(|h| h.touch_steps == Some(0));
                self.stop(cx);
                if tap && !self.press_focus.transferred(&self.focus, w) {
                    return action.map(|n| (n, adjust));
                }
            }
            TouchPhase::Cancelled => self.stop(cx),
        }
        None
    }

    fn retarget(&mut self, over: Option<Half>, w: &Window, cx: &mut Context<Self>) {
        let Some(hold) = &mut self.hold else { return };
        if hold.over == over {
            return;
        }
        hold.retarget(over, Instant::now());
        if over.is_none() {
            self.repeat = None;
        } else if self.repeat.is_none() {
            self.schedule(w, cx);
        }
        cx.notify();
    }

    fn schedule(&mut self, w: &Window, cx: &mut Context<Self>) {
        let Some(mut next) = self.hold.as_ref().map(|hold| hold.next) else {
            return;
        };
        let weak = cx.weak_entity();
        // Dropping the task cancels its wake on exit, blur, release or removal.
        // Read the current binding and direction after waking, never at press time.
        self.repeat = Some(w.spawn(cx, async move |cx| {
            loop {
                cx.background_executor()
                    .timer(next.saturating_duration_since(Instant::now()))
                    .await;
                let wake = cx.update(|w, cx| {
                    let state = weak.upgrade()?;
                    let current = state.read(cx);
                    if !w.is_window_active() || current.press_focus.transferred(&current.focus, w) {
                        state.update(cx, |s, cx| s.stop(cx));
                        return None;
                    }
                    let (step, at) = state.update(cx, |s, _| {
                        let hold = s.hold.as_mut()?;
                        hold.over?;
                        let (scale, adjust) = s.adjust.as_ref()?;
                        let step = hold
                            .tick(Instant::now())
                            .and_then(|half| half.target(*scale, s.value))
                            .map(|value| (value, adjust.clone()));
                        Some((step, hold.next))
                    })?;
                    if let Some((value, adjust)) = step {
                        adjust(Input::Pointer(value), w, cx);
                    }
                    Some(at)
                });
                let Ok(Some(at)) = wake else { break };
                next = at;
            }
        }));
    }
}

fn direct_repeat(state: &gpui::Entity<State>, hit: gpui::Hitbox, w: &mut Window) {
    let state = state.clone();
    let handle = move |phase: TouchPhase,
                       at: Point<Pixels>,
                       drag: Option<&gpui::TouchDragEvent>,
                       w: &mut Window,
                       cx: &mut App| {
        let s = state.read(cx);
        if matches!(phase, TouchPhase::Started) {
            if s.hold.is_some() || w.default_prevented() {
                return;
            }
            let origin = drag.map_or(at, |e| e.start_position);
            if !hit.is_hovered_at(origin, w) {
                return;
            }
            if let Some(e) = drag.filter(|e| e.position == e.start_position) {
                // Request the directional offer on Linux without claiming a tap.
                w.claim_touch_drag_along(e, gpui::Axis::Vertical);
                return;
            }
            let Some(contact) = s.pending_touch else {
                return;
            };
            if Some(contact.down) != w.touch_preview_started_at(state.entity_id()) {
                return;
            }
            if let Some(e) = drag {
                // Once armed inside a scroll view, even a straight exit
                // belongs to this contact. direct() cancels it without a tap.
                let crossed = hit.is_hovered_at(at, w)
                    && Half::at(hit.bounds, origin) != Half::at(hit.bounds, at);
                if !contact.accepts_drag(Instant::now(), crossed)
                    || !w.claim_touch_drag_along(e, gpui::Axis::Vertical)
                {
                    return;
                }
            }
        } else if !s.repeating_touch() {
            return;
        }
        let edit = state.update(cx, |s, cx| s.direct(phase, at, hit.bounds, w, cx));
        if let Some((value, adjust)) = edit {
            adjust(Input::Pointer(value), w, cx);
        }
        w.prevent_default();
        cx.stop_propagation();
    };
    let held = handle.clone();
    w.on_mouse_event(move |e: &gpui::LongPressEvent, phase, w, cx| {
        if phase.bubble() {
            held(e.phase, e.position, None, w, cx);
        }
    });
    w.on_mouse_event(move |e: &gpui::TouchDragEvent, phase, w, cx| {
        if phase.bubble() {
            handle(e.phase, e.position, Some(e), w, cx);
        }
    });
}

/// A controlled, two-part numeric stepper. Store the new value and notify the
/// host view on change. The native-style resting appearance is the default.
/// Call [`Self::strength`] to put live glass behind the arrows.
#[derive(IntoElement)]
pub struct GlassStepper {
    id: ElementId,
    label: SharedString,
    scale: GlassValueRange,
    value: f64,
    disabled: bool,
    focus: Option<FocusHandle>,
    strength: Option<f32>,
    touch_size: Option<gpui::Size<Pixels>>,
    touch_repeat: bool,
    opaque: bool,
    change: Rc<dyn Fn(f64, &mut Window, &mut App)>,
}

impl GlassStepper {
    /// Use this control's accessible name as the visible form label too.
    pub fn labeled(self) -> crate::GlassLabeledContent {
        crate::GlassLabeledContent::new(self.label.clone(), self).centered()
    }

    /// A continuous range defaults to unit steps. A stepped range keeps its grid.
    pub fn new(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        range: impl Into<GlassValueRange>,
        value: f64,
        on_change: impl Fn(f64, &mut Window, &mut App) + 'static,
    ) -> Self {
        let range = range.into();
        Self {
            id: id.into(),
            label: label.into(),
            scale: if range.step_size().is_some() {
                range
            } else {
                range.step(1.)
            },
            value,
            disabled: false,
            focus: None,
            strength: None,
            touch_size: None,
            touch_repeat: false,
            opaque: false,
            change: Rc::new(on_change),
        }
    }
    /// Enable accelerating direct-touch holds. A short tap still commits
    /// once at lift. Crossing between arrows changes repeat direction.
    /// Within a scroll view the first 150 ms are reserved for a pan.
    /// Leaving the target cancels further edits. Mouse timing is unchanged.
    pub fn touch_repeat(mut self, enabled: bool) -> Self {
        self.touch_repeat = enabled;
        self
    }

    /// Reserve a touch area split into equal upper and lower halves around
    /// the native face. A 44 × 88 area gives each action 44 × 44.
    /// By default crossing the seam cancels the tap. Opt into accelerated
    /// holds with [`Self::touch_repeat`] before setting this target.
    pub fn in_touch_target(mut self, size: gpui::Size<Pixels>) -> impl IntoElement {
        self.touch_size = Some(gpui::size(
            size.width.max(px(20.)),
            size.height.max(face_height()),
        ));
        self
    }

    /// Use positive increments from the lower bound. The last step can be shorter.
    pub fn step(mut self, step: f64) -> Self {
        self.scale = self.scale.step(step);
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
    pub fn strength(mut self, strength: f32) -> Self {
        self.strength = Some(strength);
        self
    }
    pub fn opaque(mut self, opaque: bool) -> Self {
        self.opaque = opaque;
        self
    }
}

// SwiftUI 27.3.1 uses a smaller symbol inside the same two 20 × 12 pt
// arrow targets. Apply one transform to the shared outline in every state.
// Earlier Mac and portable references keep their captured registration.
fn chevron_transform(version: Option<(u32, u32)>) -> (f32, f32, f32) {
    match version {
        Some((26, _)) => (1., -0.3, 0.2),
        Some(v) if v >= (27, 3) => (0.82, 0.05, 0.35),
        _ => (1., 0.2, 0.2),
    }
}

impl RenderOnce for GlassStepper {
    fn render(self, window: &mut Window, cx: &mut App) -> impl IntoElement {
        let scale = self.scale;
        let value = scale.snap(self.value);
        let disabled = self.disabled;
        let state = window.use_keyed_state(self.id.clone(), cx, |w, cx| {
            let focus = self
                .focus
                .unwrap_or_else(|| cx.focus_handle())
                .tab_stop(true);
            cx.on_blur(&focus, w, |s: &mut State, _, cx| s.stop(cx))
                .detach();
            cx.observe_window_activation(w, |s: &mut State, w, cx| {
                if !w.is_window_active() {
                    s.stop(cx);
                }
            })
            .detach();
            State {
                focus,
                press_focus: Default::default(),
                targets: Default::default(),
                value,
                hold: None,
                pending: Default::default(),
                pending_touch: None,
                repeat: None,
                adjust: None,
            }
        });
        let focus = state.read(cx).focus.clone();
        if disabled {
            crate::focus::leave_disabled(&focus, window, cx);
        }
        let weak = state.downgrade();
        let adjust: Adjust = Rc::new(move |input, w, cx| {
            let Some(state) = weak.upgrade() else { return };
            if disabled {
                return;
            }
            let next = state.update(cx, |s, cx| {
                // Discrete actions take ownership even if the
                // requested value is already displayed. Only the original
                // press and its timer may leave that hold armed.
                if matches!(input, Input::Key(_) | Input::Set(_)) {
                    s.stop(cx);
                }
                let n = input.resolve(scale, s.value, &mut None)?;
                s.value = n;
                cx.notify();
                Some(n)
            });
            if let Some(next) = next {
                (self.change)(next, w, cx);
            }
        });
        let focused = !disabled && focus.is_focused(window) && window.is_window_active();
        let held = state.update(cx, |s, cx| {
            let repeat = s.repeating_touch() || s.pending_touch.is_some();
            if (repeat || s.pending.part().is_some())
                && (repeat != self.touch_repeat
                    || s.value != value
                    || s.adjust.as_ref().is_some_and(|a| a.0 != scale))
            {
                s.stop(cx);
            }
            s.value = value;
            s.adjust = Some((scale, adjust.clone()));
            // Blur observers run after paint. Retire the highlight on the
            // transfer frame without requiring focus for a pointer press.
            let lost_focus = s.press_focus.update(focused);
            if disabled || lost_focus {
                s.stop(cx);
            } else if s
                .hold
                .as_ref()
                .and_then(|h| h.over)
                .is_some_and(|half| !half.available(scale, value))
            {
                // The limit stops this arrow. The opposite arrow can still be reached.
                s.retarget(None, window, cx);
            }
            s.hold.as_ref().and_then(|h| h.over)
        });
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let opaque =
            crate::control_style::solid_track(window, self.opaque, self.strength.is_some());
        let version = crate::control_style::macos_version();
        let mac26 = matches!(version, Some((26, _)));
        let (glyph_scale, dx, dy) = chevron_transform(version);
        let material = (self.strength.is_some() || opaque).then(|| {
            GlassSurface::at_strength(self.strength.unwrap_or(0.5), px(5.))
                .opaque(opaque)
                .with_adaptive_foreground(window)
        });
        let preview = window
            .touch_preview(state.entity_id())
            .filter(|&i| state.read(cx).pending.part() == Some(i))
            .map(|index| if index == 0 { Half::Up } else { Half::Down });
        let paint_state = state.clone();
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let peer_spec = (self.label, focus.clone(), adjust.clone());
        #[cfg(not(any(target_os = "macos", target_os = "windows", gpui_accesskit)))]
        let _ = self.label;
        let face = canvas(
            move |bounds, w, _| crate::touch::target(bounds, self.touch_size, w),
            move |bounds, hit, w, cx| {
                let state = paint_state.read(cx);
                let relocated = state.targets.relocated(
                    bounds,
                    self.touch_size,
                    w.scale_factor(),
                    &state.pending,
                    state.hold.as_ref(),
                    state.pending_touch.is_some(),
                );
                if relocated {
                    // Drop the timer even while the pointer is stationary
                    // or outside the arrows waiting to re-enter.
                    paint_state.update(cx, |s, cx| s.stop(cx));
                }
                if !disabled {
                    let mid = bounds.center().y;
                    let owner = paint_state.entity_id();
                    // Keep the preview, cancellation and release on the regular
                    // display tick while the contact can still become a scroll.
                    let down = paint_state.clone();
                    if self.touch_repeat {
                        direct_repeat(&paint_state, hit.clone(), w);
                    }
                    crate::touch::PendingPress::observe(
                        w,
                        hit,
                        &paint_state,
                        |s| &s.pending,
                        move |at, w, cx| {
                            if down.read(cx).hold.is_some() {
                                crate::touch::PendingPress::protect_mouse(w, cx);
                                return;
                            }
                            let half = if at.y < mid { Half::Up } else { Half::Down };
                            // A prior tap can have left an endpoint before paint.
                            // Arm repeat from the same value the next tick uses.
                            if half.available(scale, down.read(cx).value) {
                                w.preview_touch(owner, usize::from(half == Half::Down), cx);
                                if self.touch_repeat {
                                    down.update(cx, |s, _| {
                                        s.pending_touch =
                                            w.touch_preview_started_at(owner).map(|down| Contact {
                                                down,
                                                can_scroll: w.touch_preview_can_scroll(owner),
                                            })
                                    });
                                }
                            }
                        },
                    );
                }
                let ink = if let Some((surface, ink)) = material {
                    surface.paint_with_calibration(
                        bounds,
                        w,
                        crate::GlassCalibration::for_window(w, cx),
                    );
                    Hsla::from(ink)
                } else {
                    Hsla::from(rgb(if dark { 0xffffff } else { 0 }))
                };
                // Waiting touches and captured holds share one highlight.
                let highlighted = held
                    .or_else(|| preview.filter(|h| !disabled && h.available(scale, value)))
                    .filter(|_| !relocated);
                let half_height = bounds.size.height / 2.;
                for half in [Half::Up, Half::Down] {
                    let up = half == Half::Up;
                    let sign = if up { -1. } else { 1. };
                    let center = bounds.center() + point(px(0.), half_height * (0.5 * sign));
                    let enabled = !disabled && half.available(scale, value);
                    let alpha = if highlighted == Some(half) {
                        0.17
                    } else if material.is_some() {
                        0.
                    } else if enabled {
                        0.08
                    } else {
                        0.04
                    };
                    let top = if up { px(5.) } else { px(0.) };
                    let bottom = if up { px(0.) } else { px(5.) };
                    let origin = if up {
                        bounds.origin
                    } else {
                        bounds.origin + point(px(0.), half_height)
                    };
                    let rect = Bounds::new(origin, size(bounds.size.width, half_height));
                    w.paint_quad(fill(rect, ink.opacity(alpha)).corner_radii(Corners {
                        top_left: top,
                        top_right: top,
                        bottom_left: bottom,
                        bottom_right: bottom,
                    }));
                    // Rounded caps and apex, mirrored about the horizontal seam.
                    let p = |x: f32, y: f32| {
                        center + point(px(dx + x * glyph_scale), px(dy + y * glyph_scale * sign))
                    };
                    let mut path = PathBuilder::fill();
                    path.move_to(p(-5.35, -1.8));
                    path.line_to(p(-0.66, 3.0));
                    path.curve_to(p(0.66, 3.0), p(0., 3.65));
                    path.line_to(p(5.35, -1.8));
                    path.curve_to(p(5.35, -3.1), p(6., -2.45));
                    path.curve_to(p(4.05, -3.1), p(4.7, -3.75));
                    path.line_to(p(0., 1.03));
                    path.line_to(p(-4.05, -3.1));
                    path.curve_to(p(-5.35, -3.1), p(-4.7, -3.75));
                    path.curve_to(p(-5.35, -1.8), p(-6., -2.45));
                    path.close();
                    if let Ok(path) = path.build() {
                        w.paint_path(path, ink.opacity(if enabled { 0.84 } else { 0.26 }));
                    }
                }
                if highlighted.is_none() {
                    w.paint_quad(fill(
                        Bounds::new(
                            bounds.center() - point(px(7.), px(if mac26 { 0. } else { 0.5 })),
                            size(px(14.), px(1.)),
                        ),
                        ink.opacity(if mac26 { 0.10 } else { 0.22 }),
                    ));
                }
                if focused && !w.last_input_was_touch() {
                    w.paint_quad(
                        gpui::outline(bounds.dilate(px(3.)), rgba(0x2484ff99), Default::default())
                            .corner_radii(px(8.))
                            .border_widths(px(3.)),
                    );
                }
                if !disabled {
                    // A new physical press replaces a lost release, even if
                    // the new press misses the stepper. A promoted tap does
                    // not take ownership of a held mouse button.
                    let prior = paint_state.clone();
                    w.on_mouse_event(move |e: &MouseDownEvent, phase, w, cx| {
                        if phase.capture()
                            && !w.is_touch_tap()
                            && e.button == MouseButton::Left
                            && prior.read(cx).hold.is_some()
                        {
                            prior.update(cx, |s, cx| s.stop(cx));
                        }
                    });
                    // Register before mouse-down so a quick exit before the
                    // first pressed repaint cannot leave auto-repeat armed.
                    let tracking = paint_state.clone();
                    w.on_mouse_event(move |e: &MouseMoveEvent, phase, w, cx| {
                        if !phase.capture()
                            || tracking.read(cx).hold.is_none()
                            || tracking.read(cx).repeating_touch()
                        {
                            return;
                        }
                        tracking.update(cx, |s, cx| {
                            if e.pressed_button != Some(MouseButton::Left) {
                                s.stop(cx);
                            } else {
                                let over = Half::at(bounds, e.position)
                                    .filter(|half| half.available(scale, s.value));
                                s.retarget(over, w, cx);
                            }
                        });
                    });
                }
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                {
                    let (label, focus, action) = peer_spec;
                    let peer = w.use_keyed_state("stepper-ax", cx, |w, cx| {
                        crate::slider_access::Peer::incrementor(w, cx, focus, action.clone())
                    });
                    let visible = bounds.intersect(&w.content_mask().bounds);
                    peer.update(cx, |peer, _| {
                        if let Some(peer) = peer {
                            peer.update(&label, visible, scale, value, !disabled, focused, action);
                        }
                    });
                }
            },
        )
        .size_full();
        let control = div()
            .id(self.id)
            .flex_none()
            .w(px(20.))
            .h(face_height())
            .child(face)
            .when(disabled, |el| {
                // Do not let a click on an unavailable input move keyboard focus
                // to the nearest focusable ancestor.
                el.on_mouse_down(MouseButton::Left, |_, w, _| w.prevent_default())
            });
        #[cfg(target_os = "windows")]
        let control = {
            use crate::windows_access::{NumericRange, Role};
            let range = NumericRange {
                role: Role::SpinButton,
                orientation: gpui::windows_accesskit::Orientation::Vertical,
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
            .role(gpui::Role::SpinButton)
            .aria_label(self.label)
            .aria_disabled(disabled)
            .aria_min_numeric_value(scale.min)
            .aria_max_numeric_value(scale.max)
            .aria_numeric_value(value)
            .aria_numeric_value_step(scale.increment())
            .when(!disabled, |el| {
                let inc = adjust.clone();
                let dec = adjust.clone();
                let set = adjust.clone();
                el.when(Half::Up.available(scale, value), |el| {
                    el.on_a11y_action(gpui::AccessibleAction::Increment, move |_, w, cx| {
                        inc(Input::Key("up"), w, cx)
                    })
                })
                .when(Half::Down.available(scale, value), |el| {
                    el.on_a11y_action(gpui::AccessibleAction::Decrement, move |_, w, cx| {
                        dec(Input::Key("down"), w, cx)
                    })
                })
                .on_a11y_action(
                    gpui::AccessibleAction::SetValue,
                    move |data, w, cx| {
                        if let Some(gpui::accesskit::ActionData::NumericValue(v)) = data
                            && v.is_finite()
                        {
                            set(Input::Set(*v), w, cx);
                        }
                    },
                )
            });
        let tap = self
            .touch_size
            .map(|area| (area, adjust.clone(), state.clone()));
        let control = control.when(!disabled, |el| {
            let up = state.clone();
            let release = move |_: &MouseUpEvent, w: &mut Window, cx: &mut App| {
                // A padded tap can reach outside-up before its own handler.
                // Only a matching pair may end a mouse hold. Claimed touch
                // releases are handled by direct_repeat.
                let s = up.read(cx);
                if s.hold.is_some() && !s.repeating_touch() && s.pending.owns_up(w.is_touch_tap()) {
                    up.update(cx, |s, cx| s.stop(cx));
                }
            };
            let down = adjust.clone();
            let keys = state.clone();
            el.track_focus(&focus)
                .tab_stop(true)
                .on_mouse_down(MouseButton::Left, move |e, w, cx| {
                    w.prevent_default();
                    let Some(half) = Half::at(state.read(cx).targets.face.painted(), e.position)
                    else {
                        return;
                    };
                    let current = state.read(cx);
                    if !current
                        .pending
                        .accepts(w.is_touch_tap(), Some(usize::from(half == Half::Down)))
                        || (w.is_touch_tap() && current.press_focus.transferred(&current.focus, w))
                    {
                        return;
                    }
                    let Some(next) = half.target(scale, state.read(cx).value) else {
                        return;
                    };
                    state.update(cx, |s, cx| {
                        s.pending_touch = None;
                        s.pending.arm_mouse(w.is_touch_tap());
                        s.hold = Some(Hold::begin(half, Instant::now()));
                        s.schedule(w, cx);
                        cx.notify();
                    });
                    // A direct tap emits a synchronous down/up pair on lift.
                    // Only a physical mouse needs a separate held frame.
                    if !w.last_input_was_touch() {
                        crate::request_glass_frame(w);
                    }
                    down(Input::Pointer(next), w, cx);
                })
                .on_mouse_up(MouseButton::Left, release.clone())
                .on_mouse_up_out(MouseButton::Left, release)
                .on_key_down(move |e: &KeyDownEvent, w, cx| {
                    // GPUI clears the preview on key down, but may still
                    // promote the lift. Retire the pending repeat too.
                    if keys.read(cx).pending.part().is_some() {
                        keys.update(cx, |s, cx| s.stop(cx));
                    }
                    if e.keystroke.modifiers != Default::default() {
                        return;
                    }
                    match e.keystroke.key.as_str() {
                        "escape" if keys.read(cx).hold.is_some() => {
                            keys.update(cx, |s, cx| s.stop(cx));
                        }
                        "up" => adjust(Input::Key("up"), w, cx),
                        "down" => adjust(Input::Key("down"), w, cx),
                        "home" => adjust(Input::Key("home"), w, cx),
                        "end" => adjust(Input::Key("end"), w, cx),
                        _ => return,
                    }
                    cx.stop_propagation();
                    w.prevent_default();
                })
        });
        if let Some((area, adjust, target)) = tap {
            // Send the direction through the same live binding as keyboard
            // increments. A captured number would replay on every queued tap.
            crate::touch::tap_regions(
                control,
                area,
                gpui::Axis::Vertical,
                2,
                move |index, w, cx| {
                    let current = target.read(cx);
                    if !current.pending.accepts(w.is_touch_tap(), Some(index))
                        || current.press_focus.transferred(&current.focus, w)
                    {
                        return;
                    }
                    let half = if index == 0 { Half::Up } else { Half::Down };
                    adjust(half.input(), w, cx);
                },
            )
            .into_any_element()
        } else {
            control.into_any_element()
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn compact_chevrons_keep_the_earlier_and_portable_profiles_separate() {
        let original = chevron_transform(None);
        assert_eq!(chevron_transform(Some((27, 2))), original);
        assert_eq!(chevron_transform(Some((26, 7))), (1., -0.3, 0.2));
        let (scale, dx, dy) = chevron_transform(Some((27, 3)));
        assert!(scale < original.0 && scale > 0.);
        // Include the outer control points of the caps in the bounds.
        assert!(6. * scale + dx.abs() < 10.);
        assert!(3.75 * scale + dy.abs() < 6.);
    }

    #[test]
    fn successive_steps_use_the_last_request_and_rearm_the_opposite_half() {
        let scale = GlassValueRange::new(0.0..=7.).step(3.);
        for (mut value, forward, reverse, expected) in [
            (0., Half::Up, Half::Down, [3., 6., 7., 6.]),
            (7., Half::Down, Half::Up, [6., 3., 0., 3.]),
        ] {
            assert!(!reverse.available(scale, value));
            let mut changes = Vec::new();
            for half in [forward, forward, forward, forward, reverse] {
                if let Some(next) = half.input().resolve(scale, value, &mut None) {
                    value = next;
                    changes.push(value);
                }
                if changes.len() == 1 {
                    assert!(reverse.available(scale, value));
                }
            }
            assert_eq!(changes, expected);
        }
    }

    #[test]
    fn moving_the_stepper_retires_pressed_and_paused_holds_on_the_first_frame() {
        let now = Instant::now();
        let face = Bounds::new(point(px(170.), px(88.)), size(px(20.), px(24.)));
        let mut moved = face;
        moved.origin.x += px(32.);
        let padding = Some(size(px(44.), px(88.)));
        for mut hold in [Hold::begin(Half::Up, now), Hold::touch(Half::Down, now)] {
            for over in [hold.over, None] {
                hold.retarget(over, now);
                let targets = Targets::default();
                let pending = crate::touch::PendingPress::default();
                assert!(!targets.relocated(face, padding, 2., &pending, None, false));
                assert!(!targets.relocated(face, padding, 2., &pending, Some(&hold), false));
                assert!(targets.relocated(moved, padding, 2., &pending, Some(&hold), false));
                assert_eq!(targets.face.painted(), moved);
                assert_eq!(Half::at(targets.face.painted(), face.center()), None);
                assert!(!targets.relocated(face, padding, 2., &pending, None, false));
            }
        }
    }

    #[test]
    fn touch_padding_and_display_scale_have_distinct_effects_on_stepper_holds() {
        let now = Instant::now();
        let targets = Targets::default();
        let pending = crate::touch::PendingPress::default();
        let mouse = Hold::begin(Half::Up, now);
        let touch = Hold::touch(Half::Down, now);
        let face = Bounds::new(point(px(170.), px(88.)), size(px(20.), px(24.)));
        let mut snapped = face;
        snapped.origin.x += px(0.5);
        let padding = Some(size(px(44.), px(88.)));
        assert!(!targets.relocated(face, None, 1., &pending, None, false));
        assert!(!targets.relocated(face, padding, 1., &pending, Some(&mouse), false));
        assert!(!targets.relocated(snapped, padding, 2., &pending, Some(&mouse), false));
        assert!(targets.relocated(snapped, None, 2., &pending, Some(&touch), false));
        assert!(targets.relocated(snapped, padding, 2., &pending, None, true));
        // The same half-point shift without a scale change is real movement.
        assert!(targets.relocated(face, padding, 2., &pending, Some(&mouse), false));
    }

    #[test]
    fn crossing_and_reentry_share_one_repeat_clock_without_catching_up() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let mut press = Hold::begin(Half::Up, start);
        press.retarget(None, at(70));
        press.retarget(Some(Half::Up), at(250));
        assert_eq!(press.tick(at(499)), None);
        assert_eq!(press.tick(at(500)), Some(Half::Up));
        press.retarget(Some(Half::Down), at(590));
        assert_eq!(press.tick(at(599)), None);
        assert_eq!(press.tick(at(600)), Some(Half::Down));
        press.retarget(None, at(630));
        assert_eq!(press.tick(at(1200)), None);
        press.retarget(Some(Half::Down), at(1300));
        assert_eq!(press.tick(at(1301)), None);
        assert_eq!(press.tick(at(1400)), Some(Half::Down));
        assert_eq!(press.tick(at(1870)), Some(Half::Down));
        assert_eq!(press.tick(at(1871)), None);
        assert_eq!(press.tick(at(1970)), Some(Half::Down));
    }

    #[test]
    fn a_scrolling_contact_yields_early_drags_and_offsets_only_the_first_tick() {
        let down = Instant::now();
        let at = |ms| down + Duration::from_millis(ms);
        let contact = Contact {
            down,
            can_scroll: true,
        };
        for crossed in [false, true] {
            for ms in [80, 133, 149] {
                assert!(!contact.accepts_drag(at(ms), crossed));
            }
            for ms in [150, 220, 267, 500] {
                assert!(contact.accepts_drag(at(ms), crossed));
            }
        }
        let mut hold = Hold::touch(Half::Up, contact.armed_at());
        assert_eq!(hold.tick(at(651)), None);
        assert_eq!(hold.tick(at(652)), Some(Half::Up));
        hold.retarget(Some(Half::Down), at(700));
        for ms in [1154, 1656, 2158, 2660, 2762] {
            assert_eq!(hold.tick(at(ms - 1)), None);
            assert_eq!(hold.tick(at(ms)), Some(Half::Down));
        }
        let plain = Contact {
            down,
            can_scroll: false,
        };
        assert!(plain.accepts_drag(at(80), true));
        assert!(!plain.accepts_drag(at(220), false));
        assert_eq!(Hold::touch(Half::Up, plain.armed_at()).next, at(502));
    }

    #[test]
    fn touch_holds_cross_the_seam_without_restarting_acceleration() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let mut hold = Hold::touch(Half::Up, start);
        for (step, ms) in [(1, 502), (2, 1004), (3, 1506), (4, 2008), (5, 2510)] {
            assert_eq!(hold.tick(at(ms - 1)), None);
            assert_eq!(hold.tick(at(ms)), Some(Half::Up));
            assert_eq!(hold.touch_steps, Some(step));
        }
        hold.retarget(Some(Half::Down), at(2560));
        for n in 1..=15 {
            let ms = 2510 + 102 * n;
            assert_eq!(hold.tick(at(ms - 1)), None);
            assert_eq!(hold.tick(at(ms)), Some(Half::Down));
        }
        hold.retarget(Some(Half::Up), at(4050));
        for n in 1..=23 {
            let ms = 4040 + 52 * n;
            assert_eq!(hold.tick(at(ms - 1)), None);
            assert_eq!(hold.tick(at(ms)), Some(Half::Up));
        }
        assert_eq!(hold.tick(at(5250)), None);
        assert_eq!(hold.touch_steps, Some(43));
        assert_eq!(hold.tick(at(7000)), Some(Half::Up));
        assert_eq!(hold.tick(at(7001)), None);
        assert_eq!(hold.tick(at(7052)), Some(Half::Up));
    }

    #[test]
    fn a_paused_touch_preserves_the_first_deadline_and_skips_stalled_ticks() {
        let start = Instant::now();
        let at = |ms| start + Duration::from_millis(ms);
        let mut hold = Hold::touch(Half::Down, start);
        hold.retarget(None, at(100));
        hold.retarget(Some(Half::Up), at(265));
        assert_eq!(hold.tick(at(501)), None);
        assert_eq!(hold.tick(at(502)), Some(Half::Up));
        hold.retarget(None, at(580));
        assert_eq!(hold.tick(at(1500)), None);
        hold.retarget(Some(Half::Down), at(1600));
        assert_eq!(hold.tick(at(2101)), None);
        assert_eq!(hold.tick(at(2102)), Some(Half::Down));
    }

    #[test]
    fn both_halves_stop_at_bounds_and_allow_short_last_steps() {
        let s = GlassValueRange::new(-1.0..=4.0).step(2.);
        assert!(!Half::Down.available(s, -1.));
        assert!(!Half::Up.available(s, 4.));
        assert_eq!(s.key(3., "up"), Some(4.));
        assert_eq!(s.key(4., "down"), Some(3.));
    }
    #[test]
    fn seam_and_outside_are_unambiguous() {
        let b = Bounds::new(point(px(5.), px(7.)), size(px(20.), px(24.)));
        assert_eq!(Half::at(b, point(px(15.), px(18.9))), Some(Half::Up));
        assert_eq!(Half::at(b, point(px(15.), px(19.))), Some(Half::Down));
        assert_eq!(Half::at(b, point(px(30.), px(19.))), None);
    }
}

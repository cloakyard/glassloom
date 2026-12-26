//! The two halves of a macOS-style stepper share one numeric value and focus stop.
use crate::{
    GlassSurface,
    value_range::{Adjust, GlassValueRange, Input},
};
use gpui::{
    App, Bounds, Context, Corners, ElementId, FocusHandle, Hsla, KeyDownEvent, MouseButton,
    MouseMoveEvent, MouseUpEvent, PathBuilder, Pixels, Point, SharedString, Window,
    WindowAppearance, canvas, div, fill, point, prelude::*, px, rgb, rgba, size,
};
use std::{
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
    fn key(self) -> &'static str {
        match self {
            Self::Up => "up",
            Self::Down => "down",
        }
    }
    fn target(self, scale: GlassValueRange, value: f64) -> Option<f64> {
        Input::Key(self.key()).resolve(scale, value, &mut None)
    }
    fn available(self, scale: GlassValueRange, value: f64) -> bool {
        self.target(scale, value).is_some()
    }
}

// A mouse press owns the repeat clock until release. Leaving either half
// pauses it, while re-entering or crossing the seam retargets the next tick.
struct Hold {
    over: Option<Half>,
    next: Instant,
}

impl Hold {
    fn begin(half: Half, now: Instant) -> Self {
        Self {
            over: Some(half),
            next: now + INITIAL_DELAY,
        }
    }

    fn retarget(&mut self, over: Option<Half>, now: Instant) {
        if self.over.is_none() && over.is_some() && self.next <= now {
            self.next = now + INTERVAL;
        }
        self.over = over;
    }

    fn tick(&mut self, now: Instant) -> Option<Half> {
        let half = self.over?;
        if now < self.next {
            return None;
        }
        self.next += INTERVAL;
        if self.next <= now {
            self.next = now + INTERVAL;
        }
        Some(half)
    }
}

struct State {
    focus: FocusHandle,
    bounds: Bounds<Pixels>,
    value: f64,
    hold: Option<Hold>,
    repeat: Option<gpui::Task<()>>,
    adjust: Option<(GlassValueRange, Adjust)>,
}

impl State {
    fn stop(&mut self, cx: &mut Context<Self>) {
        self.repeat = None;
        if self.hold.take().is_some() {
            cx.notify();
        }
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
                    if !w.is_window_active() {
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
            opaque: false,
            change: Rc::new(on_change),
        }
    }
    /// Reserve a touch area split into equal upper and lower halves around
    /// the native face. A 44 × 88 area gives each action 44 × 44.
    /// Crossing the seam cancels the tap. Holding never starts mouse repeat.
    pub fn in_touch_target(mut self, size: gpui::Size<Pixels>) -> impl IntoElement {
        let scale = self.scale;
        let value = scale.snap(self.value);
        let change = self.change.clone();
        let disabled = self.disabled;
        let size = gpui::size(size.width.max(px(20.)), size.height.max(face_height()));
        self.touch_size = Some(size);
        crate::touch::tap_regions(self, size, gpui::Axis::Vertical, 2, move |index, w, cx| {
            let half = if index == 0 { Half::Up } else { Half::Down };
            if !disabled && let Some(next) = half.target(scale, value) {
                change(next, w, cx);
            }
        })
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
                bounds: Default::default(),
                value,
                hold: None,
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
                // Keyboard and accessibility take ownership even if the
                // requested value is already displayed. Only the original
                // mouse press and its timer may leave that hold armed.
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
        let held = state.update(cx, |s, cx| {
            s.value = value;
            s.adjust = Some((scale, adjust.clone()));
            if disabled {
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
        let focused = !disabled && focus.is_focused(window) && window.is_window_active();
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let opaque =
            crate::control_style::solid_track(window, self.opaque, self.strength.is_some());
        let mac26 = crate::control_style::macos_26();
        let material = (self.strength.is_some() || opaque).then(|| {
            GlassSurface::at_strength(self.strength.unwrap_or(0.5), px(5.))
                .opaque(opaque)
                .with_adaptive_foreground(window)
        });
        let preview = window
            .touch_preview(state.entity_id())
            .map(|index| if index == 0 { Half::Up } else { Half::Down });
        let paint_state = state.clone();
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let peer_spec = (self.label, focus.clone(), adjust.clone());
        #[cfg(not(any(target_os = "macos", target_os = "windows", gpui_accesskit)))]
        let _ = self.label;
        let face = canvas(
            move |bounds, w, _| crate::touch::target(bounds, self.touch_size, w),
            move |bounds, hit, w, cx| {
                if !disabled {
                    let mid = bounds.center().y;
                    let owner = paint_state.entity_id();
                    // Keep the preview, cancellation and release on one display
                    // link. A layer hint switches Metal into a separate AppKit
                    // transaction in the middle of a direct-contact sequence.
                    crate::touch::on_stationary_contact(w, hit, move |at, w, cx| {
                        let half = if at.y < mid { Half::Up } else { Half::Down };
                        if half.available(scale, value) {
                            w.preview_touch(owner, usize::from(half == Half::Down), cx);
                        }
                    });
                }
                if paint_state.read(cx).bounds != bounds {
                    paint_state.update(cx, |s, _| s.bounds = bounds);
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
                // A stationary touch and a mouse hold share the highlight
                // and seam. Only the latter owns repeat and changes the value.
                let highlighted =
                    held.or_else(|| preview.filter(|h| !disabled && h.available(scale, value)));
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
                    // The 26.7.3 chevrons sit just left of center in both
                    // halves. The 27.2.1 reference has a rightward bias.
                    let offset = if mac26 { -0.3 } else { 0.2 };
                    let p = |x: f32, y: f32| center + point(px(x + offset), px(0.2 + y * sign));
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
                    // Register before mouse-down so a quick exit before the
                    // first pressed repaint cannot leave auto-repeat armed.
                    let tracking = paint_state.clone();
                    w.on_mouse_event(move |e: &MouseMoveEvent, phase, w, cx| {
                        if !phase.capture() || tracking.read(cx).hold.is_none() {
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
        control.when(!disabled, |el| {
            let up = state.clone();
            let release = move |_: &MouseUpEvent, _: &mut Window, cx: &mut App| {
                up.update(cx, |s, cx| s.stop(cx))
            };
            let down = adjust.clone();
            let keys = state.clone();
            el.track_focus(&focus)
                .tab_stop(true)
                .on_mouse_down(MouseButton::Left, move |e, w, cx| {
                    w.prevent_default();
                    let Some(half) = Half::at(state.read(cx).bounds, e.position) else {
                        return;
                    };
                    let Some(next) = half.target(scale, state.read(cx).value) else {
                        return;
                    };
                    state.update(cx, |s, cx| {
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
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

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

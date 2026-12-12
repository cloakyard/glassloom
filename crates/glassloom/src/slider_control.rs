//! A controlled horizontal slider. The lens changes shape independently of the hit area.
use crate::{GlassSliderThumb, GlassSurface, focus, pair_motion::reduced_motion};
use gpui::{
    App, Bounds, Context, ElementId, FocusHandle, Hsla, KeyDownEvent, MouseButton, MouseMoveEvent,
    MouseUpEvent, Pixels, SharedString, Window, WindowAppearance, canvas, div, fill, point,
    prelude::*, px, rgb, rgba, size,
};
use std::{ops::RangeInclusive, rc::Rc, time::Instant};

type Change = Rc<dyn Fn(f64, &mut Window, &mut App)>;
type Editing = Rc<dyn Fn(bool, &mut Window, &mut App)>;

#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Scale {
    pub min: f64,
    pub max: f64,
    step: Option<f64>,
}

impl Scale {
    fn new(range: RangeInclusive<f64>) -> Self {
        Self::for_control(range, "slider")
    }

    pub(crate) fn for_control(range: RangeInclusive<f64>, control: &str) -> Self {
        let (min, max) = range.into_inner();
        assert!(
            max > min && (max - min).is_finite(),
            "{control} requires a finite increasing range"
        );
        Self {
            min,
            max,
            step: None,
        }
    }

    pub(crate) fn stepped(mut self, step: f64, control: &str) -> Self {
        assert!(
            step.is_finite() && step > 0. && (self.span() / step).is_finite(),
            "{control} step must be finite and positive"
        );
        self.step = Some(step.min(self.span()));
        self
    }

    fn span(self) -> f64 {
        self.max - self.min
    }

    // Treat floating point noise at an exact multiple as a complete step.
    fn intervals(self, step: f64) -> f64 {
        let n = self.span() / step;
        if (n - n.round()).abs() <= 4. * f64::EPSILON * n {
            n.round()
        } else {
            n.ceil()
        }
    }

    pub(crate) fn snap(self, value: f64) -> f64 {
        if value.is_nan() || value <= self.min {
            return self.min;
        }
        if value >= self.max {
            return self.max;
        }
        let Some(step) = self.step else { return value };
        // The upper endpoint remains reachable even for a partial last interval.
        let low = self.min + ((value - self.min) / step).floor() * step;
        let high = (low + step).min(self.max);
        let n = ((value - self.min) / step).round();
        let snapped =
            if n >= self.intervals(step) || (high == self.max && value - low >= high - value) {
                high
            } else {
                self.min + n * step
            };
        snapped.clamp(self.min, self.max)
    }

    pub(crate) fn fraction(self, value: f64) -> f32 {
        ((self.snap(value) - self.min) / self.span()) as f32
    }

    pub(crate) fn increment(self) -> f64 {
        self.step.unwrap_or(self.span() / 100.)
    }

    pub(crate) fn key(self, value: f64, key: &str) -> Option<f64> {
        let by = match key {
            "left" | "down" => -1.,
            "right" | "up" => 1.,
            "pageup" => 10.,
            "pagedown" => -10.,
            "home" => return Some(self.min),
            "end" => return Some(self.max),
            _ => return None,
        };
        if let Some(step) = self.step {
            let index = if value >= self.max {
                self.intervals(step)
            } else {
                ((value - self.min) / step).round()
            };
            Some(self.snap(self.min + (index + by) * step))
        } else {
            Some(self.snap(value + by * self.increment()))
        }
    }

    fn at(self, bounds: Bounds<Pixels>, x: Pixels) -> f64 {
        let fraction = (x - bounds.left() - px(15.)) / travel(bounds);
        self.snap(self.min + f64::from(fraction.clamp(0., 1.)) * self.span())
    }
}

fn travel(bounds: Bounds<Pixels>) -> Pixels {
    (bounds.size.width - px(30.)).max(px(1.))
}

#[derive(Clone, Copy)]
pub(crate) enum Input {
    Pointer(f64),
    Drag(f64),
    Set(f64),
    Key(&'static str),
}

impl Input {
    pub(crate) fn resolve(
        self,
        scale: Scale,
        old: f64,
        last_pointer: &mut Option<f64>,
    ) -> Option<f64> {
        let next = match self {
            // macOS repeats a stationary drag. The host may have rounded the
            // last continuous request before rendering it back to us.
            Self::Pointer(n) | Self::Drag(n) => {
                if last_pointer.replace(n) == Some(n) {
                    return None;
                }
                n
            }
            Self::Key(key) => scale.key(old, key)?,
            Self::Set(n) => scale.snap(n),
        };
        if next == old {
            return None;
        }
        if !matches!(self, Self::Pointer(_) | Self::Drag(_)) {
            *last_pointer = None;
        }
        Some(next)
    }
}

pub(crate) type Adjust = Rc<dyn Fn(Input, &mut Window, &mut App)>;

// A short visual response to a continuous edit. Store fractions so a resize
// scales both ends together. The app and accessibility always get the real value.
#[derive(Clone, Copy)]
struct Follow {
    from: f32,
    to: f32,
    moved: Instant,
}

impl Follow {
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

struct State {
    follow: Option<Follow>,
    focus: FocusHandle,
    thumb: GlassSliderThumb,
    bounds: Bounds<Pixels>,
    last_pointer_value: Option<f64>,
    value: f64,
    editing: Option<Editing>,
}

impl State {
    fn end(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        if self.thumb.is_pressed() {
            self.follow = None;
            self.thumb.release();
            cx.notify();
            if let Some(edit) = &self.editing {
                edit(false, w, cx);
            }
        }
    }
}

/// A horizontal slider with a host-owned value. Give each slider a stable ID.
/// The range must be finite and increasing. Pointer edits are continuous unless
/// a step is supplied. The host should publish each requested value and redraw.
#[derive(IntoElement)]
pub struct GlassSlider {
    id: ElementId,
    label: SharedString,
    scale: Scale,
    value: f64,
    change: Change,
    editing: Option<Editing>,
    focus: Option<FocusHandle>,
    disabled: bool,
    ticks: bool,
    smooth_tracking: bool,
    strength: f32,
    opaque: bool,
    reduce_motion: bool,
    accent: Option<Hsla>,
    track: Option<Hsla>,
}

impl GlassSlider {
    pub fn new(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        range: RangeInclusive<f64>,
        value: f64,
        on_change: impl Fn(f64, &mut Window, &mut App) + 'static,
    ) -> Self {
        Self {
            id: id.into(),
            label: label.into(),
            scale: Scale::new(range),
            value,
            change: Rc::new(on_change),
            editing: None,
            focus: None,
            disabled: false,
            ticks: false,
            smooth_tracking: false,
            strength: 0.,
            opaque: false,
            reduce_motion: false,
            accent: None,
            track: None,
        }
    }
    /// Snap to multiples of a positive step measured from the lower limit.
    pub fn step(mut self, step: f64) -> Self {
        self.scale = self.scale.stepped(step, "slider");
        self
    }
    /// Show tick marks for stepped values when there is space for them.
    pub fn ticks(mut self, show: bool) -> Self {
        self.ticks = show;
        self
    }
    /// Notify the host on pointer down and once on release or interruption.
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
    /// still publishes each snapped value immediately. This opt-in uses early frames
    /// in active three-buffer Mac windows. Reduce Motion uses direct tracking.
    pub fn smooth_tracking(mut self, enabled: bool) -> Self {
        self.smooth_tracking = enabled;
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
            cx.on_blur(&focus, w, State::end).detach();
            cx.observe_window_activation(w, |s: &mut State, w, cx| {
                if !w.is_window_active() {
                    s.end(w, cx);
                }
            })
            .detach();
            State {
                follow: None,
                focus,
                thumb: Default::default(),
                bounds: Default::default(),
                last_pointer_value: None,
                value,
                editing: None,
            }
        });
        let focus = state.read(cx).focus.clone();
        if disabled && focus.is_focused(window) {
            #[cfg(gpui_accesskit)]
            window.blur(cx);
            #[cfg(not(gpui_accesskit))]
            window.blur();
        }
        let reduced = self.reduce_motion || reduced_motion(cx);
        let smooth = self.smooth_tracking && !reduced && !disabled;
        let (thumb, follow) = state.update(cx, |s, cx| {
            if !smooth {
                s.follow = None;
            }
            s.value = value;
            s.editing = self.editing;
            if disabled && s.thumb.is_pressed() {
                s.thumb = GlassSliderThumb::default();
                if let Some(edit) = s.editing.clone() {
                    window.defer(cx, move |w, cx| edit(false, w, cx));
                }
            }
            (s.thumb, s.follow)
        });
        let focused = !disabled && focus.is_focused(window) && window.is_window_active();
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let opacity = if disabled { 0.42 } else { 1. };
        let accent = self
            .accent
            .unwrap_or_else(|| rgb(if dark { 0x0a84ff } else { 0x007aff }).into());
        let track = self
            .track
            .unwrap_or_else(|| rgba(if dark { 0xffffff38 } else { 0x00000024 }).into());
        let change = self.change;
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
                let next = input.resolve(scale, s.value, &mut s.last_pointer_value)?;
                let previous = s.value;
                s.follow = None;
                s.value = next;
                cx.notify();
                Some((previous, next))
            });
            if let Some((previous, next)) = next {
                change(next, w, cx);
                if smooth && matches!(input, Input::Drag(_)) && crate::request_glass_frame(w) {
                    target.update(cx, |s, _| {
                        if s.thumb.is_pressed() {
                            s.follow = Some(Follow {
                                from: scale.fraction(previous),
                                to: scale.fraction(next),
                                moved: Instant::now(),
                            });
                        }
                    });
                }
            }
        });
        let tracking = state.clone();
        let drag = adjust.clone();
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let peer_spec = (self.label, focus.clone(), adjust.clone());
        let face = canvas(
            |_, _, _| (),
            move |bounds: Bounds<Pixels>, _, w, _cx| {
                let length = travel(bounds);
                let x = bounds.left() + px(15.);
                let y = bounds.center().y;
                let target = length * scale.fraction(value);
                let offset = follow.map_or(target, |f| f.offset(target, length, Instant::now()));
                if focused {
                    w.paint_quad(
                        gpui::outline(bounds, rgba(0x2484ff98), Default::default())
                            .corner_radii(px(7.))
                            .border_widths(px(2.)),
                    );
                }
                for (width, color) in [(length, track), (offset, accent)] {
                    if width > px(0.) {
                        w.paint_quad(
                            fill(
                                Bounds::new(point(x, y - px(3.)), size(width, px(6.))),
                                color.opacity(opacity),
                            )
                            .corner_radii(px(3.)),
                        );
                    }
                }
                if self.ticks
                    && let Some(step) = scale.step
                {
                    let intervals = scale.intervals(step);
                    if intervals <= f64::from(f32::from(length)) / 5. {
                        for i in 1..intervals as u32 {
                            let at = length * ((f64::from(i) * step / scale.span()) as f32);
                            if length - at < px(4.) {
                                continue;
                            }
                            w.paint_quad(fill(
                                Bounds::new(
                                    point(x + at - px(0.5), y - px(2.)),
                                    size(px(1.), px(4.)),
                                ),
                                rgba(0xffffff99),
                            ));
                        }
                    }
                }
                thumb.paint_with_calibration(
                    point(x + offset, y),
                    Hsla::from(rgb(0xffffff)).opacity(opacity),
                    GlassSurface::at_strength(self.strength, px(16.)).opaque(self.opaque),
                    reduced,
                    w,
                    crate::GlassCalibration::for_window(w, _cx),
                );
                tracking.update(_cx, |s, _| s.bounds = bounds);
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
                                value,
                                !disabled,
                                focused,
                                action,
                            );
                        }
                    });
                }
                if !disabled {
                    w.on_mouse_event(move |e: &MouseMoveEvent, phase, w, cx| {
                        if !phase.capture() || !tracking.read(cx).thumb.is_pressed() {
                            return;
                        }
                        if e.pressed_button != Some(MouseButton::Left) {
                            tracking.update(cx, |s, cx| s.end(w, cx));
                            return;
                        }
                        tracking.update(cx, |s, cx| {
                            s.thumb.move_to(e.position.x);
                            cx.notify();
                        });
                        drag(Input::Drag(scale.at(bounds, e.position.x)), w, cx);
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
            .child(face);
        #[cfg(target_os = "windows")]
        let control = {
            use crate::windows_access::{self, Action, ActionData, Node, Role};
            let mut node = Node::new(Role::Slider);
            node.set_label(self.label.to_string());
            node.set_orientation(gpui::windows_accesskit::Orientation::Horizontal);
            node.set_min_numeric_value(scale.min);
            node.set_max_numeric_value(scale.max);
            node.set_numeric_value(value);
            node.set_numeric_value_step(scale.increment());
            node.set_numeric_value_jump((10. * scale.increment()).min(scale.span()));
            if disabled {
                node.set_disabled();
                node.set_read_only();
            } else {
                node.add_action(Action::Focus);
                node.add_action(Action::SetValue);
            }
            let handle = focus.clone();
            let set = adjust.clone();
            control.relative().child(windows_access::control(
                None,
                None,
                node,
                Some(handle.clone()),
                move |request, w, cx| match (request.action, request.data) {
                    (Action::Focus, _) => focus::focus(&handle, w, cx),
                    (Action::SetValue, Some(ActionData::NumericValue(n))) if n.is_finite() => {
                        set(Input::Set(n), w, cx)
                    }
                    _ => {}
                },
            ))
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
                if !released.read(cx).thumb.is_pressed() {
                    return;
                }
                up(
                    Input::Pointer(scale.at(released.read(cx).bounds, e.position.x)),
                    w,
                    cx,
                );
                released.update(cx, |s, cx| s.end(w, cx));
            };
            el.track_focus(&focus)
                .tab_stop(true)
                .cursor_pointer()
                .on_mouse_down(MouseButton::Left, move |e, w, cx| {
                    focus::focus(&focus, w, cx);
                    pressed.update(cx, |s, cx| {
                        s.follow = None;
                        s.last_pointer_value = None;
                        s.thumb.press(e.position.x);
                        if let Some(edit) = &s.editing {
                            edit(true, w, cx);
                        }
                        cx.notify();
                    });
                    down(
                        Input::Pointer(scale.at(pressed.read(cx).bounds, e.position.x)),
                        w,
                        cx,
                    );
                    cx.stop_propagation();
                })
                .on_mouse_up(MouseButton::Left, release.clone())
                .on_mouse_up_out(MouseButton::Left, release)
                .on_key_down(move |event: &KeyDownEvent, w, cx| {
                    if event.keystroke.modifiers != Default::default() {
                        return;
                    }
                    let key = event.keystroke.key.as_str();
                    if key == "escape" && state.read(cx).thumb.is_pressed() {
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

    fn discrete(min: f64, max: f64, step: f64) -> Scale {
        Scale {
            min,
            max,
            step: Some(step),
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
        let scale = Scale::new(0.0..=100.);
        let mut last = None;
        let drag = Input::Drag(37.125);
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
        let decimal = discrete(0.1, 0.4, 0.1);
        assert!((decimal.key(0.4, "left").unwrap() - 0.3).abs() < 1e-12);
    }

    #[test]
    fn continuous_pointer_values_and_keyboard_limits() {
        let scale = Scale::new(0.0..=1.0);
        assert_eq!(scale.snap(0.12345), 0.12345);
        assert_eq!(scale.key(0., "pageup"), Some(0.1));
        assert_eq!(scale.key(1., "pagedown"), Some(0.9));
        assert_eq!(scale.key(0.6, "home"), Some(0.));
        assert_eq!(scale.key(0.1, "end"), Some(1.));
        assert_eq!(scale.snap(f64::NAN), 0.);
        assert_eq!(scale.snap(f64::INFINITY), 1.);
    }

    #[test]
    #[should_panic(expected = "slider requires a finite increasing range")]
    fn reject_empty_range() {
        Scale::new(1.0..=1.0);
    }

    #[test]
    #[should_panic(expected = "slider step")]
    fn reject_invalid_step() {
        GlassSlider::new("invalid", "Invalid", 0.0..=1.0, 0., |_, _, _| {}).step(0.);
    }
}

//! Two ordinary GPUI children separated by a draggable, one-point rule.
use gpui::{
    Along, AnyElement, App, Axis, Bounds, Context, CursorStyle, ElementId, FocusHandle,
    KeyDownEvent, MouseButton, MouseMoveEvent, MouseUpEvent, Pixels, SharedString, Window,
    WindowAppearance, canvas, div, prelude::*, px, rgb, rgba,
};
use std::rc::Rc;

type Resize = Rc<dyn Fn(Pixels, &mut Window, &mut App)>;

#[derive(Clone, Copy)]
struct Limits {
    first: Pixels,
    second: Pixels,
}

impl Limits {
    fn constrain(self, requested: Pixels, span: Pixels) -> Pixels {
        let upper = (span - px(1.) - self.second).max(self.first);
        requested.clamp(self.first, upper)
    }
}

struct State {
    focus: FocusHandle,
    preferred: Option<Pixels>,
    span: Pixels,
    // Pointer coordinate and leading pane size at mouse-down. Keep this
    // origin when clamped, including when the pointer reverses direction.
    grab: Option<(Pixels, Pixels)>,
    keyboard: bool,
}

impl State {
    fn position(&self, limits: Limits) -> Pixels {
        limits.constrain(
            self.preferred.unwrap_or((self.span - px(1.)) * 0.5),
            self.span,
        )
    }
    fn end(&mut self, cx: &mut Context<Self>) {
        self.grab = None;
        self.keyboard = true;
        cx.notify();
    }
}

#[derive(Clone, Copy)]
enum Change {
    Pointer(Pixels),
    Step(f32),
    Start,
    End,
    #[cfg(gpui_accesskit)]
    Set(Pixels),
}

fn key(axis: Axis, key: &str) -> Option<Change> {
    Some(match (axis, key) {
        (Axis::Horizontal, "left") | (Axis::Vertical, "up") => Change::Step(-8.),
        (Axis::Horizontal, "right") | (Axis::Vertical, "down") => Change::Step(8.),
        (_, "home") => Change::Start,
        (_, "end") => Change::End,
        _ => return None,
    })
}

/// Two resizable panes that fill a bounded parent. The leading pane starts at
/// half the available space. A stable ID retains the user's size while mounted.
#[derive(IntoElement)]
pub struct GlassSplitView {
    id: ElementId,
    axis: Axis,
    first: AnyElement,
    second: AnyElement,
    limits: Limits,
    initial: Option<Pixels>,
    label: SharedString,
    resize: Option<Resize>,
}

impl GlassSplitView {
    /// Arrange left and right panes with a vertical divider.
    pub fn horizontal(
        id: impl Into<ElementId>,
        left: impl IntoElement,
        right: impl IntoElement,
    ) -> Self {
        Self {
            id: id.into(),
            axis: Axis::Horizontal,
            first: left.into_any_element(),
            second: right.into_any_element(),
            limits: Limits {
                first: px(0.),
                second: px(0.),
            },
            initial: None,
            label: "Resize panes".into(),
            resize: None,
        }
    }

    /// Arrange upper and lower panes with a horizontal divider.
    pub fn vertical(
        id: impl Into<ElementId>,
        top: impl IntoElement,
        bottom: impl IntoElement,
    ) -> Self {
        Self {
            axis: Axis::Vertical,
            ..Self::horizontal(id, top, bottom)
        }
    }

    /// Reserve minimum sizes along the split axis. A parent smaller than
    /// their sum plus the divider clips the overflow at its trailing edge.
    pub fn minimums(mut self, first: Pixels, second: Pixels) -> Self {
        self.limits = Limits {
            first: valid(first),
            second: valid(second),
        };
        self
    }

    /// Restore a previously saved leading width or height on first mount.
    pub fn initial_size(mut self, size: Pixels) -> Self {
        self.initial = Some(valid(size));
        self
    }

    /// Give the divider a descriptive name for accessibility.
    pub fn label(mut self, label: impl Into<SharedString>) -> Self {
        self.label = label.into();
        self
    }

    /// Observe user changes in logical pixels, excluding the divider.
    pub fn on_resize(mut self, callback: impl Fn(Pixels, &mut Window, &mut App) + 'static) -> Self {
        self.resize = Some(Rc::new(callback));
        self
    }
}

fn valid(value: Pixels) -> Pixels {
    if f32::from(value).is_finite() {
        value.max(px(0.))
    } else {
        px(0.)
    }
}

impl RenderOnce for GlassSplitView {
    fn render(self, w: &mut Window, cx: &mut App) -> impl IntoElement {
        let Self {
            id,
            axis,
            first,
            second,
            limits,
            initial,
            label: _label,
            resize,
        } = self;
        let state = w.use_keyed_state(id.clone(), cx, |w, cx| {
            let focus = cx.focus_handle().tab_stop(true);
            cx.on_blur(&focus, w, |s: &mut State, _, cx| s.end(cx))
                .detach();
            cx.observe_window_activation(w, |s: &mut State, w, cx| {
                if !w.is_window_active() {
                    s.end(cx);
                }
            })
            .detach();
            State {
                focus,
                preferred: initial,
                span: px(0.),
                grab: None,
                keyboard: true,
            }
        });
        let s = state.read(cx);
        let focus = s.focus.clone();
        let focused = s.keyboard && focus.is_focused(w) && w.is_window_active();
        let preferred = s.preferred;
        let horizontal = axis == Axis::Horizontal;
        let target = state.clone();
        let change = Rc::new(move |action: Change, w: &mut Window, cx: &mut App| {
            let changed = target.update(cx, |s, cx| {
                let old = s.position(limits);
                let requested = match action {
                    Change::Pointer(pointer) => {
                        let (down, start) = s.grab?;
                        start + (pointer - down)
                    }
                    Change::Step(delta) => old + px(delta),
                    Change::Start => px(0.),
                    Change::End => s.span,
                    #[cfg(gpui_accesskit)]
                    Change::Set(value) => value,
                };
                let next = limits.constrain(requested, s.span);
                if !matches!(action, Change::Pointer(_)) {
                    s.keyboard = true;
                    s.grab = None;
                    cx.notify();
                }
                if next == old {
                    return None;
                }
                s.preferred = Some(next);
                cx.notify();
                Some(next)
            });
            if let (Some(value), Some(handler)) = (changed, &resize) {
                handler(value, w, cx);
            }
        });
        let tracking = state.clone();
        let drag = change.clone();
        let measure = canvas(
            |_, _, _| (),
            move |bounds: Bounds<Pixels>, _, w, cx| {
                let span = bounds.size.along(axis);
                if tracking.read(cx).span != span {
                    tracking.update(cx, |s, cx| {
                        s.span = span;
                        cx.notify();
                    });
                }
                w.on_mouse_event(move |e: &MouseMoveEvent, phase, w, cx| {
                    if !phase.capture() || tracking.read(cx).grab.is_none() {
                        return;
                    }
                    if e.pressed_button == Some(MouseButton::Left) {
                        drag(Change::Pointer(e.position.along(axis)), w, cx);
                    } else {
                        tracking.update(cx, |s, _| s.grab = None);
                    }
                });
            },
        )
        .absolute()
        .size_full();

        let up = change.clone();
        let released = state.clone();
        let release = move |e: &MouseUpEvent, w: &mut Window, cx: &mut App| {
            if released.read(cx).grab.is_some() {
                up(Change::Pointer(e.position.along(axis)), w, cx);
                released.update(cx, |s, _| s.grab = None);
                cx.stop_propagation();
            }
        };
        let pressed = state.clone();
        let handle = div()
            .id("divider")
            .absolute()
            .occlude()
            .track_focus(&focus)
            .tab_stop(true)
            .when_else(
                horizontal,
                |el| {
                    el.left(px(-3.))
                        .w(px(7.))
                        .h_full()
                        .cursor(CursorStyle::ResizeColumn)
                },
                |el| {
                    el.top(px(-3.))
                        .h(px(7.))
                        .w_full()
                        .cursor(CursorStyle::ResizeRow)
                },
            )
            .when(focused, |el| el.bg(rgba(0x007aff66)));
        #[cfg(gpui_accesskit)]
        let handle = {
            let inc = change.clone();
            let dec = change.clone();
            let set = change.clone();
            let s = state.read(cx);
            handle
                .role(gpui::Role::Splitter)
                .aria_label(_label)
                .aria_orientation(if horizontal {
                    gpui::Orientation::Vertical
                } else {
                    gpui::Orientation::Horizontal
                })
                .aria_min_numeric_value(f32::from(limits.first) as f64)
                .aria_max_numeric_value(f32::from(limits.constrain(s.span, s.span)) as f64)
                .aria_numeric_value(f32::from(s.position(limits)) as f64)
                .aria_numeric_value_step(8.)
                .on_a11y_action(gpui::AccessibleAction::Increment, move |_, w, cx| {
                    inc(Change::Step(8.), w, cx)
                })
                .on_a11y_action(gpui::AccessibleAction::Decrement, move |_, w, cx| {
                    dec(Change::Step(-8.), w, cx)
                })
                .on_a11y_action(gpui::AccessibleAction::SetValue, move |data, w, cx| {
                    if let Some(gpui::accesskit::ActionData::NumericValue(value)) = data
                        && (*value as f32).is_finite()
                    {
                        set(Change::Set(px(*value as f32)), w, cx);
                    }
                })
        };
        let handle = handle
            .on_mouse_down(MouseButton::Left, move |e, w, cx| {
                crate::focus::focus(&focus, w, cx);
                pressed.update(cx, |s, cx| {
                    s.grab = Some((e.position.along(axis), s.position(limits)));
                    s.keyboard = false;
                    cx.notify();
                });
                cx.stop_propagation();
            })
            .on_mouse_up(MouseButton::Left, release.clone())
            .on_mouse_up_out(MouseButton::Left, release)
            .on_key_down(move |event: &KeyDownEvent, w, cx| {
                if event.keystroke.modifiers == Default::default()
                    && let Some(action) = key(axis, &event.keystroke.key)
                {
                    change(action, w, cx);
                    w.prevent_default();
                    cx.stop_propagation();
                }
            });
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let divider = div()
            .relative()
            .flex_none()
            .bg(rgb(if dark { 0x393939 } else { 0xe5e5e5 }))
            .when_else(
                horizontal,
                |el| el.w(px(1.)).h_full(),
                |el| el.h(px(1.)).w_full(),
            )
            .child(handle);
        let leading = div().overflow_hidden().child(first).when_else(
            horizontal,
            |el| el.min_w(limits.first).h_full(),
            |el| el.min_h(limits.first).w_full(),
        );
        let leading = match preferred {
            None => leading.flex_1(),
            Some(size) => leading.flex_basis(size),
        };
        let trailing = div().overflow_hidden().flex_1().child(second).when_else(
            horizontal,
            |el| el.min_w(limits.second).h_full(),
            |el| el.min_h(limits.second).w_full(),
        );
        div()
            .id(id)
            .relative()
            .size_full()
            .overflow_hidden()
            .flex()
            .when_else(horizontal, |el| el.flex_row(), |el| el.flex_col())
            .child(measure)
            .child(leading)
            .child(divider)
            .child(trailing)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn divider_consumes_one_point_and_respects_asymmetric_limits() {
        let limits = Limits {
            first: px(88.),
            second: px(112.),
        };
        assert_eq!(limits.constrain(px(-30.), px(400.)), px(88.));
        assert_eq!(limits.constrain(px(399.), px(400.)), px(287.));
        assert_eq!(limits.constrain(px(199.5), px(400.)), px(199.5));
        assert_eq!(limits.constrain(px(160.), px(201.)), px(88.));
        assert_eq!(limits.constrain(px(40.), px(150.)), px(88.));
    }

    #[test]
    fn only_the_split_axis_accepts_arrow_keys() {
        assert!(key(Axis::Horizontal, "down").is_none());
        assert!(key(Axis::Vertical, "left").is_none());
        assert!(matches!(key(Axis::Vertical, "up"), Some(Change::Step(-8.))));
        assert!(matches!(
            key(Axis::Horizontal, "right"),
            Some(Change::Step(8.))
        ));
        assert!(matches!(key(Axis::Horizontal, "home"), Some(Change::Start)));
        assert!(matches!(key(Axis::Vertical, "end"), Some(Change::End)));
    }

    #[test]
    fn invalid_preferences_cannot_reach_layout() {
        for n in [f32::NAN, f32::INFINITY, f32::NEG_INFINITY, -1.] {
            assert_eq!(valid(px(n)), px(0.));
        }
    }
}

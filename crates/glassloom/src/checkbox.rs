//! The desktop checkbox style of a SwiftUI Toggle.
use crate::button::{DirectAction, PressAction, Tracking};
use gpui::{
    App, Bounds, Context, ElementId, FocusHandle, Hsla, KeyDownEvent, MouseButton, MouseUpEvent,
    PathBuilder, Pixels, SharedString, Window, WindowAppearance, canvas, div, fill, point,
    prelude::*, px, rgb, rgba, size,
};
use std::{cell::Cell, rc::Rc};

/// A mixed selection describes a collection, never a third value written to an item.
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub enum CheckState {
    #[default]
    Off,
    On,
    Mixed,
}

impl From<bool> for CheckState {
    fn from(value: bool) -> Self {
        if value { Self::On } else { Self::Off }
    }
}

#[cfg(gpui_accesskit)]
use gpui::Toggled;
#[cfg(all(target_os = "windows", not(gpui_accesskit)))]
use gpui::windows_accesskit::Toggled;

#[cfg(any(gpui_accesskit, target_os = "windows"))]
impl From<CheckState> for Toggled {
    fn from(state: CheckState) -> Self {
        match state {
            CheckState::Mixed => Self::Mixed,
            CheckState::On => true.into(),
            CheckState::Off => false.into(),
        }
    }
}

impl CheckState {
    /// Summarize a set of values. Empty selections have no aggregate state.
    pub fn from_values(values: impl IntoIterator<Item = bool>) -> Option<Self> {
        let mut values = values.into_iter();
        let first = values.next()?;
        Some(if values.any(|v| v != first) {
            Self::Mixed
        } else {
            first.into()
        })
    }

    /// SwiftUI checks every source when activating a mixed checkbox.
    pub fn next_value(self) -> bool {
        self != Self::On
    }

    // All targets and input devices share one action for exactly one
    // render. The next render always begins from the host's value.
    pub(crate) fn toggle_action(
        self,
        change: impl Fn(bool, &mut Window, &mut App) + 'static,
    ) -> impl Fn(&mut Window, &mut App) {
        let request = self.requests();
        move |w, cx| change(request(), w, cx)
    }

    fn requests(self) -> impl Fn() -> bool {
        let latest = Cell::new(self);
        move || {
            let next = latest.get().next_value();
            latest.set(next.into());
            next
        }
    }
}

struct State {
    direct: DirectAction,
    focus: FocusHandle,
    tracking: Tracking,
}

impl State {
    fn track(&mut self, next: Tracking, cx: &mut Context<Self>) {
        if self.tracking != next {
            self.tracking = next;
            cx.notify();
        }
    }
}

/// A host-controlled checkbox with a clickable label. The callback receives
/// the requested Boolean for every selected item. Publish it and notify the view.
#[derive(IntoElement)]
pub struct GlassCheckbox {
    id: ElementId,
    label: SharedString,
    value: CheckState,
    press: PressAction,
    focus: Option<FocusHandle>,
    disabled: bool,
    hidden_label: bool,
    touch_size: Option<gpui::Size<Pixels>>,
    accent: Option<Hsla>,
}

impl GlassCheckbox {
    pub fn new(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        value: impl Into<CheckState>,
        on_change: impl Fn(bool, &mut Window, &mut App) + 'static,
    ) -> Self {
        let value = value.into();
        Self {
            id: id.into(),
            label: label.into(),
            value,
            press: Rc::new(value.toggle_action(on_change)),
            focus: None,
            disabled: false,
            hidden_label: false,
            touch_size: None,
            accent: None,
        }
    }
    /// Center the box and its optional label in a reserved touch area.
    /// Give the area at least the width of the labeled control. Only direct
    /// taps use the padding. A mixed value resolves to checked as usual.
    pub fn in_touch_target(mut self, size: gpui::Size<Pixels>) -> impl IntoElement {
        self.touch_size = Some(size);
        self
    }

    /// Keep the accessible name even when only the box is visible.
    pub fn labels_hidden(mut self, hidden: bool) -> Self {
        self.hidden_label = hidden;
        self
    }
    pub fn track_focus(mut self, focus: &FocusHandle) -> Self {
        self.focus = Some(focus.clone());
        self
    }
    pub fn disabled(mut self, disabled: bool) -> Self {
        self.disabled = disabled;
        self
    }
    pub fn accent(mut self, color: impl Into<Hsla>) -> Self {
        self.accent = Some(color.into());
        self
    }
}

// One outline in points, shared by native paths and the Linux glyph atlas.
enum Segment {
    Line(f32, f32),
    Quad(f32, f32, f32, f32),
}

const START: (f32, f32) = (-4.56, 1.75);
const CHECK: [Segment; 6] = [
    Segment::Quad(-5.25, -0.15, -3.08, 0.34),
    Segment::Line(-1.15, 2.44),
    Segment::Line(3.23, -3.96),
    Segment::Quad(4.95, -5.15, 4.82, -2.83),
    Segment::Line(-0.31, 4.43),
    Segment::Quad(-1.02, 5.35, -1.92, 4.57),
];

#[cfg(all(target_os = "linux", gpui_accesskit))]
fn cached_check(bounds: Bounds<Pixels>, ink: Hsla, w: &mut Window, cx: &App) -> bool {
    // Compiling the path pipeline on the first click can stall software
    // Vulkan past the next click. Cache one alpha mask per device size.
    // GPUI tints it at paint time, including mixed-to-disabled transitions.
    static SVG: std::sync::LazyLock<String> = std::sync::LazyLock::new(|| {
        use std::fmt::Write;
        let mut svg = format!(
            r#"<svg xmlns="http://www.w3.org/2000/svg" viewBox="-8 -8 16 16"><path d="M{} {}"#,
            START.0, START.1
        );
        for segment in CHECK {
            match segment {
                Segment::Line(x, y) => write!(svg, "L{x} {y}"),
                Segment::Quad(a, b, x, y) => write!(svg, "Q{a} {b} {x} {y}"),
            }
            .unwrap();
        }
        svg.push_str(r#"Z"/></svg>"#);
        svg
    });
    w.paint_svg(
        bounds,
        "glassloom/checkbox/check.svg".into(),
        Some(SVG.as_bytes()),
        gpui::TransformationMatrix::unit(),
        ink,
        cx,
    )
    .is_ok()
}

fn mark(bounds: Bounds<Pixels>, value: CheckState, ink: Hsla, w: &mut Window, _cx: &App) {
    let center = bounds.center();
    match value {
        CheckState::Off => (),
        CheckState::Mixed => w.paint_quad(
            fill(
                Bounds::new(center - point(px(3.25), px(1.)), size(px(6.5), px(2.))),
                ink,
            )
            .corner_radii(px(1.)),
        ),
        CheckState::On => {
            #[cfg(all(target_os = "linux", gpui_accesskit))]
            if cached_check(bounds, ink, w, _cx) {
                return;
            }
            let p = |x: f32, y: f32| center + point(px(x), px(y));
            let mut path = PathBuilder::fill();
            path.move_to(p(START.0, START.1));
            for segment in CHECK {
                match segment {
                    Segment::Line(x, y) => path.line_to(p(x, y)),
                    Segment::Quad(a, b, x, y) => path.curve_to(p(x, y), p(a, b)),
                }
            }
            path.close();
            if let Ok(path) = path.build() {
                w.paint_path(path, ink);
            }
        }
    }
}

impl RenderOnce for GlassCheckbox {
    fn render(mut self, window: &mut Window, cx: &mut App) -> impl IntoElement {
        let state = window.use_keyed_state(self.id.clone(), cx, |w, cx| {
            let focus = self
                .focus
                .unwrap_or_else(|| cx.focus_handle())
                .tab_stop(true);
            cx.observe_window_activation(w, |s: &mut State, w, cx| {
                if !w.is_window_active() {
                    s.direct.pending.cancel();
                    s.track(Tracking::Idle, cx);
                }
            })
            .detach();
            State {
                direct: DirectAction::new(Some(self.value)),
                focus,
                tracking: Tracking::Idle,
            }
        });
        let focus = state.read(cx).focus.clone();
        let disabled = self.disabled;
        let value = self.value;
        state.update(cx, |s, cx| {
            if s.direct.press_focus.update(focus.is_focused(window)) {
                s.direct.pending.cancel();
                s.track(Tracking::Idle, cx);
            }
            s.direct.acknowledge(&mut s.tracking, Some(value));
            s.direct.sync(Some(value), disabled);
        });
        let current = state.read(cx).tracking;
        let input = if disabled {
            Tracking::Idle
        } else {
            current.for_value(Some(value))
        };
        if current != input {
            state.update(cx, |s, cx| s.track(input, cx));
        }
        if disabled && focus.is_focused(window) {
            #[cfg(gpui_accesskit)]
            window.blur(cx);
            #[cfg(not(gpui_accesskit))]
            window.blur();
        }
        let focused = !disabled && focus.is_focused(window) && window.is_window_active();
        let pressed = matches!(input, Tracking::Pointer { inside: true, .. })
            || (!disabled
                && state.read(cx).direct.pending.part().is_some()
                && window.touch_preview(state.entity_id()).is_some());
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let ink = Hsla::from(rgb(if dark { 0xffffff } else { 0 }));
        let selected = value != CheckState::Off;
        let disabled_tint = disabled
            && selected
            && crate::control_style::macos_26()
            && crate::button::standard_contrast(window);
        let face_color = if disabled && !disabled_tint {
            ink.opacity(if selected { 0.075 } else { 0.05 })
        } else if selected {
            let color = self
                .accent
                .unwrap_or_else(|| crate::control_style::selection(dark));
            color.opacity(if disabled_tint { 0.44 } else { 1. })
        } else {
            ink.opacity(0.1)
        };
        let mark_color = if disabled_tint {
            Hsla::from(rgb(0xffffff)).opacity(0.5)
        } else if disabled {
            ink.opacity(0.26)
        } else {
            rgb(0xffffff).into()
        };
        let tracking = state.clone();
        let pointer = self.press.clone();
        self.press = DirectAction::interrupting_command(&state, self.press, |s, cx| {
            s.track(Tracking::Idle, cx);
            s.direct.command();
        });
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let peer_spec = (self.label.clone(), focus.clone(), self.press.clone());
        let face = canvas(
            move |bounds, w, _| crate::touch::target(bounds, self.touch_size, w),
            move |row: Bounds<Pixels>, hit, w, _cx| {
                let s = tracking.read(_cx);
                let relocated = s.direct.bounds.relocated(
                    row,
                    w.scale_factor(),
                    &s.direct.pending,
                    s.tracking != Tracking::Idle,
                );
                if relocated {
                    tracking.update(_cx, |s, cx| s.track(Tracking::Idle, cx));
                }
                if !disabled {
                    let owner = tracking.entity_id();
                    let down = tracking.clone();
                    crate::touch::PendingPress::observe(
                        w,
                        hit,
                        &tracking,
                        |s| &s.direct.pending,
                        move |_, w, cx| {
                            if down.read(cx).tracking != Tracking::Idle {
                                crate::touch::PendingPress::protect_mouse(w, cx);
                            } else {
                                crate::touch::preview_press(w, owner, 0, cx);
                            }
                        },
                    );
                }
                let bounds = Bounds::new(
                    point(row.left(), row.center().y - px(8.)),
                    size(px(16.), px(16.)),
                );
                if focused && !w.last_input_was_touch() {
                    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                    let ring = crate::picker_access::system_color(dark, true);
                    #[cfg(any(not(target_os = "macos"), gpui_accesskit))]
                    let ring = if dark { 0x1aa9ff7f } else { 0x0067f47f };
                    w.paint_quad(
                        gpui::outline(bounds.dilate(px(3.)), rgba(ring), Default::default())
                            .corner_radii(px(8.))
                            .border_widths(px(3.)),
                    );
                }
                w.paint_quad(fill(bounds, face_color).corner_radii(px(5.)));
                if pressed && !relocated {
                    w.paint_quad(fill(bounds, ink.opacity(0.1)).corner_radii(px(5.)));
                }
                mark(bounds, value, mark_color, w, _cx);
                let visible = row.intersect(&w.content_mask().bounds);
                if !disabled {
                    Tracking::observe_mouse(
                        w,
                        tracking,
                        |s| s.tracking,
                        State::track,
                        move |_, event, _| visible.contains(&event.position),
                    );
                }
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                {
                    use crate::button_access::{Checked, Peer};
                    let (label, focus, press) = peer_spec;
                    let peer = w.use_keyed_state("checkbox-ax", _cx, |w, cx| {
                        Peer::new(w, cx, focus, press.clone())
                    });
                    peer.update(_cx, |peer, _| {
                        if let Some(peer) = peer {
                            peer.update(
                                &label,
                                visible,
                                !disabled,
                                focused,
                                Some(Checked::Checkbox(value)),
                                press,
                            );
                        }
                    });
                }
            },
        )
        .absolute()
        .inset_0()
        .size_full();
        let control = div()
            .id(self.id)
            .relative()
            .flex_none()
            .flex()
            .items_center()
            .child(div().size(px(16.)).flex_none())
            .when(!self.hidden_label, |row| {
                row.gap(px(6.)).child(
                    div()
                        .text_size(px(13.))
                        .text_color(ink.opacity(if disabled { 0.35 } else { 0.85 }))
                        .child(self.label.clone()),
                )
            })
            .child(face);
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let control = {
            let press = self.press.clone();
            control.child(crate::windows_access::toggle_control(
                crate::windows_access::Role::CheckBox,
                self.label,
                value.into(),
                disabled,
                focus.clone(),
                move |w, cx| press(w, cx),
            ))
        };
        #[cfg(gpui_accesskit)]
        let control = control
            .role(gpui::Role::CheckBox)
            .aria_label(self.label)
            .aria_toggled(value.into())
            .aria_disabled(disabled)
            .when(!disabled, |row| {
                let press = self.press.clone();
                row.on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| press(w, cx))
            });
        let padded = self.touch_size.map(|area| {
            let action = (!disabled).then(|| {
                DirectAction::padded(
                    state.clone(),
                    |s| (&mut s.direct, &s.focus),
                    pointer.clone(),
                )
            });
            (area, action)
        });
        let control = control.when(!disabled, |row| {
            let up = state.clone();
            let out = state.clone();
            let key = state.clone();
            let press = pointer;
            row.track_focus(&focus)
                .tab_stop(true)
                .on_mouse_down(MouseButton::Left, move |_, w, cx| {
                    w.prevent_default();
                    if w.is_touch_tap() && state.read(cx).direct.pending.part().is_none() {
                        return;
                    }
                    state.update(cx, |s, cx| {
                        s.track(Tracking::down(Some(value)), cx);
                        s.direct.pending.arm_mouse(w.is_touch_tap());
                    });
                    crate::request_glass_frame(w);
                    cx.stop_propagation();
                })
                .on_mouse_up_out(MouseButton::Left, move |_, w, cx| {
                    if out.read(cx).tracking != Tracking::Idle
                        && out.read(cx).direct.pending.owns_up(w.is_touch_tap())
                    {
                        out.update(cx, |s, cx| s.track(Tracking::Idle, cx));
                    }
                })
                .on_mouse_up(MouseButton::Left, move |_: &MouseUpEvent, w, cx| {
                    if !up.read(cx).direct.pending.owns_up(w.is_touch_tap()) {
                        return;
                    }
                    let armed = up.read(cx).tracking != Tracking::Idle;
                    let activate = up.update(cx, |s, cx| {
                        s.track(Tracking::Idle, cx);
                        armed && w.is_window_active() && s.direct.release(&s.focus, w)
                    });
                    if activate {
                        press(w, cx);
                    }
                })
                .on_key_down(move |e: &KeyDownEvent, w, cx| {
                    key.read(cx).direct.pending.cancel();
                    if e.keystroke.key == "space" && e.keystroke.modifiers == Default::default() {
                        if !e.is_held {
                            (self.press)(w, cx);
                        }
                        w.prevent_default();
                        cx.stop_propagation();
                    }
                })
        });
        if let Some((area, action)) = padded {
            crate::touch::single_target(control, area, action).into_any_element()
        } else {
            control.into_any_element()
        }
    }
}

#[cfg(test)]
mod tests {
    use super::CheckState::*;

    #[test]
    fn queued_toggles_alternate_until_the_host_accepts_or_rejects_them() {
        for initial in [Mixed, Off, On] {
            let first = initial.next_value();
            let request = initial.requests();
            assert_eq!(request(), first);
            assert_eq!(request(), !first);
            assert_eq!(request(), first);
            // A host rendering the original value declined the last change.
            assert_eq!(initial.requests()(), first);
            assert_eq!(super::CheckState::from(first).requests()(), !first);
        }
    }

    #[test]
    fn selection_summary_is_independent_of_order() {
        for (items, expected) in [
            ([true, false], Mixed),
            ([false, true], Mixed),
            ([true, true], On),
            ([false, false], Off),
        ] {
            assert_eq!(super::CheckState::from_values(items), Some(expected));
        }
        assert_eq!(super::CheckState::from_values([]), None);
    }

    #[test]
    fn mixed_resolves_to_checked() {
        assert!(Mixed.next_value() && Off.next_value() && !On.next_value());
    }
}

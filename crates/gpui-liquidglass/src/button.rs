//! A desktop push button with a live glass face and one action shared by its input paths.
use crate::GlassSurface;
use gpui::{
    App, Context, ElementId, FocusHandle, HitboxBehavior, KeyDownEvent, MouseButton,
    MouseMoveEvent, SharedString, Window, WindowAppearance, canvas, div, prelude::*, px, rgba,
};
use std::rc::Rc;

pub(crate) type PressAction = Rc<dyn Fn(&mut Window, &mut App)>;

#[derive(Clone, Copy, PartialEq, Default)]
enum Tracking {
    #[default]
    Idle,
    Pointer {
        inside: bool,
    },
}

struct ButtonState {
    focus: FocusHandle,
    tracking: Tracking,
    circle: Option<gpui::Bounds<gpui::Pixels>>,
}

impl ButtonState {
    fn contains(&self, position: gpui::Point<gpui::Pixels>) -> bool {
        let Some(bounds) = self.circle else {
            return true;
        };
        let delta = position - bounds.center();
        f32::from(delta.x).hypot(f32::from(delta.y))
            <= f32::from(bounds.size.width.min(bounds.size.height)) * 0.5
    }

    fn track(&mut self, next: Tracking, cx: &mut Context<Self>) {
        if self.tracking != next {
            self.tracking = next;
            cx.notify();
        }
    }
}

/// An ordinary desktop action button. Provide a stable ID unique among its siblings.
#[derive(IntoElement)]
pub struct GlassButton {
    id: ElementId,
    label: SharedString,
    press: PressAction,
    focus: Option<FocusHandle>,
    disabled: bool,
    presenting: Option<FocusHandle>,
    sheet_opener: bool,
    opaque: bool,
    strength: Option<f32>,
    circular: bool,
    compact: bool,
    shared_size: Option<gpui::Size<gpui::Pixels>>,
    content: Option<gpui::AnyElement>,
}

impl GlassButton {
    pub fn new(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        press: impl Fn(&mut Window, &mut App) + 'static,
    ) -> Self {
        Self {
            id: id.into(),
            label: label.into(),
            press: Rc::new(press),
            focus: None,
            disabled: false,
            presenting: None,
            sheet_opener: false,
            opaque: false,
            strength: None,
            shared_size: None,
            circular: false,
            compact: false,
            content: None,
        }
    }

    /// Use an existing glass backplate. The button owns only its hit area, feedback and content.
    pub fn on_shared_surface(mut self, size: gpui::Size<gpui::Pixels>) -> Self {
        self.circular = false;
        self.shared_size = Some(size);
        self
    }

    pub(crate) fn compact(mut self) -> Self {
        self.compact = true;
        self
    }

    /// Use a circular hit area on a shared surface. In an overlap the last painted
    /// circle under the pointer owns the press. Empty corners pass through.
    pub fn on_shared_circle(mut self, diameter: gpui::Pixels) -> Self {
        self.shared_size = Some(gpui::size(diameter, diameter));
        self.circular = true;
        self
    }

    /// Replace the visible label, e.g. with a toolbar icon. The accessible name is preserved.
    pub fn content(mut self, content: impl IntoElement) -> Self {
        self.content = Some(content.into_any_element());
        self
    }

    /// Supply a stable handle when the host needs to focus the button programmatically.
    pub fn track_focus(mut self, focus: &FocusHandle) -> Self {
        self.focus = Some(focus.clone());
        self
    }

    /// Block pointer, keyboard and accessible actions while this button presents a sheet.
    /// Retain the visible focus ring until the sheet hands focus to its first action.
    pub fn presenting_sheet(mut self, sheet: Option<&crate::GlassSheet>) -> Self {
        self.sheet_opener = true;
        self.presenting = sheet.map(|sheet| sheet.scope.clone());
        self
    }

    pub fn disabled(mut self, disabled: bool) -> Self {
        self.disabled = disabled;
        self
    }

    pub fn opaque(mut self, opaque: bool) -> Self {
        self.opaque = opaque;
        self
    }

    /// Override the native-style face with the app's Clear–Regular–Frosted preference.
    pub fn strength(mut self, strength: f32) -> Self {
        self.strength = Some(strength);
        self
    }
}

impl RenderOnce for GlassButton {
    fn render(self, window: &mut Window, cx: &mut App) -> impl IntoElement {
        let state = window.use_keyed_state(self.id.clone(), cx, |window, cx| {
            // GPUI reads the tracked handle itself when building the tab order.
            let focus = self
                .focus
                .unwrap_or_else(|| cx.focus_handle())
                .tab_stop(true);
            cx.on_blur(&focus, window, |state: &mut ButtonState, _, cx| {
                state.track(Tracking::Idle, cx)
            })
            .detach();
            cx.observe_window_activation(window, |state: &mut ButtonState, window, cx| {
                if !window.is_window_active() {
                    state.track(Tracking::Idle, cx);
                }
            })
            .detach();
            ButtonState {
                focus,
                tracking: Tracking::Idle,
                circle: None,
            }
        });
        let disabled = self.disabled || self.presenting.is_some();
        let handoff = !self.disabled
            && self
                .presenting
                .as_ref()
                .is_some_and(|scope| scope.is_focused(window));
        if disabled && state.read(cx).tracking != Tracking::Idle {
            state.update(cx, |s, cx| s.track(Tracking::Idle, cx));
        }
        let focus = state.read(cx).focus.clone();
        let tracking = state.read(cx).tracking;
        let pressed = matches!(tracking, Tracking::Pointer { inside: true });
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        // The smaller Aqua face admits more of the backdrop than the broad Regular capsule.
        let face_material = GlassSurface::at_strength(
            self.strength.unwrap_or(if dark { 0.5 } else { 0.35 }),
            px(1000.),
        )
        .opaque(self.opaque);
        let shared_size = self.shared_size;
        let circular = self.circular;
        let focused =
            (handoff || (!disabled && focus.is_focused(window))) && window.is_window_active();
        let face = canvas(
            |bounds, window, _| window.insert_hitbox(bounds, HitboxBehavior::Normal),
            {
                let state = state.clone();
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                let (label, action, focus) =
                    (self.label.clone(), self.press.clone(), focus.clone());
                move |bounds, hitbox: gpui::Hitbox, window, cx| {
                    let circle = circular.then_some(bounds);
                    if state.read(cx).circle != circle {
                        state.update(cx, |s, _| s.circle = circle);
                    }
                    let brightness = if pressed {
                        if dark { 20. / 255. } else { -20. / 255. }
                    } else {
                        0.
                    };
                    let radius = if self.compact {
                        px(6.)
                    } else {
                        bounds.size.height * 0.5
                    };
                    if shared_size.is_none() {
                        face_material.paint_with_brightness(bounds, brightness, window);
                    } else if pressed {
                        let shade = rgba(if dark { 0xffffff22 } else { 0x00000022 });
                        window.paint_quad(gpui::fill(bounds, shade).corner_radii(radius));
                    }
                    if focused {
                        window.paint_quad(
                            gpui::outline(
                                bounds.dilate(px(3.)),
                                rgba(0x2484ff82),
                                Default::default(),
                            )
                            .corner_radii(radius + px(3.))
                            .border_widths(px(3.)),
                        );
                    }
                    if matches!(tracking, Tracking::Pointer { .. }) {
                        window.on_mouse_event(move |event: &MouseMoveEvent, phase, window, cx| {
                            if phase.capture() {
                                let next = if event.pressed_button == Some(MouseButton::Left) {
                                    Tracking::Pointer {
                                        inside: hitbox.is_hovered(window)
                                            && state.read(cx).contains(event.position),
                                    }
                                } else {
                                    Tracking::Idle
                                };
                                state.update(cx, |s, cx| s.track(next, cx));
                            }
                        });
                    }
                    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                    {
                        // Keyed to this painted child. Removing it also removes the native AX peer.
                        let peer = window.use_keyed_state("glass-button-ax", cx, |w, cx| {
                            crate::button_access::Peer::new(w, cx, focus.clone(), action.clone())
                        });
                        let visible = bounds.intersect(&window.content_mask().bounds);
                        peer.update(cx, |peer, _| {
                            if let Some(peer) = peer {
                                peer.update(
                                    &label,
                                    visible,
                                    !disabled,
                                    focus.is_focused(window),
                                    None,
                                    action,
                                );
                            }
                        });
                    }
                    #[cfg(any(not(target_os = "macos"), gpui_accesskit))]
                    let _ = cx;
                }
            },
        )
        .absolute()
        .inset_0()
        .size_full();

        let color = match (dark, disabled && !handoff) {
            (false, false) => 0x000000ff,
            (true, false) => 0xffffffff,
            (false, true) => 0x00000055,
            (true, true) => 0xffffff66,
        };
        let button = div()
            .id(self.id)
            .relative()
            .flex_none()
            .flex()
            .items_center()
            .justify_center()
            .h(px(28.))
            .px(px(14.))
            .when_some(shared_size, |el, size| {
                el.w(size.width).h(size.height).px_0()
            })
            .rounded_full()
            .text_size(px(13.))
            .text_color(rgba(color))
            .child(face)
            .child(
                self.content
                    .unwrap_or_else(|| self.label.clone().into_any_element()),
            );

        #[cfg(gpui_accesskit)]
        let button = button
            .role(gpui::Role::Button)
            .aria_label(self.label)
            .aria_disabled(disabled)
            .when(!disabled, |button| {
                let press = self.press.clone();
                button.on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| press(w, cx))
            });

        button.when(!disabled, |button| {
            let down = state.clone();
            let up = state.clone();
            let out = state.clone();

            let press = self.press.clone();
            button
                .track_focus(&focus)
                .tab_stop(true)
                .when(self.sheet_opener, |button| {
                    let reopen = self.press.clone();
                    button.on_action(move |_: &crate::sheet::ReopenSheet, w, cx| {
                        cx.stop_propagation();
                        reopen(w, cx);
                    })
                })
                .on_mouse_down(MouseButton::Left, move |event, _, cx| {
                    if !down.read(cx).contains(event.position) {
                        return;
                    }
                    if circular {
                        cx.stop_propagation();
                    }
                    down.update(cx, |s, cx| s.track(Tracking::Pointer { inside: true }, cx));
                })
                .on_mouse_up_out(MouseButton::Left, move |_, _, cx| {
                    out.update(cx, |s, cx| s.track(Tracking::Idle, cx));
                })
                .on_mouse_up(MouseButton::Left, move |event, window, cx| {
                    let armed = matches!(up.read(cx).tracking, Tracking::Pointer { .. })
                        && up.read(cx).contains(event.position);
                    up.update(cx, |s, cx| s.track(Tracking::Idle, cx));
                    if armed {
                        press(window, cx);
                    }
                })
                .on_key_down(move |event: &KeyDownEvent, window, cx| {
                    if event.keystroke.key.as_str() == "space"
                        && event.keystroke.modifiers == Default::default()
                    {
                        (self.press)(window, cx);
                        cx.stop_propagation();
                    }
                })
        })
    }
}

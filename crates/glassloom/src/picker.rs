//! A single-selection desktop segmented picker with separate pressed and committed choices.
use crate::GlassSurface;
use gpui::{
    App, Bounds, Context, ElementId, FocusHandle, HitboxBehavior, Hsla, KeyDownEvent, MouseButton,
    MouseMoveEvent, Pixels, SharedString, Window, WindowAppearance, canvas, div, prelude::*, px,
    rgb, rgba,
};
use std::rc::Rc;

pub(crate) type SelectAction = Rc<dyn Fn(usize, &mut Window, &mut App)>;

#[derive(Default, PartialEq, Copy, Clone)]
struct Interaction {
    tracking: bool,
    pressed: Option<usize>,
    keyboard: Option<usize>,
}

impl Interaction {
    fn keyboard_index(self, selected: usize, count: usize) -> usize {
        self.keyboard
            .filter(|i| *i < count)
            .or((selected < count).then_some(selected))
            .unwrap_or(0)
    }
}

struct PickerState {
    focus: FocusHandle,
    interaction: Interaction,
    selected: usize,
}

impl PickerState {
    fn set(&mut self, next: Interaction, cx: &mut Context<Self>) {
        if self.interaction != next {
            self.interaction = next;
            cx.notify();
        }
    }
}

/// A controlled picker. Render it with the updated selected index after an action.
/// An out-of-range index leaves the group unselected. An empty group has no tab stop.
#[derive(IntoElement)]
pub struct GlassSegmentedPicker {
    id: ElementId,
    label: SharedString,
    labels: Vec<SharedString>,
    selected: usize,
    select: SelectAction,
    disabled: bool,
    opaque: bool,
    strength: Option<f32>,
    accent: Option<Hsla>,
    focus: Option<FocusHandle>,
}

impl GlassSegmentedPicker {
    pub fn new<S: Into<SharedString>>(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        options: impl IntoIterator<Item = S>,
        selected: usize,
        on_change: impl Fn(usize, &mut Window, &mut App) + 'static,
    ) -> Self {
        Self {
            id: id.into(),
            label: label.into(),
            labels: options.into_iter().map(Into::into).collect(),
            selected,
            select: Rc::new(on_change),
            disabled: false,
            opaque: false,
            strength: None,
            accent: None,
            focus: None,
        }
    }

    pub fn disabled(mut self, value: bool) -> Self {
        self.disabled = value;
        self
    }
    pub fn opaque(mut self, value: bool) -> Self {
        self.opaque = value;
        self
    }
    /// Draw the app's glass material beneath the track. The default Mac track is translucent.
    pub fn strength(mut self, value: f32) -> Self {
        self.strength = Some(value);
        self
    }
    pub fn accent(mut self, color: impl Into<Hsla>) -> Self {
        self.accent = Some(color.into());
        self
    }
    pub fn track_focus(mut self, focus: &FocusHandle) -> Self {
        self.focus = Some(focus.clone());
        self
    }
}

impl RenderOnce for GlassSegmentedPicker {
    fn render(mut self, window: &mut Window, cx: &mut App) -> impl IntoElement {
        self.opaque |= crate::reduced_transparency(window);
        let state = window.use_keyed_state(self.id.clone(), cx, |window, cx| {
            let focus = self
                .focus
                .unwrap_or_else(|| cx.focus_handle())
                .tab_stop(true);
            cx.on_blur(&focus, window, |state: &mut PickerState, _, cx| {
                state.set(Interaction::default(), cx)
            })
            .detach();
            cx.observe_window_activation(window, |state: &mut PickerState, w, cx| {
                if !w.is_window_active() {
                    state.set(Interaction::default(), cx);
                }
            })
            .detach();
            PickerState {
                focus,
                interaction: Interaction::default(),
                selected: self.selected,
            }
        });
        let count = self.labels.len();
        let disabled = self.disabled || count == 0;
        if disabled && state.read(cx).interaction != Interaction::default() {
            state.update(cx, |s, cx| s.set(Interaction::default(), cx));
        }
        if state.read(cx).selected != self.selected {
            state.update(cx, |s, cx| {
                s.selected = self.selected;
                let keyboard = s
                    .interaction
                    .keyboard
                    .and((self.selected < count).then_some(self.selected));
                s.set(
                    Interaction {
                        keyboard,
                        ..Interaction::default()
                    },
                    cx,
                );
            });
        }
        let focus = state.read(cx).focus.clone();
        let interaction = state.read(cx).interaction;
        let selected = self.selected;
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let text_style = window.text_style();
        let width = self
            .labels
            .iter()
            .flat_map(|label| label.lines())
            .map(|line| {
                window
                    .text_system()
                    .shape_line(
                        line.to_owned().into(),
                        px(13.),
                        &[text_style.to_run(line.len())],
                        None,
                    )
                    .width
                    .ceil()
            })
            .max()
            .unwrap_or_default()
            + px(24.);
        let accent = self.accent.unwrap_or_else(|| {
            #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
            {
                let color = crate::picker_access::system_color(dark, false);
                if color != 0x007affff {
                    return rgba(color).into();
                }
            }
            // The blue face differs slightly from the system accent in each appearance.
            rgb(if dark { 0x117dff } else { 0x0277f8 }).into()
        });
        let track = match (dark, self.opaque) {
            (true, true) => rgba(0x38383aff),
            (false, true) => rgba(0xe5e5eaff),
            (true, false) => rgba(0xffffff15),
            (false, false) => rgba(0x00000014),
        };
        #[cfg(target_os = "windows")]
        let group_id = crate::windows_access::node_id(&focus, window, cx);
        let mut group = div()
            .id(self.id)
            .relative()
            .flex_none()
            .flex()
            .h(px(24.))
            .w(width * count as f32)
            .text_size(px(13.))
            .line_height(px(24.));
        #[cfg(gpui_accesskit)]
        {
            group = group
                .role(gpui::Role::RadioGroup)
                .aria_label(self.label.clone())
                .aria_disabled(disabled);
        }

        #[cfg(target_os = "windows")]
        {
            use crate::windows_access::{Node, Role, control};
            let mut node = Node::new(Role::RadioGroup);
            node.set_label(self.label.to_string());
            if disabled {
                node.set_disabled();
            }
            group = group.child(control(Some(group_id), None, node, None, |_, _, _| {}));
        }

        let tracking_state = state.clone();
        let strength = self.strength;
        let opaque = self.opaque;
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let peer_spec = (
            self.label,
            self.labels.clone(),
            self.select.clone(),
            focus.clone(),
        );
        let track_face = canvas(
            |bounds, w, _| w.insert_hitbox(bounds, HitboxBehavior::Normal),
            move |bounds: Bounds<Pixels>, hitbox: gpui::Hitbox, w, cx| {
                if let Some(value) = strength {
                    GlassSurface::at_strength(value, px(6.))
                        .opaque(opaque)
                        .paint_with_calibration(
                            bounds,
                            w,
                            crate::GlassCalibration::for_window(w, cx),
                        );
                }
                w.paint_quad(gpui::fill(bounds, track).corner_radii(px(6.)));
                if interaction.tracking {
                    w.on_mouse_event(move |event: &MouseMoveEvent, phase, w, cx| {
                        if !phase.capture() {
                            return;
                        }
                        let tracking = event.pressed_button == Some(MouseButton::Left);
                        let pressed = (tracking
                            && hitbox.is_hovered(w)
                            && bounds.contains(&event.position))
                        .then(|| ((event.position.x - bounds.origin.x) / width).floor() as usize)
                        .filter(|&i| i < count);
                        tracking_state.update(cx, |s, cx| {
                            s.set(
                                Interaction {
                                    tracking,
                                    pressed,
                                    keyboard: None,
                                },
                                cx,
                            )
                        });
                    });
                }
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                {
                    let (label, labels, action, focus) = peer_spec;
                    let peer = w.use_keyed_state("picker-accessibility", cx, |w, cx| {
                        crate::picker_access::Peer::new(w, cx, action.clone(), focus.clone())
                    });
                    let visible = bounds.intersect(&w.content_mask().bounds);
                    peer.update(cx, |peer, _| {
                        if let Some(peer) = peer {
                            peer.update(
                                &label,
                                &labels,
                                selected,
                                !disabled,
                                focus.is_focused(w),
                                bounds,
                                visible,
                                action,
                            );
                        }
                    });
                }
                #[cfg(any(not(target_os = "macos"), gpui_accesskit))]
                let _ = cx;
            },
        )
        .absolute()
        .inset_0()
        .size_full();
        group = group.child(track_face);

        for (index, label) in self.labels.into_iter().enumerate() {
            let checked = index == selected;
            let pressed = interaction.pressed == Some(index);
            let mut item = div()
                .id(index)
                .relative()
                .flex_none()
                .h_full()
                .w(width)
                .flex()
                .justify_center()
                .items_center()
                .rounded(px(6.))
                .text_color(rgba(match (checked || dark, disabled) {
                    (true, false) => 0xffffffff,
                    (true, true) => 0xffffff88,
                    (false, false) => 0x000000ff,
                    (false, true) => 0x00000065,
                }));
            if checked {
                item = item.bg(accent.opacity(if disabled { 0.7 } else { 1. }));
            }
            if pressed {
                let shade = match (dark, checked) {
                    (true, true) => 0xffffff1b,
                    (true, false) => 0xffffff2e,
                    (false, true) => 0x00000018,
                    (false, false) => 0x0000002b,
                };
                item = item.child(div().absolute().inset_0().rounded(px(6.)).bg(rgba(shade)));
            }
            if index > 0
                && !checked
                && index - 1 != selected
                && !pressed
                && interaction.pressed != Some(index - 1)
            {
                item = item.child(
                    div()
                        .absolute()
                        .left_0()
                        .top(px(5.))
                        .h(px(14.))
                        .w(px(1.))
                        .bg(rgba(if dark { 0xffffff45 } else { 0x00000045 })),
                );
            }
            #[cfg(target_os = "windows")]
            {
                use crate::windows_access::{Action, Node, Role, control};
                let mut node = Node::new(Role::RadioButton);
                node.set_label(label.to_string());
                node.set_toggled(checked.into());
                node.set_selected(checked);
                if disabled {
                    node.set_disabled();
                } else {
                    node.add_action(Action::Focus);
                    node.add_action(Action::Click);
                }
                let handle = focus.clone();
                let cursor = state.clone();
                let action = self.select.clone();
                let focused_item =
                    !disabled && interaction.keyboard_index(selected, count) == index;
                item = item.child(control(
                    None,
                    Some(group_id),
                    node,
                    focused_item.then(|| handle.clone()),
                    move |request, w, cx| match request.action {
                        Action::Focus => {
                            crate::focus::focus(&handle, w, cx);
                            cursor.update(cx, |s, cx| {
                                s.set(
                                    Interaction {
                                        keyboard: Some(index),
                                        ..Interaction::default()
                                    },
                                    cx,
                                )
                            });
                        }
                        Action::Click if !checked => action(index, w, cx),
                        _ => {}
                    },
                ));
            }
            #[cfg(gpui_accesskit)]
            {
                item = item
                    .role(gpui::Role::RadioButton)
                    .aria_label(label.clone())
                    .aria_toggled(checked.into())
                    .aria_disabled(disabled)
                    .when(!disabled, |el| {
                        let action = self.select.clone();
                        el.on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| {
                            if !checked {
                                action(index, w, cx)
                            }
                        })
                    });
            }
            if !disabled {
                let down = state.clone();
                let up = state.clone();
                let action = self.select.clone();
                item = item
                    .on_mouse_down(MouseButton::Left, move |_, window, cx| {
                        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                        if !crate::picker_access::pointer_takes_focus() {
                            window.prevent_default();
                        }
                        #[cfg(any(not(target_os = "macos"), gpui_accesskit))]
                        let _ = window;
                        down.update(cx, |s, cx| {
                            s.set(
                                Interaction {
                                    tracking: true,
                                    pressed: Some(index),
                                    keyboard: None,
                                },
                                cx,
                            )
                        });
                    })
                    .on_mouse_up(MouseButton::Left, move |_, w, cx| {
                        let armed = up.read(cx).interaction.tracking;
                        up.update(cx, |s, cx| s.set(Interaction::default(), cx));
                        if armed && !checked {
                            action(index, w, cx);
                        }
                    });
            }
            group = group.child(item.child(label));
        }
        if !disabled && focus.is_focused(window) && window.is_window_active() {
            let index = interaction.keyboard_index(selected, count);
            #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
            let ring = crate::picker_access::system_color(dark, true);
            #[cfg(any(not(target_os = "macos"), gpui_accesskit))]
            let ring = if dark { 0x1aa9ff7f } else { 0x0067f47f };
            group = group.child(
                div()
                    .absolute()
                    .left(width * index as f32 - px(3.))
                    .top(px(-3.))
                    .w(width + px(6.))
                    .h(px(30.))
                    .rounded(px(9.))
                    .border(px(3.))
                    .border_color(rgba(ring)),
            );
        }
        group.when(!disabled, |el| {
            let outside = state.clone();
            let action = self.select;
            el.track_focus(&focus)
                .tab_stop(true)
                .on_mouse_up_out(MouseButton::Left, move |_, _, cx| {
                    outside.update(cx, |s, cx| {
                        if s.interaction.tracking {
                            s.set(Interaction::default(), cx);
                        }
                    });
                })
                .on_key_down(move |event: &KeyDownEvent, w, cx| {
                    if event.keystroke.modifiers != Default::default() {
                        return;
                    }
                    let current = state.read(cx).interaction.keyboard_index(selected, count);
                    let cursor = match event.keystroke.key.as_str() {
                        "left" => {
                            if current == 0 {
                                count - 1
                            } else {
                                current - 1
                            }
                        }
                        "right" => (current + 1) % count,
                        "space" => {
                            if current != selected {
                                action(current, w, cx);
                            }
                            cx.stop_propagation();
                            return;
                        }
                        _ => return,
                    };
                    state.update(cx, |s, cx| {
                        s.set(
                            Interaction {
                                keyboard: Some(cursor),
                                ..Interaction::default()
                            },
                            cx,
                        )
                    });
                    cx.stop_propagation();
                })
        })
    }
}

//! A single-selection desktop segmented picker with separate pressed and committed choices.
use crate::GlassSurface;
use gpui::{
    App, Bounds, Context, ElementId, FocusHandle, HitboxBehavior, Hsla, KeyDownEvent, MouseButton,
    MouseDownEvent, MouseMoveEvent, Pixels, SharedString, Window, WindowAppearance, canvas, div,
    prelude::*, px, rgb, rgba,
};
use std::rc::Rc;

pub(crate) type SelectAction = Rc<dyn Fn(usize, &mut Window, &mut App)>;

#[derive(Clone, Copy, PartialEq)]
struct Contact {
    origin: usize,
    scroll: bool,
}

impl Contact {
    fn new(origin: usize, owner: gpui::EntityId, w: &Window) -> Self {
        Self {
            origin,
            scroll: crate::touch::ScrollGrip::in_scroll_view(owner, w),
        }
    }

    // A held selection tracks horizontally even after the finger exits the
    // row. Keep the X bounds, disabled options and occlusion checks intact.
    fn project(
        self,
        selected: usize,
        mut at: gpui::Point<Pixels>,
        center: Pixels,
    ) -> gpui::Point<Pixels> {
        if self.scroll && self.origin == selected {
            at.y = center;
        }
        at
    }

    fn dim(self, selected: usize, standard: bool, dark: bool) -> Option<f32> {
        // SwiftUI 27.3 unselected drags retain 20% (light) or 41% (dark)
        // of the original label contrast without shading the track.
        (standard && self.scroll && self.origin != selected).then_some(if dark {
            0.41
        } else {
            0.20
        })
    }
}

#[derive(Default, PartialEq, Copy, Clone)]
struct Interaction {
    // A promoted mouse-up must never finish a direct drag.
    origin: Option<usize>,
    contact: Option<Contact>,
    pressed: Option<usize>,
    keyboard: Option<usize>,
    // Relative motion keeps the pickup point stable for a shared capsule.
    // The standard desktop picker only changes when the hit option changes.
    slide: Option<Slide>,
}

#[derive(PartialEq, Copy, Clone)]
struct Slide {
    start: Pixels,
    // A returning capsule may straddle two options. Keep its pickup
    // independent of the option under the contact.
    pickup: Option<Pixels>,
    // None is a stationary press. A drag that reaches its pickup point
    // again still owns the capsule, even at zero displacement.
    current: Option<Pixels>,
}

impl Slide {
    fn catch(start: Pixels, left: Pixels, width: Pixels, offset: Pixels) -> Option<Pixels> {
        let edge = left + offset;
        (edge..edge + width).contains(&start).then_some(offset)
    }

    fn offset(self, origin: usize, width: Pixels, count: usize) -> Option<Pixels> {
        let delta = match self.current {
            Some(x) => x - self.start,
            None => return self.pickup,
        };
        let anchor = self.pickup.unwrap_or(width * origin as f32);
        Some((anchor + delta).clamp(px(0.), width * count.saturating_sub(1) as f32))
    }
}

impl Interaction {
    // Several pointer events can arrive between paints. Only the live mouse
    // owner can move the preview, even if a previous frame showed a press.
    fn mouse_move(
        &self,
        button: Option<MouseButton>,
        active: bool,
        x: Pixels,
        hit: impl FnOnce() -> Option<usize>,
    ) -> Option<Self> {
        self.origin?;
        if button != Some(MouseButton::Left) || !active {
            return Some(Self::default());
        }
        let pressed = hit();
        let mut slide = self.slide;
        if pressed.is_some()
            && let Some(scrub) = &mut slide
            && (scrub.current.is_some() || x != scrub.start)
        {
            scrub.current = Some(x);
        }
        let next = Self {
            pressed,
            slide,
            ..*self
        };
        (next != *self).then_some(next)
    }

    fn preview(self, width: Pixels, count: usize) -> Option<Pixels> {
        self.pressed?;
        let origin = self.origin.or_else(|| self.contact.map(|c| c.origin))?;
        self.slide?.offset(origin, width, count)
    }

    fn cursor(self, selected: usize, enabled: &[bool]) -> Option<usize> {
        self.keyboard
            .into_iter()
            .chain([selected])
            .find(|&i| enabled.get(i) == Some(&true))
            .or_else(|| enabled.iter().position(|&available| available))
    }

    fn at_cursor(index: usize) -> Self {
        Self {
            keyboard: Some(index),
            ..Self::default()
        }
    }

    // Return the new owner and an optional selection request. Space takes
    // ownership even on the committed option. Otherwise a late mouse-up
    // or direct lift could still commit the old preview before repaint.
    fn key(
        self,
        key: &str,
        held: bool,
        selected: usize,
        enabled: &[bool],
    ) -> Option<(Self, Option<usize>)> {
        let current = self.cursor(selected, enabled)?;
        match key {
            "left" | "right" => {
                let next = adjacent(enabled, current, key == "right");
                Some((Self::at_cursor(next), None))
            }
            "escape"
                if self.origin.is_some()
                    || self.contact.is_some()
                    || Some(current) != Self::default().cursor(selected, enabled) =>
            {
                Some((Self::default(), None))
            }
            "space" if held => Some((self, None)),
            "space" => Some((
                Self::at_cursor(current),
                (current != selected).then_some(current),
            )),
            _ => None,
        }
    }

    // Reconcile a live preview before painting or exposing it to an assistive client.
    // Do not revive a cancelled drag or a stale cursor when an option returns.
    fn reconcile(self, unavailable: impl Fn(usize) -> bool) -> Self {
        let origin = self.origin.or_else(|| self.contact.map(|c| c.origin));
        if origin.is_some_and(&unavailable)
            || (self.pressed != origin && self.pressed.is_some_and(&unavailable))
            || self.keyboard.is_some_and(unavailable)
        {
            Self::default()
        } else {
            self
        }
    }
}

fn adjacent(enabled: &[bool], mut index: usize, forward: bool) -> usize {
    for _ in 0..enabled.len() {
        index = if forward {
            (index + 1) % enabled.len()
        } else if index == 0 {
            enabled.len() - 1
        } else {
            index - 1
        };
        if enabled[index] {
            break;
        }
    }
    index
}

struct PickerState {
    bounds: crate::touch::PressBounds,
    press_focus: crate::focus::PressFocus,
    focus: FocusHandle,
    interaction: Interaction,
    labels: Vec<SharedString>,
    selected: crate::touch::Selection<usize>,
    pending: crate::touch::PendingPress,
    pending_pickup: Option<Pixels>,
    motion: Option<crate::GlassPairMotion>,
    escape: Option<gpui::Subscription>,
}

impl PickerState {
    fn pickup(&self, start: Pixels, width: Pixels, count: usize) -> Option<Pixels> {
        let offset = self
            .motion
            .as_ref()?
            .presented()
            .clamp(px(0.), width * count.saturating_sub(1) as f32);
        Slide::catch(start, self.bounds.painted().left(), width, offset)
    }

    // macOS can leave keyboard focus on an editor during a pointer press.
    // Listen only for the life of this gesture and only in its own window.
    fn arm_escape(&mut self, window: &Window, cx: &mut Context<Self>) {
        if self.escape.is_some() {
            return;
        }
        let owner = cx.weak_entity();
        let id = window.window_handle().window_id();
        self.escape = Some(cx.intercept_keystrokes(move |event, w, cx| {
            if event.keystroke.key != "escape"
                || event.keystroke.modifiers != Default::default()
                || w.window_handle().window_id() != id
            {
                return;
            }
            let _ = owner.update(cx, |s, cx| {
                if s.interaction.origin.is_some()
                    || s.interaction.contact.is_some()
                    || s.pending.part().is_some()
                {
                    s.pending.cancel();
                    s.set(Interaction::default(), cx);
                    cx.stop_propagation();
                }
            });
        }));
    }

    fn set(&mut self, next: Interaction, cx: &mut Context<Self>) {
        if next.origin.is_none() && next.contact.is_none() && self.pending.part().is_none() {
            self.escape = None;
        }
        if self.interaction != next {
            self.interaction = next;
            cx.notify();
        }
    }

    fn finish(&mut self, index: usize, w: &Window, cx: &mut Context<Self>) -> bool {
        let idle = self.interaction == Interaction::default();
        self.set(Interaction::default(), cx);
        if self.press_focus.transferred(&self.focus, w) {
            return false;
        }
        // Rapid clicks can arrive before the host paints its last selection.
        // Re-selecting the requested option is a no-op. Returning to the
        // previously painted option is a real change.
        let changed = self.selected.request(index);
        if changed && idle {
            // Expanded taps may have had no drag or pressed state to clear.
            cx.notify();
        }
        changed
    }
}

// The touch recognizer offers the first movement beyond tap slop before
// scrolling. Ordinary drags must lift on a live option.
fn track_contact(
    window: &mut Window,
    hit: gpui::Hitbox,
    width: Pixels,
    state: gpui::Entity<PickerState>,
    enabled: Rc<[bool]>,
    select: SelectAction,
    shared: bool,
) {
    use gpui::{Axis, TouchDragEvent, TouchPhase};
    window.on_mouse_event(move |event: &TouchDragEvent, phase, w, cx| {
        if phase.capture() {
            if matches!(event.phase, TouchPhase::Started) && event.position == event.start_position
            {
                state.read(cx).pending.cancel();
            }
            return;
        }
        let option = |at: gpui::Point<Pixels>, w: &Window| {
            let bounds = hit.bounds;
            if !bounds.contains(&at) || at.x >= bounds.right() || at.y >= bounds.bottom() {
                return None;
            }
            let index = ((at.x - bounds.origin.x) / width).floor() as usize;
            (enabled.get(index) == Some(&true) && hit.is_hovered_at(at, w)).then_some(index)
        };
        let picker = state.read(cx);
        let input = picker.interaction;
        let selected = picker.selected.committed;
        let pickup = picker.pending_pickup;
        let contact = match event.phase {
            TouchPhase::Started => {
                let Some(index) = option(event.start_position, w) else {
                    return;
                };
                if input.origin.is_some() || input.contact.is_some() {
                    if event.position == event.start_position {
                        crate::touch::PendingPress::protect_mouse(w, cx);
                    }
                    return;
                }
                if event.position == event.start_position {
                    crate::touch::preview_press(w, state.entity_id(), index, cx);
                    state.update(cx, |s, cx| {
                        s.pending.offer(event, state.entity_id(), w);
                        if s.pending.part().is_some() {
                            // Freeze at down, before a scroll host decides which
                            // axis owns the drag. A cancelled offer releases it.
                            s.pending_pickup =
                                s.pickup(event.start_position.x, width, enabled.len());
                            s.arm_escape(w, cx);
                        }
                    });
                    return;
                }
                if state.read(cx).pending.part() != Some(index) {
                    return;
                }
                state.read(cx).pending.cancel();
                if !w.claim_touch_drag_along(event, Axis::Horizontal) {
                    if !crate::touch::ScrollGrip::Held(index).claim_vertical(
                        event,
                        state.entity_id(),
                        w,
                    ) {
                        return;
                    }
                    if index != selected {
                        // A vertical exit from a held label reserves the
                        // page without dragging the current selection.
                        cx.stop_propagation();
                        return;
                    }
                }
                Contact::new(index, state.entity_id(), w)
            }
            _ => match input.contact {
                Some(contact) => contact,
                None => return,
            },
        };
        let done = matches!(event.phase, TouchPhase::Ended | TouchPhase::Cancelled);
        let pressed = option(
            contact.project(selected, event.position, hit.bounds.center().y),
            w,
        );
        let next = if done {
            Interaction::default()
        } else {
            Interaction {
                contact: Some(contact),
                pressed,
                slide: shared.then_some(Slide {
                    start: event.start_position.x,
                    pickup,
                    current: Some(event.position.x),
                }),
                ..Interaction::default()
            }
        };
        cx.stop_propagation();
        if matches!(event.phase, TouchPhase::Ended)
            && w.is_window_active()
            && let Some(index) = pressed
        {
            if state.update(cx, |s, cx| s.finish(index, w, cx)) {
                select(index, w, cx);
            }
        } else if input != next {
            state.update(cx, |s, cx| s.set(next, cx));
        }
    });
}

struct SharedFace {
    size: gpui::Size<Pixels>,
    ink: Hsla,
    content: Box<dyn FnMut(usize, Hsla) -> gpui::AnyElement>,
}

/// A controlled picker. Render it with the updated selected index after an action.
/// An out-of-range index leaves the group unselected. An empty group has no tab stop.
/// Keep each choice's index and accessible label stable during a gesture.
/// Replacing the origin, preview or keyboard choice cancels that input.
#[derive(IntoElement)]
pub struct GlassSegmentedPicker {
    id: ElementId,
    label: SharedString,
    labels: Vec<SharedString>,
    enabled: Rc<[bool]>,
    selected: usize,
    select: SelectAction,
    disabled: bool,
    opaque: bool,
    strength: Option<f32>,
    accent: Option<Hsla>,
    focus: Option<FocusHandle>,
    touch_size: Option<gpui::Size<Pixels>>,
    shared: Option<SharedFace>,
}

impl GlassSegmentedPicker {
    /// Use this control's accessible name as the visible form label too.
    pub fn labeled(self) -> crate::GlassLabeledContent {
        crate::GlassLabeledContent::new(self.label.clone(), self).centered()
    }

    pub fn new<S: Into<SharedString>>(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        options: impl IntoIterator<Item = S>,
        selected: usize,
        on_change: impl Fn(usize, &mut Window, &mut App) + 'static,
    ) -> Self {
        let labels: Vec<_> = options.into_iter().map(Into::into).collect();
        Self {
            id: id.into(),
            label: label.into(),
            enabled: vec![true; labels.len()].into(),
            labels,
            selected,
            select: Rc::new(on_change),
            disabled: false,
            opaque: false,
            strength: None,
            accent: None,
            focus: None,
            touch_size: None,
            shared: None,
        }
    }

    /// Give every option a minimum tap size. Segments widen together to
    /// keep the dividers aligned with their touch boundaries. Taps and
    /// horizontal drags use the extra height around the 24 pt face.
    /// Dragging previews an enabled option and commits only on lift.
    pub fn touch_targets(mut self, minimum: gpui::Size<Pixels>) -> Self {
        self.touch_size = Some(minimum);
        self
    }

    /// Place equal-size segments on an existing glass plate. Supply the size of
    /// one segment and the plate's adaptive foreground. The builder receives
    /// each index and its current ink for drawing an icon, thumbnail or text.
    /// Keep the original option labels descriptive for accessibility.
    ///
    /// This replaces the desktop track and its strength setting. The moving
    /// capsule previews a drag without committing a value until release.
    /// Catching it during a return continues from the last visible position.
    pub fn on_shared_surface<E: IntoElement>(
        mut self,
        segment: gpui::Size<Pixels>,
        ink: impl Into<Hsla>,
        mut content: impl FnMut(usize, Hsla) -> E + 'static,
    ) -> Self {
        self.shared = Some(SharedFace {
            size: gpui::size(segment.width.max(px(1.)), segment.height.max(px(1.))),
            ink: ink.into(),
            content: Box::new(move |index, ink| content(index, ink).into_any_element()),
        });
        self
    }

    /// Disable all options, keeping the selected face visible.
    pub fn disabled(mut self, value: bool) -> Self {
        self.disabled = value;
        self
    }
    /// Make one zero-based option unavailable without changing the selection.
    /// Navigation skips it. An out-of-range index is ignored. Disabling the
    /// entire picker takes precedence over individual options.
    pub fn disabled_option(mut self, index: usize, disabled: bool) -> Self {
        if let Some(option) = Rc::make_mut(&mut self.enabled).get_mut(index) {
            *option = !disabled;
        }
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
        self.opaque =
            crate::control_style::solid_track(window, self.opaque, self.strength.is_some());
        let mac26 = crate::control_style::macos_26();
        let state = window.use_keyed_state(self.id.clone(), cx, |window, cx| {
            let focus = self
                .focus
                .unwrap_or_else(|| cx.focus_handle())
                .tab_stop(true);
            cx.on_blur(&focus, window, |state: &mut PickerState, _, cx| {
                state.pending.cancel();
                state.set(Interaction::default(), cx)
            })
            .detach();
            cx.observe_window_activation(window, |state: &mut PickerState, w, cx| {
                if !w.is_window_active() {
                    state.pending.cancel();
                    state.set(Interaction::default(), cx);
                }
            })
            .detach();
            PickerState {
                bounds: Default::default(),
                press_focus: Default::default(),
                focus,
                interaction: Interaction::default(),
                labels: Vec::new(),
                selected: crate::touch::Selection::new(self.selected),
                pending: Default::default(),
                pending_pickup: None,
                motion: None,
                escape: None,
            }
        });
        let count = self.labels.len();
        let mut enabled = self.enabled;
        if self.disabled {
            Rc::make_mut(&mut enabled).fill(false);
        }
        let selected = self.selected;
        let focus = state.read(cx).focus.clone();
        let preview = window.touch_preview(state.entity_id());
        let interaction = state.update(cx, |s, cx| {
            if s.press_focus.update(focus.is_focused(window)) {
                s.pending.cancel();
                s.set(Interaction::default(), cx);
            }
            // An index may still exist after its option was replaced. Compare
            // only the active slots so unrelated edits leave a drag intact.
            let unavailable =
                |i: usize| enabled.get(i) != Some(&true) || s.labels.get(i) != self.labels.get(i);
            if s.pending.part().is_some_and(&unavailable) {
                s.pending.cancel();
            }
            // Acknowledging the previous release must not cancel a newer
            // mouse press or touch. A different host selection still wins.
            let tracking = s.interaction.origin.is_some()
                || s.interaction.contact.is_some()
                || (preview.is_some() && preview == s.pending.part());
            let interaction = if s.selected.sync(selected, tracking) {
                s.pending.cancel();
                Interaction::default()
            } else {
                s.interaction.reconcile(unavailable)
            };
            // Reuse this render's vector for the next input check, layout and AX.
            s.labels = self.labels;
            s.set(interaction, cx);
            interaction
        });
        let cursor = interaction.cursor(selected, &enabled);
        let disabled = cursor.is_none();
        if disabled {
            crate::focus::leave_disabled(&focus, window, cx);
        }
        let pending = preview.filter(|i| state.read(cx).pending.part() == Some(*i));
        let highlighted = interaction.pressed.or(pending);
        let cursor_index = cursor.unwrap_or_default();
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let shared = self.shared.is_some();
        let height = self
            .shared
            .as_ref()
            .map_or(px(24.), |face| face.size.height);
        let radius = if shared { height / 2. } else { px(6.) };
        let width = if let Some(face) = &self.shared {
            // Icons and thumbnails have a fixed face. Their accessible
            // labels need no shaping or measurement during a drag.
            face.size.width
        } else {
            // Layout measures the same advances as shape_line without
            // copying labels into owned strings or preparing decorations.
            let mut run = window.text_style().to_run(0);
            state
                .read(cx)
                .labels
                .iter()
                .flat_map(|label| label.lines())
                .map(|line| {
                    run.len = line.len();
                    window
                        .text_system()
                        .layout_line(line, px(13.), std::slice::from_ref(&run), None)
                        .width
                        .ceil()
                })
                .max()
                .unwrap_or_default()
                + px(if mac26 { 20. } else { 24. })
        };
        let width = self
            .touch_size
            .map_or(width, |minimum| width.max(minimum.width));
        let inset = self
            .shared
            .as_ref()
            .map(|face| crate::control_style::inset_selection(face.ink.l > 0.5));
        let accent = self.accent.unwrap_or_else(|| {
            inset.map_or_else(
                || crate::control_style::selection(dark),
                |(_, color)| color.into(),
            )
        });
        let standard = !self.opaque && crate::button::standard_contrast(window);
        let dim = interaction
            .contact
            .or_else(|| pending.map(|i| Contact::new(i, state.entity_id(), window)))
            .and_then(|contact| contact.dim(selected, standard, dark));
        let mac26_standard = mac26 && standard;
        let track = match (dark, self.opaque) {
            (true, true) => rgba(0x38383aff),
            (false, true) => rgba(0xe5e5eaff),
            (true, false) if mac26_standard => rgba(0xffffff14),
            (true, false) => rgba(0xffffff15),
            (false, false) => rgba(0x00000014),
        };
        // The label and the selection tint attenuate independently. Keep the
        // stronger foreground for solid surfaces and increased contrast.
        let normal = Hsla::from(rgb(if dark { 0xffffff } else { 0 }));
        // On macOS 26 the divider changes the track by a tenth of the
        // distance to the foreground, on both the teal and plum fields.
        let divider = normal.opacity(if mac26_standard { 0.10 } else { 69. / 255. });
        let (unselected, unavailable) = if standard {
            (normal.opacity(0.85), normal.opacity(0.26))
        } else {
            (normal, normal.opacity(if dark { 0.53 } else { 0.40 }))
        };
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let group_id = crate::windows_access::node_id(&focus, window, cx);
        let mut group = div()
            .id(self.id)
            .relative()
            .flex_none()
            .flex()
            .h(height)
            .w(width * count as f32)
            .text_size(px(13.))
            .line_height(height);
        #[cfg(gpui_accesskit)]
        {
            group = group
                .role(gpui::Role::RadioGroup)
                .aria_label(self.label.clone())
                .aria_disabled(disabled);
        }

        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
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
        let pointer_enabled = enabled.clone();
        let strength = self.strength.filter(|_| !shared);
        let opaque = self.opaque;
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let peer_spec = (
            self.label,
            state.clone(),
            enabled.clone(),
            self.select.clone(),
            focus.clone(),
        );
        let target_height = self
            .touch_size
            .map_or(height, |size| size.height.max(height));
        let drag = (!disabled).then(|| (state.clone(), enabled.clone(), self.select.clone()));
        let track_face = canvas(
            move |mut bounds, w, _| {
                bounds.origin.y -= (target_height - bounds.size.height) / 2.;
                bounds.size.height = target_height;
                w.insert_hitbox(bounds, HitboxBehavior::Normal)
            },
            move |bounds: Bounds<Pixels>, hitbox: gpui::Hitbox, w, cx| {
                let s = tracking_state.read(cx);
                let relocated = s.bounds.relocated(
                    bounds,
                    w.scale_factor(),
                    &s.pending,
                    s.interaction.origin.is_some() || s.interaction.contact.is_some(),
                );
                if relocated {
                    tracking_state.update(cx, |s, cx| {
                        s.set(Interaction::default(), cx);
                        s.motion = None;
                        cx.notify();
                    });
                }
                if let Some(value) = strength {
                    GlassSurface::at_strength(value, px(6.))
                        .opaque(opaque)
                        .paint_with_calibration(
                            bounds,
                            w,
                            crate::GlassCalibration::for_window(w, cx),
                        );
                }
                if !shared {
                    // Selection, pressure and dividers share the same paint.
                    // A moved track can drop the old tint immediately, without
                    // waiting for the next render or allocating overlay divs.
                    w.paint_quad(gpui::fill(bounds, track).corner_radii(radius));
                    let active = highlighted.filter(|_| !relocated);
                    let slot = |i: usize| {
                        let mut face = bounds;
                        face.origin.x += width * i as f32;
                        face.size.width = width;
                        face
                    };
                    if let Some(&available) = pointer_enabled.get(selected) {
                        let tint = if available {
                            1.
                        } else if mac26_standard {
                            0.42
                        } else {
                            0.7
                        };
                        w.paint_quad(
                            gpui::fill(slot(selected), accent.opacity(tint)).corner_radii(radius),
                        );
                    }
                    if let Some(index) = active.filter(|_| dim.is_none()) {
                        // The selected face responds like the filled slider rail.
                        let amount = match (dark, index == selected) {
                            (_, true) if mac26_standard => 0.096,
                            (false, false) if mac26_standard => 0.19,
                            (true, true) => 27. / 255.,
                            (true, false) => 46. / 255.,
                            (false, true) => 24. / 255.,
                            (false, false) => 43. / 255.,
                        };
                        w.paint_quad(
                            gpui::fill(slot(index), normal.opacity(amount)).corner_radii(radius),
                        );
                    }
                    for i in 1..count {
                        if i != selected
                            && i - 1 != selected
                            && active != Some(i)
                            && active != Some(i - 1)
                        {
                            let mut edge = slot(i);
                            edge.origin.y += px(5.);
                            edge.size = gpui::size(px(1.), px(14.));
                            w.paint_quad(gpui::fill(edge, divider));
                        }
                    }
                }
                if let Some((target, options, select)) = drag {
                    track_contact(w, hitbox.clone(), width, target, options, select, shared);
                }
                // A new press or a lost button may precede the first pressed frame.
                if !disabled {
                    let previous = tracking_state.clone();
                    w.on_mouse_event(move |event: &MouseDownEvent, phase, w, cx| {
                        if phase.capture()
                            && !w.is_touch_tap()
                            && event.button == MouseButton::Left
                            && previous.read(cx).interaction.origin.is_some()
                        {
                            previous.update(cx, |s, cx| s.set(Interaction::default(), cx));
                        }
                    });
                    w.on_mouse_event(move |event: &MouseMoveEvent, phase, w, cx| {
                        if !phase.capture() {
                            return;
                        }
                        let hit = || {
                            (hitbox.is_hovered(w) && bounds.contains(&event.position))
                                .then(|| {
                                    ((event.position.x - bounds.origin.x) / width).floor() as usize
                                })
                                .filter(|&i| pointer_enabled.get(i) == Some(&true))
                        };
                        let input = &tracking_state.read(cx).interaction;
                        if let Some(next) = input.mouse_move(
                            event.pressed_button,
                            w.is_window_active(),
                            event.position.x,
                            hit,
                        ) {
                            tracking_state.update(cx, |s, cx| s.set(next, cx));
                        }
                    });
                }
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                {
                    let (label, picker, enabled_for_peer, action, focus) = peer_spec;
                    let peer = w.use_keyed_state("picker-accessibility", cx, |w, cx| {
                        crate::picker_access::Peer::new(w, cx, action.clone(), focus.clone())
                    });
                    let visible = bounds.intersect(&w.content_mask().bounds);
                    peer.update(cx, |peer, cx| {
                        if let Some(peer) = peer {
                            peer.update(
                                &label,
                                &picker.read(cx).labels,
                                selected,
                                cursor_index,
                                &enabled_for_peer,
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
        if let Some((face, _)) = inset
            && selected < count
        {
            let offset = state.update(cx, |s, cx| {
                let home = width * selected as f32;
                let motion = s
                    .motion
                    .get_or_insert_with(|| crate::GlassPairMotion::new(home));
                if let Some(x) = interaction
                    .preview(width, count)
                    .or(pending.and(s.pending_pickup))
                {
                    // The contact owns the capsule until lift. Retarget from
                    // the last painted contact on commit or cancellation.
                    motion.place(x);
                } else {
                    motion.set_target(home);
                }
                motion
                    .gap(window, cx)
                    .clamp(px(0.), width * (count - 1) as f32)
            });
            group = group.child(
                div()
                    .absolute()
                    .left(offset)
                    .top_0()
                    .w(width)
                    .h(height)
                    .rounded(radius)
                    .bg(face)
                    .shadow_sm()
                    .when(!enabled[selected], |el| el.opacity(0.5)),
            );
        } else if state.read(cx).motion.is_some() {
            state.update(cx, |s, _| s.motion = None);
        }

        let system_labels =
            !shared && matches!(crate::control_style::macos_version(), Some((27, _)));
        for (index, label) in state.read(cx).labels.iter().enumerate() {
            let disabled = !enabled[index];
            let checked = index == selected;
            let pressed = highlighted == Some(index);
            let dimmed = dim.filter(|_| pressed);
            let ink: Hsla = if let Some(face) = &self.shared {
                if checked { accent } else { face.ink }
            } else {
                match (checked, disabled) {
                    (true, false) => rgba(0xffffffff).into(),
                    (true, true) => rgba(0xffffff88).into(),
                    (false, false) => unselected,
                    (false, true) => unavailable,
                }
            };
            let mut item = div()
                .id(index)
                .relative()
                .flex_none()
                .h_full()
                .w(width)
                .flex()
                // Center each line using its actual glyph advance. Centering
                // the rounded text box shifted short labels left at 1×.
                .flex_col()
                .justify_center()
                .text_center()
                .rounded(radius)
                .text_color(ink.opacity(dimmed.unwrap_or(1.)));
            #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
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
                let focused_item = !disabled && cursor_index == index;
                item = item.child(control(
                    None,
                    Some(group_id),
                    node,
                    focused_item.then(|| handle.clone()),
                    move |request, w, cx| match request.action {
                        Action::Focus if !disabled => {
                            crate::focus::focus(&handle, w, cx);
                            cursor.update(cx, |s, cx| {
                                s.pending.cancel();
                                s.set(Interaction::at_cursor(index), cx);
                            });
                        }
                        Action::Click if !disabled && !checked => action(index, w, cx),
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
                    .when(
                        !disabled && focus.is_focused(window) && cursor_index == index,
                        |el| el.aria_active_descendant(),
                    )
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
                    .on_mouse_down(MouseButton::Left, move |event, window, cx| {
                        let input = down.read(cx);
                        if input.interaction.contact.is_some()
                            || !input.pending.accepts(window.is_touch_tap(), Some(index))
                        {
                            window.prevent_default();
                            return;
                        }
                        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                        if !crate::focus::pointer_takes_focus() {
                            window.prevent_default();
                        }
                        down.update(cx, |s, cx| {
                            s.pending.arm_mouse(window.is_touch_tap());
                            s.arm_escape(window, cx);
                            s.set(
                                Interaction {
                                    origin: Some(index),
                                    pressed: Some(index),
                                    slide: shared.then(|| Slide {
                                        start: event.position.x,
                                        pickup: s.pickup(event.position.x, width, count),
                                        current: None,
                                    }),
                                    ..Interaction::default()
                                },
                                cx,
                            )
                        });
                        crate::request_glass_frame(window);
                    })
                    .on_mouse_up(MouseButton::Left, move |_, w, cx| {
                        // A keyboard command or direct drag can take ownership
                        // before a late release reaches the picker.
                        if up.read(cx).interaction.origin.is_none()
                            || !up.read(cx).pending.owns_up(w.is_touch_tap())
                        {
                            return;
                        }
                        let changed = up.update(cx, |s, cx| {
                            if w.is_window_active() {
                                s.finish(index, w, cx)
                            } else {
                                s.set(Interaction::default(), cx);
                                false
                            }
                        });
                        if changed {
                            action(index, w, cx);
                        }
                    });
            } else {
                let up = state.clone();
                item = item
                    .on_mouse_down(MouseButton::Left, |_, w, _| w.prevent_default())
                    .on_mouse_up(MouseButton::Left, move |_, w, cx| {
                        if up.read(cx).interaction.origin.is_some()
                            && up.read(cx).pending.owns_up(w.is_touch_tap())
                        {
                            up.update(cx, |s, cx| s.set(Interaction::default(), cx));
                        }
                    });
            }
            if let Some(face) = &mut self.shared {
                item = item
                    .items_center()
                    .when(disabled, |el| el.opacity(0.45))
                    .when(pressed, |el| el.opacity(dimmed.unwrap_or(0.72)))
                    .child((face.content)(index, ink));
            } else {
                // One point of top padding shifts centered text down 0.5 pt.
                // The native 24 pt track, selection and hit area stay fixed.
                item = item
                    .when(system_labels, |el| el.pt(px(1.)))
                    .child(label.clone());
            }
            group = group.child(item);
        }
        if !disabled
            && focus.is_focused(window)
            && window.is_window_active()
            && !window.last_input_was_touch()
        {
            let index = cursor_index;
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
                    .h(height + px(6.))
                    .rounded(radius + px(3.))
                    .border(px(3.))
                    .border_color(rgba(ring)),
            );
        }
        let tap = self.touch_size.filter(|_| count != 0).map(|minimum| {
            let size = gpui::size(width * count as f32, minimum.height.max(height));
            (size, enabled.clone(), self.select.clone(), state.clone())
        });
        let group = group.when(!disabled, |el| {
            let outside = state.clone();
            let action = self.select;
            el.track_focus(&focus)
                .tab_stop(true)
                .on_mouse_up_out(MouseButton::Left, move |_, w, cx| {
                    outside.update(cx, |s, cx| {
                        if s.interaction.origin.is_some() && s.pending.owns_up(w.is_touch_tap()) {
                            s.set(Interaction::default(), cx);
                        }
                    });
                })
                .on_key_down(move |event: &KeyDownEvent, w, cx| {
                    state.read(cx).pending.cancel();
                    if event.keystroke.modifiers != Default::default() {
                        return;
                    }
                    let input = state.read(cx).interaction;
                    if let Some((next, request)) = input.key(
                        event.keystroke.key.as_str(),
                        event.is_held,
                        selected,
                        &enabled,
                    ) {
                        if next != input {
                            state.update(cx, |s, cx| s.set(next, cx));
                        }
                        if let Some(index) = request {
                            action(index, w, cx);
                        }
                        cx.stop_propagation();
                    }
                })
        });
        if let Some((size, enabled, action, state)) = tap {
            crate::touch::tap_regions(
                group,
                size,
                gpui::Axis::Horizontal,
                count,
                move |index, w, cx| {
                    if enabled[index]
                        && state
                            .read(cx)
                            .pending
                            .accepts(w.is_touch_tap(), Some(index))
                        && state.update(cx, |s, cx| s.finish(index, w, cx))
                    {
                        action(index, w, cx);
                    }
                },
            )
            .into_any_element()
        } else {
            group.into_any_element()
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{Contact, Interaction, Slide, adjacent};
    use gpui::{MouseButton, px};

    fn unavailable(enabled: &[bool]) -> impl Fn(usize) -> bool + '_ {
        |index| enabled.get(index) != Some(&true)
    }

    #[test]
    fn catching_a_returning_capsule_keeps_the_visible_offset_across_both_options() {
        let left = px(120.);
        let width = px(80.);
        let offset = px(47.5);
        // The same capsule occupies the tail of slot 0 and the head of slot 1.
        for (origin, start) in [(0, px(181.)), (1, px(214.))] {
            let pickup = Slide::catch(start, left, width, offset);
            let mut mouse = Interaction {
                origin: Some(origin),
                pressed: Some(origin),
                slide: Some(Slide {
                    start,
                    pickup,
                    current: None,
                }),
                ..Default::default()
            };
            assert_eq!(mouse.preview(width, 3), Some(offset));
            for delta in [1., -4., 0., 31., -7.] {
                let x = start + px(delta);
                let hit = ((x - left) / width).floor() as usize;
                mouse = mouse
                    .mouse_move(Some(MouseButton::Left), true, x, || Some(hit))
                    .unwrap();
                let touch = Interaction {
                    contact: Some(Contact {
                        origin,
                        scroll: true,
                    }),
                    pressed: Some(hit),
                    slide: Some(Slide {
                        start,
                        pickup,
                        current: Some(x),
                    }),
                    ..Default::default()
                };
                assert_eq!(mouse.preview(width, 3), Some(offset + px(delta)));
                assert_eq!(touch.preview(width, 3), mouse.preview(width, 3));
                for input in [mouse, touch] {
                    let (cancelled, request) = input.key("escape", false, 2, &[true; 3]).unwrap();
                    assert_eq!(cancelled.preview(width, 3), None);
                    assert_eq!(request, None);
                }
            }
        }
        let edge = left + offset;
        assert_eq!(Slide::catch(edge, left, width, offset), Some(offset));
        for start in [edge - px(1.), edge + width] {
            let pickup = Slide::catch(start, left, width, offset);
            assert_eq!(pickup, None);
            let drag = Slide {
                start,
                pickup,
                current: Some(start + px(1.)),
            };
            let origin = ((start - left) / width).floor() as usize;
            assert_eq!(
                drag.offset(origin, width, 3),
                Some(width * origin as f32 + px(1.))
            );
        }
    }

    #[test]
    fn shared_capsule_tracks_inside_one_choice_and_reverses_without_changing_selection() {
        let down = Interaction {
            origin: Some(1),
            pressed: Some(1),
            slide: Some(Slide {
                start: px(191.),
                pickup: None,
                current: None,
            }),
            ..Default::default()
        };
        let left = Some(MouseButton::Left);
        assert_eq!(down.preview(px(85.), 3), None);
        assert!(down.mouse_move(left, true, px(191.), || Some(1)).is_none());
        let mut drag = down;
        for (x, hit, expected) in [
            (200., 1, 94.),
            (235., 2, 129.),
            (302., 2, 170.),
            (192., 1, 86.),
            (191., 1, 85.),
            (190., 1, 84.),
            (162., 1, 56.),
            (84., 0, 0.),
        ] {
            drag = drag.mouse_move(left, true, px(x), || Some(hit)).unwrap();
            assert_eq!(drag.preview(px(85.), 3), Some(px(expected)));
            assert_eq!(drag.cursor(1, &[true; 3]), Some(1));
            assert!(drag.mouse_move(left, true, px(x), || Some(hit)).is_none());
            let touch = Interaction {
                origin: None,
                contact: Some(Contact {
                    origin: 1,
                    scroll: false,
                }),
                ..drag
            };
            assert_eq!(touch.preview(px(85.), 3), drag.preview(px(85.), 3));
        }
    }

    #[test]
    fn shared_capsule_stops_when_obscured_interrupted_or_disabled() {
        let drag = Interaction {
            origin: Some(0),
            pressed: Some(1),
            slide: Some(Slide {
                start: px(17.),
                pickup: None,
                current: Some(px(67.)),
            }),
            ..Default::default()
        };
        let left = Some(MouseButton::Left);
        let outside = drag.mouse_move(left, true, px(200.), || None).unwrap();
        assert_eq!(outside.preview(px(48.), 3), None);
        assert!(outside.mouse_move(left, true, px(210.), || None).is_none());
        let back = outside.mouse_move(left, true, px(51.), || Some(1)).unwrap();
        assert_eq!(back.preview(px(48.), 3), Some(px(34.)));
        for cancelled in [
            back.mouse_move(left, false, px(51.), || unreachable!())
                .unwrap(),
            back.reconcile(unavailable(&[true, false, true])),
            back.reconcile(unavailable(&[])),
        ] {
            assert_eq!(cancelled.preview(px(48.), 3), None);
            assert!(
                cancelled
                    .mouse_move(left, true, px(67.), || Some(1))
                    .is_none()
            );
        }
    }

    #[test]
    fn space_retires_each_preview_even_when_the_selection_does_not_change() {
        for direct in [false, true] {
            let held = Interaction {
                origin: (!direct).then_some(0),
                contact: direct.then_some(Contact {
                    origin: 0,
                    scroll: false,
                }),
                pressed: Some(2),
                slide: Some(Slide {
                    start: px(12.),
                    pickup: None,
                    current: Some(px(108.)),
                }),
                ..Default::default()
            };
            let enabled = [true; 3];
            let (owner, request) = held.key("space", false, 0, &enabled).unwrap();
            assert_eq!(request, None);
            assert!(owner.origin.is_none() && owner.contact.is_none());
            assert!(owner.pressed.is_none() && owner.slide.is_none());
            assert_eq!(owner.preview(px(48.), 3), None);
            assert_eq!(owner.cursor(0, &enabled), Some(0));
            let (next, request) = owner.key("right", false, 0, &enabled).unwrap();
            assert_eq!(request, None);
            assert_eq!(next.key("space", false, 0, &enabled).unwrap().1, Some(1));
            assert_eq!(next.key("space", true, 0, &enabled).unwrap().1, None);
        }
    }

    #[test]
    fn a_lost_button_or_inactive_window_ends_the_drag_before_repaint() {
        let near = Interaction {
            origin: Some(0),
            pressed: Some(0),
            ..Default::default()
        };
        let left = Some(MouseButton::Left);
        for (button, active) in [
            (None, true),
            (Some(MouseButton::Right), true),
            (left, false),
        ] {
            let cancelled = near
                .mouse_move(button, active, px(0.), || unreachable!())
                .unwrap();
            assert_eq!(cancelled.origin, None);
            assert_eq!(cancelled.pressed, None);
            // The old listener is still installed. Moving to Far with Left
            // down again cannot rearm its release without a new press.
            assert!(
                cancelled
                    .mouse_move(left, true, px(0.), || Some(2))
                    .is_none()
            );
        }
    }

    #[test]
    fn a_held_button_can_leave_and_return_without_extra_updates() {
        let near = Interaction {
            origin: Some(0),
            pressed: Some(0),
            ..Default::default()
        };
        let left = Some(MouseButton::Left);
        assert!(near.mouse_move(left, true, px(0.), || Some(0)).is_none());
        let outside = near.mouse_move(left, true, px(0.), || None).unwrap();
        assert_eq!(outside.pressed, None);
        let far = outside.mouse_move(left, true, px(0.), || Some(2)).unwrap();
        assert_eq!(far.origin, Some(0));
        assert_eq!(far.pressed, Some(2));
    }

    #[test]
    fn stale_mouse_moves_leave_keyboard_and_direct_contact_owners_alone() {
        let keyboard = Interaction {
            keyboard: Some(1),
            ..Default::default()
        };
        let direct = Interaction {
            contact: Some(Contact {
                origin: 0,
                scroll: false,
            }),
            pressed: Some(2),
            ..Default::default()
        };
        for owner in [keyboard, direct] {
            for button in [None, Some(MouseButton::Left)] {
                assert!(
                    owner
                        .mouse_move(button, true, px(0.), || unreachable!())
                        .is_none()
                );
            }
        }
    }

    #[test]
    fn only_a_scroll_host_selection_tracks_beyond_the_row() {
        use gpui::{point, px};
        for x in [-96., 96.] {
            let at = point(px(x), px(-148.));
            let selected = Contact {
                origin: 1,
                scroll: true,
            };
            let label = Contact {
                origin: 0,
                scroll: true,
            };
            let standalone = Contact {
                origin: 1,
                scroll: false,
            };
            assert_eq!(selected.project(1, at, px(0.)), point(px(x), px(0.)));
            assert_eq!(label.project(1, at, px(0.)), at);
            assert_eq!(standalone.project(1, at, px(0.)), at);
            assert_eq!(selected.dim(1, true, false), None);
            assert_eq!(standalone.dim(0, true, true), None);
            assert_eq!(label.dim(1, false, true), None);
            assert_eq!(label.dim(1, true, false), Some(0.20));
            assert_eq!(label.dim(1, true, true), Some(0.41));
        }
    }

    #[test]
    fn traversal_is_a_single_reversible_ring_of_only_available_choices() {
        for count in 0..=5 {
            for mask in 0..(1 << count) {
                let enabled: Vec<_> = (0..count).map(|i| mask & (1 << i) != 0).collect();
                let ring: Vec<_> = (0..count).filter(|&i| enabled[i]).collect();
                let idle = Interaction::default();
                // With no selection, tab to the first usable option or skip the group.
                assert_eq!(idle.cursor(usize::MAX, &enabled), ring.first().copied());
                for (position, &current) in ring.iter().enumerate() {
                    let next = ring[(position + 1) % ring.len()];
                    assert_eq!(idle.cursor(current, &enabled), Some(current));
                    assert_eq!(adjacent(&enabled, current, true), next);
                    assert_eq!(adjacent(&enabled, next, false), current);
                }
            }
        }
    }

    #[test]
    fn removed_drag_endpoints_and_unavailable_previews_do_not_revive() {
        let drag = Interaction {
            origin: Some(0),
            pressed: Some(2),
            ..Interaction::default()
        };
        let all = [true; 3];
        assert_eq!(
            drag.reconcile(unavailable(&[true, false, true])).pressed,
            Some(2)
        );
        for options in [&[false, true, true][..], &[true, true], &[]] {
            let restored = drag
                .reconcile(unavailable(options))
                .reconcile(unavailable(&all));
            assert_eq!(restored.origin, None);
            assert_eq!(restored.pressed, None);
        }
        let preview = Interaction {
            keyboard: Some(1),
            ..Default::default()
        };
        let restored = preview
            .reconcile(unavailable(&[true, false, true]))
            .reconcile(unavailable(&all));
        assert_eq!(restored.cursor(2, &all), Some(2));
    }
}

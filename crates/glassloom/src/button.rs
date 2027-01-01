//! A desktop push button with a live glass face and one action shared by its input paths.
#[cfg(target_os = "macos")]
mod help;
mod pressure;
mod touch_lift;

use crate::{
    CheckState, GlassCalibration, GlassParameter, GlassSurface, Lens,
    focus::{fallback, focus, snapshot},
};
use gpui::{
    App, Context, ElementId, FocusHandle, KeyDownEvent, MouseButton, MouseDownEvent,
    MouseMoveEvent, MouseUpEvent, SharedString, Window, canvas, div, prelude::*, px, rgba,
};
use std::rc::Rc;

// A system popover can open well after activation (for example, after
// reviewing a share). Retain neither the button nor its window. Track the
// clipped face before optical lift while the original control is mounted.
#[cfg(target_os = "macos")]
#[derive(Clone, Default)]
pub(crate) struct ButtonAnchor(Rc<std::cell::RefCell<Option<PaintedButton>>>);

#[cfg(target_os = "macos")]
struct PaintedButton {
    window: gpui::WindowId,
    owner: gpui::WeakEntity<ButtonState>,
    bounds: gpui::Bounds<gpui::Pixels>,
}

#[cfg(target_os = "macos")]
impl ButtonAnchor {
    pub(crate) fn bounds(&self, window: &Window) -> Option<gpui::Bounds<gpui::Pixels>> {
        let current = self.0.borrow();
        let face = current.as_ref()?;
        if window.window_handle().window_id() != face.window || face.owner.upgrade().is_none() {
            return None;
        }
        Some(face.bounds)
    }
}

pub(crate) type PressAction = Rc<dyn Fn(&mut Window, &mut App)>;

pub(crate) fn keyboard_navigation(_cx: &App) -> bool {
    // Read AppKit on the UI thread at the time of the request. Explicit
    // accessibility focus and modal focus restoration use their own paths.
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    unsafe {
        unsafe extern "C" {
            fn gpg_keyboard_navigation() -> bool;
        }
        gpg_keyboard_navigation()
    }
    #[cfg(any(not(target_os = "macos"), gpui_accesskit))]
    true
}

// AppKit keeps the current pointer sequence when another window of
// this app becomes key. Losing the application still cancels tracking.
fn same_app_handoff(window: &Window) -> bool {
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    unsafe {
        unsafe extern "C" {
            fn gpg_button_app_active() -> bool;
        }
        !window.is_window_active() && gpg_button_app_active()
    }
    #[cfg(any(not(target_os = "macos"), gpui_accesskit))]
    {
        let _ = window;
        false
    }
}

pub(crate) fn standard_contrast(_window: &Window) -> bool {
    // Keep control colors and the renderer on the same per-window snapshot.
    // GPUI refreshes it on display notifications, even without a theme change.
    #[cfg(any(target_os = "macos", target_os = "windows", gpui_accesskit))]
    return !_window.increased_contrast();
    #[cfg(not(any(target_os = "macos", target_os = "windows", gpui_accesskit)))]
    true
}

fn tab_direction(key: &str, mut modifiers: gpui::Modifiers) -> Option<bool> {
    let backward = modifiers.shift;
    modifiers.shift = false;
    (key == "tab" && modifiers == Default::default()).then_some(backward)
}

#[derive(Clone, Copy, Debug, PartialEq, Default)]
pub(super) enum Tracking {
    #[default]
    Idle,
    Pointer {
        inside: bool,
        toggle: Option<CheckState>,
    },
}

impl Tracking {
    pub(super) fn down(toggle: Option<CheckState>) -> Self {
        Self::Pointer {
            inside: true,
            toggle,
        }
    }

    // A host update (including a keyboard or accessibility action) owns
    // the new value. The old pointer release must not toggle it back.
    pub(super) fn for_value(self, current: Option<CheckState>) -> Self {
        match self {
            Self::Pointer { toggle, .. } if toggle != current => Self::Idle,
            _ => self,
        }
    }

    fn interrupt(self, disabled: bool, blocked: bool) -> Self {
        match self {
            _ if blocked => Self::Idle,
            // SwiftUI drops the highlight, but the original down can still
            // finish if this same control is re-enabled before mouse-up.
            Self::Pointer { .. } if disabled => self.moved(true, false),
            _ => self,
        }
    }

    pub(super) fn moved(self, held: bool, inside: bool) -> Self {
        match self {
            Self::Pointer { toggle, .. } if held => Self::Pointer { inside, toggle },
            _ => Self::Idle,
        }
    }

    fn mouse_move(
        self,
        button: Option<MouseButton>,
        inside: impl FnOnce() -> bool,
    ) -> Option<Self> {
        if self == Self::Idle {
            return None;
        }
        let held = button == Some(MouseButton::Left);
        let next = self.moved(held, held && inside());
        (next != self).then_some(next)
    }

    // A second down or a lost button can arrive before the first pressed
    // paint. Retire only the mouse owner, leaving direct previews to GPUI.
    pub(super) fn observe_mouse<T: 'static>(
        window: &mut Window,
        state: gpui::Entity<T>,
        current: impl Fn(&T) -> Self + Copy + 'static,
        track: impl Fn(&mut T, Self, &mut Context<T>) + Copy + 'static,
        inside: impl Fn(&T, &MouseMoveEvent, &Window) -> bool + 'static,
    ) {
        let previous = state.clone();
        window.on_mouse_event(move |event: &MouseDownEvent, phase, w, cx| {
            if phase.capture()
                && !w.is_touch_tap()
                && event.button == MouseButton::Left
                && current(previous.read(cx)) != Self::Idle
            {
                previous.update(cx, |s, cx| track(s, Self::Idle, cx));
            }
        });
        window.on_mouse_event(move |event: &MouseMoveEvent, phase, window, cx| {
            if !phase.capture() {
                return;
            }
            let s = state.read(cx);
            if let Some(next) =
                current(s).mouse_move(event.pressed_button, || inside(s, event, window))
            {
                state.update(cx, |s, cx| track(s, next, cx));
            }
        });
    }
}

/// The preview owns the activation even for a tap in the extra padding.
/// For a toggle, distinguish an external correction from acknowledgment
/// of an earlier tap delivered before the next host render.
pub(crate) struct DirectAction {
    pub(crate) bounds: crate::touch::PressBounds,
    pub(crate) press_focus: crate::focus::PressFocus,
    pub(crate) pending: crate::touch::PendingPress,
    value: crate::touch::Selection<Option<CheckState>>,
}

impl DirectAction {
    pub(crate) fn new(value: Option<CheckState>) -> Self {
        Self {
            bounds: Default::default(),
            press_focus: Default::default(),
            pending: Default::default(),
            value: crate::touch::Selection::new(value),
        }
    }

    pub(crate) fn sync(&mut self, value: Option<CheckState>, blocked: bool) {
        if self.value.sync(value, self.pending.part().is_some()) || blocked {
            self.pending.cancel();
        }
    }

    // A new down can arrive before the host acknowledges the preceding
    // command. Keep the pointer attached to the accepted value. Unrelated
    // changes are still rejected by Tracking::for_value.
    pub(crate) fn acknowledge(&self, tracking: &mut Tracking, value: Option<CheckState>) {
        if let Tracking::Pointer { toggle, .. } = tracking
            && *toggle == self.value.committed
            && *toggle != value
            && self.value.latest() == value
        {
            *toggle = value;
        }
    }

    fn record(&mut self) {
        if let Some(value) = self.value.latest() {
            self.value.request(Some(value.next_value().into()));
        }
    }

    pub(crate) fn command(&mut self) {
        self.pending.cancel();
        self.record();
    }

    // Space and accessibility activation have no pointer release to retire
    // the gesture or request a render if the host rejects the change.
    pub(crate) fn interrupting_command<T: 'static>(
        state: &gpui::Entity<T>,
        press: PressAction,
        prepare: fn(&mut T, &mut Context<T>),
    ) -> PressAction {
        let state = state.downgrade();
        Rc::new(move |w, cx| {
            let Some(state) = state.upgrade() else { return };
            state.update(cx, |s, cx| {
                prepare(s, cx);
                cx.notify();
            });
            press(w, cx);
        })
    }

    pub(crate) fn accepts(&mut self, tap: bool) -> bool {
        if !self.pending.accepts(tap, None) {
            return false;
        }
        self.record();
        true
    }

    pub(crate) fn release(&mut self, focus: &FocusHandle, w: &Window) -> bool {
        if self.press_focus.transferred(focus, w) && !same_app_handoff(w) {
            self.pending.cancel();
            return false;
        }
        self.accepts(w.is_touch_tap())
    }

    pub(crate) fn padded<T: 'static>(
        state: gpui::Entity<T>,
        action: fn(&mut T) -> (&mut Self, &FocusHandle),
        press: PressAction,
    ) -> PressAction {
        Rc::new(move |w, cx| {
            if state.update(cx, |s, cx| {
                let (direct, focus) = action(s);
                let accepted = direct.release(focus, w);
                if accepted && direct.value.committed.is_some() {
                    cx.notify();
                }
                accepted
            }) {
                press(w, cx);
            }
        })
    }
}

struct ButtonState {
    material: crate::GlassMaterialHistory,
    direct: DirectAction,
    destination: Option<Box<Destination>>,
    space_down: std::cell::Cell<bool>,
    feedback: Option<Box<crate::toolbar_highlight::Feedback>>,
    hold: touch_lift::Hold,
    focus: FocusHandle,
    tracking: Tracking,
    target: HitTarget,
}

#[derive(Clone, Copy, PartialEq)]
enum HitTarget {
    Shared,
    Circle(gpui::Bounds<gpui::Pixels>),
    Face(gpui::Bounds<gpui::Pixels>, gpui::Pixels),
}

impl HitTarget {
    // SwiftUI tests the rounded face on mouse down. Once armed, the whole
    // layout box tracks the drag. Overlapping toolbar circles stay circular.
    fn admits(self, position: gpui::Point<gpui::Pixels>) -> bool {
        let Self::Face(bounds, radius) = self else {
            return self.tracks(position);
        };
        let r = f32::from(radius.min(bounds.size.width.min(bounds.size.height) * 0.5));
        let delta = position - bounds.center();
        let dx = f32::from(delta.x).abs() - f32::from(bounds.size.width) * 0.5 + r;
        let dy = f32::from(delta.y).abs() - f32::from(bounds.size.height) * 0.5 + r;
        dx.max(0.).hypot(dy.max(0.)) <= r
    }

    fn tracks(self, position: gpui::Point<gpui::Pixels>) -> bool {
        match self {
            Self::Shared => true, // The host hitbox already clips shared actions.
            Self::Face(bounds, _) => bounds.contains(&position),
            Self::Circle(bounds) => {
                let delta = position - bounds.center();
                f32::from(delta.x).hypot(f32::from(delta.y))
                    <= f32::from(bounds.size.width.min(bounds.size.height)) * 0.5
            }
        }
    }
}

impl ButtonState {
    fn blur(&mut self, window: &mut Window, cx: &mut Context<Self>) {
        self.space_down.set(false);
        if self.hold.dragging || self.direct.pending.part().is_some() {
            self.direct.pending.cancel();
            self.hold.interrupt();
            cx.notify();
        }
        if !same_app_handoff(window) {
            self.track(Tracking::Idle, cx);
        }
    }

    fn track(&mut self, next: Tracking, cx: &mut Context<Self>) {
        if self.tracking != next {
            if let Some(feedback) = &mut self.feedback {
                feedback.track(next, std::time::Instant::now());
            }
            self.tracking = next;
            cx.notify();
        }
    }
}

/// Desktop sizes measured from SwiftUI's glass button style at 2×.
/// Large preserves the original 28-point GPUI button.
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub enum GlassButtonSize {
    /// Matches SwiftUI's compact 9 pt label on a 13 pt face. Prefer Small
    /// or larger for text that meets the 10 pt desktop reading minimum.
    Mini,
    Small,
    Regular,
    #[default]
    Large,
    ExtraLarge,
}

struct Metrics {
    height: f32,
    padding: f32,
    font: f32,
    radius: f32,
}

impl GlassButtonSize {
    fn hit_radius(self) -> f32 {
        // Regular rejected a 2 pt diagonal inset and accepted 3 pt. Its
        // painted 6 pt corner would admit both. Keep the rim unchanged.
        match self {
            Self::Regular => 7.,
            _ => self.metrics().radius,
        }
    }

    fn metrics(self) -> Metrics {
        let (height, padding, font, radius) = match self {
            Self::Mini => (13., 8., 9., 4.),
            Self::Small => (20., 10., 11., 5.),
            Self::Regular => (24., 12., 13., 6.),
            Self::Large => (28., 14., 13., 14.),
            Self::ExtraLarge => (36., 18., 13., 18.),
        };
        Metrics {
            height,
            padding,
            font,
            radius,
        }
    }
}

/// Visual treatment of a standalone desktop action. Keyboard shortcuts are independent.
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub enum GlassButtonStyle {
    #[default]
    Glass,
    GlassProminent,
    Bordered,
    Plain,
}

impl GlassButtonStyle {
    fn is_glass(self) -> bool {
        matches!(self, Self::Glass | Self::GlassProminent)
    }

    // Both native flat styles use translucent ink. Plain changes only its
    // label on press. Bordered instead changes the opacity of its capsule.
    fn ink(self, dark: bool, pressed: bool, disabled: bool) -> u32 {
        let alpha = match (self, disabled, pressed) {
            (Self::Plain, true, _) => 0x70,
            (Self::Plain, false, true) => 0xa3,
            (_, true, _) => 0x40,
            _ => 0xd9,
        };
        (if dark { 0xffffff00 } else { 0 }) | alpha
    }
}

fn default_key(key: &str, modifiers: gpui::Modifiers) -> bool {
    key == "enter"
        && gpui::Modifiers {
            shift: false,
            ..modifiers
        } == Default::default()
}

// A guide is announced as a button, even when it opens a URL. Both
// presentations own the destination that was visible when the press began.
#[derive(Clone, PartialEq)]
enum Destination {
    Link(SharedString),
    Guide(SharedString),
    #[cfg(target_os = "macos")]
    Topic(Rc<help::Topic>),
}

impl Destination {
    // Keep ordinary buttons to one nullable pointer. A repaint of the same
    // destination does not allocate, even if the label or its ink changed.
    fn interrupted(
        previous: &mut Option<Box<Self>>,
        current: Option<&Self>,
        disabled: bool,
    ) -> bool {
        if previous.as_deref() == current {
            return disabled && current.is_some();
        }
        *previous = current.cloned().map(Box::new);
        true
    }
}

/// A text link. By default the operating system opens the destination.
/// Use `on_open` to route it within the application or to enforce a URL policy.
#[derive(IntoElement)]
pub struct GlassLink {
    button: GlassButton,
    destination: SharedString,
}

impl GlassLink {
    pub fn new(
        id: impl Into<ElementId>,
        title: impl Into<SharedString>,
        destination: impl Into<SharedString>,
    ) -> Self {
        let destination = destination.into();
        let url = destination.clone();
        let button = GlassButton::new(id, title, move |_, cx| cx.open_url(&url))
            .style(GlassButtonStyle::Plain);
        Self {
            button,
            destination,
        }
    }

    /// Present this destination as a circular Help button. The title remains
    /// the accessible name. Any custom opener, focus handle and disabled
    /// state survive the change of presentation.
    pub fn into_help(mut self) -> GlassHelpLink {
        self.button.link = Some(Destination::Guide(self.destination));
        GlassHelpLink::from_button(self.button.style(GlassButtonStyle::Glass))
    }

    /// Replace the system opener for pointer, keyboard and accessibility activation.
    pub fn on_open(mut self, open: impl Fn(&str, &mut Window, &mut App) + 'static) -> Self {
        let url = self.destination.clone();
        self.button.press = Rc::new(move |w, cx| open(&url, w, cx));
        self
    }

    pub fn track_focus(mut self, focus: &FocusHandle) -> Self {
        self.button = self.button.track_focus(focus);
        self
    }

    pub fn disabled(mut self, disabled: bool) -> Self {
        self.button = self.button.disabled(disabled);
        self
    }
}

impl RenderOnce for GlassLink {
    fn render(mut self, _: &mut Window, _: &mut App) -> impl IntoElement {
        self.button.link = Some(Destination::Link(self.destination));
        self.button
    }
}

fn link_ink(dark: bool, pressed: bool, disabled: bool) -> u32 {
    // sRGB samples of SwiftUI Link over the two neutral reference backgrounds.
    match (dark, disabled, pressed) {
        (false, true, _) => 0x005bdc72,
        (false, false, true) => 0x004cb4ff,
        (false, false, false) => 0x0068daff,
        (true, true, _) => 0x419cff80,
        (true, false, true) => 0x6fcaffff,
        (true, false, false) => 0x419cffff,
    }
}

/// A compact Help affordance. The visible question mark and the descriptive
/// accessible name invoke the same action. The host can open local help, a
/// popover or an external URL. No network request is made by the control.
///
/// The circular button measures 24 pt on desktop and 44 pt under the
/// application's [touch presentation](crate::GlassControlPresentation::Touch).
#[derive(IntoElement)]
pub struct GlassHelpLink {
    button: GlassButton,
    strength: f32,
    opaque: bool,
}

impl GlassHelpLink {
    pub fn new(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        show: impl Fn(&mut Window, &mut App) + 'static,
    ) -> Self {
        Self::from_button(GlassButton::new(id, label, show))
    }

    fn from_button(button: GlassButton) -> Self {
        Self {
            button,
            strength: 0.5,
            opaque: false,
        }
    }
    pub fn strength(mut self, value: f32) -> Self {
        self.strength = value;
        self
    }
    pub fn opaque(mut self, opaque: bool) -> Self {
        self.opaque = opaque;
        self
    }

    /// Pair the question mark, glass and press feedback over a known opaque
    /// sRGB background. Supply the current color on every render.
    pub fn opaque_backdrop(mut self, color: gpui::Rgba) -> Self {
        self.button = self.button.opaque_backdrop(color);
        self
    }

    /// Override [crate::GlassAdaptiveMaterial] when a backdrop is supplied.
    pub fn adaptive_material(mut self, enabled: bool) -> Self {
        self.button = self.button.adaptive_material(enabled);
        self
    }

    pub fn track_focus(mut self, handle: &FocusHandle) -> Self {
        self.button = self.button.track_focus(handle);
        self
    }
    pub fn disabled(mut self, disabled: bool) -> Self {
        self.button = self.button.disabled(disabled);
        self
    }
}

pub(crate) const SHARED_PRESS: u8 = 0x22;

impl RenderOnce for GlassHelpLink {
    fn render(self, w: &mut Window, cx: &mut App) -> impl IntoElement {
        // Keep the face, circular hit test and accessible bounds concentric.
        let diameter = match crate::GlassControlPresentation::current(cx) {
            crate::GlassControlPresentation::Desktop => px(24.),
            crate::GlassControlPresentation::Touch => px(44.),
        };
        let mut button = self.button;
        let mut surface =
            GlassSurface::at_strength(self.strength, diameter / 2.).opaque(self.opaque);
        surface.adaptive_material = button.adaptive_material;
        let (face, ink) = if let Some(host) = button.opaque_backdrop {
            // The parent surface owns the optical decision for local actions,
            // guide links and Help Book destinations alike.
            let resolve = |history: &mut crate::GlassMaterialHistory, w: &Window| {
                surface.with_feedback_over_samples(&[host], history, SHARED_PRESS, w, cx)
            };
            if crate::GlassAdaptiveMaterial::enabled(surface.adaptive_material, cx) {
                w.with_global_id(button.id.clone(), |id, w| {
                    w.with_element_state(id, |history: Option<crate::GlassMaterialHistory>, w| {
                        let mut history = history.unwrap_or_default();
                        (resolve(&mut history, w), history)
                    })
                })
            } else {
                resolve(&mut Default::default(), w)
            }
        } else {
            surface.with_adaptive_foreground(w)
        };
        button.shared_white_ink = Some(ink.r == 1.);
        let glyph = div()
            .text_color(ink)
            .text_size(px(17.))
            .font_weight(gpui::FontWeight::SEMIBOLD)
            .when(button.disabled, |d| d.opacity(0.42))
            .child("?");
        div()
            .relative()
            .flex_none()
            .size(diameter)
            .child(face)
            .child(button.on_shared_circle(diameter).content(glyph))
    }
}

/// An ordinary desktop action button. Provide a stable ID unique among its siblings.
#[derive(IntoElement)]
pub struct GlassButton {
    #[cfg(target_os = "macos")]
    pub(crate) anchor: Option<ButtonAnchor>,
    #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
    windows_parent: Option<gpui::windows_accesskit::NodeId>,
    id: ElementId,
    label: SharedString,
    press: PressAction,
    toggle: Option<CheckState>,
    link: Option<Destination>,
    style: GlassButtonStyle,
    focus: Option<FocusHandle>,
    disabled: bool,
    presenting: Option<FocusHandle>,
    sheet_opener: bool,
    recover_after_activation: bool,
    opaque: bool,
    opaque_backdrop: Option<gpui::Rgba>,
    adaptive_material: Option<bool>,
    strength: Option<f32>,
    circular: bool,
    tab_stop: bool,
    pub(crate) toolbar_highlight: bool,
    pub(crate) toolbar_lift: Option<(crate::toolbar_highlight::PairLift, usize)>,
    compact: bool,
    inline_label: Option<crate::GlassLayoutDirection>,
    size: GlassButtonSize,
    shared_size: Option<gpui::Size<gpui::Pixels>>,
    shared_white_ink: Option<bool>,
    touch_size: Option<gpui::Size<gpui::Pixels>>,
    content: Option<gpui::AnyElement>,
}

impl GlassButton {
    /// Request ordinary keyboard focus, respecting macOS Keyboard Navigation.
    /// Call this for the first enabled button in a button-only window or when
    /// selecting a particular button. Direct GPUI and AX focus remain available.
    pub fn focus_for_navigation(handle: &FocusHandle, window: &mut Window, cx: &mut App) {
        if keyboard_navigation(cx) {
            focus(handle, window, cx);
        }
    }

    /// Call just before removing a tracked button, then notify the view.
    /// After repaint, move focus to the next surviving tab stop only if the
    /// removed control still owns it. Explicit host focus changes take priority.
    pub fn prepare_removal(handle: &FocusHandle, window: &mut Window) {
        Self::recover_focus(handle, None, None, window);
    }

    /// Before removing a batch of buttons, pass their tracked handles and the
    /// persistent container that handles Tab. Track the container with a
    /// non-tab-stop handle. If the window runs out of stops, that container
    /// can still receive Tab once the buttons return, without selecting one.
    pub fn prepare_removals<'a>(
        handles: impl IntoIterator<Item = &'a FocusHandle>,
        container: &FocusHandle,
        window: &mut Window,
    ) {
        if let Some(removed) = handles.into_iter().find(|h| h.is_focused(window)) {
            Self::recover_focus(removed, Some(container), None, window);
        }
    }

    pub(crate) fn recover_focus(
        handle: &FocusHandle,
        container: Option<&FocusHandle>,
        destination: Option<&FocusHandle>,
        window: &mut Window,
    ) {
        if !handle.is_focused(window) {
            return;
        }
        let removed = handle.clone();
        let container = container.map(FocusHandle::downgrade);
        let destination = destination.map(FocusHandle::downgrade);
        let order = snapshot(handle, window);
        // Next-frame callbacks run before paint. Check the rebuilt dispatch tree.
        window.on_next_frame(move |w, _| {
            w.on_next_frame(move |w, cx| {
                if removed.is_focused(w) && !removed.is_rendered(w) {
                    // A newly revealed destination may not have been in the old tab order.
                    if let Some(next) = destination.and_then(|weak| weak.upgrade())
                        && next.tab_stop
                        && next.is_rendered(w)
                    {
                        focus(&next, w, cx);
                        return;
                    }
                    fallback(&order, w, cx);
                    if w.focused(cx).is_none()
                        && let Some(root) = container.and_then(|weak| weak.upgrade())
                        && !root.tab_stop
                        && root.is_rendered(w)
                    {
                        focus(&root, w, cx);
                    }
                }
            });
        });
    }

    /// Optional root key handler for button-only views without Tab bindings.
    /// Follow the window's tab order in either direction. Leave shortcuts alone.
    pub fn handle_tab(event: &KeyDownEvent, window: &mut Window, cx: &mut App) {
        let Some(backward) = tab_direction(&event.keystroke.key, event.keystroke.modifiers) else {
            return;
        };
        if !keyboard_navigation(cx) {
            return;
        }
        if backward {
            #[cfg(gpui_accesskit)]
            window.focus_prev(cx);
            #[cfg(not(gpui_accesskit))]
            window.focus_prev();
        } else {
            #[cfg(gpui_accesskit)]
            window.focus_next(cx);
            #[cfg(not(gpui_accesskit))]
            window.focus_next();
        }
        window.prevent_default();
        cx.stop_propagation();
    }

    pub fn new(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        press: impl Fn(&mut Window, &mut App) + 'static,
    ) -> Self {
        Self {
            id: id.into(),
            label: label.into(),
            press: Rc::new(press),
            #[cfg(target_os = "macos")]
            anchor: None,
            #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
            windows_parent: None,
            toggle: None,
            link: None,
            style: GlassButtonStyle::Glass,
            focus: None,
            disabled: false,
            presenting: None,
            sheet_opener: false,
            recover_after_activation: false,
            opaque: false,
            opaque_backdrop: None,
            adaptive_material: None,
            strength: None,
            shared_size: None,
            shared_white_ink: None,
            touch_size: None,
            circular: false,
            tab_stop: true,
            toolbar_highlight: false,
            toolbar_lift: None,
            compact: false,
            inline_label: None,
            size: GlassButtonSize::default(),
            content: None,
        }
    }

    /// Emphasize an action with the system accent, like SwiftUI’s glassProminent.
    /// Disabled actions return to ordinary glass. This only changes appearance.
    /// Return-key routing stays with the host and toggles retain their own selection.
    pub fn prominent(self, prominent: bool) -> Self {
        self.style(if prominent {
            GlassButtonStyle::GlassProminent
        } else {
            GlassButtonStyle::Glass
        })
    }

    /// Set a standalone action’s appearance. Toggles and shared toolbar
    /// items keep their own material and hit geometry.
    pub fn style(mut self, style: GlassButtonStyle) -> Self {
        self.style = style;
        self
    }

    /// Pair this button with a bubbling key handler for its containing focus scope.
    /// Attach the handler with `on_key_down` on a common ancestor. Rebuild both
    /// together on each render so disabling or removing the action also retires
    /// its shortcut. A child can consume Return before it reaches this handler.
    pub fn into_default_action(
        self,
    ) -> (
        impl IntoElement,
        impl Fn(&KeyDownEvent, &mut Window, &mut App) + 'static,
    ) {
        let available = !self.disabled && self.presenting.is_none() && self.toggle.is_none();
        let press = self.press.clone();
        (
            self,
            move |event: &KeyDownEvent, window: &mut Window, cx: &mut App| {
                if available && default_key(&event.keystroke.key, event.keystroke.modifiers) {
                    window.prevent_default();
                    cx.stop_propagation();
                    press(window, cx);
                }
            },
        )
    }

    /// A host-controlled, regular-size glass toggle. SwiftUI shows a mixed
    /// group with the unselected face but reports it as mixed to accessibility.
    /// Apply the requested Boolean to every item and notify the view.
    pub fn toggle(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        value: impl Into<CheckState>,
        on_change: impl Fn(bool, &mut Window, &mut App) + 'static,
    ) -> Self {
        let value = value.into();
        let mut button = Self::new(id, label, value.toggle_action(on_change));
        button.toggle = Some(value);
        button.control_size(GlassButtonSize::Regular)
    }

    /// Size the face, label and focus ring together. Shared surfaces retain
    /// their explicit geometry and use only the chosen text size.
    pub fn control_size(mut self, size: GlassButtonSize) -> Self {
        self.size = size;
        self
    }

    /// Center this button in a reserved rectangular tap target. Give the target
    /// at least the size of the face. Only direct taps use the extra area.
    /// Mouse, keyboard and accessibility keep the geometry of the button.
    pub fn in_touch_target(mut self, size: gpui::Size<gpui::Pixels>) -> impl IntoElement {
        self.touch_size = Some(size);
        self
    }

    // Navigation links keep their intrinsic face. Measure with the same
    // font and horizontal insets so a long title never gets a 44 pt box.
    pub(crate) fn navigation_touch_target(mut self, window: &mut Window) -> Self {
        let metrics = self.size.metrics();
        let run = window.text_style().to_run(self.label.len());
        let advance = window
            .text_system()
            .layout_line(&self.label, px(metrics.font), &[run], None)
            .width;
        let width = advance.ceil() + px(2. * metrics.padding);
        self.touch_size = Some(gpui::size(width.max(px(44.)), px(44.)));
        self
    }

    /// Use an existing glass backplate. The button owns only its hit area, feedback and content.
    pub fn on_shared_surface(mut self, size: gpui::Size<gpui::Pixels>) -> Self {
        self.circular = false;
        self.shared_size = Some(size);
        self
    }

    #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
    pub(crate) fn windows_parent(mut self, parent: gpui::windows_accesskit::NodeId) -> Self {
        self.windows_parent = Some(parent);
        self
    }

    // Preserve direct and accessibility focus while the enclosing grid
    // owns the single position in the window's Tab order.
    pub(crate) fn grid_stop(mut self, active: bool) -> Self {
        self.tab_stop = active;
        self
    }

    pub(crate) fn compact(mut self) -> Self {
        self.compact = true;
        self
    }

    // Keep the normal input state, keyboard handling and accessible peer.
    // The group supplies the resting treatment behind all its labels.
    pub(crate) fn inline_label(mut self, direction: crate::GlassLayoutDirection) -> Self {
        self.inline_label = Some(direction);
        self.content = None;
        self.control_size(GlassButtonSize::Regular)
            .style(GlassButtonStyle::Bordered)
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

    pub(crate) fn recover_after_activation(mut self) -> Self {
        self.recover_after_activation = true;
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

    /// Use a solid face. Standalone text buttons keep one readable label color
    /// through presses, drag-out and reentry. Custom children own their colors.
    pub fn opaque(mut self, opaque: bool) -> Self {
        self.opaque = opaque;
        self
    }

    /// Give a standalone text [toggle](Self::toggle) or regular-size glass
    /// action its uniform sRGB host color.
    /// Regular glass adapts its exposure and label together over very
    /// bright or dark fields. On macOS 26 the standard prominent blue
    /// also changes its press direction with the field.
    /// The solid fallback uses a tint under Reduce
    /// Transparency or [opaque(true)](Self::opaque). Omit this for artwork.
    /// A custom strength, increased contrast, an invalid color or a
    /// translucent host skips the adjustment.
    pub fn opaque_backdrop(mut self, color: gpui::Rgba) -> Self {
        self.opaque_backdrop = Some(color);
        self
    }

    /// Override [`crate::GlassAdaptiveMaterial`] on a standalone glass text
    /// button. Supply a known host with [`Self::opaque_backdrop`] each frame.
    /// A selected toggle or a prominent action keeps the system accent.
    pub fn adaptive_material(mut self, enabled: bool) -> Self {
        self.adaptive_material = Some(enabled);
        self
    }

    /// Override the native-style face with the app's Clear–Regular–Frosted preference.
    pub fn strength(mut self, strength: f32) -> Self {
        self.strength = Some(strength);
        self
    }
}

// Only ordinary standalone labels own both the face and its foreground.
// Resolve the pair before painting so the text and pressed face agree.
fn opaque_face(surface: GlassSurface, dark: bool, pressed: bool) -> (GlassSurface, bool) {
    let (mut surface, ink) = surface.resolve_foreground(dark, false);
    let white = ink.r == 1.;
    if pressed {
        let [tone, edge] = surface.paired_tones.as_mut().expect("opaque button");
        // SwiftUI presses darken Aqua and lighten Dark Aqua by about 20
        // levels. Keep the same ink through drag-out and reentry. At the
        // black/white crossover, cap the face shift and keep rim feedback.
        if dark {
            *tone = tone.saturating_add(20);
            *edge = edge.saturating_add(20);
        } else {
            *tone = tone.saturating_sub(20).max(if white { 0 } else { 117 });
            *edge = edge.saturating_sub(20);
        }
    }
    (surface, white)
}

fn system_accent(_dark: bool) -> u32 {
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    let accent = crate::picker_access::system_color(_dark, false);
    #[cfg(any(not(target_os = "macos"), gpui_accesskit))]
    let accent = 0x007affff;
    accent
}

fn press_shift(dark: bool) -> f32 {
    if dark { 20. / 255. } else { -20. / 255. }
}

fn accent_color(accent: u32, dark: bool, pressed: bool, prominent: bool) -> gpui::Rgba {
    // The prominent face admits some backdrop through the ordinary lens.
    // Calibrate the default blue separately from the solid toggle selection.
    if prominent && accent == 0x007affff {
        return rgba(match (dark, pressed) {
            (false, false) => 0x0066e9f3,
            (false, true) => 0x0052d5f3,
            (true, false) => 0x0083fffa,
            (true, true) => 0x0098fffa,
        });
    }
    // The saturated system blue lifts farther in the red channel in Dark Aqua.
    if pressed && dark && accent == 0x007affff {
        return rgba(0x278effff);
    }
    let mut color = rgba(accent);
    if pressed {
        let shift = press_shift(dark);
        for channel in [&mut color.r, &mut color.g, &mut color.b] {
            *channel = (*channel + shift).clamp(0., 1.);
        }
    }
    color
}

#[derive(Clone, Copy)]
enum AccentRim {
    Contour(gpui::Rgba),
    Horizontal([gpui::Rgba; 2]),
}

// The two half-point reflections are relative to the system accent. Apply
// the press before clipping: raising an already clipped blue face adds red.
fn toggle_rim(accent: u32, dark: bool, pressed: bool, mac26_regular: bool) -> AccentRim {
    let base = rgba(accent);
    let shift = if pressed { press_shift(dark) } else { 0. };
    let lift = |r: f32, g: f32, b: f32| gpui::Rgba {
        r: (base.r + shift + r / 255.).clamp(0., 1.),
        g: (base.g + shift + g / 255.).clamp(0., 1.),
        b: (base.b + shift + b / 255.).clamp(0., 1.),
        a: 1.,
    };
    // Regular 26.7.3 reflects the accent down both sides as well. The
    // selected blue differs from the prominent action on the same field.
    if mac26_regular {
        return AccentRim::Contour(if dark {
            lift(0., 50., 32.)
        } else {
            lift(37., 61., 32.)
        });
    }
    AccentRim::Horizontal([lift(8., 36., 22.), lift(21., 64., 32.)])
}

// Regular SwiftUI prominent buttons on 26.7.3. The first pixel of the
// reflection reacts independently of the interior, especially in Dark Aqua.
// Preserve the small backdrop contribution when transparency is enabled.
fn regular_prominent(
    dark: bool,
    pressed: bool,
    opaque: bool,
    field: Option<crate::calibration::ButtonField>,
) -> (gpui::Rgba, gpui::Rgba) {
    let (face, edge) = match (dark, pressed, opaque) {
        (false, false, false) => (0x006cecfa, 0x2bb2f5ff),
        (false, true, false) => (0x0058d8fa, 0x35a6eaff),
        (true, false, false) => (0x097efefd, 0x00b1feff),
        (true, true, false) => (0x1d88fefd, 0x00bbfeff),
        (false, false, true) => (0x0077faff, 0x26b7feff),
        (false, true, true) => (0x0063e6ff, 0x30acf3ff),
        (true, false, true) => (0x0078ffff, 0x00a9ffff),
        (true, true, true) => (0x1483ffff, 0x00b5ffff),
    };
    let (mut face, mut edge) = (rgba(face), rgba(edge));
    if let Some(field) = field.filter(|f| !opaque && f.shadow + f.highlight > 0.) {
        // The live blue lifts on black and darkens on white in *both*
        // appearances. Fit the reflection separately, leaving a small
        // contribution from the live lens even at either endpoint.
        let shadow = field.shadow > 0.;
        let amount = field.shadow + field.highlight;
        // Within each polarity interpolate the measured tint before
        // easing back to the appearance on saturated midtones.
        let (low, high, rim_low, rim_high) = match (shadow, pressed) {
            (true, false) => (0x0078ff, 0x0a7efd, 0x00a9ff, 0x00b1fe),
            (true, true) => (0x1483ff, 0x1e88fd, 0x00b5ff, 0x00bbfe),
            (false, false) => (0x006eeb, 0x007afe, 0x2bb2f5, 0x25b7ff),
            (false, true) => (0x005ad7, 0x0066ea, 0x35a6ea, 0x30acf4),
        };
        let t = field.prominent_tint();
        let tint = |low, high| {
            gpui::rgb(low).blend(gpui::Rgba {
                a: t,
                ..gpui::rgb(high)
            })
        };
        face = gpui::Rgba {
            a: face.a + (254. / 255. - face.a) * amount,
            ..face.blend(gpui::Rgba {
                a: amount,
                ..tint(low, high)
            })
        };
        edge = edge.blend(gpui::Rgba {
            a: amount,
            ..tint(rim_low, rim_high)
        });
    }
    (face, edge)
}

fn paint_accent(
    bounds: gpui::Bounds<gpui::Pixels>,
    radius: gpui::Pixels,
    dark: bool,
    accent: Option<gpui::Rgba>,
    rim: Option<AccentRim>,
    window: &mut Window,
) {
    let reflection = |tint: gpui::Rgba, width| {
        gpui::outline(bounds, tint, Default::default())
            .corner_radii(radius)
            .border_widths(gpui::Edges {
                top: width,
                bottom: width,
                left: px(0.),
                right: px(0.),
            })
    };
    let highlight = if let Some(color) = accent {
        let edge = px(0.5);
        // A selected SwiftUI glass toggle retains a faint shadow in Aqua,
        // but there is no dark outline around the accent in Dark Aqua.
        if color.a == 1. && !(rim.is_some() && dark) {
            let shadow = if rim.is_some() {
                0x00000025
            } else {
                0x00000070
            };
            window.paint_quad(
                gpui::fill(bounds.dilate(edge), rgba(shadow)).corner_radii(radius + edge),
            );
        }
        let face = gpui::fill(bounds, color).corner_radii(radius);
        if let Some(AccentRim::Contour(border)) = rim {
            // One rounded quad covers the sides and corners without a
            // second coverage edge where translucent borders overlap.
            window.paint_quad(face.border_widths(px(1.)).border_color(border));
            return;
        }
        window.paint_quad(face);
        if let Some(AccentRim::Horizontal([inner, outer])) = rim {
            let scale = window.scale_factor();
            if scale >= 2. {
                window.paint_quad(reflection(inner, px(1.)));
                window.paint_quad(reflection(outer, edge));
            } else {
                // Integrate the subpixel highlight into the outer pixel.
                let tint = inner.blend(gpui::Rgba {
                    a: 0.5 * scale,
                    ..outer
                });
                window.paint_quad(reflection(tint, px(1.)));
            }
            return;
        }
        if color.a < 1. {
            // Aqua has a blue keyline outside the face. Dark Aqua keeps
            // the glass shadow. The outer half of each reflection is brighter.
            if !dark {
                window.paint_quad(
                    gpui::outline(bounds.dilate(edge), rgba(0x005ac9f0), Default::default())
                        .corner_radii(radius + edge)
                        .border_widths(edge),
                );
            }
            let blue = |lift: f32| gpui::Rgba {
                r: 0.,
                g: (color.g + lift / 255.).min(1.),
                b: 1.,
                a: 1.,
            };
            window.paint_quad(reflection(blue(42.), px(1.)));
            if window.scale_factor() >= 2. {
                window.paint_quad(reflection(blue(72.), edge));
            }
            return;
        }
        let mut highlight = color;
        highlight.r = (color.r + 0.065).min(1.);
        highlight.g = (color.g + 0.17).min(1.);
        highlight.b = (color.b + 0.12).min(1.);
        highlight
    } else if crate::control_style::macos_26() && standard_contrast(window) {
        // The disabled Mac 26 toggle blends the system accent halfway
        // over its own resting material, including its reflection.
        let mut tint = rgba(system_accent(dark));
        tint.a *= 0.5;
        window.paint_quad(gpui::fill(bounds, tint).corner_radii(radius));
        return;
    } else {
        // Mute a disabled selection without losing the specular edges.
        window.paint_quad(gpui::fill(bounds, rgba(0x80808066)).corner_radii(radius));
        rgba(if dark { 0xffffff3a } else { 0xaeeeff62 })
    };
    window.paint_quad(reflection(highlight, px(1.)));
}

impl RenderOnce for GlassButton {
    fn render(mut self, window: &mut Window, cx: &mut App) -> impl IntoElement {
        self.opaque |= crate::reduced_transparency(window);
        let lifts_on_touch = self.lifts_on_touch();
        let tracks_touch = self.tracks_touch();
        let state = window.use_keyed_state(self.id.clone(), cx, |window, cx| {
            // GPUI reads the tracked handle itself when building the tab order.
            let focus = self
                .focus
                .unwrap_or_else(|| cx.focus_handle())
                .tab_stop(true);
            cx.on_blur(&focus, window, ButtonState::blur).detach();
            cx.observe_window_activation(window, |state: &mut ButtonState, window, cx| {
                if !window.is_window_active() {
                    state.space_down.set(false);
                    state.direct.pending.cancel();
                    state.hold = Default::default();
                    if !same_app_handoff(window) {
                        state.track(Tracking::Idle, cx);
                    }
                }
            })
            .detach();
            ButtonState {
                material: Default::default(),
                direct: DirectAction::new(self.toggle),
                destination: self.link.clone().map(Box::new),
                space_down: Default::default(),
                feedback: None,
                hold: Default::default(),
                focus,
                tracking: Tracking::Idle,
                target: HitTarget::Shared,
            }
        });
        let disabled = self.disabled || self.presenting.is_some();
        // Like mouse presses, a press on this same button can finish after
        // a temporary disable. A sheet opener blocked by its sheet cannot.
        let adaptive = self.opaque_backdrop.is_some()
            && crate::can_sample_material(self.opaque)
            && self.style == GlassButtonStyle::Glass
            && self.shared_size.is_none()
            && self.content.is_none()
            && !self.sheet_opener
            && self.link.is_none()
            && self.toggle != Some(CheckState::On)
            && crate::GlassAdaptiveMaterial::enabled(self.adaptive_material, cx);
        let material_dark = state.update(cx, |s, cx| {
            // A release must never follow a replacement route, including
            // when the host has already restored the original one.
            if Destination::interrupted(&mut s.destination, self.link.as_ref(), disabled) {
                if self.link.is_none() {
                    s.space_down.set(false);
                }
                s.direct.pending.cancel();
                s.hold.interrupt();
                s.track(Tracking::Idle, cx);
            }
            if s.direct.press_focus.update(s.focus.is_focused(window)) {
                s.blur(window, cx);
            }
            // A key can retire the preview while the recognizer still owes
            // a synthetic tap. The old tap must not run after keyboard input.
            s.direct.acknowledge(&mut s.tracking, self.toggle);
            s.direct.sync(
                self.toggle,
                self.presenting.is_some() || !window.last_input_was_touch(),
            );
            if s.hold.dragging
                && !(tracks_touch && window.last_input_was_touch() && s.tracking == Tracking::Idle)
            {
                s.hold.interrupt();
            }
            s.material
                .resolve(adaptive, self.opaque_backdrop.as_slice())
        });
        let handoff = !self.disabled
            && self
                .presenting
                .as_ref()
                .is_some_and(|scope| scope.is_focused(window));
        let tracking = state.read(cx).tracking;
        let interrupted = tracking
            .for_value(self.toggle)
            .interrupt(self.disabled, self.presenting.is_some());
        if interrupted != tracking {
            state.update(cx, |s, cx| s.track(interrupted, cx));
        }
        let routed = self.link.is_some();
        // Only a text Link advertises a URL to platform accessibility.
        let link = match self.link {
            Some(Destination::Link(url)) => Some(url),
            _ => None,
        };
        let mut focus = state.read(cx).focus.clone();
        // SwiftUI clears focus when a Link becomes disabled. Ordinary
        // buttons retain their ring until the next traversal.
        if link.is_some() && self.disabled && focus.is_focused(window) {
            #[cfg(gpui_accesskit)]
            window.blur(cx);
            #[cfg(not(gpui_accesskit))]
            window.blur();
        }
        let retained = self.disabled && self.presenting.is_none() && focus.is_focused(window);
        let tab_stop = self.tab_stop && !self.disabled;
        if focus.tab_stop != tab_stop {
            focus = focus.tab_stop(tab_stop);
            state.update(cx, |s, _| s.focus = focus.clone());
        }
        let tracking = state.read(cx).tracking;
        let touch = window
            .touch_preview_started_at(state.entity_id())
            .filter(|_| !disabled && state.read(cx).direct.pending.part().is_some());
        let held = touch.is_some() || state.read(cx).hold.dragging;
        let pressed = held || matches!(tracking, Tracking::Pointer { inside: true, .. });
        let lift = touch_lift::frame(&state, lifts_on_touch, held, window, cx);
        let dark = material_dark.unwrap_or_else(|| crate::GlassProfiles::dark(window.appearance()));
        if self.toolbar_highlight && !disabled && window.is_window_active() {
            let reduced = crate::pair_motion::reduced_motion(cx);
            let frame = state.update(cx, |s, _| {
                let clock = std::time::Instant::now;
                let feedback = s.feedback.get_or_insert_with(|| {
                    Box::new(crate::toolbar_highlight::Feedback::new(dark, clock()))
                });
                feedback.layout(tracking, touch, dark, reduced, clock)
            });
            if let Some((pair, index)) = self.toolbar_lift.take() {
                pair.set(index, frame.lift);
            }
            if frame.moving {
                window.request_animation_frame();
            }
        } else if state.read(cx).feedback.is_some() {
            state.update(cx, |s, _| s.feedback = None);
        }
        if self.recover_after_activation {
            let opener = focus.clone();
            let activate = self.press;
            self.press = Rc::new(move |w, cx| {
                // Dispatch can replace the page that owns this handle.
                Self::prepare_removal(&opener, w);
                activate(w, cx);
            });
        }
        let is_link = link.is_some();
        let toggle = self.toggle;
        let pointer = self.press.clone();
        if toggle.is_some() || routed {
            self.press = DirectAction::interrupting_command(&state, self.press, |s, cx| {
                s.track(Tracking::Idle, cx);
                s.direct.command();
            });
        }
        let style = if toggle.is_some() || (self.shared_size.is_some() && !self.style.is_glass()) {
            GlassButtonStyle::Glass
        } else {
            self.style
        };
        let mut metrics = self.size.metrics();
        if style == GlassButtonStyle::Plain {
            metrics.padding = 0.;
            metrics.height = metrics.font + 3.;
            metrics.radius = 0.;
        }
        let inline = self.inline_label;
        let large_target =
            inline.is_some() && crate::GlassControlPresentation::current(cx).enabled(None);
        if large_target {
            metrics.height = 44.;
        }
        let selected = toggle == Some(CheckState::On);
        // The regular SwiftUI action and unselected toggle share a face.
        // A disabled prominent action also returns to that material.
        let regular = self.size == GlassButtonSize::Regular
            && self.shared_size.is_none()
            && self.content.is_none()
            && self.strength.is_none()
            && window.is_window_active()
            && standard_contrast(window);
        let mac26_regular = regular && crate::control_style::macos_26();
        let prominent =
            style == GlassButtonStyle::GlassProminent && !disabled && window.is_window_active();
        let tint = (prominent || (selected && !disabled)).then(|| system_accent(dark));
        let (accent, rim) = if mac26_regular && prominent && tint == Some(0x007affff) {
            let field = self
                .opaque_backdrop
                .filter(|_| !self.opaque && !self.sheet_opener && !is_link)
                .and_then(|host| GlassCalibration::for_window(window, cx).button_field(host, dark));
            let (face, rim) = regular_prominent(dark, pressed, self.opaque, field);
            (Some(face), Some(AccentRim::Contour(rim)))
        } else {
            let rim = tint
                .filter(|_| {
                    selected && (mac26_regular || (!self.opaque && standard_contrast(window)))
                })
                .map(|base| toggle_rim(base, dark, pressed, mac26_regular));
            let accent = tint.map(|base| {
                let mut color = accent_color(base, dark, pressed, prominent);
                if self.opaque {
                    color.a = 1.;
                }
                color
            });
            (accent, rim)
        };
        let paired = style.is_glass()
            && self.opaque
            && self.shared_size.is_none()
            && self.content.is_none()
            && !self.sheet_opener;
        // The smaller translucent Aqua face admits more of the backdrop than
        // Regular. An opaque button starts at the Regular neutral instead.
        let adjust_inactive = !window.is_window_active()
            && !self.opaque
            && !disabled
            && self.strength.is_none()
            && self.content.is_none()
            && self.shared_size.is_none()
            && !self.sheet_opener
            && standard_contrast(window);
        let mut face_material = GlassSurface::at_strength(
            self.strength.unwrap_or_else(|| {
                if paired {
                    0.5
                } else if self.opaque {
                    GlassCalibration::default().button_strength(dark)
                } else {
                    crate::GlassProfiles::current(cx)
                        .for_dark(dark)
                        .button_strength(dark)
                }
            }),
            px(metrics.radius),
        )
        .opaque(self.opaque);
        face_material.material_dark = material_dark;
        let (face_material, white_ink) = if paired {
            opaque_face(face_material, dark, pressed)
        } else if material_dark.is_some() {
            let (surface, ink) = face_material.pair_samples(
                self.opaque_backdrop.as_slice(),
                gpui::rgb(if dark { 0xffffff } else { 0 }),
                // Reserve contrast for the press endpoint from the first
                // frame. The backing should not flash on touch or drag-out.
                Lens::Button {
                    pressed: true,
                    adjust_inactive,
                    mac26_regular,
                    exposure: None,
                },
                window,
                cx,
            );
            (surface, ink.r == 1.)
        } else {
            (face_material, dark)
        };
        let exposure = self
            .opaque_backdrop
            .filter(|_| {
                regular
                    && material_dark.is_none()
                    && style == GlassButtonStyle::Glass
                    && !self.opaque
                    && !self.sheet_opener
                    && !is_link
                    && !selected
            })
            .and_then(|host| {
                GlassCalibration::for_window(window, cx).button_exposure(
                    host,
                    dark,
                    pressed,
                    mac26_regular,
                )
            });
        let white_ink = exposure.map_or(white_ink, |resolved| resolved.white_ink);
        let solid_face = self
            .opaque_backdrop
            .filter(|_| {
                paired
                    && (toggle.is_some() || self.size == GlassButtonSize::Regular)
                    && self.strength.is_none()
                    && accent.is_none()
                    && standard_contrast(window)
            })
            .and_then(|host| crate::calibration::opaque_button(dark, host, pressed));
        let shared_size = self.shared_size;
        let circular = self.circular;
        let focused = (handoff || retained || (!disabled && focus.is_focused(window)))
            && window.is_window_active();
        let label_for_width = (inline.is_none()
            && shared_size.is_none()
            && self.content.is_none()
            && !self.opaque
            && window.scale_factor() > 1.
            && !self.label.contains('\n'))
        .then(|| self.label.clone());
        let face = canvas(
            move |bounds, window, _| crate::touch::target(bounds, self.touch_size, window),
            {
                let state = state.clone();
                let drag_action = tracks_touch.then(|| self.press.clone());
                #[cfg(gpui_accesskit)]
                let keyboard_release = self.press.clone();
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                let destination = link.clone();
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                let (label, action, focus) =
                    (self.label.clone(), self.press.clone(), focus.clone());
                move |bounds, hitbox: gpui::Hitbox, window, cx| {
                    let target = if circular {
                        HitTarget::Circle(bounds)
                    } else if shared_size.is_some() || inline.is_some() {
                        HitTarget::Shared
                    } else {
                        HitTarget::Face(
                            bounds,
                            px(if style == GlassButtonStyle::Plain {
                                0.
                            } else {
                                self.size.hit_radius()
                            }),
                        )
                    };
                    let s = state.read(cx);
                    let relocated = s.direct.bounds.relocated(
                        bounds,
                        window.scale_factor(),
                        &s.direct.pending,
                        s.tracking != Tracking::Idle || s.hold.dragging,
                    );
                    if relocated {
                        state.update(cx, |s, cx| {
                            s.hold = Default::default();
                            s.feedback = None;
                            s.track(Tracking::Idle, cx);
                            cx.notify();
                        });
                    }
                    let pressed = pressed && !relocated;
                    let lift = if relocated { 0. } else { lift };
                    let padded = self.touch_size.is_some();
                    if let Some(action) = drag_action {
                        touch_lift::observe_drag(window, state.clone(), hitbox.clone(), action);
                    }
                    touch_lift::observe(
                        window,
                        &state,
                        hitbox.clone(),
                        lifts_on_touch,
                        move |at| !disabled && (padded || target.admits(at)),
                    );
                    if state.read(cx).target != target {
                        state.update(cx, |s, _| s.target = target);
                    }
                    let radius = if shared_size.is_none() {
                        px(metrics.radius)
                    } else if self.compact {
                        px(6.)
                    } else {
                        bounds.size.height * 0.5
                    };
                    if shared_size.is_none() {
                        // GPUI rounds an intrinsic text width up to whole points.
                        // Snap the face to the glyph advance in device pixels while
                        // leaving layout, the hit area and keyboard ring untouched.
                        let mut face = bounds;
                        if let Some(label) = label_for_width {
                            let run = window.text_style().to_run(label.len());
                            let line = window.text_system().layout_line(
                                &label,
                                px(metrics.font),
                                &[run],
                                None,
                            );
                            let scale = window.scale_factor();
                            let width = (f32::from(line.width) * scale).ceil() / scale
                                + 2. * metrics.padding;
                            let excess = f32::from(bounds.size.width) - width;
                            if (0.0..1.0).contains(&excess) {
                                face.origin.x += px(excess);
                                face.size.width = px(width);
                            }
                        }
                        // Scale only the snapped face. Layout, focus, input and
                        // accessibility all keep the original bounds and radius.
                        let (face, radius) = touch_lift::geometry(face, radius, lift);
                        if let Some(direction) = inline {
                            let ink = if dark { 0xffffff00 } else { 0 };
                            if pressed {
                                window.paint_quad(
                                    gpui::fill(face, rgba(ink | 0x2b)).corner_radii(radius),
                                );
                            }
                            // The group clips the separator before each line's
                            // first button, including after wrapping and in RTL.
                            let x = if direction.is_rtl() {
                                bounds.right()
                            } else {
                                bounds.left() - px(1.)
                            };
                            let rule = gpui::Bounds::new(
                                gpui::point(x, bounds.top() + px(5.)),
                                gpui::size(px(1.), bounds.size.height - px(10.)),
                            );
                            window.paint_quad(gpui::fill(rule, rgba(ink | 0x50)));
                        } else if style == GlassButtonStyle::Bordered {
                            let alpha = match (dark, disabled, pressed) {
                                (true, false, true) if mac26_regular => 0x2a,
                                (true, false, false) if mac26_regular => 0x14,
                                (true, true, _) if mac26_regular => 0x0a,
                                (false, true, _) => 0x09,
                                (false, false, true) => 0x2b,
                                (false, false, false) => 0x13,
                                (true, true, _) => 0x0c,
                                (true, false, true) => 0x30,
                                (true, false, false) => 0x16,
                            };
                            let tint = if dark { 0xffffff00 } else { 0 };
                            window.paint_quad(
                                gpui::fill(face, rgba(tint | alpha)).corner_radii(radius),
                            );
                        } else if let Some([fill, rim]) = solid_face {
                            window.paint_quad(
                                gpui::fill(face, fill)
                                    .corner_radii(radius)
                                    .border_widths(px(1.))
                                    .border_color(rim),
                            );
                        } else if style.is_glass() && accent.is_none_or(|color| color.a < 1.) {
                            let calibration = face_material.profile(window, cx);
                            let lens = Lens::Button {
                                pressed: pressed && !paired,
                                adjust_inactive,
                                mac26_regular: mac26_regular && !prominent && !self.opaque,
                                exposure,
                            };
                            let surface = GlassSurface {
                                radius,
                                ..face_material
                            };
                            if surface.paint_lens(face, lens, window, calibration)
                                && let Some(pair) = exposure
                            {
                                // Replace the one-point shader shadow along
                                // the entire contour. A rectangular clip left
                                // dark fragments at the four rounded corners.
                                window.paint_quad(
                                    gpui::outline(
                                        face.dilate(px(1.)),
                                        pair.outside,
                                        Default::default(),
                                    )
                                    .corner_radii(radius + px(1.))
                                    .border_widths(px(1.)),
                                );
                                if pair.rim.a > 0. {
                                    window.paint_quad(
                                        gpui::outline(face, pair.rim, Default::default())
                                            .corner_radii(radius)
                                            .border_widths(px(
                                                calibration.value(GlassParameter::RimWidthScale)
                                            )),
                                    );
                                }
                            }
                        }
                        if selected || prominent {
                            paint_accent(face, radius, dark, accent, rim, window);
                        }
                    } else if selected || prominent {
                        paint_accent(bounds, radius, dark, accent, rim, window);
                    } else if let Some(feedback) = &state.read(cx).feedback {
                        let hovered =
                            hitbox.is_hovered(window) && target.tracks(window.mouse_position());
                        feedback.paint(bounds, hovered, window);
                    } else if pressed {
                        let ink = if self.shared_white_ink.unwrap_or(dark) {
                            0xffffff00
                        } else {
                            0
                        };
                        let shade = rgba(ink | u32::from(SHARED_PRESS));
                        window.paint_quad(gpui::fill(bounds, shade).corner_radii(radius));
                    }
                    if focused && !window.last_input_was_touch() {
                        let (width, tint) = if shared_size.is_some() {
                            (px(3.), 0x2484ff82)
                        } else {
                            (
                                px(if style.is_glass() { 3.5 } else { 3. }),
                                if dark { 0x29aaff80 } else { 0x0067fb7e },
                            )
                        };
                        // A group clips at its own contour. Keep each focus
                        // ring fully inside its command, clear of other labels.
                        let outset = if inline.is_some() { px(0.) } else { width };
                        window.paint_quad(
                            gpui::outline(bounds.dilate(outset), rgba(tint), Default::default())
                                .corner_radii(radius + outset)
                                .border_widths(width),
                        );
                    }
                    if matches!(tracking, Tracking::Pointer { .. }) {
                        // A disabled button has no bubble handlers. Retire its
                        // original press even if the release is over a sibling.
                        let released = state.clone();
                        #[cfg(gpui_accesskit)]
                        let release_hitbox = hitbox.clone();
                        window.on_mouse_event(move |event: &MouseUpEvent, phase, window, cx| {
                            if event.button != MouseButton::Left
                                || !released
                                    .read(cx)
                                    .direct
                                    .pending
                                    .owns_up(window.is_touch_tap())
                            {
                                return;
                            }
                            if phase.capture() && (disabled || !window.is_window_active()) {
                                released.update(cx, |s, cx| s.track(Tracking::Idle, cx));
                            }
                            // Linux GPUI suppresses hover after a key until the next
                            // mouse move. A stationary release still has a position.
                            #[cfg(gpui_accesskit)]
                            if phase.bubble() && window.last_input_was_keyboard() && !disabled {
                                let armed = released.read(cx).tracking != Tracking::Idle
                                    && release_hitbox.is_hovered_at(event.position, window)
                                    && released.read(cx).target.tracks(event.position);
                                released.update(cx, |s, cx| s.track(Tracking::Idle, cx));
                                if armed {
                                    keyboard_release(window, cx);
                                }
                            }
                        });
                    }
                    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                    let (ax_hitbox, visible) = {
                        let visible = bounds.intersect(&window.content_mask().bounds);
                        if let Some(anchor) = self.anchor {
                            anchor.0.replace(Some(PaintedButton {
                                window: window.window_handle().window_id(),
                                owner: state.downgrade(),
                                bounds: visible,
                            }));
                        }
                        (hitbox.id, visible)
                    };
                    if !disabled || tracking != Tracking::Idle {
                        Tracking::observe_mouse(
                            window,
                            state,
                            |s| s.tracking,
                            ButtonState::track,
                            move |s, event, window| {
                                !disabled
                                    && hitbox.is_hovered(window)
                                    && s.target.tracks(event.position)
                            },
                        );
                    }
                    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                    {
                        // Keyed to this painted child. Removing it also removes the native AX peer.
                        let peer = window.use_keyed_state("glass-button-ax", cx, |w, cx| {
                            crate::button_access::Peer::new(w, cx, focus.clone(), action.clone())
                        });
                        peer.update(cx, |peer, _| {
                            if let Some(peer) = peer {
                                peer.set_hitbox(ax_hitbox);
                                peer.set_link(destination.as_ref().map(|url| url.as_ref()));
                                peer.update(
                                    &label,
                                    visible,
                                    !disabled,
                                    focus.is_focused(window),
                                    toggle.map(crate::button_access::Checked::Toggle),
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

        let white_ink = if let Some(color) =
            accent.filter(|color| self.opaque || (prominent && color.a == 1.))
        {
            crate::calibration::contrasting_ink(color, 1.).r == 1.
        } else {
            prominent || white_ink
        };
        let color = match (white_ink, disabled && !handoff) {
            (false, false) => 0x000000ff,
            (true, false) => 0xffffffff,
            (false, true) => 0x00000055,
            (true, true) => 0xffffff66,
        };
        // SwiftUI offsets the face beneath disabled text by a nearly fixed
        // amount. Keep ordinary alpha for custom content and solid fallbacks.
        let color = if is_link {
            link_ink(dark, pressed, disabled)
        } else if style.is_glass() {
            color
        } else {
            style.ink(dark, pressed, disabled)
        };
        let glass_label = style.is_glass()
            && self.disabled
            && self.presenting.is_none()
            && shared_size.is_none()
            && self.content.is_none()
            && !self.opaque
            && window.is_window_active();
        let button = div()
            .when(is_link && !disabled, |el| el.cursor_pointer())
            .when(glass_label, |button| button.disabled_glass_label(white_ink))
            .id(self.id)
            .relative()
            .flex_none()
            .flex()
            .items_center()
            .justify_center()
            .h(px(metrics.height))
            .px(px(metrics.padding))
            .when_some(shared_size, |el, size| {
                el.w(size.width).h(size.height).px_0()
            })
            .when(inline.is_some(), |el| {
                el.flex_auto()
                    .flex_shrink_0()
                    .min_w_0()
                    .max_w_full()
                    .when(large_target, |el| el.min_w(px(44.)))
            })
            .when(shared_size.is_none(), |el| el.rounded(px(metrics.radius)))
            .when(shared_size.is_some(), |el| el.rounded_full())
            .text_size(px(metrics.font))
            .text_color(rgba(color))
            .child(face)
            .child(self.content.unwrap_or_else(|| {
                if inline.is_some() {
                    div()
                        .min_w_0()
                        .truncate()
                        .child(self.label.clone())
                        .into_any_element()
                } else {
                    self.label.clone().into_any_element()
                }
            }));

        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let button = {
            use crate::windows_access::*;
            let mut node = Node::new(if is_link { Role::Link } else { Role::Button });
            node.set_label(self.label.to_string());
            if let Some(url) = &link {
                node.set_url(url.to_string());
                node.set_value(url.to_string());
                node.set_read_only();
            }
            if let Some(value) = toggle {
                node.set_toggled(value.into());
            }
            if disabled {
                node.set_disabled();
            } else {
                node.add_action(Action::Focus);
            }
            // A disabled hyperlink still advertises Invoke. UIA rejects it
            // while disabled, even for clients holding an earlier pattern.
            if is_link || !disabled {
                node.add_action(Action::Click);
            }
            let press = self.press.clone();
            let handle = focus.clone();
            button.child(control(
                None,
                self.windows_parent,
                node,
                Some(handle.clone()),
                move |req, w, cx| match req.action {
                    Action::Focus if !disabled => crate::focus::focus(&handle, w, cx),
                    Action::Click if !disabled => press(w, cx),
                    _ => {}
                },
            ))
        };
        #[cfg(gpui_accesskit)]
        let button = button
            // Both roles map to AT-SPI toggle buttons when toggled. The
            // pinned adapter only honors disabled state for Switch.
            .when_some(link, |el, url| el.aria_description(url))
            .role(if is_link {
                gpui::Role::Link
            } else if toggle.is_some() {
                gpui::Role::Switch
            } else {
                gpui::Role::Button
            })
            .when_some(toggle, |button, value| button.aria_toggled(value.into()))
            .aria_label(self.label)
            .aria_disabled(disabled)
            .when(!disabled, |button| {
                let press = self.press.clone();
                button.on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| press(w, cx))
            });

        let button = button.when(self.toolbar_highlight, |button| {
            button.on_hover(|_, window, _| window.refresh())
        });

        // SwiftUI keeps the ring on a newly disabled button. Keep dispatch
        // attached for traversal, but never activate a disabled action.
        let button = button.when(retained, |button| {
            button.track_focus(&focus).on_key_down(|event, window, cx| {
                let key = &event.keystroke;
                if key.key == "space" && key.modifiers == Default::default() {
                    window.prevent_default();
                    cx.stop_propagation();
                } else if tab_direction(&key.key, key.modifiers).is_some()
                    && keyboard_navigation(cx)
                {
                    // A disabled stop has no position in SwiftUI's traversal.
                    #[cfg(gpui_accesskit)]
                    window.blur(cx);
                    #[cfg(not(gpui_accesskit))]
                    window.blur();
                    Self::handle_tab(event, window, cx);
                }
            })
        });

        // X11 can deliver repeated Space downs without the repeat flag.
        // Watch for the real key-up even when a Help button retains focus
        // while disabled. A destination change alone must not rearm Space.
        let button = button.when(routed, |button| {
            let release = state.clone();
            button.on_key_up(move |event, _, cx| {
                if event.keystroke.key == "space" {
                    release.read(cx).space_down.set(false);
                }
            })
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
        let button = button.when(!disabled, |button| {
            let down = state.clone();
            let up = state.clone();
            let out = state.clone();

            let press = pointer;
            button
                .track_focus(&focus)
                .tab_stop(tab_stop)
                .when(self.sheet_opener, |button| {
                    let reopen = self.press.clone();
                    button.on_action(move |_: &crate::sheet::ReopenSheet, w, cx| {
                        cx.stop_propagation();
                        reopen(w, cx);
                    })
                })
                .on_mouse_down(MouseButton::Left, move |event, window, cx| {
                    // A desktop pointer press should not create a keyboard
                    // ring. Sheet openers own a separate focus handoff.
                    if shared_size.is_none() && !self.sheet_opener {
                        window.prevent_default();
                    }
                    if !down.read(cx).target.admits(event.position)
                        || (window.is_touch_tap() && down.read(cx).direct.pending.part().is_none())
                    {
                        return;
                    }
                    if circular {
                        cx.stop_propagation();
                    }
                    down.update(cx, |s, cx| {
                        s.track(Tracking::down(toggle), cx);
                        s.direct.pending.arm_mouse(window.is_touch_tap());
                    });
                    crate::request_glass_frame(window);
                })
                .on_mouse_up_out(MouseButton::Left, move |_, _window, cx| {
                    #[cfg(gpui_accesskit)]
                    if _window.last_input_was_keyboard() {
                        // The face checks the release position during bubbling.
                        return;
                    }
                    if out.read(cx).direct.pending.owns_up(_window.is_touch_tap()) {
                        out.update(cx, |s, cx| s.track(Tracking::Idle, cx));
                    }
                })
                .on_mouse_up(MouseButton::Left, move |event, window, cx| {
                    if !up.read(cx).direct.pending.owns_up(window.is_touch_tap()) {
                        return;
                    }
                    let armed = matches!(up.read(cx).tracking, Tracking::Pointer { .. })
                        && up.read(cx).target.tracks(event.position);
                    let activate = up.update(cx, |s, cx| {
                        s.track(Tracking::Idle, cx);
                        armed && s.direct.release(&s.focus, window)
                    });
                    if activate {
                        press(window, cx);
                    }
                })
                .on_key_down(move |event: &KeyDownEvent, window, cx| {
                    state.read(cx).direct.pending.cancel();
                    if event.keystroke.key.as_str() == "space"
                        && event.keystroke.modifiers == Default::default()
                    {
                        let repeat = if routed {
                            event.is_held || state.read(cx).space_down.replace(true)
                        } else {
                            toggle.is_some() && event.is_held
                        };
                        if !repeat {
                            // A key and the old pointer up can arrive before
                            // the host repaints. Retire the pointer first.
                            if toggle.is_none() && !routed {
                                state.update(cx, |s, cx| {
                                    s.track(Tracking::Idle, cx);
                                    if s.hold.dragging {
                                        s.hold.interrupt();
                                        cx.notify();
                                    }
                                });
                            }
                            (self.press)(window, cx);
                        }
                        cx.stop_propagation();
                    }
                })
        });
        if let Some((area, action)) = padded {
            crate::touch::single_target(button, area, action).into_any_element()
        } else {
            button.into_any_element()
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{GlassButtonSize::*, HitTarget};
    use gpui::{Bounds, point, px, size};

    #[test]
    fn a_press_belongs_to_the_same_enabled_destination_and_presentation() {
        use super::Destination::{self, Guide, Link};
        let mut last = None;
        let mut interrupted = |current: Option<Destination>, disabled| {
            Destination::interrupted(&mut last, current.as_ref(), disabled)
        };
        // An ordinary button can be re-enabled during a press.
        assert!(!interrupted(None, true));
        for route in [Link, Guide] {
            let url = "https://example.invalid/guide?a=1#top";
            assert!(interrupted(Some(route(url.into())), false));
            assert!(!interrupted(Some(route(url.to_string().into())), false));
            assert!(interrupted(Some(route(url.into())), true));
            assert!(!interrupted(Some(route(url.into())), false));
            assert!(interrupted(
                Some(route("https://example.invalid/guide?a=1#end".into())),
                false
            ));
            assert!(interrupted(Some(route(url.into())), false));
        }
        assert!(interrupted(None, false));
        assert!(!interrupted(None, false));
    }

    #[test]
    fn queued_toggle_commands_and_clicks_keep_only_an_acknowledged_press() {
        use super::{CheckState::*, DirectAction, Tracking};
        for start in [Off, On, Mixed] {
            let next = Some(start.next_value().into());
            for command in [false, true] {
                let mut direct = DirectAction::new(Some(start));
                if command {
                    direct.command();
                } else {
                    assert!(direct.accepts(false));
                }
                assert_eq!(direct.value.latest(), next);
                let mut held = Tracking::down(Some(start)).moved(true, false);
                direct.acknowledge(&mut held, next);
                direct.sync(next, false);
                assert_eq!(
                    held.for_value(next),
                    Tracking::down(next).moved(true, false)
                );
                // An external update after acknowledgement cancels the same grip.
                direct.acknowledge(&mut held, Some(start));
                assert_eq!(held.for_value(Some(start)), Tracking::Idle);
            }
        }
    }

    #[test]
    fn rejected_toggle_commands_expire_on_the_next_host_render() {
        use super::{CheckState::*, DirectAction};
        for start in [Off, On, Mixed] {
            let mut direct = DirectAction::new(Some(start));
            direct.command();
            assert!(direct.accepts(false));
            direct.command();
            let requested = Some(start.next_value().into());
            assert_eq!(direct.value.latest(), requested);
            direct.sync(Some(start), false);
            assert_eq!(direct.value.latest(), Some(start));
            assert!(direct.accepts(false));
            assert_eq!(direct.value.latest(), requested);
        }
    }

    #[test]
    fn lost_mouse_capture_stays_cancelled_for_actions_and_toggles() {
        use super::{CheckState::*, MouseButton, Tracking};
        let left = Some(MouseButton::Left);
        for toggle in [None, Some(Off), Some(On), Some(Mixed)] {
            let press = Tracking::down(toggle);
            assert_eq!(press.mouse_move(left, || true), None);
            let outside = press.mouse_move(left, || false).unwrap();
            assert_eq!(outside.mouse_move(left, || true), Some(press));
            for button in [None, Some(MouseButton::Right)] {
                for from in [press, outside] {
                    let cancelled = from.mouse_move(button, || unreachable!()).unwrap();
                    assert_eq!(cancelled, Tracking::Idle);
                    assert_eq!(cancelled.mouse_move(left, || unreachable!()), None);
                }
            }
        }
    }

    #[test]
    fn temporary_disable_suspends_only_an_existing_pointer_press() {
        use super::Tracking::{self, Idle};
        let held = Tracking::down(None);
        let suspended = held.interrupt(true, false);
        assert_eq!(suspended, held.moved(true, false));
        assert_ne!(suspended, held);
        assert_eq!(suspended.interrupt(false, false), suspended);
        assert_eq!(suspended.moved(true, true), held);
        assert_eq!(suspended.moved(false, true), Idle);
        assert_eq!(held.interrupt(false, true), Idle);
        assert_eq!(Idle.interrupt(true, false), Idle);
        assert_eq!(Idle.moved(true, true), Idle);
    }

    #[test]
    fn an_external_toggle_change_cancels_reentry_even_if_the_value_returns() {
        use super::{CheckState::*, Tracking};
        for (start, updated) in [(Off, On), (On, Off), (Mixed, Off), (Off, Mixed)] {
            let down = Tracking::down(Some(start));
            let outside = down.moved(true, false);
            assert_eq!(outside.for_value(Some(start)).moved(true, true), down);
            let cancelled = outside.for_value(Some(updated)).for_value(Some(start));
            assert_eq!(cancelled.moved(true, true), Tracking::Idle);
        }
    }

    #[test]
    fn default_shortcut_leaves_other_keys_and_command_modifiers_to_the_host() {
        use gpui::Modifiers;
        assert!(super::default_key("enter", Modifiers::default()));
        assert!(super::default_key(
            "enter",
            Modifiers {
                shift: true,
                ..Default::default()
            }
        ));
        for key in ["space", "escape", "tab"] {
            assert!(!super::default_key(key, Modifiers::default()));
        }
        for modifier in [
            Modifiers {
                control: true,
                ..Default::default()
            },
            Modifiers {
                platform: true,
                ..Default::default()
            },
            Modifiers {
                alt: true,
                ..Default::default()
            },
        ] {
            assert!(!super::default_key("enter", modifier));
        }
    }

    #[test]
    fn regular_prominent_press_matches_mac_samples_over_teal_and_plum() {
        // Composite over the measured Metal lens, then check the independent
        // SwiftUI 26.7.3 interior samples at 1×, away from text and reflection.
        for (dark, pressed, lens, native) in [
            (false, false, 0x66c0d4, 0x006eeb),
            (false, true, 0x52acc0, 0x005ad7),
            (false, false, 0xd995ae, 0x006de9),
            (true, false, 0x3392a8, 0x0a7efd),
            (true, true, 0x48a7bd, 0x1e88fd),
            (true, false, 0xaf6782, 0x097efd),
        ] {
            let (face, edge) = super::regular_prominent(dark, pressed, false, None);
            let actual = gpui::rgb(lens).blend(face);
            let expected = gpui::rgb(native);
            for (a, b) in [
                (actual.r, expected.r),
                (actual.g, expected.g),
                (actual.b, expected.b),
            ] {
                assert!((a - b).abs() * 255. < 5., "{actual:?} {expected:?}");
            }
            assert!(face.a < 1. && edge.g > face.g);
            let (solid, _) = super::regular_prominent(dark, pressed, true, None);
            assert_eq!(solid.a, 1.);
        }
    }

    #[test]
    fn live_prominent_blue_follows_the_host_at_rest_and_during_press() {
        let profile = super::GlassCalibration::default();
        for dark in [false, true] {
            let resolve = |host, down, solid| {
                super::regular_prominent(dark, down, solid, profile.button_field(host, dark))
            };
            // SwiftUI 26.7.3 at 1×. Interior and the first reflected row
            // were sampled separately, away from the label and corners.
            let error = |a: gpui::Rgba, b: gpui::Rgba| {
                (a.r - b.r)
                    .abs()
                    .max((a.g - b.g).abs())
                    .max((a.b - b.b).abs())
                    * 255.
            };
            for (host, rest, held, rim, held_rim, tolerance) in [
                (0x000000, 0x0078ff, 0x1483ff, 0x00a9ff, 0x00b5ff, 1.01),
                (0x808080, 0x0a7efd, 0x1e88fd, 0x00b1fe, 0x00bbfe, 1.01),
                (0xd59f36, 0x0073f3, 0x005fdf, 0x29b4fa, 0x33a9ef, 2.0),
                (0xffffff, 0x007afe, 0x0066ea, 0x25b7ff, 0x30acf4, 1.01),
            ] {
                for (down, sample, edge) in [(false, rest, rim), (true, held, held_rim)] {
                    let (face, reflection) = resolve(gpui::rgb(host), down, false);
                    assert!(face.a < 1.);
                    assert!(error(reflection, gpui::rgb(edge)) < 1.);
                    let expected = gpui::rgb(sample);
                    // Bound the error for any lens underneath the blue.
                    for lens in [gpui::rgb(0), gpui::rgb(0xffffff)] {
                        let out = lens.blend(face);
                        assert!(
                            error(out, expected) < tolerance,
                            "{host:06x} {down} {out:?}"
                        );
                    }
                    assert_eq!(
                        resolve(gpui::rgb(host), down, true),
                        super::regular_prominent(dark, down, true, None)
                    );
                }
            }
            for host in [
                gpui::rgb(0x388fa3),
                gpui::rgb(0xa3617a),
                super::rgba(0xffffff80),
            ] {
                assert_eq!(
                    resolve(host, true, false),
                    super::regular_prominent(dark, true, false, None)
                );
            }
            // The steepest neutral ramp spans 0.12 of sRGB. Smoothstep's
            // peak slope is 1.5, for a 48-level face and a 53-level rim.
            let mut previous = resolve(gpui::rgb(0), true, false);
            for i in 1..=255 {
                let next = resolve(gpui::rgb(i * 0x010101), true, false);
                assert!((next.0.g - previous.0.g).abs() * 255. < 2.36);
                assert!((next.1.r - previous.1.r).abs() * 255. < 2.60);
                previous = next;
            }
        }
    }

    #[test]
    fn prominent_press_reverses_with_appearance_and_preserves_custom_accents() {
        for dark in [false, true] {
            let face = |pressed| super::accent_color(0x007affff, dark, pressed, true);
            assert_eq!(face(true).g > face(false).g, dark);
            assert!((face(true).g - face(false).g).abs() >= 19. / 255.);
            assert_eq!(face(true).a, face(false).a);
            assert!(face(false).a < 1.);
            assert_eq!(
                super::accent_color(0xff3300ff, dark, false, true),
                super::rgba(0xff3300ff)
            );
        }
    }

    #[test]
    fn opaque_presses_keep_the_label_readable_throughout_the_strength_range() {
        for dark in [false, true] {
            for n in 0..=1000 {
                let surface =
                    super::GlassSurface::at_strength(n as f32 / 1000., px(14.)).opaque(true);
                let (idle, white) = super::opaque_face(surface, dark, false);
                let (held, held_white) = super::opaque_face(surface, dark, true);
                let [face, rim] = idle.paired_tones.unwrap();
                let [down, down_rim] = held.paired_tones.unwrap();
                assert_eq!(white, held_white);
                assert_eq!(down_rim as i16 - rim as i16, if dark { 20 } else { -20 });
                let change = down as i16 - face as i16;
                if !dark && (118..137).contains(&face) {
                    assert_eq!(down, 117);
                } else {
                    assert_eq!(change, if dark { 20 } else { -20 });
                }
                for tone in [face, down] {
                    let v = f64::from(tone) / 255.;
                    let y = ((v + 0.055) / 1.055).powf(2.4);
                    let ratio = if white {
                        1.05 / (y + 0.05)
                    } else {
                        (y + 0.05) / 0.05
                    };
                    assert!(ratio >= 4.5, "strength {n}, tone {tone}");
                }
            }
        }
    }

    #[test]
    fn only_plain_tab_and_backtab_move_focus() {
        let mut keys = gpui::Modifiers::default();
        assert_eq!(super::tab_direction("tab", keys), Some(false));
        keys.shift = true;
        assert_eq!(super::tab_direction("tab", keys), Some(true));
        assert_eq!(super::tab_direction("space", keys), None);
        keys.control = true;
        assert_eq!(super::tab_direction("tab", keys), None);
        keys.shift = false;
        assert_eq!(super::tab_direction("tab", keys), None);
    }

    #[test]
    fn rounded_down_and_rectangular_tracking_are_distinct() {
        for (control, inset) in [
            (Mini, 2),
            (Small, 2),
            (Regular, 3),
            (Large, 5),
            (ExtraLarge, 6),
        ] {
            let height = control.metrics().height;
            let bounds = Bounds::new(point(px(16.), px(32.)), size(px(80.), px(height)));
            let target = HitTarget::Face(bounds, px(control.hit_radius()));
            for i in 1..=6 {
                let offset = i as f32;
                for x in [offset, 80. - offset] {
                    for y in [offset, height - offset] {
                        let p = bounds.origin + point(px(x), px(y));
                        assert_eq!(target.admits(p), i >= inset, "{control:?} {p:?}");
                        assert!(target.tracks(p));
                    }
                }
            }
            let outside = bounds.origin + point(px(-1.), px(height / 2.));
            assert!(!target.admits(outside) && !target.tracks(outside));
        }
    }

    #[test]
    fn shared_circles_still_reject_corners_during_a_drag() {
        let bounds = Bounds::new(point(px(0.), px(0.)), size(px(44.), px(44.)));
        let circle = HitTarget::Circle(bounds);
        assert!(circle.admits(bounds.center()) && circle.tracks(bounds.center()));
        assert!(!circle.admits(bounds.origin) && !circle.tracks(bounds.origin));
        assert!(HitTarget::Shared.admits(bounds.origin));
    }

    #[test]
    fn desktop_size_metrics_preserve_the_default_and_fit_the_face() {
        assert_eq!(super::GlassButtonSize::default(), Large);
        for (size, height, font) in [
            (Mini, 13., 9.),
            (Small, 20., 11.),
            (Regular, 24., 13.),
            (Large, 28., 13.),
            (ExtraLarge, 36., 13.),
        ] {
            let m = size.metrics();
            assert_eq!(m.height, height);
            assert_eq!(m.font, font);
            assert!(m.radius * 2. <= m.height && m.font < m.height);
            assert!(m.padding >= m.radius);
        }
    }
}

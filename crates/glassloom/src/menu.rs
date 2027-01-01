//! Cascading command menus with one focus owner and window-bounded glass panels.
mod aim;
mod contact;
mod model;
mod motion;
mod panel;
mod surface;
use crate::{
    GlassCommandMenu, GlassLayoutDirection,
    button::PressAction,
    touch::{self, PendingPress},
};
#[cfg(gpui_accesskit)]
use gpui::Anchor;
#[cfg(not(gpui_accesskit))]
use gpui::Corner as Anchor;
use gpui::{
    App, Context, ElementId, Entity, FocusHandle, Hsla, KeyDownEvent, MouseButton, PathBuilder,
    ScrollHandle, SharedString, Window, anchored, canvas, deferred, div, point, prelude::*, px,
    rgba,
};
pub use model::GlassMenuItems;
use model::{Command, Tracking};
use std::{rc::Rc, time::Duration};
pub use surface::GlassMenuSurface;

const DESKTOP_ROW: f32 = 24.;

#[cfg(all(target_os = "windows", not(gpui_accesskit)))]
struct MenuIds {
    panel: crate::windows_access::NodeId,
    rows: Vec<crate::windows_access::NodeId>,
}

#[cfg(all(target_os = "windows", not(gpui_accesskit)))]
impl MenuIds {
    fn new() -> Self {
        Self {
            panel: crate::windows_access::fresh_id(),
            rows: Vec::new(),
        }
    }
}

// The list receives its final layout before the moving glass can show
// commands. Hit testing must use the last frame, even if the event loop
// has since stalled long enough for the animation clock to finish.
struct Opening {
    started: std::time::Instant,
    rows_visible: bool,
}

impl Opening {
    fn new() -> Self {
        Self {
            started: std::time::Instant::now(),
            rows_visible: false,
        }
    }
}

struct State {
    material: [crate::GlassMaterialHistory; 2],
    focus: FocusHandle,
    // A mouse-opened menu still accepts keys when macOS Keyboard Navigation
    // is off. Give the popup temporary focus without focusing its trigger.
    capture: Option<(FocusHandle, gpui::Subscription)>,
    tracking: Tracking,
    touch_rows: bool,
    trigger_press: PendingPress,
    mouse: Option<contact::MousePress>,
    contact: Option<contact::Contact>,
    typeahead: model::Typeahead,
    aim: Option<aim::Aim>,
    early_hover: Option<contact::EarlyHover>,
    pending: Option<gpui::Task<()>>,
    scrolls: Vec<ScrollHandle>,
    #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
    menu_ids: Vec<MenuIds>,
    trigger: gpui::Bounds<gpui::Pixels>,
    reveals: Vec<Opening>,
    first_enabled: Option<usize>,
    app_menu: Option<GlassCommandMenu>,
    snapshot: Option<GlassMenuItems>,
    refresh_snapshot: bool,
    return_focus: Option<FocusHandle>,
}

impl State {
    fn new(
        focus: FocusHandle,
        return_focus: Option<FocusHandle>,
        w: &mut Window,
        cx: &mut Context<Self>,
    ) -> Self {
        cx.on_blur(&focus, w, |s: &mut Self, _, cx| {
            s.set(Tracking::default(), cx)
        })
        .detach();
        cx.observe_window_activation(w, |s: &mut Self, w, cx| {
            if !w.is_window_active() {
                s.set(Tracking::default(), cx);
            }
        })
        .detach();
        Self {
            material: Default::default(),
            focus,
            return_focus,
            capture: None,
            tracking: Tracking::default(),
            touch_rows: false,
            trigger_press: PendingPress::default(),
            mouse: None,
            contact: None,
            typeahead: Default::default(),
            aim: None,
            early_hover: None,
            pending: None,
            scrolls: vec![ScrollHandle::new()],
            #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
            menu_ids: vec![MenuIds::new()],
            trigger: Default::default(),
            reveals: Vec::new(),
            first_enabled: None,
            app_menu: None,
            snapshot: None,
            refresh_snapshot: false,
        }
    }

    fn input(&self) -> &FocusHandle {
        self.capture
            .as_ref()
            .map_or(&self.focus, |(handle, _)| handle)
    }

    // GPUI can deliver blur after painting. The focused handle already
    // identifies the new owner during dispatch and on the transfer frame.
    fn owns_input(&self, w: &Window) -> bool {
        self.input().is_focused(w) && w.is_window_active()
    }

    fn inside(&self, position: &gpui::Point<gpui::Pixels>) -> bool {
        self.panel_at(*position).is_some()
    }

    fn navigate(&mut self, next: Tracking, cx: &mut Context<Self>) {
        self.set(next, cx);
        if let Some(index) = self.tracking.active {
            self.scrolls[self.tracking.path.len()].scroll_to_item(index);
        }
    }

    fn highlight(
        &mut self,
        next: Tracking,
        items: &[model::Item],
        delay: Option<Duration>,
        w: &Window,
        cx: &mut Context<Self>,
    ) {
        self.navigate(next, cx);
        let Some(delay) = delay else { return };
        if self
            .tracking
            .active
            .and_then(|i| items.get(i))
            .and_then(model::Item::children)
            .is_none()
        {
            return;
        }
        let timer = cx.background_executor().timer(delay);
        self.pending = Some(cx.spawn_in(w, async move |state, cx| {
            timer.await;
            let _ = state.update(cx, |s, cx| {
                let mut next = s.tracking.clone();
                next.preview_branch();
                let prefix = std::mem::take(&mut s.typeahead);
                s.set(next, cx);
                s.typeahead = prefix;
            });
        }));
    }

    fn set(&mut self, tracking: Tracking, cx: &mut Context<Self>) {
        self.trigger_press.cancel();
        self.early_hover = None;
        if !tracking.pressed
            || self
                .mouse
                .as_ref()
                .is_some_and(|p| self.tracking.path.get(..p.depth) != tracking.path.get(..p.depth))
        {
            // A drag can cross into a sibling panel. The old command no
            // longer exists on this path, but the drag itself stays live.
            self.mouse = None;
        }
        if self.contact.take().is_some() {
            cx.notify();
        }
        if !tracking.open {
            self.reveals.clear();
            self.touch_rows = false;
            self.snapshot = None;
            self.refresh_snapshot = false;
        }
        if !tracking.open && self.capture.take().is_some() {
            self.return_focus = None;
        }
        self.pending = None;
        self.aim = None;
        self.typeahead = Default::default();
        if tracking != self.tracking {
            // Preserve the scroll offsets of common ancestors. Siblings at
            // the same depth are independent lists and start at the top.
            if tracking.path != self.tracking.path {
                let common = tracking
                    .path
                    .iter()
                    .zip(&self.tracking.path)
                    .take_while(|(a, b)| a == b)
                    .count();
                self.reveals.truncate(common + 1);
                self.scrolls.truncate(common + 1);
                self.scrolls
                    .resize_with(tracking.path.len() + 1, ScrollHandle::new);
                #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
                {
                    self.menu_ids.truncate(common + 1);
                    self.menu_ids
                        .resize_with(tracking.path.len() + 1, MenuIds::new);
                }
            }
            if tracking.open {
                self.reveals
                    .resize_with(tracking.path.len() + 1, Opening::new);
            }
            self.tracking = tracking;
            cx.notify();
        }
    }
}

fn dismiss(state: &Entity<State>, cx: &mut App) {
    state.update(cx, |s, cx| s.set(Tracking::default(), cx));
}

fn close(state: &Entity<State>, w: &mut Window, cx: &mut App) {
    let s = state.read(cx);
    let owns_focus = s.input().is_focused(w);
    let release = owns_focus && s.capture.is_some();
    let restore = s
        .return_focus
        .clone()
        .filter(|target| owns_focus && target.is_rendered(w));
    dismiss(state, cx);
    if let Some(handle) = restore {
        crate::focus::focus(&handle, w, cx);
    } else if release {
        #[cfg(gpui_accesskit)]
        w.blur(cx);
        #[cfg(not(gpui_accesskit))]
        w.blur();
    }
}

fn activate(state: &Entity<State>, action: &PressAction, w: &mut Window, cx: &mut App) {
    if state.read(cx).tracking.open {
        close(state, w, cx);
        action(w, cx);
    }
}

fn open(state: &Entity<State>, pressed: bool, w: &mut Window, cx: &mut App) {
    let opening = state.update(cx, |s, cx| {
        let opening = !s.tracking.open;
        // Capture availability on the original dispatch path. While the menu
        // owns focus its path no longer contains the field or pane.
        if opening {
            // Start the root reveal at activation. Command queries and focus
            // transfer may already occupy part of its first display interval.
            s.reveals.push(Opening::new());
            s.snapshot = s.app_menu.as_ref().map(|menu| menu.items(w, cx));
        }
        if (s.app_menu.is_some() || !crate::button::keyboard_navigation(cx))
            && !s.focus.is_focused(w)
            && s.capture.is_none()
        {
            let handle = cx.focus_handle();
            let blur = cx.on_blur(&handle, w, |s, _, cx| s.set(Tracking::default(), cx));
            s.capture = Some((handle, blur));
            s.return_focus = w.focused(cx);
        }
        crate::focus::focus(s.input(), w, cx);
        s.scrolls[0].scroll_to_item(0);
        s.touch_rows = w.is_touch_tap() || w.is_touch_hold();
        let mut tracking = Tracking::opened(pressed && !s.touch_rows);
        tracking.active = s.first_enabled;
        s.set(tracking, cx);
        opening
    });
    if opening {
        crate::request_glass_frame(w);
    }
}

/// Keep the menu alive across the frame where More disappears. Its owner
/// can read the old selection and release transient keyboard capture before
/// replacing the command tree, even if no trigger is rendered this frame.
#[derive(Clone)]
pub(crate) struct ToolbarMenu(Entity<State>);

#[derive(Clone)]
struct ToolbarTrigger {
    #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
    parent: crate::windows_access::NodeId,
    diameter: gpui::Pixels,
    material: crate::toolbar::ToolbarMaterial,
    menu: ToolbarMenu,
}

impl ToolbarMenu {
    pub(crate) fn new(focus: &FocusHandle, window: &mut Window, cx: &mut App) -> Self {
        Self(
            window.use_keyed_state("adaptive-toolbar-menu", cx, |w, cx| {
                State::new(focus.clone(), None, w, cx)
            }),
        )
    }

    /// Return the selected top-level row or submenu child in the old tree.
    pub(crate) fn dismiss(
        &self,
        window: &mut Window,
        cx: &mut App,
    ) -> Option<(usize, Option<usize>)> {
        let state = self.0.read(cx);
        // More survives an overflow change even when its trigger disappears.
        // A contact on the old command set must not open the replacement.
        state.trigger_press.cancel();
        if !state.tracking.open {
            return None;
        }
        let selection = state
            .tracking
            .active
            .map(|index| match state.tracking.path.first() {
                Some(&group) => (group, Some(index)),
                None => (index, None),
            });
        close(&self.0, window, cx);
        selection
    }
}

/// A menu of commands. Keep its ID stable and give each item a single-line label.
/// Each enabled item owns its action. Closing the menu never invokes a fallback item.
#[derive(Clone, IntoElement)]
pub struct GlassMenu {
    id: ElementId,
    label: SharedString,
    commands: GlassMenuItems,
    app_menu: Option<GlassCommandMenu>,
    direction: GlassLayoutDirection,
    focus: Option<FocusHandle>,
    disabled: bool,
    surface: GlassMenuSurface,
    title: bool,
    trigger_backdrop: Option<gpui::Rgba>,
    toolbar: Option<ToolbarTrigger>,
    accent: Option<Hsla>,
    preview_delay: Option<Duration>,
    popup: Option<(Entity<State>, gpui::Point<gpui::Pixels>)>,
    window_margin: f32,
}

impl GlassMenu {
    pub fn new(id: impl Into<ElementId>, label: impl Into<SharedString>) -> Self {
        Self {
            id: id.into(),
            label: label.into(),
            commands: GlassMenuItems::default(),
            app_menu: None,
            direction: GlassLayoutDirection::default(),
            focus: None,
            disabled: false,
            surface: GlassMenuSurface::default(),
            title: false,
            trigger_backdrop: None,
            toolbar: None,
            accent: None,
            preview_delay: Some(Duration::from_millis(200)),
            popup: None,
            window_margin: panel::MARGIN,
        }
    }
    /// A content toolbar title and disclosure chevron sharing one glass
    /// capsule. The full title opens the menu. Use it as the leading view
    /// of a [crate::GlassToolbar] and keep its ID stable when renaming it.
    pub fn toolbar_title(id: impl Into<ElementId>, title: impl Into<SharedString>) -> Self {
        Self {
            title: true,
            ..Self::new(id, title)
        }
    }

    /// Mirror the trigger, panel alignment, branch arrows and submenu keys
    /// together. A child can still open on the other side near a window edge.
    pub fn layout_direction(mut self, direction: GlassLayoutDirection) -> Self {
        self.direction = direction;
        self
    }

    pub(crate) fn command_menu(mut self, menu: GlassCommandMenu) -> Self {
        self.app_menu = Some(menu);
        self
    }

    pub(crate) fn toolbar_trigger(
        mut self,
        diameter: gpui::Pixels,
        material: crate::toolbar::ToolbarMaterial,
        menu: ToolbarMenu,
        commands: GlassMenuItems,
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))] parent: crate::windows_access::NodeId,
    ) -> Self {
        self.commands = commands;
        self.surface = self
            .surface
            .strength(material.strength())
            .opaque(material.opaque);
        self.toolbar = Some(ToolbarTrigger {
            #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
            parent,
            diameter,
            material,
            menu,
        });
        self
    }

    #[cfg(target_os = "macos")]
    fn status_items(commands: &GlassCommandMenu, w: &Window, cx: &mut App) -> GlassMenuItems {
        let owner = w.window_handle();
        let focus = w.focused(cx).map(|handle| handle.downgrade());
        commands.items_with(w, cx, move |action, _, cx| {
            // Never redirect a pending action into another field or another
            // window after a focus handoff, or after the original owner closes.
            let _ = owner.update(cx, |_, w, cx| {
                if w.focused(cx).map(|handle| handle.downgrade()) == focus {
                    crate::commands::dispatch_if_available(action, w, cx);
                }
            });
        })
    }

    /// Capture command availability on the owner before opening a nonactivating
    /// status window. Each existing callback rechecks availability at dispatch.
    #[cfg(target_os = "macos")]
    pub(crate) fn status_window(
        mut self,
        w: &Window,
        cx: &mut App,
    ) -> Option<(Self, gpui::Size<gpui::Pixels>)> {
        let commands = self.app_menu.take()?;
        commands.commands().next()?;
        self.commands = Self::status_items(&commands, w, cx);
        // The nonactivating window itself fits the visible display. Keeping
        // the in-window margin would push rows away from the system item.
        self.window_margin = 0.;
        // A system status item is a desktop trigger. Its point is only
        // for placement. SwiftUI shows all commands on the first frame.
        self.surface = self.surface.reveal_duration(Duration::ZERO);
        let size = panel::status_extent(w, &self.commands.items);
        Some((self, size))
    }

    /// Titles, ordering and geometry are fixed for a registration. Avoid
    /// rebuilding handlers or invalidating the popup for unrelated edits.
    #[cfg(target_os = "macos")]
    pub(crate) fn refresh_status(
        &mut self,
        commands: &GlassCommandMenu,
        w: &Window,
        cx: &mut App,
    ) -> bool {
        if commands
            .commands()
            .zip(self.commands.items.iter())
            .all(|(command, row)| command.available(w, cx) == row.enabled())
        {
            return false;
        }
        self.commands = Self::status_items(commands, w, cx);
        if let Some((state, _)) = &self.popup {
            state.update(cx, |s, cx| {
                s.revalidate_command(&self.commands.items);
                if !s.tracking.valid(&self.commands.items) {
                    // Keep the menu open without implicitly choosing a
                    // replacement command under the user's finger or Return.
                    s.set(Tracking::opened(false), cx);
                }
            });
        }
        true
    }

    #[cfg(target_os = "macos")]
    pub(crate) fn open_status(
        &mut self,
        pressed: bool,
        w: &mut Window,
        cx: &mut App,
        close: impl Fn(&mut Window) + 'static,
    ) {
        if self.popup.is_some() {
            return;
        }
        self.present_at(Default::default(), pressed, w, cx);
        if let Some((state, _)) = &self.popup {
            w.observe(state, cx, move |state, w, cx| {
                if !state.read(cx).tracking.open {
                    close(w);
                }
            })
            .detach();
        }
    }

    /// Present commands at a window-relative point. Keep the returned menu in the view
    /// and render it as an overlay. Escape or activation restores the previous focus.
    pub fn open_at(
        mut self,
        position: gpui::Point<gpui::Pixels>,
        w: &mut Window,
        cx: &mut App,
    ) -> Self {
        self.present_at(position, false, w, cx);
        self
    }

    fn present_at(
        &mut self,
        position: gpui::Point<gpui::Pixels>,
        pressed: bool,
        w: &mut Window,
        cx: &mut App,
    ) {
        let restore = w.focused(cx);
        let state = cx.new(|cx| State::new(cx.focus_handle(), restore, w, cx));
        w.observe(&state, cx, |_, w, _| w.refresh()).detach();
        // A point popup opens before its first render. Install the command
        // tree now so availability is captured on the original focus path.
        let has_items = if let Some(menu) = &self.app_menu {
            state.update(cx, |s, _| s.app_menu = Some(menu.clone()));
            menu.commands().next().is_some()
        } else {
            !self.commands.items.is_empty()
        };
        if !self.disabled && has_items {
            open(&state, pressed, w, cx);
        }
        self.popup = Some((state, position));
    }

    /// Whether a retained point popup still owns its menu. Inline triggers
    /// manage their own state and are unaffected by these popup methods.
    pub fn is_popup_open(&self, cx: &App) -> bool {
        self.popup
            .as_ref()
            .is_some_and(|(state, _)| state.read(cx).tracking.open)
    }

    // A source can disconnect and reconnect between two draws. Cancel the
    // held gesture synchronously even when the next set of rows is identical.
    pub(crate) fn invalidate_commands(&self, cx: &mut App) {
        let Some((state, _)) = &self.popup else {
            return;
        };
        state.update(cx, |s, cx| {
            if !s.tracking.open {
                return;
            }
            if s.tracking.pressed || s.contact.is_some() || s.snapshot.is_some() {
                s.set(Tracking::opened(false), cx);
            }
            // Detached Mac menus already observe their owner and retain
            // keyboard selection when the highlighted command stays valid.
            if let Some(snapshot) = &mut s.snapshot {
                for row in Rc::make_mut(&mut snapshot.items) {
                    row.command = Command::Disabled;
                }
                s.refresh_snapshot = true;
                cx.notify();
            }
        });
    }

    pub fn dismiss_popup(&self, w: &mut Window, cx: &mut App) {
        if let Some((state, _)) = &self.popup
            && state.read(cx).tracking.open
        {
            close(state, w, cx);
        }
    }

    pub fn item(
        mut self,
        label: impl Into<SharedString>,
        action: impl Fn(&mut Window, &mut App) + 'static,
    ) -> Self {
        self.commands = self.commands.item(label, action);
        self
    }

    pub fn disabled_item(mut self, label: impl Into<SharedString>) -> Self {
        self.commands = self.commands.disabled_item(label);
        self
    }

    /// Add a nested panel. Tap, hover, the forward arrow or an accessibility click opens it.
    /// The parent stays highlighted until the user returns or chooses a sibling.
    pub fn submenu(
        mut self,
        label: impl Into<SharedString>,
        build: impl FnOnce(GlassMenuItems) -> GlassMenuItems,
    ) -> Self {
        self.commands = self.commands.submenu(label, build);
        self
    }

    /// Show the child after pausing on a branch with arrows or typeahead.
    /// Defaults to 200 ms. Pass `None` to require explicit entry. The forward arrow,
    /// Return, pointer and assistive activation never wait for the timer.
    pub fn submenu_delay(mut self, delay: Option<Duration>) -> Self {
        self.preview_delay = delay;
        self
    }

    /// Insert a divider before the next item. Leading and trailing dividers are ignored.
    pub fn separator(mut self) -> Self {
        self.commands = self.commands.separator();
        self
    }
    pub fn track_focus(mut self, focus: &FocusHandle) -> Self {
        self.focus = Some(focus.clone());
        self
    }
    /// Disabling a focused trigger or removing all its items moves focus
    /// to the next available control. A point popup returns input to its
    /// previous owner if that owner is still present.
    pub fn disabled(mut self, value: bool) -> Self {
        self.disabled = value;
        self
    }
    /// Replace the panel style for the trigger, root and every submenu.
    /// Subsequent calls to strength, opaque or opaque_backdrop edit that style.
    pub fn surface(mut self, surface: GlassMenuSurface) -> Self {
        self.surface = surface;
        self
    }
    pub fn opaque(mut self, value: bool) -> Self {
        self.surface = self.surface.opaque(value);
        self
    }
    /// Override [`crate::GlassAdaptiveMaterial`] for both the trigger and panels.
    /// Use [`Self::opaque_trigger_backdrop`] when their hosts differ.
    pub fn adaptive_material(mut self, enabled: bool) -> Self {
        self.surface = self.surface.adaptive_material(enabled);
        self
    }

    /// Supply the uniform sRGB background behind the trigger and panels. Consulted
    /// with adaptive materials, Reduce Transparency or [opaque(true)](Self::opaque). Omitting the
    /// hint, passing a translucent color or an invalid channel gives neutral
    /// panels. This never enables sampling or forces opacity.
    pub fn opaque_backdrop(mut self, color: gpui::Rgba) -> Self {
        self.surface = self.surface.opaque_backdrop(color);
        self
    }

    /// Override just the host color of the trigger, for example when
    /// it sits in a toolbar above a panel with a different backdrop hint.
    /// This takes precedence over the shared hint regardless of builder order.
    pub fn opaque_trigger_backdrop(mut self, color: gpui::Rgba) -> Self {
        self.trigger_backdrop = Some(color);
        self
    }

    pub fn strength(mut self, value: f32) -> Self {
        self.surface = self.surface.strength(value);
        self
    }
    pub fn accent(mut self, value: impl Into<Hsla>) -> Self {
        self.accent = Some(value.into());
        self
    }
}

// A row shares its menu's keyboard handle. Focusing a command through
// AppKit must also move the highlight without invoking the command.
#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
#[derive(Clone)]
pub(super) struct CommandFocus {
    menu: Entity<State>,
    path: Rc<[usize]>,
    index: usize,
}

#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
impl CommandFocus {
    pub(super) fn select(self, w: &mut Window, cx: &mut App) {
        self.menu.update(cx, |s, cx| {
            if s.owns_input(w) && s.tracking.open && s.tracking.path.starts_with(&self.path) {
                let mut next = s.tracking.clone();
                next.pressed = false;
                next.point(self.path.len(), Some(self.index), false);
                s.navigate(next, cx);
            }
        });
    }
}

#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
fn peer(
    label: SharedString,
    focus: FocusHandle,
    action: Option<PressAction>,
    item: Option<(Entity<Option<crate::button_access::MenuPeer>>, CommandFocus)>,
    expanded: bool,
    focused: bool,
) -> impl IntoElement {
    canvas(
        // Use the scroll viewport that registered the hit target. The
        // opening lens adds a smaller, animated mask during paint only.
        |bounds, w, _| bounds.intersect(&w.content_mask().bounds),
        move |_, visible, w, cx| {
            let enabled = action.is_some();
            let action = action.unwrap_or_else(|| Rc::new(|_, _| {}));
            // A reference to a command in a dismissed menu must never be
            // rebound to a replacement popup rendered in the same frame.
            let key = item.as_ref().map_or_else(
                || ElementId::from("menu-access"),
                |(panel, _)| ElementId::from(("menu-item", panel.entity_id())),
            );
            let node = w.use_keyed_state(key, cx, |w, cx| {
                crate::button_access::Peer::new(w, cx, focus.clone(), action.clone())
            });
            node.update(cx, |node, cx| {
                if let Some(node) = node {
                    let item = item.and_then(|(peer, select)| {
                        peer.read(cx).as_ref().map(|menu| (menu, select))
                    });
                    node.menu_role(item, expanded);
                    node.update(&label, visible, enabled, focused, None, action)
                }
            });
        },
    )
    .absolute()
    .inset_0()
    .size_full()
}

fn record_trigger(
    state: &Entity<State>,
    bounds: gpui::Bounds<gpui::Pixels>,
    target: Option<gpui::Hitbox>,
    window: &mut Window,
    cx: &mut App,
) {
    if let Some(target) = target {
        let owner = state.entity_id();
        PendingPress::observe(
            window,
            target,
            state,
            |s| &s.trigger_press,
            move |_, w, cx| {
                touch::preview_press(w, owner, 0, cx);
            },
        );
    }
    if state.read(cx).trigger != bounds {
        state.update(cx, |s, cx| {
            s.trigger_press.cancel();
            s.trigger = bounds;
            if s.tracking.open {
                cx.notify();
            }
        });
    }
}

fn measure(window: &Window, s: &SharedString) -> gpui::Pixels {
    let line = crate::label::first_line(s);
    let run = window.text_style().to_run(line.len());
    window
        .text_system()
        .shape_line(line, px(13.), &[run], None)
        .width
        .ceil()
}

impl RenderOnce for GlassMenu {
    fn render(self, window: &mut Window, cx: &mut App) -> impl IntoElement {
        let opaque = self.surface.is_opaque(window);
        let (state, position) = match (&self.popup, &self.toolbar) {
            (Some((state, point)), _) => (state.clone(), Some(*point)),
            (_, Some(trigger)) => (trigger.menu.0.clone(), None),
            _ => (
                window.use_keyed_state(self.id.clone(), cx, |w, cx| {
                    let focus = self.focus.unwrap_or_else(|| cx.focus_handle());
                    State::new(focus, None, w, cx)
                }),
                None,
            ),
        };
        let mut commands = self.commands;
        let mut empty = commands.items.is_empty();
        if let Some(menu) = self.app_menu {
            // Before first paint GPUI has no dispatch root. Only validate
            // for a live keyboard trigger or when opening with the pointer.
            empty = menu.commands().next().is_none();
            let active = state.read(cx);
            if let Some(snapshot) = &active.snapshot {
                commands = snapshot.clone();
            } else if active.focus.is_focused(window) && active.focus.is_rendered(window) {
                commands = menu.items(window, cx);
            }
            let refresh = state.update(cx, |s, _| {
                s.app_menu = Some(menu);
                std::mem::take(&mut s.refresh_snapshot)
            });
            if refresh {
                // The dispatch tree still describes the previous paint. Wait
                // until the new handlers on the owner have been installed.
                let target = state.downgrade();
                window.on_next_frame(move |w, cx| {
                    let Some(target) = target.upgrade() else {
                        return;
                    };
                    target.update(cx, |s, cx| {
                        if s.tracking.open
                            && !s.refresh_snapshot
                            && s.owns_input(w)
                            && let Some(menu) = &s.app_menu
                        {
                            s.snapshot = Some(menu.items(w, cx));
                            cx.notify();
                        }
                    });
                });
            }
        } else if state.read(cx).app_menu.is_some() {
            state.update(cx, |s, _| {
                s.app_menu = None;
                s.snapshot = None;
            });
        }
        let disabled = self.disabled || empty;
        let items = commands.items;
        let diameter = self.toolbar.as_ref().map(|trigger| {
            let first = items.iter().position(model::Item::enabled);
            if state.read(cx).first_enabled != first {
                state.update(cx, |s, _| s.first_enabled = first);
            }
            trigger.diameter
        });
        // Disarm an invalidated press before checking keyboard selection.
        // A disabled row beneath a held pointer need not dismiss the menu.
        if state.read(cx).contact.is_some() || state.read(cx).mouse.is_some() {
            state.update(cx, |s, _| s.revalidate_command(&items));
        }
        let current = state.read(cx);
        if disabled || !current.tracking.valid(&items) {
            // close saves the editor's return path before dismissal drops
            // the popup's temporary input capture.
            // Preserve a host focus change made during the same update.
            if current.tracking.open && current.owns_input(window) {
                close(&state, window, cx);
            } else {
                dismiss(&state, cx);
            }
            // An inline trigger can still own focus even when already
            // closed. Its disabled face will have no focus node this frame.
            if disabled {
                let focus = state.read(cx).focus.clone();
                crate::focus::leave_disabled(&focus, window, cx);
            }
        } else if current.tracking.open && !current.owns_input(window) {
            dismiss(&state, cx);
        }
        if state.read(cx).early_hover.is_some() {
            state.update(cx, |s, cx| s.resume_hover(&items, window, cx));
        }
        let focus = state.read(cx).focus.clone();
        let input = state.read(cx).input().clone();
        let tracking = state.read(cx).tracking.clone();
        if position.is_some() && !tracking.open {
            return div().id(self.id).absolute().size_0();
        }
        let focused = !disabled && focus.is_focused(window) && window.is_window_active();
        // Keep the accessibility owner while suppressing the keyboard
        // ring for a touch. Previewing must not open the popup or take
        // focus from an editor before the recognizer awards the tap.
        let ring = focused && !window.last_input_was_touch();
        let preview = !disabled && !tracking.open && position.is_none();
        let pending = &state.read(cx).trigger_press;
        // GPUI clears the preview on a key down, even if keyboard focus
        // stayed on an editor. A late synthetic tap must not open the menu.
        if pending.part().is_some() && window.touch_preview(state.entity_id()).is_none() {
            pending.cancel();
        }
        let pressed = tracking.open || (preview && pending.part().is_some());
        let hit = move |bounds, w: &mut Window, _: &mut App| {
            preview.then(|| crate::touch::target(bounds, None, w))
        };
        let mut surface = self.surface;
        let trigger_host = self.trigger_backdrop.or(surface.backdrop);
        let adaptive = trigger_host.is_some()
            && crate::can_sample_material(opaque)
            && crate::GlassAdaptiveMaterial::enabled(surface.adaptive_material, cx);
        let mut history = state.read(cx).material;
        let trigger_dark = history[0].resolve(adaptive, trigger_host.as_slice());
        surface.material_dark = history[1].resolve(adaptive, surface.backdrop.as_slice());
        if state.read(cx).material != history {
            state.update(cx, |s, _| s.material = history);
        }
        let window_dark = crate::GlassProfiles::dark(window.appearance());
        let dark = trigger_dark.unwrap_or(window_dark);
        let width = if position.is_some() {
            px(0.)
        } else if let Some(diameter) = diameter {
            diameter
        } else {
            measure(window, &self.label) + px(48.)
        };
        let trigger_height = diameter.unwrap_or(px(if self.title { 32. } else { 24. }));
        let mut plate = crate::GlassSurface::at_strength(surface.strength, px(16.)).opaque(opaque);
        plate.material_dark = trigger_dark;
        let (backplate, title_ink) = if self.title && trigger_dark.is_some() {
            plate.pair_samples(
                trigger_host.as_slice(),
                rgba(0),
                crate::Lens::Surface,
                window,
                cx,
            )
        } else {
            plate.with_adaptive_foreground(window)
        };
        let [tint, foreground] = if self.title {
            [if pressed { rgba(0x88888833) } else { rgba(0) }, title_ink]
        } else if opaque {
            crate::GlassProfiles::current(cx).opaque_menu_trigger_colors(
                window.appearance(),
                self.trigger_backdrop.or(self.surface.backdrop),
                pressed,
            )
        } else {
            let tint = match (dark, pressed) {
                (true, true) => 0xffffff33,
                (true, false) => 0xffffff1a,
                (false, true) => 0x0000002b,
                (false, false) => 0x00000016,
            };
            let tint = rgba(tint);
            let ink = if let (Some(_), Some(host)) = (trigger_dark, trigger_host) {
                crate::calibration::contrasting_ink(host.blend(tint), 1.)
            } else {
                rgba(if dark { 0xffffffff } else { 0x000000ff })
            };
            [tint, ink]
        };
        let direction = self.direction;
        let rtl = direction.is_rtl();
        let (back, forward) = direction.edges("left", "right");
        let geometry = state.clone();
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let parent = self.toolbar.as_ref().map(|trigger| trigger.parent);
        let mut trigger = if position.is_some() {
            div().id(self.id).absolute().top_0().left_0().size_0()
        } else if let Some(trigger) = self.toolbar {
            let diameter = trigger.diameter;
            let radius = diameter * 0.5;
            let mut face = trigger.material.face(diameter);
            face.material_dark = trigger_dark;
            let ink = rgba(if dark { 0xffffffff } else { 0x000000ff });
            let (face, ink) = if trigger_dark.is_some() {
                face.pair_samples(
                    trigger_host.as_slice(),
                    ink,
                    crate::Lens::Surface,
                    window,
                    cx,
                )
            } else {
                (face, ink)
            };
            div()
                .id(self.id)
                .relative()
                .flex_none()
                .size(diameter)
                .child(face)
                .child(
                    div()
                        .absolute()
                        .inset_0()
                        .rounded(radius)
                        .when(pressed, |el| {
                            el.bg(rgba(if dark { 0xffffff33 } else { 0x00000022 }))
                        }),
                )
                .child(
                    canvas(hit, move |bounds, target, w, cx| {
                        record_trigger(&geometry, bounds, target, w, cx);
                        let center = bounds.center();
                        let mut path = PathBuilder::stroke(px(1.6));
                        let sign = if rtl { -1. } else { 1. };
                        for x in [-6., 1.] {
                            path.move_to(center + point(px(x * sign), px(-6.)));
                            path.line_to(center + point(px((x + 6.) * sign), px(0.)));
                            path.line_to(center + point(px(x * sign), px(6.)));
                        }
                        if let Ok(path) = path.build() {
                            w.paint_path(path, ink);
                        }
                    })
                    .absolute()
                    .inset_0()
                    .size_full(),
                )
                .when(ring, |el| {
                    el.child(
                        div()
                            .absolute()
                            .inset(px(-3.))
                            .border(px(3.))
                            .border_color(rgba(0x2484ff82))
                            .rounded(radius + px(3.)),
                    )
                })
        } else {
            div()
                .id(self.id)
                .relative()
                .flex_none()
                .w(width)
                .h(trigger_height)
                // The toolbar clips its leading slot. Reserve space for
                // the ring outside the title on all four sides.
                .when(self.title, |el| el.m(px(4.)))
                .rounded(if self.title { px(16.) } else { px(6.) })
                .map(|el| {
                    if self.title {
                        el.child(backplate)
                            .child(div().absolute().inset_0().rounded_full().bg(tint))
                            .font_weight(gpui::FontWeight::SEMIBOLD)
                    } else {
                        el.bg(tint)
                    }
                })
                .text_size(px(13.))
                .line_height(trigger_height)
                .text_color(foreground)
                .when(disabled, |el| el.opacity(0.45))
                .child(
                    div()
                        .map(|el| {
                            if rtl {
                                el.pr(px(12.)).text_right()
                            } else {
                                el.pl(px(12.))
                            }
                        })
                        .child(self.label.clone()),
                )
                .child(
                    canvas(hit, move |bounds, target, w, cx| {
                        #[cfg(all(target_os = "linux", gpui_accesskit))]
                        if !disabled && !opaque && !tracking.open {
                            w.prepare_glass(bounds, gpui::GlassPreparation::SURFACE);
                        }
                        record_trigger(&geometry, bounds, target, w, cx);
                        // Measure the entire button for the reveal. Only
                        // the chevron is inset at the trailing edge.
                        let c = point(
                            if rtl {
                                bounds.left() + px(13.)
                            } else {
                                bounds.right() - px(13.)
                            },
                            bounds.center().y,
                        );
                        let mut path = PathBuilder::stroke(px(1.6));
                        path.move_to(c + point(px(-3.4), px(-1.6)));
                        path.line_to(c + point(px(0.), px(1.6)));
                        path.line_to(c + point(px(3.4), px(-1.6)));
                        if let Ok(path) = path.build() {
                            w.paint_path(path, foreground);
                        }
                    })
                    .absolute()
                    .inset_0()
                    .size_full(),
                )
                .when(ring, |el| {
                    el.child(
                        div()
                            .absolute()
                            .inset(px(-3.))
                            .border(px(3.))
                            .border_color(rgba(0x2484ff82))
                            .rounded(if self.title { px(19.) } else { px(9.) }),
                    )
                })
        };
        let opener = state.clone();
        let toggle: PressAction = Rc::new(move |w, cx| {
            if opener.read(cx).tracking.open {
                close(&opener, w, cx)
            } else {
                open(&opener, false, w, cx)
            }
        });
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        {
            if position.is_none() {
                trigger = trigger.child(peer(
                    self.label.clone(),
                    focus.clone(),
                    (!disabled).then(|| toggle.clone()),
                    None,
                    tracking.open,
                    focused && !tracking.open,
                ));
            }
        }
        #[cfg(gpui_accesskit)]
        {
            let action = toggle.clone();
            if position.is_none() {
                trigger = trigger
                    .role(gpui::Role::Button)
                    .aria_label(self.label.clone())
                    .aria_expanded(tracking.open)
                    .aria_disabled(disabled)
                    .when(!disabled, |el| {
                        el.on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| {
                            action(w, cx)
                        })
                    });
            }
        }
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        if position.is_none() {
            use crate::windows_access::*;
            let mut node = Node::new(Role::Button);
            node.set_label(self.label.to_string());
            // The pinned UIA adapter has Invoke for popup buttons, but no
            // ExpandCollapse provider. The open popup exposes its own Menu tree.
            node.set_has_popup(gpui::windows_accesskit::HasPopup::Menu);
            if disabled {
                node.set_disabled()
            } else {
                node.add_action(Action::Click);
                node.add_action(Action::Focus);
            }
            let handle = focus.clone();
            let toggle = toggle.clone();
            trigger = trigger.child(control(
                None,
                parent,
                node,
                Some(handle.clone()),
                move |req, w, cx| match req.action {
                    Action::Focus => crate::focus::focus(&handle, w, cx),
                    Action::Click => toggle(w, cx),
                    _ => {}
                },
            ));
        }
        if disabled {
            return trigger;
        }
        if tracking.open {
            let dark = surface.material_dark.unwrap_or(window_dark);
            let panels = panel::Panels {
                #[cfg(any(target_os = "windows", target_os = "macos", gpui_accesskit))]
                label: self.label,
                direction,
                state: state.clone(),
                width,
                trigger_height,
                window_margin: self.window_margin,
                position,
                dark,
                surface,
                opaque,
                accent: self.accent.unwrap_or_else(|| {
                    rgba(match (opaque, dark) {
                        (true, false) => 0x0064e1ff,
                        (true, true) => 0x0052d2ff,
                        (false, _) => 0x007affff,
                    })
                    .into()
                }),
            };
            let listener = state.clone();
            let commands = items.clone();
            trigger = trigger
                .child(
                    canvas(
                        |_, _, _| (),
                        move |_, _, w, cx| contact::listen(listener, commands, w, cx),
                    )
                    .absolute()
                    .size_0(),
                )
                .children(panels.render(&items, &tracking, window, cx));
        }
        let down = state.clone();
        let up = state.clone();
        trigger
            .when(!cfg!(gpui_accesskit) || !tracking.open, |el| {
                // GPUI only applies element tab_stop to handles it allocates.
                // Explicitly tracked triggers must opt in on the handle itself.
                let tab_stop = position.is_none() && crate::button::keyboard_navigation(cx);
                el.track_focus(&input.tab_stop(tab_stop))
            })
            .when(position.is_none(), |el| {
                el.on_mouse_down(MouseButton::Left, move |_, w, cx| {
                    if down.read(cx).trigger_press.accepts(w.is_touch_tap(), None) {
                        open(&down, true, w, cx);
                    }
                    w.prevent_default();
                    cx.stop_propagation();
                })
                .on_mouse_up(MouseButton::Left, move |_, _, cx| {
                    up.update(cx, |s, _| {
                        s.release_mouse();
                    })
                })
            })
            .on_key_down(move |event: &KeyDownEvent, w, cx| {
                let key = event.keystroke.key.as_str();
                let mut modifiers = event.keystroke.modifiers;
                let shift = modifiers.shift;
                modifiers.shift = false;
                if modifiers != Default::default() {
                    return;
                }
                if state.read(cx).early_hover.is_some() {
                    state.update(cx, |s, _| s.early_hover = None);
                }
                let mut next = state.read(cx).tracking.keyboard();
                let Some(current) = next.current(&items) else {
                    return;
                };
                let typed = event.keystroke.key_char.as_deref().unwrap_or(key);
                if next.open
                    && typed.chars().count() == 1
                    && typed.chars().all(|c| !c.is_control() && !c.is_whitespace())
                {
                    state.update(cx, |s, cx| {
                        s.aim = None;
                        if let Some(i) =
                            s.typeahead
                                .find(current, next.active, typed, std::time::Instant::now())
                        {
                            next.active = Some(i);
                            let prefix = std::mem::take(&mut s.typeahead);
                            s.highlight(next, current, self.preview_delay, w, cx);
                            s.typeahead = prefix;
                        }
                    });
                    cx.stop_propagation();
                    return;
                }
                if shift {
                    return;
                }
                match key {
                    "space" | "enter" if !event.is_held => {
                        if next.open
                            && let Some(i) = next.active
                        {
                            if next.enter(current) {
                                state.update(cx, |s, cx| s.navigate(next, cx));
                            } else if let Some(Command::Invoke(action)) =
                                current.get(i).map(|e| &e.command)
                            {
                                activate(&state, action, w, cx);
                            }
                        } else if next.path.is_empty() && position.is_none() {
                            toggle(w, cx);
                        }
                    }
                    _ if next.open && key == forward => {
                        if next.enter(current) {
                            state.update(cx, |s, cx| s.navigate(next, cx));
                        }
                    }
                    _ if next.open && (key == back || key == "escape") => {
                        if next.back() {
                            state.update(cx, |s, cx| s.navigate(next, cx));
                        } else if key == "escape" {
                            close(&state, w, cx);
                        } else {
                            return;
                        }
                    }
                    "home" | "end" if next.open => {
                        next.active = None;
                        next.step(current, key == "home");
                        state.update(cx, |s, cx| {
                            s.highlight(next, current, self.preview_delay, w, cx)
                        });
                    }
                    "up" | "down" => {
                        let opening = !next.open;
                        next.open = true;
                        next.step(current, key == "down");
                        state.update(cx, |s, cx| {
                            s.highlight(next, current, self.preview_delay, w, cx)
                        });
                        if opening {
                            crate::request_glass_frame(w);
                        }
                    }
                    _ => return,
                }
                cx.stop_propagation();
            })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn navigation_skips_disabled_rows_and_stops_at_ends() {
        let menu = GlassMenu::new("layers", "Layers")
            .separator()
            .item("Depth", |_, _| {})
            .disabled_item("Currents")
            .separator()
            .separator()
            .item("Reset", |_, _| {})
            .separator();
        assert_eq!(menu.commands.items.len(), 3);
        assert!(!menu.commands.items[0].divider);
        assert!(menu.commands.items[2].divider);
        for (down, first, last) in [(true, 0, 2), (false, 2, 0)] {
            let mut t = Tracking::opened(false);
            for (direction, expected) in [(down, first), (down, last), (down, last), (!down, first)]
            {
                t.step(&menu.commands.items, direction);
                assert_eq!(t.active, Some(expected));
            }
        }
    }

    #[test]
    fn disabling_the_active_row_invalidates_its_selection_but_allows_reopening() {
        let before = GlassMenu::new("edit", "Edit").item("Restore", |_, _| {});
        let after = GlassMenu::new("edit", "Edit").disabled_item("Restore");
        let mut tracking = Tracking::opened(false);
        tracking.step(&before.commands.items, true);
        assert_eq!(tracking.active, Some(0));
        assert!(!tracking.valid(&after.commands.items));
        let mut reopened = Tracking::opened(false);
        reopened.step(&after.commands.items, true);
        assert!(reopened.valid(&after.commands.items));
        assert!(reopened.active.is_none());
    }

    #[test]
    fn no_action_means_no_keyboard_target() {
        let menu = GlassMenu::new("layers", "Layers").disabled_item("Unavailable");
        for rows in [&[][..], &menu.commands.items[..]] {
            let mut t = Tracking::opened(false);
            t.step(rows, true);
            t.step(rows, false);
            assert_eq!(t, Tracking::opened(false));
        }
    }
}

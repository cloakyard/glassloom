//! A desktop status item and its window-owned menu or glass panel.
//! Native callbacks only enqueue activation. Views and actions stay on GPUI's
//! foreground executor. macOS can present a nonactivating status panel.
use crate::{GlassButton, GlassCommandMenu, GlassMenu, GlassPopover};
use gpui::{
    AnyElement, App, ElementId, FocusHandle, Pixels, SharedString, Size, Task, Window, div, point,
    prelude::*, px,
};
use std::{
    cell::{Cell, RefCell},
    io,
    rc::Rc,
};

#[cfg(all(target_os = "linux", gpui_accesskit))]
#[path = "extra/linux.rs"]
mod native;
#[cfg(target_os = "macos")]
#[path = "extra/mac.rs"]
mod native;
#[cfg(target_os = "windows")]
#[path = "extra/windows.rs"]
mod native;
#[cfg(not(any(gpui_accesskit, target_os = "windows", target_os = "macos")))]
mod native {
    pub type Registration = ();
    pub fn register(
        _: String,
        _: async_channel::Sender<()>,
        _: &mut gpui::Window,
        _: &mut gpui::App,
    ) -> gpui::Task<std::io::Result<()>> {
        gpui::Task::ready(Err(std::io::ErrorKind::Unsupported.into()))
    }
}

/// Keep the returned guard in the owning view. Dropping it removes the
/// desktop item and stops forwarding activations. No process-wide singleton.
#[must_use = "retain the registration while the status item is visible"]
pub struct GlassStatusItem {
    _native: native::Registration,
    _events: Task<()>,
}

impl GlassStatusItem {
    /// Install one status button. The label must be nonempty, single-line
    /// and fit a Windows notification tip. Missing tray support is an error.
    pub fn install(
        label: impl Into<SharedString>,
        w: &mut Window,
        cx: &mut App,
        activate: impl Fn(&mut Window, &mut App) + 'static,
    ) -> Task<io::Result<Self>> {
        Self::register(
            label.into(),
            w,
            cx,
            activate,
            #[cfg(target_os = "macos")]
            None,
        )
    }

    fn register(
        label: SharedString,
        w: &mut Window,
        cx: &mut App,
        activate: impl Fn(&mut Window, &mut App) + 'static,
        #[cfg(target_os = "macos")] intercept: Option<native::Intercept>,
    ) -> Task<io::Result<Self>> {
        if label.trim().is_empty()
            || label.chars().any(char::is_control)
            || label.encode_utf16().count() > 127
        {
            return Task::ready(Err(io::Error::new(
                io::ErrorKind::InvalidInput,
                "Invalid status item label",
            )));
        }
        let (send, receive) = async_channel::bounded(1);
        let registration = native::register(label.to_string(), send, w, cx);
        #[cfg(target_os = "macos")]
        let mut activate = native::when_key(activate);
        let events = w.spawn(cx, async move |cx| {
            while let Ok(_press) = receive.recv().await {
                if cx
                    .update(|w, cx| {
                        #[cfg(target_os = "macos")]
                        if intercept.as_ref().is_some_and(|open| open(_press, w, cx)) {
                            return;
                        }
                        cx.activate(true);
                        w.activate_window();
                        activate(w, cx);
                    })
                    .is_err()
                {
                    break;
                }
            }
        });
        cx.spawn(async move |_| {
            Ok(Self {
                _native: registration.await?,
                _events: events,
            })
        })
    }
}

#[derive(Default, Debug, Clone, Copy, PartialEq, Eq)]
pub enum GlassMenuBarStyle {
    #[default]
    Menu,
    Panel,
}

/// One retained extra per window anchor. Desktop and in-window activation
/// share the same presentation, commands, strength and dismissal behavior.
#[derive(Clone)]
pub struct GlassMenuBarExtra {
    label: SharedString,
    commands: GlassCommandMenu,
    style: Rc<Cell<GlassMenuBarStyle>>,
    menu: Rc<RefCell<Option<GlassMenu>>>,
    panel: GlassPopover,
    #[cfg(target_os = "macos")]
    detached: Rc<Cell<Option<gpui::AnyWindowHandle>>>,
    opener: FocusHandle,
    initial: FocusHandle,
    strength: f32,
    opaque: bool,
}

impl GlassMenuBarExtra {
    pub fn new(
        label: impl Into<SharedString>,
        commands: GlassCommandMenu,
        panel_size: Size<Pixels>,
        cx: &mut App,
    ) -> Self {
        let label = label.into();
        Self {
            panel: GlassPopover::new(panel_size).label(label.clone()),
            #[cfg(target_os = "macos")]
            detached: Default::default(),
            label,
            commands,
            style: Default::default(),
            menu: Default::default(),
            opener: cx.focus_handle().tab_stop(true),
            initial: cx.focus_handle().tab_stop(true),
            strength: 0.5,
            opaque: false,
        }
    }
    pub fn strength(mut self, value: f32) -> Self {
        self.panel = self.panel.strength(value);
        self.strength = value;
        self
    }
    /// Tune panel contrast independently of the command menu and trigger.
    pub fn content_backing(mut self, opacity: f32) -> Self {
        self.panel = self.panel.content_backing(opacity);
        self
    }
    pub fn opaque(mut self, value: bool) -> Self {
        self.panel = self.panel.opaque(value);
        self.opaque = value;
        self
    }
    pub fn style(&self) -> GlassMenuBarStyle {
        self.style.get()
    }
    pub fn set_style(&self, style: GlassMenuBarStyle, w: &mut Window, cx: &mut App) {
        if self.style.get() != style {
            self.dismiss(w, cx);
            self.style.set(style);
            w.refresh();
        }
    }
    pub fn focus_handle(&self) -> &FocusHandle {
        &self.opener
    }
    /// Track this handle on the first enabled control in the panel.
    pub fn panel_focus(&self) -> &FocusHandle {
        &self.initial
    }
    pub fn is_presented(&self, cx: &App) -> bool {
        #[cfg(target_os = "macos")]
        if self.detached.get().is_some() {
            return true;
        }
        self.panel.is_presented()
            || self
                .menu
                .borrow()
                .as_ref()
                .is_some_and(|m| m.is_popup_open(cx))
    }
    /// Whether this window hosts the open surface. The toolbar losing focus
    /// to a detached status panel must not dismiss the panel it just opened.
    pub fn is_presented_in(&self, _w: &Window, cx: &App) -> bool {
        #[cfg(target_os = "macos")]
        if let Some(handle) = self.detached.get() {
            return handle == _w.window_handle();
        }
        self.is_presented(cx)
    }

    /// Install the optional desktop entry point. Keep the in-window trigger
    /// mounted as the anchor, including on desktops with no status area.
    pub fn install(&self, w: &mut Window, cx: &mut App) -> Task<io::Result<GlassStatusItem>> {
        let extra = self.clone();
        GlassStatusItem::install(self.label.clone(), w, cx, move |w, cx| {
            extra.activate_from(true, w, cx)
        })
    }

    /// A second activation dismisses the active surface.
    pub fn activate(&self, w: &mut Window, cx: &mut App) {
        self.activate_from(false, w, cx);
    }

    fn activate_from(&self, status_item: bool, w: &mut Window, cx: &mut App) {
        if self.is_presented(cx) {
            self.dismiss(w, cx);
            return;
        }
        match self.style() {
            GlassMenuBarStyle::Menu => {
                let Some(anchor) = self.panel.anchor_bounds() else {
                    return;
                };
                let at = point(anchor.origin.x, anchor.bottom() + px(4.));
                // A registered status item already chose the command menu.
                // Its point only places the surface. Keep the reveal local to
                // this popup so later toolbar and shortcut entries still unfold.
                let surface = crate::GlassMenuSurface::default();
                let surface = if status_item {
                    surface.reveal_duration(std::time::Duration::ZERO)
                } else {
                    surface
                };
                let popup = self
                    .commands
                    .trigger("extra-commands")
                    .surface(surface)
                    .strength(self.strength)
                    .opaque(self.opaque)
                    .open_at(at, w, cx);
                self.menu.replace(Some(popup));
            }
            GlassMenuBarStyle::Panel => self.panel.present(&self.opener, &self.initial, w, cx),
        }
        w.refresh();
    }
    /// Call on the owning view when a command provider changes, including
    /// disconnect and immediate reconnect. Cancel the old press now and
    /// refresh the menu after the owner repaints its action handlers.
    /// A custom panel stays open. Notify the owner as usual after edits.
    pub fn invalidate_commands(&self, cx: &mut App) {
        if self.style() != GlassMenuBarStyle::Menu {
            return;
        }
        #[cfg(target_os = "macos")]
        if let Some(handle) = self.detached.get() {
            native::invalidate_commands(handle, cx);
            return;
        }
        if let Some(menu) = self.menu.borrow().as_ref() {
            menu.invalidate_commands(cx);
        }
    }

    pub fn dismiss(&self, w: &mut Window, cx: &mut App) {
        #[cfg(target_os = "macos")]
        if let Some(handle) = self.detached.take() {
            if handle == w.window_handle() {
                w.remove_window();
            } else {
                let _ = handle.update(cx, |_, w, _| w.remove_window());
            }
            return;
        }
        if let Some(menu) = self.menu.take() {
            menu.dismiss_popup(w, cx);
        }
        self.panel.dismiss(w, cx);
        w.refresh();
    }

    pub fn trigger(&self, id: impl Into<ElementId>) -> gpui::Div {
        let extra = self.clone();
        self.panel.anchor(
            GlassButton::new(id, self.label.clone(), move |w, cx| extra.activate(w, cx))
                .track_focus(&self.opener)
                .strength(self.strength)
                .opaque(self.opaque),
        )
    }

    /// Place last in the full-size window root. The builder runs only for
    /// the panel style and can contain ordinary interactive GPUI views.
    pub fn overlay<E: IntoElement>(
        &self,
        id: impl Into<ElementId>,
        build: impl FnOnce() -> E,
    ) -> AnyElement {
        let id = id.into();
        if self.style() == GlassMenuBarStyle::Menu {
            div()
                .id(id)
                .absolute()
                .size_0()
                .children(self.menu.borrow().clone())
                .into_any_element()
        } else {
            self.panel.overlay(id, build)
        }
    }
}

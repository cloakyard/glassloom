//! Main-thread AppKit accessibility peer for the pinned 0.2.2 GPUI view.
use gpui::{App, AsyncWindowContext, Bounds, FocusHandle, Pixels, Window};
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use std::{
    cell::{Cell, RefCell},
    ffi::c_void,
    ptr::NonNull,
    rc::{Rc, Weak},
};

pub(super) enum Checked {
    Switch(bool),
    Checkbox(crate::CheckState),
    Toggle(crate::CheckState),
}

unsafe extern "C" {
    fn gpg_button_peer_new(
        host: *mut c_void,
        context: *mut c_void,
        action: extern "C" fn(*mut c_void, bool),
        hit: extern "C" fn(*mut c_void, f64, f64) -> bool,
    ) -> *mut c_void;
    fn gpg_button_peer_update(
        peer: *mut c_void,
        label: *const u8,
        length: usize,
        x: f64,
        y: f64,
        w: f64,
        h: f64,
        enabled: bool,
        focused: bool,
        toggle: bool,
        checkbox: bool,
        checked: u8,
    );
    fn gpg_button_peer_drop(peer: *mut c_void);
    fn gpg_button_peer_link(peer: *mut c_void, url: *const u8, len: usize);
    fn gpg_button_peer_menu(peer: *mut c_void, owner: *mut c_void, expanded: bool);
    fn gpg_menu_peer_new(host: *mut c_void) -> *mut c_void;
    fn gpg_menu_peer_update(
        peer: *mut c_void,
        label: *const u8,
        len: usize,
        rect: *const f64,
        visible: bool,
        focused: bool,
    );
    fn gpg_menu_peer_drop(peer: *mut c_void);
}

#[derive(Clone)]
enum FocusTarget {
    Handle(FocusHandle),
    Command(super::menu::CommandFocus),
}

// Keep the exact backdrop ID and clipped anchor for a presented opener.
// Resolve it only on a missed AX hit, never in the normal button paint path.
pub(crate) struct PopoverOpener {
    window: gpui::WindowId,
    focus: gpui::WeakFocusHandle,
    pub(crate) backdrop: Cell<Option<(gpui::HitboxId, Bounds<Pixels>)>>,
}

#[derive(Clone, Default)]
struct Openers(Rc<RefCell<Vec<Weak<PopoverOpener>>>>);
impl gpui::Global for Openers {}

impl Openers {
    fn current(cx: &mut App) -> Self {
        cx.try_global::<Self>()
            .cloned()
            .unwrap_or_else(|| cx.default_global::<Self>().clone())
    }

    fn backdrop(
        &self,
        window: gpui::WindowId,
        focus: &FocusHandle,
        at: gpui::Point<Pixels>,
    ) -> Option<gpui::HitboxId> {
        self.0
            .try_borrow()
            .ok()?
            .iter()
            .rev()
            .filter_map(Weak::upgrade)
            .find(|opener| opener.window == window && opener.focus == *focus)?
            .backdrop
            .get()
            .and_then(|(id, anchor)| anchor.contains(&at).then_some(id))
    }
}

impl PopoverOpener {
    pub(crate) fn register(w: &Window, cx: &mut App, focus: &FocusHandle) -> Rc<Self> {
        let opener = Rc::new(Self {
            window: w.window_handle().window_id(),
            focus: focus.downgrade(),
            backdrop: Cell::new(None),
        });
        let openers = Openers::current(cx);
        let mut slots = openers.0.borrow_mut();
        slots.retain(|weak| weak.strong_count() > 0);
        slots.push(Rc::downgrade(&opener));
        opener
    }
}

struct Action {
    openers: Openers,
    window: AsyncWindowContext,
    hitbox: Option<gpui::HitboxId>,
    focus: FocusTarget,
    press: super::button::PressAction,
}

extern "C" fn hit(context: *mut c_void, x: f64, y: f64) -> bool {
    // GPUI and the native peers share the main thread. Do not publish a
    // target during reentrant AppKit queries on a frame still being painted.
    let action = unsafe { &*context.cast::<Action>() };
    let at = gpui::point(gpui::px(x as f32), gpui::px(y as f32));
    let Some(id) = action.hitbox else {
        return false;
    };
    if action.window.accessibility_hit(id, at) {
        return true;
    }
    let FocusTarget::Handle(focus) = &action.focus else {
        return false;
    };
    action
        .openers
        .backdrop(action.window.window_handle().window_id(), focus, at)
        .is_some_and(|backdrop| action.window.accessibility_hit_through(id, at, backdrop))
}

extern "C" fn perform(context: *mut c_void, focus_only: bool) {
    // Clone before entering GPUI. The callback may remove its own button.
    let action = unsafe { &*(context.cast::<Action>()) };
    let mut window = action.window.clone();
    if focus_only {
        let target = action.focus.clone();
        let _ = window.update(|window, cx| match target {
            FocusTarget::Handle(focus) => window.focus(&focus),
            FocusTarget::Command(command) => command.select(window, cx),
        });
    } else {
        let press = action.press.clone();
        let _ = window.update(|window, cx| press(window, cx));
    }
}

pub(super) struct Peer {
    view: NonNull<c_void>,
    action: Box<Action>,
}

impl Peer {
    pub fn new(
        window: &Window,
        cx: &mut App,
        focus: FocusHandle,
        press: super::button::PressAction,
    ) -> Option<Self> {
        let RawWindowHandle::AppKit(host) = HasWindowHandle::window_handle(window).ok()?.as_raw()
        else {
            return None;
        };
        let mut action = Box::new(Action {
            openers: Openers::current(cx),
            window: window.to_async(cx),
            hitbox: None,
            focus: FocusTarget::Handle(focus),
            press,
        });
        let view = unsafe {
            gpg_button_peer_new(
                host.ns_view.as_ptr(),
                (&mut *action as *mut Action).cast(),
                perform,
                hit,
            )
        };
        Some(Self {
            view: NonNull::new(view)?,
            action,
        })
    }
    pub fn set_hitbox(&mut self, id: gpui::HitboxId) {
        self.action.hitbox = Some(id);
    }
    pub fn set_link(&self, url: Option<&str>) {
        let url = url.unwrap_or_default();
        unsafe { gpg_button_peer_link(self.view.as_ptr(), url.as_ptr(), url.len()) }
    }
    pub fn menu_role(
        &mut self,
        item: Option<(&MenuPeer, super::menu::CommandFocus)>,
        expanded: bool,
    ) {
        let owner = item.map_or(std::ptr::null_mut(), |(peer, command)| {
            self.action.focus = FocusTarget::Command(command);
            peer.0.as_ptr()
        });
        unsafe { gpg_button_peer_menu(self.view.as_ptr(), owner, expanded) }
    }
    pub fn update(
        &mut self,
        label: &str,
        bounds: Bounds<Pixels>,
        enabled: bool,
        focused: bool,
        checked: Option<Checked>,
        press: super::button::PressAction,
    ) {
        self.action.press = press;
        let number = |px: Pixels| f64::from(f32::from(px));
        unsafe {
            gpg_button_peer_update(
                self.view.as_ptr(),
                label.as_ptr(),
                label.len(),
                number(bounds.origin.x),
                number(bounds.origin.y),
                number(bounds.size.width),
                number(bounds.size.height),
                enabled,
                focused,
                checked.is_some(),
                matches!(checked, Some(Checked::Checkbox(_))),
                match checked {
                    Some(Checked::Switch(value)) => u8::from(value),
                    Some(
                        Checked::Checkbox(crate::CheckState::Mixed)
                        | Checked::Toggle(crate::CheckState::Mixed),
                    ) => 2,
                    Some(
                        Checked::Checkbox(crate::CheckState::On)
                        | Checked::Toggle(crate::CheckState::On),
                    ) => 1,
                    _ => 0,
                },
            )
        }
    }
}

impl Drop for Peer {
    fn drop(&mut self) {
        unsafe { gpg_button_peer_drop(self.view.as_ptr()) }
    }
}

pub(super) struct MenuPeer(NonNull<c_void>);

impl MenuPeer {
    pub fn new(window: &Window) -> Option<Self> {
        let RawWindowHandle::AppKit(host) = HasWindowHandle::window_handle(window).ok()?.as_raw()
        else {
            return None;
        };
        NonNull::new(unsafe { gpg_menu_peer_new(host.ns_view.as_ptr()) }).map(Self)
    }

    pub fn update(&self, label: &str, bounds: Bounds<Pixels>, visible: bool, focused: bool) {
        let rect = [
            bounds.origin.x,
            bounds.origin.y,
            bounds.size.width,
            bounds.size.height,
        ]
        .map(|v| f64::from(f32::from(v)));
        unsafe {
            gpg_menu_peer_update(
                self.0.as_ptr(),
                label.as_ptr(),
                label.len(),
                rect.as_ptr(),
                visible,
                focused,
            )
        }
    }
}

impl Drop for MenuPeer {
    fn drop(&mut self) {
        unsafe { gpg_menu_peer_drop(self.0.as_ptr()) }
    }
}

unsafe extern "C" {
    fn gpg_sheet_peer_new(host: *mut c_void) -> *mut c_void;
    fn gpg_sheet_peer_update(
        peer: *mut c_void,
        title: *const u8,
        title_len: usize,
        message: *const u8,
        message_len: usize,
        rect: *const f64,
        focused: bool,
    );
    fn gpg_sheet_peer_drop(peer: *mut c_void);
}

/// A read-only dialog target. Only the action buttons can invoke callbacks.
pub(super) struct SheetPeer(NonNull<c_void>);

impl SheetPeer {
    pub fn new(window: &Window) -> Option<Self> {
        let RawWindowHandle::AppKit(host) = HasWindowHandle::window_handle(window).ok()?.as_raw()
        else {
            return None;
        };
        NonNull::new(unsafe { gpg_sheet_peer_new(host.ns_view.as_ptr()) }).map(Self)
    }

    pub fn update(&self, title: &str, message: &str, bounds: Bounds<Pixels>, focused: bool) {
        let rect = [
            bounds.origin.x,
            bounds.origin.y,
            bounds.size.width,
            bounds.size.height,
        ]
        .map(|v| f64::from(f32::from(v)));
        unsafe {
            gpg_sheet_peer_update(
                self.0.as_ptr(),
                title.as_ptr(),
                title.len(),
                message.as_ptr(),
                message.len(),
                rect.as_ptr(),
                focused,
            )
        }
    }
}

impl Drop for SheetPeer {
    fn drop(&mut self) {
        unsafe { gpg_sheet_peer_drop(self.0.as_ptr()) }
    }
}

//! One native window per shared presenter, including during asynchronous
//! construction. Closing a scene invalidates its handle for all clones.
mod minimize;

use crate::GlassButton;
#[cfg(gpui_accesskit)]
use gpui::TaskExt;
use gpui::{
    App, ElementId, Entity, Render, Subscription, Window, WindowHandle, WindowId, WindowKind,
    WindowOptions,
};
use std::{cell::Cell, collections::HashMap, rc::Rc};

// One observer per application, shared by settings, documents and auxiliary
// windows of all root types. Entries retain neither the views nor presenters.
struct SceneRegistry {
    _observer: Subscription,
    windows: HashMap<WindowId, Box<dyn Fn()>>,
}

impl gpui::Global for SceneRegistry {}

impl SceneRegistry {
    fn track<V: Render + 'static>(cx: &mut App, handle: WindowHandle<V>, slot: &Rc<Slot<V>>) {
        if !cx.has_global::<Self>() {
            #[cfg(gpui_accesskit)]
            let observer = cx.on_window_closed(|cx, id| {
                if let Some(close) = cx.global_mut::<Self>().windows.remove(&id) {
                    close();
                    cx.refresh_windows();
                }
            });
            // This GPUI version omits the closed ID. Collect live handles
            // once per close, including windows currently on the update stack.
            #[cfg(not(gpui_accesskit))]
            let observer = cx.on_window_closed(|cx| {
                let live: std::collections::HashSet<_> =
                    cx.windows().into_iter().map(|w| w.window_id()).collect();
                let windows = &mut cx.global_mut::<Self>().windows;
                let count = windows.len();
                windows.retain(|id, close| {
                    if live.contains(id) {
                        return true;
                    }
                    close();
                    false
                });
                if windows.len() != count {
                    cx.refresh_windows();
                }
            });
            cx.set_global(Self {
                _observer: observer,
                windows: HashMap::new(),
            });
        }
        let weak = Rc::downgrade(slot);
        cx.global_mut::<Self>().windows.insert(
            handle.window_id(),
            Box::new(move || {
                if let Some(slot) = weak.upgrade()
                    && slot.handle.get() == Some(handle)
                {
                    slot.handle.set(None);
                    slot.minimized.set(false);
                    if !slot.opening.get() {
                        slot.wanted.set(false);
                    }
                }
            }),
        );
    }
}

struct Slot<V> {
    handle: Cell<Option<WindowHandle<V>>>,
    opening: Cell<bool>,
    wanted: Cell<bool>,
    minimized: Cell<bool>,
}

/// Share one presenter between app commands and settings links. Repeated requests
/// activate the existing window. Closing it allows the next request to build a
/// fresh view. Keep preferences in app-owned state to retain them across windows.
pub struct GlassSettingsWindow<V>(Rc<Slot<V>>);

impl<V> Default for GlassSettingsWindow<V> {
    fn default() -> Self {
        Self(Rc::new(Slot {
            handle: Cell::new(None),
            opening: Cell::new(false),
            wanted: Cell::new(false),
            minimized: Cell::new(false),
        }))
    }
}

impl<V> Clone for GlassSettingsWindow<V> {
    fn clone(&self) -> Self {
        Self(self.0.clone())
    }
}

impl<V: Render + 'static> GlassSettingsWindow<V> {
    pub(crate) fn is_open(&self) -> bool {
        self.0.wanted.get()
    }

    /// The options and view factories run only when a new window is needed.
    /// Deferring activation also permits a request from the settings window itself.
    pub fn show(
        &self,
        cx: &mut App,
        options: impl FnOnce(&App) -> WindowOptions + 'static,
        view: impl FnOnce(&mut Window, &mut App) -> Entity<V> + 'static,
    ) {
        self.0.wanted.set(true);
        if self.0.opening.replace(true) {
            return;
        }
        let slot = self.0.clone();
        // Return to the native event loop first, including on an AX action.
        cx.spawn(async move |cx| {
            if !slot.wanted.get() {
                slot.opening.set(false);
                return Ok(());
            }
            if let Some(handle) = slot.handle.get() {
                if handle.update(cx, |_, w, _| w.activate_window()).is_ok() {
                    slot.opening.set(false);
                    return Ok(());
                }
                slot.handle.set(None);
            }
            // Register the handle in this deferred turn. A second await would
            // expose an unregistered window to close and reopen requests.
            #[cfg(gpui_accesskit)]
            let result = cx.update(|cx| cx.open_window_sync(options(cx), view));
            #[cfg(not(gpui_accesskit))]
            let opened = cx.update(|cx| cx.open_window(options(cx), view));
            #[cfg(not(gpui_accesskit))]
            let result = opened.and_then(|window| window);
            slot.opening.set(false);
            if let Ok(handle) = &result {
                slot.handle.set(Some(*handle));
                slot.minimized.set(false);
                let _ = cx.update(|cx| SceneRegistry::track(cx, *handle, &slot));
                if !slot.wanted.get() {
                    let _ = handle.update(cx, |_, w, _| w.remove_window());
                }
            } else {
                slot.wanted.set(false);
            }
            let _ = cx.update(|cx| cx.refresh_windows());
            result.map(|_| ())
        })
        .detach_and_log_err(cx);
    }

    pub(crate) fn dismiss(&self, cx: &mut App) {
        self.0.wanted.set(false);
        if let Some(handle) = self.0.handle.get() {
            let slot = self.0.clone();
            cx.defer(move |cx| {
                if !slot.wanted.get() && slot.handle.get() == Some(handle) {
                    let _ = handle.update(cx, |_, w, _| w.remove_window());
                }
            });
        }
    }
}

type Build<V> = dyn Fn(&mut Window, &mut App) -> Entity<V>;

/// A reusable single-instance scene. Clones address the same window.
/// Keep this definition in app state, outside the render path.
pub struct GlassWindow<V> {
    presenter: GlassSettingsWindow<V>,
    options: Rc<dyn Fn(&App) -> WindowOptions>,
    view: Rc<Build<V>>,
}

impl<V> Clone for GlassWindow<V> {
    fn clone(&self) -> Self {
        Self {
            presenter: self.presenter.clone(),
            options: self.options.clone(),
            view: self.view.clone(),
        }
    }
}

impl<V: Render + 'static> GlassWindow<V> {
    pub fn new(
        options: impl Fn(&App) -> WindowOptions + 'static,
        view: impl Fn(&mut Window, &mut App) -> Entity<V> + 'static,
    ) -> Self {
        let presenter = GlassSettingsWindow::<V>::default();
        let weak = Rc::downgrade(&presenter.0);
        Self {
            presenter,
            options: Rc::new(options),
            view: Rc::new(move |window, cx| {
                let slot = weak.clone();
                let id = window.window_handle().window_id();
                let (tx, rx) = async_channel::unbounded();
                minimize::observe(window, tx);
                cx.spawn(async move |cx| {
                    while let Ok(value) = rx.recv().await {
                        let Some(slot) = slot.upgrade() else { break };
                        // A late restore from a retired window cannot affect its replacement.
                        if slot.handle.get().map(|handle| handle.window_id()) != Some(id) {
                            break;
                        }
                        if slot.minimized.replace(value) != value {
                            let _ = cx.update(|cx| cx.refresh_windows());
                        }
                    }
                })
                .detach();
                view(window, cx)
            }),
        }
    }

    /// A floating utility scene. The host window manager controls stacking.
    pub fn utility(
        options: impl Fn(&App) -> WindowOptions + 'static,
        view: impl Fn(&mut Window, &mut App) -> Entity<V> + 'static,
    ) -> Self {
        Self::new(
            move |cx| WindowOptions {
                kind: WindowKind::Floating,
                ..options(cx)
            },
            move |w, cx| {
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                {
                    use raw_window_handle::{HasWindowHandle, RawWindowHandle};
                    unsafe extern "C" {
                        fn gpg_utility_window(host: *mut std::ffi::c_void);
                    }
                    if let Ok(handle) = HasWindowHandle::window_handle(w)
                        && let RawWindowHandle::AppKit(view) = handle.as_raw()
                    {
                        // The borrowed NSView remains valid throughout this main-thread call.
                        unsafe { gpg_utility_window(view.ns_view.as_ptr()) };
                    }
                }
                view(w, cx)
            },
        )
    }

    /// Open a new instance or bring the existing instance to the front.
    pub fn show(&self, cx: &mut App) {
        let options = self.options.clone();
        let view = self.view.clone();
        self.presenter
            .show(cx, move |cx| options(cx), move |w, cx| view(w, cx));
    }

    /// Dismiss even during opening. This removes the view. Keep persistent
    /// data outside it and ask about unsaved changes before calling this.
    pub fn dismiss(&self, cx: &mut App) {
        self.presenter.dismiss(cx);
    }

    /// Includes a pending open and excludes a pending dismissal. Minimizing
    /// a live native window does not close the scene.
    pub fn is_open(&self) -> bool {
        self.presenter.0.wanted.get()
    }

    pub(crate) fn handle_in_use(&self) -> bool {
        self.presenter.0.opening.get() || self.presenter.0.handle.get().is_some()
    }

    /// The current root window, once constructed.
    pub fn handle(&self) -> Option<WindowHandle<V>> {
        self.presenter.0.handle.get().filter(|_| self.is_open())
    }

    /// Whether the visibility button should offer Hide. A window behind
    /// another app is still shown. Compositors without minimization events
    /// retain the last requested state.
    pub fn is_shown(&self) -> bool {
        self.is_open() && !self.presenter.0.minimized.get()
    }

    /// Restore an existing minimized scene instead of destroying its contents.
    pub fn toggle(&self, cx: &mut App) {
        if self.is_shown() {
            self.dismiss(cx);
        } else {
            self.show(cx);
        }
    }

    /// Construct the control on each render so a native close also updates its title.
    pub fn visibility_toggle(&self, id: impl Into<ElementId>, title: &str) -> GlassButton {
        let verb = if self.is_shown() { "Hide" } else { "Show" };
        let scene = self.clone();
        GlassButton::new(id, format!("{verb} {title}"), move |_, cx| scene.toggle(cx))
    }
}

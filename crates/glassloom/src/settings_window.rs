//! A shared presenter for an application's settings scene.
#[cfg(gpui_accesskit)]
use gpui::TaskExt;
use gpui::{App, Entity, Render, Window, WindowHandle, WindowOptions};
use std::{cell::RefCell, rc::Rc};

enum State<V> {
    Idle(Option<WindowHandle<V>>),
    Opening,
}

/// Share one presenter between app commands and settings links. Repeated requests
/// activate the existing window. Closing it allows the next request to build a
/// fresh view. Keep preferences in app-owned state to retain them across windows.
pub struct GlassSettingsWindow<V>(Rc<RefCell<State<V>>>);

impl<V> Default for GlassSettingsWindow<V> {
    fn default() -> Self {
        Self(Rc::new(RefCell::new(State::Idle(None))))
    }
}

impl<V> Clone for GlassSettingsWindow<V> {
    fn clone(&self) -> Self {
        Self(self.0.clone())
    }
}

impl<V: Render + 'static> GlassSettingsWindow<V> {
    /// The options and view factories run only when a new window is needed.
    /// Deferring activation also permits a request from the settings window itself.
    pub fn show(
        &self,
        cx: &mut App,
        options: impl FnOnce(&App) -> WindowOptions + 'static,
        view: impl FnOnce(&mut Window, &mut App) -> Entity<V> + 'static,
    ) {
        let State::Idle(previous) = self.0.replace(State::Opening) else {
            return;
        };
        let state = self.0.clone();
        // Return control to the native event loop before opening a window from an AX action.
        cx.spawn(async move |cx| {
            if let Some(handle) = previous
                && handle.update(cx, |_, w, _| w.activate_window()).is_ok()
            {
                state.replace(State::Idle(Some(handle)));
                return Ok(());
            }
            let opened = cx.update(|cx| cx.open_window(options(cx), view));
            #[cfg(not(gpui_accesskit))]
            let result = opened.and_then(|window| window);
            #[cfg(gpui_accesskit)]
            let result = opened.await;
            state.replace(State::Idle(result.as_ref().ok().copied()));
            result.map(|_| ())
        })
        .detach_and_log_err(cx);
    }
}

//! Independent windows built from one scene definition.
use gpui::{App, Entity, Render, Task, Window, WindowHandle, WindowOptions};

/// Calls the options and view factories once for each new window. State created
/// inside the view factory belongs to that window. Share app state explicitly.
pub struct GlassWindowGroup<O, F> {
    options: O,
    view: F,
}

impl<O, F> GlassWindowGroup<O, F> {
    pub fn new(options: O, view: F) -> Self {
        Self { options, view }
    }

    /// Returns the new handle or the platform's opening error on either GPUI port.
    pub fn open<V>(&self, cx: &mut App) -> Task<gpui::Result<WindowHandle<V>>>
    where
        V: Render + 'static,
        O: Fn(&App) -> WindowOptions,
        F: Fn(&mut Window, &mut App) -> Entity<V> + Clone + 'static,
    {
        let opened = cx.open_window((self.options)(cx), self.view.clone());
        #[cfg(gpui_accesskit)]
        return opened;
        #[cfg(not(gpui_accesskit))]
        Task::ready(opened)
    }
}

//! Keyed document windows. The host owns identifiers, content and persistence.
use crate::{GlassButton, GlassWindow};
use gpui::{App, ElementId, Entity, Render, SharedString, Window, WindowHandle, WindowOptions};
use std::{cell::RefCell, collections::HashMap, hash::Hash, rc::Rc};

type MakeDocument<K, V> = dyn Fn(&K, &mut Window, &mut App) -> Entity<V>;
type Options<K> = dyn Fn(&K, &App) -> WindowOptions;

struct Documents<K, V> {
    windows: RefCell<HashMap<K, GlassWindow<V>>>,
    options: Rc<Options<K>>,
    build: Rc<MakeDocument<K, V>>,
}

/// A family of document windows indexed by the application's stable key.
/// Equal keys activate one view, including while it is still opening. The
/// factory is called again after a close. Keep saved data outside the view.
/// This type does not read or write files, allocate names or resolve aliases.
pub struct GlassDocumentGroup<K, V>(Rc<Documents<K, V>>);

impl<K, V> Clone for GlassDocumentGroup<K, V> {
    fn clone(&self) -> Self {
        Self(self.0.clone())
    }
}

impl<K: Clone + Eq + Hash + 'static, V: Render + 'static> GlassDocumentGroup<K, V> {
    pub fn new(
        options: impl Fn(&K, &App) -> WindowOptions + 'static,
        build: impl Fn(&K, &mut Window, &mut App) -> Entity<V> + 'static,
    ) -> Self {
        Self(Rc::new(Documents {
            windows: RefCell::default(),
            options: Rc::new(options),
            build: Rc::new(build),
        }))
    }

    pub fn open(&self, key: K, cx: &mut App) {
        let scene = {
            let mut windows = self.0.windows.borrow_mut();
            // A closed window must not retain document data. Prune old
            // identities on each open, including after native title-bar closes.
            windows.retain(|_, scene| scene.is_open() || scene.handle_in_use());
            windows
                .entry(key)
                .or_insert_with_key(|key| {
                    let (a, b) = (key.clone(), key.clone());
                    let options = self.0.options.clone();
                    let build = self.0.build.clone();
                    GlassWindow::new(move |cx| options(&a, cx), move |w, cx| build(&b, w, cx))
                })
                .clone()
        };
        scene.show(cx);
    }

    pub fn is_open(&self, key: &K) -> bool {
        self.0
            .windows
            .borrow()
            .get(key)
            .is_some_and(GlassWindow::is_open)
    }

    pub fn handle(&self, key: &K) -> Option<WindowHandle<V>> {
        self.0
            .windows
            .borrow()
            .get(key)
            .and_then(GlassWindow::handle)
    }

    /// Programmatic close. Handle any unsaved changes before dismissing.
    pub fn dismiss(&self, key: &K, cx: &mut App) {
        let scene = self.0.windows.borrow().get(key).cloned();
        if let Some(scene) = scene {
            scene.dismiss(cx);
        }
    }

    /// Allocate a key on activation, never on render. A host can disable
    /// the returned glass button or attach a focus handle like any other button.
    pub fn new_document_button(
        &self,
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        allocate: impl Fn(&mut App) -> K + 'static,
    ) -> GlassButton {
        let group = self.clone();
        GlassButton::new(id, label, move |_, cx| group.open(allocate(cx), cx))
    }
}

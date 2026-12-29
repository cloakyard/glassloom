//! Document launch surfaces. File identity and persistence stay with the app.
use crate::{
    GlassButton, GlassDocumentGroup, GlassFieldSubmit, GlassText, GlassTextField, GlassWindow,
    focus::focus,
};
use gpui::{
    AnyElement, App, Context, ElementId, Entity, EventEmitter, FocusHandle, Focusable,
    KeyDownEvent, Render, SharedString, Window, WindowOptions, div, prelude::*, px,
};
use std::hash::Hash;

impl<K: Clone + Eq + Hash + 'static, V: Render + 'static> GlassDocumentGroup<K, V> {
    /// Open the key produced by the application's preparation callback.
    /// Return `None` to cancel without reserving a window or moving focus.
    /// An existing key reactivates its editor. Use `GlassButton::disabled`
    /// to expose availability and check the same policy in the callback
    /// when keyboard shortcuts can also start creation.
    pub fn new_document_button(
        &self,
        id: impl Into<ElementId>,
        title: impl Into<SharedString>,
        prepare: impl Fn(&mut Window, &mut App) -> Option<K> + 'static,
    ) -> GlassButton {
        let group = self.clone();
        GlassButton::new(id, title, move |w, cx| {
            if let Some(key) = prepare(w, cx) {
                group.open(key, cx);
            }
        })
    }

    /// A single reusable starting window with access to this group's editors.
    /// Keep the returned scene in app state. Closing it does not close documents.
    pub fn launch_scene<L: Render + 'static>(
        &self,
        options: impl Fn(&App) -> WindowOptions + 'static,
        build: impl Fn(Self, &mut Window, &mut App) -> Entity<L> + 'static,
    ) -> GlassWindow<L> {
        let group = self.clone();
        GlassWindow::new(options, move |w, cx| build(group.clone(), w, cx))
    }
}

/// A recent-document column next to templates and a host-supplied preview.
/// Pass actual glass buttons to retain titles, action routing and focus handles.
#[derive(IntoElement)]
pub struct GlassDocumentLaunchView {
    title: SharedString,
    recents: Vec<GlassButton>,
    templates: Vec<GlassButton>,
    edit: Option<GlassButton>,
    detail: AnyElement,
    strength: Option<f32>,
}

impl GlassDocumentLaunchView {
    pub fn new(title: impl Into<SharedString>, detail: impl IntoElement) -> Self {
        Self {
            title: title.into(),
            recents: vec![],
            templates: vec![],
            edit: None,
            detail: detail.into_any_element(),
            strength: None,
        }
    }

    pub fn recent(mut self, action: GlassButton) -> Self {
        self.recents.push(action);
        self
    }

    pub fn template(mut self, action: GlassButton) -> Self {
        self.templates.push(action);
        self
    }

    pub fn edit_control(mut self, edit: GlassButton) -> Self {
        self.edit = Some(edit);
        self
    }

    /// Apply one material strength to every action in the two collections.
    pub fn strength(mut self, strength: f32) -> Self {
        self.strength = Some(strength);
        self
    }
}

impl RenderOnce for GlassDocumentLaunchView {
    fn render(self, _: &mut Window, _: &mut App) -> impl IntoElement {
        let tune = |button: GlassButton| match self.strength {
            Some(s) => button.strength(s),
            None => button,
        };
        let empty = self.recents.is_empty();
        let sidebar = div()
            .w(px(216.))
            .h_full()
            .flex_none()
            .flex()
            .flex_col()
            .px(px(16.))
            .child(
                div()
                    .h(px(60.))
                    .flex_none()
                    .flex()
                    .items_center()
                    .justify_between()
                    .child(GlassText::new("recent-heading", self.title))
                    .children(self.edit.map(tune)),
            )
            .child(
                div()
                    .id("recent-files")
                    .flex_1()
                    .min_h(px(0.))
                    .overflow_y_scroll()
                    .when(empty, |list| {
                        list.child(GlassText::new("no-recents", "No recent files"))
                    })
                    .children(self.recents.into_iter().map(|button| {
                        div()
                            .h(px(44.))
                            .flex()
                            .items_center()
                            .overflow_hidden()
                            .child(tune(button))
                    })),
            );
        let actions = div().h(px(60.)).flex_none().flex().items_center().children(
            self.templates
                .into_iter()
                .map(|button| div().flex_1().flex().justify_center().child(tune(button))),
        );
        div().size_full().flex().child(sidebar).child(
            div()
                .flex_1()
                .min_w(px(0.))
                .h_full()
                .flex()
                .flex_col()
                .child(actions)
                .child(self.detail),
        )
    }
}

impl GlassButton {
    /// A controlled Edit/Done action. The list owns its edit selection.
    pub fn edit(
        id: impl Into<ElementId>,
        editing: bool,
        change: impl Fn(bool, &mut Window, &mut App) + 'static,
    ) -> Self {
        Self::new(id, if editing { "Done" } else { "Edit" }, move |w, cx| {
            change(!editing, w, cx)
        })
        .prominent(editing)
    }
}

/// A submitted name is a request. The host accepts it by changing its model.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum GlassRenameEvent {
    Began,
    Cancelled,
    Submitted(String),
}

/// Replaces a glass Rename button with a selected, single-line editor.
/// Return submits, Escape cancels, and both return focus to the opener.
pub struct GlassRenameButton {
    opener: FocusHandle,
    field: Entity<GlassTextField>,
    editing: bool,
    name: String,
    strength: Option<f32>,
}

impl EventEmitter<GlassRenameEvent> for GlassRenameButton {}

impl GlassRenameButton {
    pub fn new(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let field = cx.new(|cx| GlassTextField::new("File name", w, cx));
        cx.subscribe_in(&field, w, |state, field, _: &GlassFieldSubmit, w, cx| {
            let name = field.read(cx).text().to_string();
            state.finish(GlassRenameEvent::Submitted(name), w, cx);
        })
        .detach();
        Self {
            opener: cx.focus_handle().tab_stop(true),
            field,
            editing: false,
            name: String::new(),
            strength: None,
        }
    }

    pub fn strength(mut self, strength: f32) -> Self {
        self.strength = Some(strength);
        self
    }

    /// Update the next starting value without disturbing an edit in progress.
    pub fn set_name(&mut self, name: impl Into<String>) {
        self.name = name.into();
    }

    pub fn is_editing(&self) -> bool {
        self.editing
    }

    pub fn begin(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        if self.editing {
            return;
        }
        self.field.update(cx, |field, cx| {
            field.set_text(&self.name, cx);
            field.select_all(cx);
        });
        self.editing = true;
        focus(&self.field.read(cx).focus_handle(cx), w, cx);
        cx.emit(GlassRenameEvent::Began);
        cx.notify();
    }

    pub fn cancel(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        self.finish(GlassRenameEvent::Cancelled, w, cx);
    }

    fn finish(&mut self, event: GlassRenameEvent, w: &mut Window, cx: &mut Context<Self>) {
        if !self.editing {
            return;
        }
        self.editing = false;
        focus(&self.opener, w, cx);
        cx.emit(event);
        cx.notify();
    }
}

impl Focusable for GlassRenameButton {
    fn focus_handle(&self, cx: &App) -> FocusHandle {
        if self.editing {
            self.field.read(cx).focus_handle(cx)
        } else {
            self.opener.clone()
        }
    }
}

impl Render for GlassRenameButton {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        if self.editing {
            return div()
                .w_full()
                .on_key_down(cx.listener(|state, event: &KeyDownEvent, w, cx| {
                    if event.keystroke.key == "escape" {
                        state.cancel(w, cx);
                        cx.stop_propagation();
                        w.prevent_default();
                    }
                }))
                .child(self.field.clone())
                .into_any_element();
        }
        let weak = cx.weak_entity();
        let mut button = GlassButton::new("rename", "Rename", move |w, cx| {
            let _ = weak.update(cx, |state, cx| state.begin(w, cx));
        })
        .track_focus(&self.opener);
        if let Some(strength) = self.strength {
            button = button.strength(strength);
        }
        button.into_any_element()
    }
}

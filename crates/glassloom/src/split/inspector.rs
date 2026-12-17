//! A nonmodal trailing pane with persistent width and focus return.
use super::{GlassSplitView, Resize, valid};
use crate::GlassLayoutDirection;
use crate::focus::{ReturnFocus, focus};
use gpui::{
    AnyElement, App, ElementId, FocusHandle, KeyDownEvent, Pixels, SharedString, Window, div,
    prelude::*, px,
};
use std::{
    cell::{Cell, RefCell},
    rc::Rc,
};

/// Keep one inspector per window. Clones share presentation and the last
/// user-selected width. The main pane remains interactive while it is open.
#[derive(Clone)]
pub struct GlassInspector {
    presented: Rc<RefCell<Option<ReturnFocus>>>,
    width: Rc<Cell<Pixels>>,
    revision: Rc<Cell<u64>>,
    resize: Option<Resize>,
    minimum: Pixels,
    maximum: Pixels,
    main_minimum: Pixels,
    direction: GlassLayoutDirection,
    label: SharedString,
}

impl Default for GlassInspector {
    fn default() -> Self {
        Self {
            presented: Default::default(),
            width: Rc::new(Cell::new(px(240.))),
            revision: Default::default(),
            resize: None,
            minimum: px(160.),
            maximum: px(400.),
            main_minimum: px(0.),
            direction: GlassLayoutDirection::default(),
            label: "Resize inspector".into(),
        }
    }
}

impl GlassInspector {
    pub fn new() -> Self {
        Self::default()
    }

    /// Set the initial width and both limits when creating the inspector.
    pub fn column_width(mut self, min: Pixels, ideal: Pixels, max: Pixels) -> Self {
        self.minimum = valid(min);
        self.maximum = valid(max).max(self.minimum);
        self.width
            .set(valid(ideal).clamp(self.minimum, self.maximum));
        self
    }

    /// Reserve a minimum width for the main content. Below both minima
    /// the outer edge of the main content is clipped, as with GlassSplitView.
    pub fn content_minimum(mut self, width: Pixels) -> Self {
        self.main_minimum = valid(width);
        self
    }

    pub fn layout_direction(mut self, direction: GlassLayoutDirection) -> Self {
        self.direction = direction;
        self
    }

    /// Give the resizable divider an accessible name.
    pub fn label(mut self, label: impl Into<SharedString>) -> Self {
        self.label = label.into();
        self
    }

    pub fn is_presented(&self) -> bool {
        self.presented.borrow().is_some()
    }

    /// Retained width before temporary constraints from the window.
    pub fn preferred_width(&self) -> Pixels {
        self.width.get()
    }

    /// Observe accepted pointer, touch, keyboard and accessibility edits.
    /// Temporary constraints, opening and host restores never call this.
    pub fn on_resize(mut self, callback: impl Fn(Pixels, &mut Window, &mut App) + 'static) -> Self {
        self.resize = Some(Rc::new(callback));
        self
    }

    /// Apply a saved preference without presenting the inspector or moving focus.
    /// A valid restore interrupts any preview, even at the same preferred width.
    /// Reject values outside the configured limits without disturbing the drag.
    pub fn restore_width(&self, width: Pixels, w: &mut Window) -> bool {
        if !f32::from(width).is_finite() || width < self.minimum || width > self.maximum {
            return false;
        }
        self.width.set(width);
        self.revision.set(self.revision.get().wrapping_add(1));
        if self.is_presented() {
            w.refresh();
        }
        true
    }

    /// Open the inspector and focus a control inside it. Repeated requests
    /// keep the original opener, even when another control calls this method.
    pub fn present(
        &self,
        opener: &FocusHandle,
        initial: &FocusHandle,
        w: &mut Window,
        cx: &mut App,
    ) {
        if !self.is_presented() {
            self.presented
                .replace(Some(ReturnFocus::capture(opener, w)));
            w.refresh();
        }
        focus(initial, w, cx);
    }

    /// Close the pane and return focus to the opener or a surviving tab stop.
    pub fn dismiss(&self, w: &mut Window, cx: &mut App) {
        if let Some(previous) = self.presented.take() {
            // The host may present the same inspector again before the next frame.
            self.revision.set(self.revision.get().wrapping_add(1));
            w.refresh();
            previous.restore(w, cx);
        }
    }

    /// Fill a bounded parent. Only build the inspector contents while open.
    /// Unhandled Escape closes the inspector from either pane.
    pub fn view<E: IntoElement>(
        &self,
        id: impl Into<ElementId>,
        main: impl IntoElement,
        panel: impl FnOnce() -> E,
    ) -> AnyElement {
        let id = id.into();
        if !self.is_presented() {
            return div()
                .id(id)
                .size_full()
                .overflow_hidden()
                .child(main)
                .into_any_element();
        }
        let width = self.width.clone();
        let resize = self.resize.clone();
        let mut split = GlassSplitView::horizontal(id, panel(), main)
            .controlled_size(width.get())
            .resize_revision(self.revision.get())
            .minimums(self.minimum, self.main_minimum)
            .label(self.label.clone())
            .on_resize(move |next, w, cx| {
                width.set(next);
                if let Some(callback) = &resize {
                    callback(next, w, cx);
                }
            });
        split.limits.maximum = Some(self.maximum);
        split.reverse = !self.direction.is_rtl();
        let inspector = self.clone();
        div()
            .size_full()
            .child(split)
            .on_key_down(move |e: &KeyDownEvent, w, cx| {
                if e.keystroke.key == "escape" && e.keystroke.modifiers == Default::default() {
                    inspector.dismiss(w, cx);
                    w.prevent_default();
                    cx.stop_propagation();
                }
            })
            .into_any_element()
    }
}

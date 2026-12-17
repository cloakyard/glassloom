//! A nonmodal trailing pane with persistent width and focus return.
use super::{GlassSplitView, Resize, valid};
use crate::focus::{ReturnFocus, focus};
use crate::{GlassButton, GlassLayoutDirection};
use gpui::{
    AnyElement, App, ElementId, FocusHandle, KeyDownEvent, Pixels, SharedString, Window, div,
    prelude::*, px,
};
use std::{
    cell::{Cell, RefCell},
    rc::Rc,
};

struct Presentation {
    opener: ReturnFocus,
    initial: FocusHandle,
}

/// Keep one inspector per window. Clones share presentation and the last
/// user-selected width. The main pane stays interactive in side-by-side mode.
#[derive(Clone)]
pub struct GlassInspector {
    presented: Rc<RefCell<Option<Presentation>>>,
    available: Option<Pixels>,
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
            available: None,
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

    /// Supply the bounded parent's width on each render. Below the space
    /// needed for both minima and the rule, an open inspector temporarily
    /// uses the whole region. Include a visible Done action in the panel.
    pub fn adaptive(mut self, available: Pixels) -> Self {
        self.available = Some(valid(available));
        self
    }

    /// Whether an open inspector would replace the main pane at this width.
    pub fn is_compact(&self) -> bool {
        self.available
            .is_some_and(|width| width < self.minimum + self.main_minimum + px(1.))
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
            self.presented.replace(Some(Presentation {
                opener: ReturnFocus::capture(opener, w),
                initial: initial.clone(),
            }));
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
            previous.opener.restore_on_remount(w, cx);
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
        OpenInspector {
            id,
            inspector: self.clone(),
            main: main.into_any_element(),
            panel: panel().into_any_element(),
        }
        .into_any_element()
    }

    fn side_by_side(&self, main: AnyElement, panel: AnyElement) -> GlassSplitView {
        let width = self.width.clone();
        let resize = self.resize.clone();
        let mut split = GlassSplitView::horizontal("divider", panel, main)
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
        split
    }
}

#[derive(IntoElement)]
struct OpenInspector {
    id: ElementId,
    inspector: GlassInspector,
    main: AnyElement,
    panel: AnyElement,
}

impl RenderOnce for OpenInspector {
    fn render(self, w: &mut Window, cx: &mut App) -> impl IntoElement {
        let Self {
            id,
            inspector,
            main,
            panel,
        } = self;
        let compact = inspector.is_compact();
        let state = w.use_keyed_state(id.clone(), cx, |_, cx| {
            (cx.focus_handle().tab_stop(false), compact)
        });
        let (scope, previous) = state.read(cx).clone();
        if compact != previous {
            // Preserve surviving controls. Only redirect focus when the
            // main pane or divider disappears under the focused element.
            if compact
                && scope.contains_focused(w, cx)
                && let Some(current) = w.focused(cx)
                && let Some(shown) = inspector.presented.borrow().as_ref()
            {
                GlassButton::recover_focus(&current, Some(&scope), Some(&shown.initial), w);
            }
            inspector
                .revision
                .set(inspector.revision.get().wrapping_add(1));
            state.update(cx, |s, _| s.1 = compact);
        }
        let content = if compact {
            panel
        } else {
            inspector.side_by_side(main, panel).into_any_element()
        };
        div()
            .id(id)
            .track_focus(&scope)
            .size_full()
            .overflow_hidden()
            .child(content)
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

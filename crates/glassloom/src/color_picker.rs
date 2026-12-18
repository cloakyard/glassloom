//! Live sRGB editing with a single rollback point for each presentation.
use crate::{
    GlassButton, GlassLayoutDirection, GlassPopover, GlassPopoverDismissal, GlassPopoverEdge,
    GlassSlider,
};
use gpui::{
    App, ElementId, FocusHandle, Rgba, SharedString, Window, div, prelude::*, px, rgb, size,
};
use std::{cell::Cell, rc::Rc};

type Notify = Rc<dyn Fn(Rgba, &mut Window, &mut App)>;

#[derive(Clone, Copy)]
struct Selection {
    color: Rgba,
    original: Option<Rgba>,
}

impl Selection {
    fn new(color: Rgba) -> Self {
        fn unit(value: f32, fallback: f32) -> f32 {
            if value.is_nan() {
                fallback
            } else {
                value.clamp(0., 1.)
            }
        }
        Self {
            color: Rgba {
                r: unit(color.r, 0.),
                g: unit(color.g, 0.),
                b: unit(color.b, 0.),
                a: unit(color.a, 1.),
            },
            original: None,
        }
    }

    fn begin(&mut self) {
        self.original.get_or_insert(self.color);
    }

    fn update(&mut self, channel: usize, byte: f64) {
        if self.original.is_none() {
            return;
        }
        let c = &mut self.color;
        *[&mut c.r, &mut c.g, &mut c.b, &mut c.a][channel] = byte as f32 / 255.;
    }

    fn finish(&mut self, commit: bool) {
        if let Some(original) = self.original.take()
            && !commit
        {
            self.color = original;
        }
    }
}

/// A color well and an anchored editor. Keep one instance in the host view.
/// Add [Self::button] where the control belongs and [Self::overlay] last in
/// the window's relative root. Each component uses the same strength setting.
#[derive(Clone)]
pub struct GlassColorPicker {
    selection: Rc<Cell<Selection>>,
    popover: GlassPopover,
    label: SharedString,
    opener: FocusHandle,
    red: FocusHandle,
    opacity: bool,
    opaque: bool,
    strength: f32,
    change: Option<Notify>,
    commit: Option<Notify>,
}

impl GlassColorPicker {
    pub fn new(label: impl Into<SharedString>, color: Rgba, cx: &App) -> Self {
        let label = label.into();
        Self {
            selection: Rc::new(Cell::new(Selection::new(color))),
            popover: GlassPopover::new(size(px(264.), px(216.))).label(label.clone()),
            label,
            opener: cx.focus_handle().tab_stop(true),
            red: cx.focus_handle().tab_stop(true),
            opacity: true,
            opaque: false,
            strength: 0.5,
            change: None,
            commit: None,
        }
    }

    /// Send live changes, including the original color on cancellation.
    pub fn on_change(mut self, f: impl Fn(Rgba, &mut Window, &mut App) + 'static) -> Self {
        self.change = Some(Rc::new(f));
        self
    }

    /// Called once when Done accepts the current selection.
    pub fn on_commit(mut self, f: impl Fn(Rgba, &mut Window, &mut App) + 'static) -> Self {
        self.commit = Some(Rc::new(f));
        self
    }

    /// Hide the opacity slider while preserving the supplied alpha.
    pub fn supports_opacity(mut self, enabled: bool) -> Self {
        self.opacity = enabled;
        self
    }

    pub fn strength(mut self, strength: f32) -> Self {
        self.strength = strength;
        self.popover = self.popover.strength(strength);
        self
    }

    pub fn opaque(mut self, enabled: bool) -> Self {
        self.opaque = enabled;
        self.popover = self.popover.opaque(enabled);
        self
    }

    pub fn edge(mut self, edge: GlassPopoverEdge) -> Self {
        self.popover = self.popover.edge(edge);
        self
    }

    pub fn layout_direction(mut self, direction: GlassLayoutDirection) -> Self {
        self.popover = self.popover.layout_direction(direction);
        self
    }

    pub fn color(&self) -> Rgba {
        self.selection.get().color
    }

    /// Replace the model value without reporting a user edit. While open,
    /// Cancel will revert to this new value.
    pub fn set_color(&self, color: Rgba, window: &mut Window) {
        let mut next = Selection::new(color);
        if self.is_presented() {
            next.begin();
        }
        self.selection.set(next);
        window.refresh();
    }

    pub fn is_presented(&self) -> bool {
        self.popover.is_presented()
    }

    pub fn present(&self, window: &mut Window, cx: &mut App) {
        let mut value = self.selection.get();
        value.begin();
        self.selection.set(value);
        self.popover.present(&self.opener, &self.red, window, cx);
    }

    pub fn cancel(&self, window: &mut Window, cx: &mut App) {
        self.popover.dismiss(window, cx);
        self.finish(false, window, cx);
    }

    pub fn accept(&self, window: &mut Window, cx: &mut App) {
        self.popover.dismiss(window, cx);
        self.finish(true, window, cx);
    }

    fn apply(&self, next: Selection, w: &mut Window, cx: &mut App) {
        if self.selection.replace(next).color != next.color {
            w.refresh();
            if let Some(change) = &self.change {
                change(next.color, w, cx);
            }
        }
    }

    fn finish(&self, accept: bool, w: &mut Window, cx: &mut App) {
        let mut next = self.selection.get();
        if next.original.is_none() {
            return;
        }
        next.finish(accept);
        self.apply(next, w, cx);
        if accept && let Some(commit) = &self.commit {
            commit(next.color, w, cx);
        }
    }

    pub fn button(&self, id: impl Into<ElementId>) -> gpui::Div {
        let show = self.clone();
        let button = GlassButton::new(id, self.label.clone(), move |w, cx| show.present(w, cx))
            .track_focus(&self.opener)
            .strength(self.strength)
            .opaque(self.opaque)
            .content(
                div()
                    .flex()
                    .items_center()
                    .gap(px(7.))
                    .child(swatch(self.color()))
                    .child(self.label.clone()),
            );
        self.popover.anchor(button)
    }

    pub fn overlay(&self, id: impl Into<ElementId>) -> gpui::AnyElement {
        let dismissed = self.clone();
        self.popover
            .clone()
            .on_dismiss(move |reason, w, cx| {
                if reason != GlassPopoverDismissal::Action {
                    dismissed.finish(false, w, cx);
                }
            })
            .overlay(id, || self.editor())
    }

    fn editor(&self) -> impl IntoElement + use<> {
        let color = self.color();
        let channels = [color.r, color.g, color.b, color.a].map(|v| (v * 255.).round() as u8);
        let [r, g, b, a] = channels;
        let mut editor = div()
            .size_full()
            .flex()
            .flex_col()
            .justify_between()
            .p(px(14.))
            .text_size(px(13.))
            .child(
                div()
                    .flex()
                    .items_center()
                    .justify_between()
                    .child(self.label.clone())
                    .child(swatch(color))
                    .child(format!("#{r:02X}{g:02X}{b:02X}{a:02X}")),
            );
        for (index, label) in ["Red", "Green", "Blue", "Opacity"]
            .into_iter()
            .take(if self.opacity { 4 } else { 3 })
            .enumerate()
        {
            let edit = self.clone();
            let value = channels[index];
            let mut slider = GlassSlider::new(
                ("channel", index),
                label,
                0.0..=255.0,
                f64::from(value),
                move |byte, w, cx| {
                    let mut selection = edit.selection.get();
                    selection.update(index, byte);
                    edit.apply(selection, w, cx);
                },
            )
            .step(1.)
            .strength(self.strength)
            .opaque(self.opaque);
            if index == 0 {
                slider = slider.track_focus(&self.red);
            }
            editor = editor.child(
                div()
                    .w_full()
                    .flex()
                    .items_center()
                    .child(div().w(px(52.)).flex_none().child(label))
                    .child(div().flex_1().child(slider))
                    .child(
                        div()
                            .w(px(28.))
                            .flex_none()
                            .text_right()
                            .child(value.to_string()),
                    ),
            );
        }
        let cancel = self.clone();
        let done = self.clone();
        editor.child(
            div()
                .flex()
                .justify_end()
                .gap(px(8.))
                .child(
                    GlassButton::new("cancel", "Cancel", move |w, cx| cancel.cancel(w, cx))
                        .strength(self.strength)
                        .opaque(self.opaque),
                )
                .child(
                    GlassButton::new("done", "Done", move |w, cx| done.accept(w, cx))
                        .prominent(true)
                        .strength(self.strength)
                        .opaque(self.opaque),
                ),
        )
    }
}

// Show alpha on both a light and a dark backing, including for black and white.
fn swatch(color: Rgba) -> impl IntoElement {
    div()
        .relative()
        .flex()
        .w(px(28.))
        .h(px(14.))
        .flex_none()
        .rounded(px(3.))
        .overflow_hidden()
        .child(div().flex_1().h_full().bg(rgb(0xffffff)))
        .child(div().flex_1().h_full().bg(rgb(0x222222)))
        .child(div().absolute().inset_0().bg(color))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rollback_preserves_unquantized_channels_and_the_last_commit() {
        let original = Rgba {
            r: 0.1,
            g: 0.1234,
            b: 0.6,
            a: 0.7325,
        };
        let mut s = Selection::new(original);
        s.begin();
        s.update(0, 231.);
        s.begin();
        s.update(3, 0.);
        s.finish(false);
        assert_eq!(s.color, original);

        s.begin();
        s.update(1, 1.);
        s.finish(true);
        let committed = Rgba {
            g: 1. / 255.,
            ..original
        };
        assert_eq!(s.color, committed);
        s.update(2, 0.); // Late drag from a dismissed editor.
        s.begin();
        s.update(0, 0.);
        s.finish(false);
        assert_eq!(s.color, committed);
    }
}

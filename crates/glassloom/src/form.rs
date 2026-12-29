//! Settings layouts. The host supplies each control and owns its state.
mod grouped;
pub(crate) use grouped::scroll::measure_editor;
pub use grouped::{GlassFormSection, GlassGroupedForm};

use gpui::{
    AnyElement, App, AvailableSpace, Div, Pixels, SharedString, Window, WindowAppearance, canvas,
    div, hsla, prelude::*, px, size,
};

/// A transparent collection. Pass it to a parent's `.children(group)` to keep
/// its children in the parent's layout and hit-test order.
#[derive(Default)]
pub struct GlassGroup(Vec<AnyElement>);

impl GlassGroup {
    pub fn new() -> Self {
        Self::default()
    }

    /// Apply a modifier to each member without adding a shared container.
    pub fn each<E: IntoElement>(self, mut modify: impl FnMut(AnyElement) -> E) -> Self {
        Self(
            self.0
                .into_iter()
                .map(|child| modify(child).into_any_element())
                .collect(),
        )
    }
}

impl ParentElement for GlassGroup {
    fn extend(&mut self, children: impl IntoIterator<Item = AnyElement>) {
        self.0.extend(children);
    }
}

impl IntoIterator for GlassGroup {
    type Item = AnyElement;
    type IntoIter = std::vec::IntoIter<AnyElement>;
    fn into_iter(self) -> Self::IntoIter {
        self.0.into_iter()
    }
}

/// A centered label/value pair. In a form the label shares a column with its siblings.
pub struct GlassLabeledContent {
    label: AnyElement,
    value: AnyElement,
    rtl: bool,
    text: bool,
    centered: bool,
    guide: Option<Pixels>,
}

impl GlassLabeledContent {
    pub fn new(label: impl IntoElement, value: impl IntoElement) -> Self {
        Self {
            label: label.into_any_element(),
            value: value.into_any_element(),
            rtl: false,
            text: false,
            centered: false,
            guide: None,
        }
    }

    /// Adjacent read-only text rows share a continuous line rhythm.
    pub fn text(label: impl Into<SharedString>, value: impl Into<SharedString>) -> Self {
        let mut row = Self::new(label.into(), value.into());
        row.text = true;
        row
    }

    /// Give the value keyboard focus when the label or its caption is pressed.
    /// Pass the focus handle of an enabled editor in this row. The label adds
    /// no tab stop and respects a child that prevents default handling.
    pub fn focus_value(mut self, value: &gpui::FocusHandle) -> Self {
        let handle = value.clone();
        self.label = div()
            .min_w_0()
            .max_w_full()
            .on_mouse_down(gpui::MouseButton::Left, move |_, w, cx| {
                if !w.default_prevented() && handle.is_rendered(w) {
                    // A parent that tracks focus would otherwise claim the press
                    // after this handler, redirecting the next keystroke.
                    w.prevent_default();
                    crate::focus::focus(&handle, w, cx);
                }
            })
            .child(self.label)
            .into_any_element();
        self
    }

    /// Center a label beside a taller control such as a switch.
    pub fn centered(mut self) -> Self {
        self.centered = true;
        self.guide = None;
        self
    }

    /// Align the first lines in a column form or standalone pair. Supply the
    /// distances from the top of each element to its first baseline. A caption
    /// below the label then grows the row without displacing the control.
    /// For a field with 4 pt of extra space above the body text, use e.g.
    /// `.first_baseline(px(13.), px(17.))`. Grouped sections set their own alignment.
    pub fn first_baseline(mut self, label: Pixels, value: Pixels) -> Self {
        for distance in [label, value] {
            assert!(distance >= px(0.) && f32::from(distance).is_finite());
        }
        self.centered = false;
        self.guide = Some(value - label);
        self
    }

    /// Reverse a standalone pair. Inside a form the form sets the direction.
    pub fn mirrored(mut self) -> Self {
        self.rtl = !self.rtl;
        self
    }
}

impl IntoElement for GlassLabeledContent {
    type Element = Div;
    fn into_element(self) -> Div {
        let row = div()
            .flex()
            .justify_center()
            .gap(px(8.))
            .when(self.rtl, |d| d.flex_row_reverse());
        match self.guide {
            None => row.items_center().child(self.label).child(self.value),
            Some(delta) => {
                align_baselines(row, div().flex_none().child(self.label), self.value, delta)
            }
        }
    }
}

fn align_baselines(row: Div, label: Div, value: AnyElement, delta: Pixels) -> Div {
    let row = row.items_start();
    if delta > px(0.) {
        row.child(label.mt(delta)).child(value)
    } else if delta < px(0.) {
        row.child(label)
            .child(div().flex_1().min_w_0().mt(-delta).child(value))
    } else {
        row.child(label).child(value)
    }
}

/// A leading-aligned, two-column settings form. By default labels use
/// their intrinsic widths. Use [Self::label_width] for compact panes.
#[derive(Default, IntoElement)]
pub struct GlassForm {
    rows: Vec<GlassLabeledContent>,
    label_width: Option<Pixels>,
    stacked: bool,
    rtl: bool,
}

impl GlassForm {
    pub fn columns() -> Self {
        Self::default()
    }

    /// Put each label above its value when large type or a narrow pane
    /// would split words. Column width and alignment guides don't apply.
    pub fn stacked() -> Self {
        Self {
            stacked: true,
            ..Self::default()
        }
    }

    /// Reserve this width for all labels, allowing text to wrap and skipping
    /// the intrinsic measurement pass. Leave room for an 8 pt gap and the
    /// widest control. Set the width again when the pane changes size.
    pub fn label_width(mut self, width: Pixels) -> Self {
        assert!(width > px(0.) && f32::from(width).is_finite());
        self.label_width = Some(width);
        self
    }

    pub fn row(mut self, row: GlassLabeledContent) -> Self {
        self.rows.push(row);
        self
    }

    pub fn rows(mut self, rows: impl IntoIterator<Item = GlassLabeledContent>) -> Self {
        self.rows.extend(rows);
        self
    }

    pub fn mirrored(mut self) -> Self {
        self.rtl = !self.rtl;
        self
    }
}

impl RenderOnce for GlassForm {
    fn render(self, window: &mut Window, cx: &mut App) -> impl IntoElement {
        let mut form = div().flex().flex_col().w_full();
        if self.stacked {
            form = form.gap(px(8.)).when(self.rtl, |d| d.text_right());
            for row in self.rows {
                form = form.child(
                    div()
                        .flex()
                        .flex_col()
                        .w_full()
                        .gap(px(4.))
                        .child(row.label)
                        .child(
                            div()
                                .flex()
                                .w_full()
                                .when(self.rtl, |d| d.justify_end())
                                .child(row.value),
                        ),
                );
            }
            return form;
        }
        let mut rows = self.rows;
        let mut column = self.label_width.unwrap_or_default();
        // Reuse the original vector. An explicit column can let GPUI perform
        // all wrapping in the host layout, without a separate root canvas.
        let sizes = if self.label_width.is_none() {
            rows.iter_mut()
                .map(|row| {
                    let natural = row.label.layout_as_root(
                        size(AvailableSpace::MaxContent, AvailableSpace::MaxContent),
                        window,
                        cx,
                    );
                    column = column.max(natural.width);
                    natural
                })
                .collect::<Vec<_>>()
        } else {
            Vec::new()
        };
        let mut previous_text = false;
        for (index, row) in rows.into_iter().enumerate() {
            let mut slot = div()
                .flex()
                .flex_none()
                .w(column)
                .when(!self.rtl, |d| d.justify_end())
                .when(!self.rtl && self.label_width.is_some(), |d| d.text_right());
            let mut label = row.label;
            if let Some(natural) = sizes.get(index) {
                // Keep the same element, including its hitboxes.
                slot = slot.child(
                    canvas(
                        move |bounds, w, cx| {
                            label.prepaint_at(bounds.origin, w, cx);
                            label
                        },
                        |_, mut label, w, cx| label.paint(w, cx),
                    )
                    .flex_none()
                    .w(natural.width)
                    .h(natural.height),
                );
            } else {
                slot = slot.child(div().min_w_0().max_w_full().child(label));
            }
            let gap = if index == 0 || (previous_text && row.text) {
                0.
            } else {
                8.
            };
            previous_text = row.text;
            let line = div()
                .flex()
                .w_full()
                .gap(px(8.))
                .mt(px(gap))
                .when(self.rtl, |d| d.flex_row_reverse());
            form = form.child(match row.guide {
                Some(delta) => align_baselines(line, slot, row.value, delta),
                None if row.centered => line.items_center().child(slot).child(row.value),
                None => line.items_end().child(slot).child(row.value),
            });
        }
        form
    }
}

/// A labeled settings surface. Its translucent fill accumulates when nested.
#[derive(IntoElement)]
pub struct GlassGroupBox {
    label: Option<AnyElement>,
    body: Div,
    rtl: bool,
}

impl GlassGroupBox {
    pub fn new(label: impl IntoElement) -> Self {
        Self {
            label: Some(label.into_any_element()),
            ..Self::untitled()
        }
    }

    /// Omit both the visible heading and the space reserved below it.
    /// Give each enclosed control its own accessible name.
    pub fn untitled() -> Self {
        Self {
            label: None,
            body: div()
                .flex()
                .flex_col()
                .gap(px(8.))
                .w_full()
                .p(px(5.))
                .rounded(px(12.)),
            rtl: false,
        }
    }

    pub fn mirrored(mut self) -> Self {
        self.rtl = !self.rtl;
        self
    }
}

impl ParentElement for GlassGroupBox {
    fn extend(&mut self, children: impl IntoIterator<Item = AnyElement>) {
        self.body.extend(children);
    }
}

impl RenderOnce for GlassGroupBox {
    fn render(self, w: &mut Window, _: &mut App) -> impl IntoElement {
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        div()
            .flex()
            .flex_col()
            .w_full()
            .gap(px(3.))
            .when_some(self.label, |container, title| {
                container.child(
                    crate::GlassTextStyle::SUBHEADLINE
                        .metrics(div())
                        .flex()
                        .w_full()
                        .px(px(10.))
                        .when(self.rtl, |d| d.justify_end())
                        .child(div().min_w_0().max_w_full().child(title)),
                )
            })
            .child(self.body.bg(if dark {
                hsla(0., 0., 1., 0.03)
            } else {
                hsla(0., 0., 0., 0.028)
            }))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn column_guides_shift_only_the_shallower_side_and_can_be_cleared() {
        let pair = GlassLabeledContent::new(div(), div())
            .centered()
            .first_baseline(px(13.), px(17.));
        assert_eq!(pair.guide, Some(px(4.)));
        assert!(!pair.centered);
        let pair = pair.first_baseline(px(22.), px(17.));
        assert_eq!(pair.guide, Some(px(-5.)));
        assert_eq!(pair.centered().guide, None);
    }

    #[test]
    #[should_panic]
    fn invalid_label_column_fails_before_layout() {
        let _ = GlassForm::columns().label_width(px(f32::INFINITY));
    }

    #[test]
    #[should_panic]
    fn invalid_guide_fails_before_layout() {
        let _ = GlassLabeledContent::new(div(), div()).first_baseline(px(-1.), px(9.));
    }
}

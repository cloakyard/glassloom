//! Settings layouts. The host supplies each control and owns its state.
mod grouped;
pub(crate) use grouped::scroll::measure_editor;
pub use grouped::{GlassFormSection, GlassGroupedForm};

use gpui::{
    AnyElement, App, AvailableSpace, Div, SharedString, Window, WindowAppearance, canvas, div,
    prelude::*, px, rgba, size,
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
}

impl GlassLabeledContent {
    pub fn new(label: impl IntoElement, value: impl IntoElement) -> Self {
        Self {
            label: label.into_any_element(),
            value: value.into_any_element(),
            rtl: false,
            text: false,
            centered: false,
        }
    }

    /// Adjacent read-only text rows share a continuous line rhythm.
    pub fn text(label: impl Into<SharedString>, value: impl Into<SharedString>) -> Self {
        let mut row = Self::new(label.into(), value.into());
        row.text = true;
        row
    }

    /// Center a label beside a taller control such as a switch.
    pub fn centered(mut self) -> Self {
        self.centered = true;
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
        div()
            .flex()
            .items_center()
            .justify_center()
            .gap(px(8.))
            .when(self.rtl, |d| d.flex_row_reverse())
            .child(self.label)
            .child(self.value)
    }
}

/// A leading-aligned, two-column settings form. Labels use their intrinsic
/// widths. Give the form enough space for its widest label and widest control.
#[derive(Default, IntoElement)]
pub struct GlassForm {
    rows: Vec<GlassLabeledContent>,
    rtl: bool,
}

impl GlassForm {
    pub fn columns() -> Self {
        Self::default()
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
        let mut column = px(0.);
        let rows = self
            .rows
            .into_iter()
            .map(|mut row| {
                let natural = row.label.layout_as_root(
                    size(AvailableSpace::MaxContent, AvailableSpace::MaxContent),
                    window,
                    cx,
                );
                column = column.max(natural.width);
                (row, natural)
            })
            .collect::<Vec<_>>();
        let mut form = div().flex().flex_col().w_full();
        let mut previous_text = false;
        for (index, (row, natural)) in rows.into_iter().enumerate() {
            // Reuse the measured element, including its hitboxes, instead of
            // mounting a second copy just to discover the intrinsic size.
            let mut label = row.label;
            let measured = canvas(
                move |bounds, w, cx| {
                    label.prepaint_at(bounds.origin, w, cx);
                    label
                },
                |_, mut label, w, cx| label.paint(w, cx),
            )
            .flex_none()
            .w(natural.width)
            .h(natural.height);
            let slot = div()
                .flex()
                .flex_none()
                .w(column)
                .when(!self.rtl, |d| d.justify_end())
                .child(measured);
            let gap = if index == 0 || (previous_text && row.text) {
                0.
            } else {
                8.
            };
            previous_text = row.text;
            form = form.child(
                div()
                    .flex()
                    .w_full()
                    .gap(px(8.))
                    .mt(px(gap))
                    .when(self.rtl, |d| d.flex_row_reverse())
                    .map(|d| {
                        if row.centered {
                            d.items_center()
                        } else {
                            d.items_end()
                        }
                    })
                    .child(slot)
                    .child(row.value),
            );
        }
        form
    }
}

/// A labeled settings surface. Its translucent fill accumulates when nested.
#[derive(IntoElement)]
pub struct GlassGroupBox {
    label: AnyElement,
    body: Div,
    rtl: bool,
}

impl GlassGroupBox {
    pub fn new(label: impl IntoElement) -> Self {
        Self {
            label: label.into_any_element(),
            body: div()
                .flex()
                .flex_col()
                .gap(px(8.))
                .w_full()
                .p(px(5.))
                .rounded(px(11.)),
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
        let label = div()
            .flex()
            .w_full()
            .px(px(10.))
            .text_size(px(11.))
            .line_height(px(13.))
            .when(self.rtl, |d| d.justify_end())
            .child(self.label);
        div()
            .flex()
            .flex_col()
            .w_full()
            .gap(px(3.))
            .child(label)
            .child(
                self.body
                    .bg(rgba(if dark { 0xffffff07 } else { 0x00000008 })),
            )
    }
}

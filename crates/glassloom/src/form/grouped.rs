//! Grouped forms let GPUI decide line breaks at the actual container width.
//! No extra layout pass or duplicate interactive elements are needed.
pub(super) mod scroll;

use super::{GlassForm, GlassLabeledContent};
use crate::{GlassMaterialSurface, GlassScrollReader, GlassScrollView};
use gpui::{
    AnyElement, App, Div, ElementId, Pixels, Size, Window, WindowAppearance, div, prelude::*, px,
    rgba,
};

impl GlassForm {
    /// A list of rounded settings sections with adaptive label and value rows.
    pub fn grouped() -> GlassGroupedForm {
        GlassGroupedForm::default()
    }
}

/// A titled group of settings. Add stacked rows for full-width controls.
pub struct GlassFormSection {
    title: AnyElement,
    footer: Option<AnyElement>,
    rows: Vec<Row>,
}

enum Row {
    Adaptive(GlassLabeledContent),
    Inline(GlassLabeledContent),
    Stacked(GlassLabeledContent),
}

impl GlassFormSection {
    pub fn new(title: impl IntoElement) -> Self {
        Self {
            title: title.into_any_element(),
            footer: None,
            rows: Vec::new(),
        }
    }

    /// Add a note below the group, outside the material and the control hit areas.
    pub fn footer(mut self, note: impl IntoElement) -> Self {
        self.footer = Some(note.into_any_element());
        self
    }

    /// Place the value at the trailing edge. If both items cannot fit,
    /// the value moves to its own line and the label can wrap.
    pub fn row(mut self, row: GlassLabeledContent) -> Self {
        self.rows.push(Row::Adaptive(row));
        self
    }

    pub fn rows(mut self, rows: impl IntoIterator<Item = GlassLabeledContent>) -> Self {
        self.rows.extend(rows.into_iter().map(Row::Adaptive));
        self
    }

    /// Reserve the control's intrinsic width and wrap the label beside it.
    /// Use for a compact switch or stepper that must remain inline.
    pub fn inline(mut self, row: GlassLabeledContent) -> Self {
        self.rows.push(Row::Inline(row));
        self
    }

    /// Put the value below its label and offer it the entire content width.
    pub fn stacked(mut self, row: GlassLabeledContent) -> Self {
        self.rows.push(Row::Stacked(row));
        self
    }
}

impl Row {
    fn view(self, rtl: bool) -> Div {
        let frame = div().flex().w_full().min_w_0().py(px(10.)).gap(px(8.));
        let label = |element| {
            div()
                .min_w_0()
                .max_w_full()
                .when(rtl, |d| d.text_right())
                .child(element)
        };
        match self {
            Self::Inline(row) => frame
                .when(row.centered, |d| d.items_center())
                .when(rtl, |d| d.flex_row_reverse())
                .child(label(row.label).flex_1())
                .child(div().flex_none().child(row.value)),
            Self::Adaptive(row) => frame
                .when(row.centered, |d| d.items_center())
                .flex_wrap()
                .when(rtl, |d| d.flex_row_reverse())
                .child(label(row.label))
                .child(
                    div()
                        .flex()
                        .flex_auto()
                        .min_w_0()
                        .max_w_full()
                        .when(!rtl, |d| d.justify_end().text_right())
                        .child(row.value),
                ),
            Self::Stacked(row) => frame
                .flex_col()
                .child(label(row.label).w_full())
                .child(row.value),
        }
    }
}

/// A grouped settings form. The host owns the control state.
/// Grouping and direction never reorder the children in the focus chain.
#[derive(Default, IntoElement)]
pub struct GlassGroupedForm {
    sections: Vec<GlassFormSection>,
    rtl: bool,
    material: Option<GlassMaterialSurface>,
    scroll: Option<GlassScrollReader>,
}

impl GlassGroupedForm {
    pub fn section(mut self, section: GlassFormSection) -> Self {
        self.sections.push(section);
        self
    }

    /// Apply a standard material to each section body. Headers and footers
    /// continue to use the surrounding window's ink.
    pub fn material(mut self, surface: GlassMaterialSurface) -> Self {
        self.material = Some(surface);
        self
    }

    /// Constrain the form to a vertical viewport. Keep a reader and a stable
    /// ID per form. All controls stay mounted for keyboard navigation. Moving
    /// focus or reflowing a row brings its control into view. Wheel and page
    /// scrolling otherwise leave focus and the chosen scroll position alone.
    /// Index jumps are only available for fixed-cell collections.
    pub fn scrollable(
        mut self,
        id: impl Into<ElementId>,
        reader: &GlassScrollReader,
        viewport: Size<Pixels>,
    ) -> impl IntoElement {
        self.scroll = Some(reader.clone());
        GlassScrollView::vertical(id, reader, viewport.height).content(viewport.width, self)
    }

    /// Place labels on the right and values on the left.
    pub fn mirrored(mut self) -> Self {
        self.rtl = !self.rtl;
        self
    }
}

impl RenderOnce for GlassGroupedForm {
    fn render(self, window: &mut Window, cx: &mut App) -> impl IntoElement {
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        // SwiftUI grouped forms inset each section by 20 pt, then inset
        // its content another 10 pt. Header and footer follow the inner edge.
        let mut form = div().flex().flex_col().w_full().p(px(20.)).gap(px(30.));
        let mut tracking = self
            .scroll
            .map(|reader| scroll::Rows::new(reader, window, cx));
        let caption = |text| {
            div()
                .w_full()
                .px(px(10.))
                .text_size(px(13.))
                .line_height(px(16.))
                .when(self.rtl, |d| d.text_right())
                .child(text)
        };
        for section in self.sections {
            if section.rows.is_empty() {
                continue;
            }
            let mut body = div().relative().flex().flex_col().w_full().px(px(10.));
            let separator = if let Some(surface) = self.material {
                let ink = surface.foreground(window).primary;
                body = body.text_color(ink).child(surface);
                gpui::Rgba { a: 0.12, ..ink }
            } else {
                body = body
                    .rounded(px(11.))
                    .bg(rgba(if dark { 0xffffff0c } else { 0x00000008 }));
                rgba(if dark { 0xffffff20 } else { 0x00000018 })
            };
            for (index, row) in section.rows.into_iter().enumerate() {
                if index != 0 {
                    body = body.child(div().h(px(1.)).w_full().bg(separator));
                }
                let row = row.view(self.rtl);
                body = body.child(match &mut tracking {
                    Some(rows) => rows.track(row, cx),
                    None => row,
                });
            }
            let mut group = div()
                .flex()
                .flex_col()
                .w_full()
                .gap(px(10.))
                .child(caption(section.title).font_weight(gpui::FontWeight::SEMIBOLD))
                .child(body);
            if let Some(note) = section.footer {
                group = group.child(
                    caption(note)
                        .text_size(px(11.))
                        .line_height(px(14.))
                        .opacity(0.65),
                );
            }
            form = form.child(group);
        }
        match tracking {
            Some(rows) => rows.attach(form.flex_none(), window),
            None => form,
        }
    }
}

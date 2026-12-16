use glassloom::{
    GlassSplitView,
    gpui::{Div, Window, WindowAppearance, div, prelude::*, px, rgb},
};

pub fn study(w: &Window) -> Div {
    let dark = matches!(
        w.appearance(),
        WindowAppearance::Dark | WindowAppearance::VibrantDark
    );
    let pane = |color| div().size_full().bg(rgb(color));
    div()
        .size_full()
        .flex()
        .flex_col()
        .gap(px(24.))
        .items_center()
        .pt(px(16.))
        .bg(rgb(if dark { 0x1e1e1e } else { 0xffffff }))
        .child(
            div().w(px(400.)).h(px(88.)).child(
                GlassSplitView::horizontal("columns", pane(0x2675c7), pane(0xe86440))
                    .minimums(px(88.), px(112.))
                    .label("Column width")
                    .on_resize(|width, _, _| println!("column {}", f32::from(width))),
            ),
        )
        .child(
            div().w(px(400.)).h(px(208.)).child(
                GlassSplitView::vertical("rows", pane(0x1ca680), pane(0x9452c4))
                    .minimums(px(48.), px(64.))
                    .label("Row height")
                    .on_resize(|height, _, _| println!("row {}", f32::from(height))),
            ),
        )
}

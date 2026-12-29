//! Shared with the Metal comparison window. All dimensions are logical points.
use glassloom::{GlassGrid, GlassGridRow, GlassLayoutDirection, GlassTextField};
use gpui::{Axis, Context, Entity, MouseButton, Render, Window, div, prelude::*, px, rgb};
#[derive(Default, Clone, Copy)]
pub(super) struct Tiles {
    pub(super) rtl: bool,
    pub(super) inserted: bool,
    pub(super) mode: usize,
    pub(super) dark: bool,
}

impl Render for Tiles {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let tile = |i: u32| {
            div()
                .bg(rgb(((40 + 20 * i) << 16) + (120 << 8) + 230 - 20 * i))
                .on_mouse_down(MouseButton::Left, move |_, _, _| println!("hit {i}"))
        };
        let mut grid = GlassGrid::intrinsic("colors", 3)
            .spacing(px(12.), px(8.))
            .trailing_column(1)
            .when(self.rtl, |g| g.direction(GlassLayoutDirection::RightToLeft))
            .when(self.mode == 1, |g| g.bottom())
            .row(
                GlassGridRow::new()
                    .baseline(px(36.), tile(0).w(px(80.)).h(px(56.)))
                    .baseline(px(28.), tile(1).w(px(60.)).h(px(44.)))
                    .baseline(
                        px(if self.mode == 0 { 40. } else { 10. }),
                        tile(2).w(px(60.)).h(px(64.)),
                    ),
            )
            .row(
                GlassGridRow::new()
                    .cell(tile(3).w(px(66.)).h(px(60.)))
                    .cell(tile(4).w(px(100.)).h(px(48.)))
                    .unsized_axis(Axis::Vertical, 1, tile(5).w(px(88.)).h_full()),
            );
        if self.inserted {
            grid = grid.row(
                GlassGridRow::new()
                    .cell(tile(6).w(px(116.)).h(px(44.)))
                    .cell(tile(7).w(px(132.)).h(px(44.))),
            );
        }
        // Keep system window corners and the border outside the comparison.
        div().size_full().relative().child(
            div()
                .absolute()
                .left(px(40.))
                .top(px(34.))
                .w(px(440.))
                .h(px(312.))
                .bg(rgb(if self.dark { 0x1e1e1e } else { 0xffffff }))
                .child(
                    grid.row(GlassGridRow::new().unsized_axis(
                        Axis::Horizontal,
                        3,
                        tile(8).w_full().h(px(2.)),
                    ))
                    .row(
                        GlassGridRow::new()
                            .unsized_axis(Axis::Horizontal, 2, tile(9).w_full().h(px(44.)))
                            .cell(tile(10).w(px(56.)).h(px(44.))),
                    ),
                ),
        )
    }
}

pub(super) struct Fields(Entity<GlassTextField>, Entity<GlassTextField>);
impl Fields {
    pub(super) fn new(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let mut field = |key| {
            let editor = cx.new(|cx| GlassTextField::new(key, w, cx).height(px(24.)));
            cx.observe(&editor, |_, _, cx| cx.notify()).detach();
            editor
        };
        Self(field("Enter name"), field("Enter city"))
    }
}

impl Render for Fields {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let row = |key: &'static str, field: &Entity<GlassTextField>| {
            GlassGridRow::new()
                .key(key)
                .cell(div().w(px(80.)).h(px(24.)).child(key))
                .cell(div().w(px(168.)).h(px(24.)).child(field.clone()))
        };
        let mut grid = GlassGrid::intrinsic("address", 2)
            .spacing(px(12.), px(8.))
            .row(row("Name", &self.0));
        if !self.0.read(cx).is_empty() && self.1.read(cx).is_empty() {
            grid = grid.row(
                GlassGridRow::new()
                    .key("hint")
                    .cell(div().w(px(120.)).h(px(40.)).child("Address")),
            );
        }
        div()
            .w(px(440.))
            .h(px(312.))
            .bg(rgb(0xffffff))
            .child(grid.row(row("City", &self.1)))
    }
}

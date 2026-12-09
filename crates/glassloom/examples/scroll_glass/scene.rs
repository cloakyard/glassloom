use glassloom::{
    GlassMaterial, GlassScrollReader, GlassScrollView, GlassSurface,
    gpui::{Div, div, prelude::*, px, rgb},
};

const WIDTHS: &[u16] = &[47, 78, 52, 63, 42, 87, 59, 77, 43, 52];
const HEIGHTS: &[u16] = &[31, 44, 24, 49, 37, 33, 38];
const COLORS: [u32; 10] = [
    0x34538b, 0xdc8d62, 0x408982, 0xf1ce81, 0x84456f, 0x63acc1, 0xb85053, 0x88a85d, 0x645789,
    0xe4bca5,
];

#[derive(Default)]
pub struct ScrollScene {
    horizontal: GlassScrollReader,
    vertical: GlassScrollReader,
}

impl ScrollScene {
    pub fn draw(&self) -> Div {
        let row = WIDTHS.iter().enumerate().fold(
            div().flex().flex_row().flex_none(),
            |row, (i, width)| {
                row.child(
                    div()
                        .flex_none()
                        .w(px(*width as f32))
                        .h(px(176.))
                        .bg(rgb(COLORS[i])),
                )
            },
        );
        let column = HEIGHTS.iter().enumerate().fold(
            div().flex().flex_col().flex_none(),
            |column, (i, height)| {
                column.child(
                    div()
                        .flex_none()
                        .w(px(520.))
                        .h(px(*height as f32))
                        .bg(rgb(COLORS[i])),
                )
            },
        );
        let mut board = div()
            .relative()
            .w(px(520.))
            .h(px(352.))
            .flex()
            .flex_col()
            .child(
                GlassScrollView::horizontal("horizontal", &self.horizontal, px(520.))
                    .content(px(176.), row),
            )
            .child(
                GlassScrollView::vertical("vertical", &self.vertical, px(176.))
                    .content(px(520.), column),
            );
        for top in [56., 232.] {
            for (i, material) in [
                GlassMaterial::Clear,
                GlassMaterial::Regular,
                GlassMaterial::Frosted,
            ]
            .into_iter()
            .enumerate()
            {
                board = board.child(
                    div()
                        .absolute()
                        .left(px(36. + i as f32 * 160.))
                        .top(px(top))
                        .w(px(128.))
                        .h(px(64.))
                        .child(GlassSurface::new(material, px(32.))),
                );
            }
        }
        board
    }
}

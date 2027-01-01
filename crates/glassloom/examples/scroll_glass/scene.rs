use glassloom::{
    GlassMaterial, GlassScrollReader, GlassScrollView, GlassShape, GlassSurface,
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
    outer: GlassScrollReader,
}

impl ScrollScene {
    // Keep this study separate from the short two-axis scroll fixture.
    // Every 352 pt viewport has a unique exposed color column, so readback
    // can recover the scroll offset independently of the GPU lens pixels.
    #[allow(dead_code)] // The native comparison probe also includes this module.
    pub fn lenses(&self, circles: bool) -> Div {
        let mut column = div().flex().flex_col().flex_none();
        for color in COLORS {
            column = column.child(div().flex_none().w(px(520.)).h(px(96.)).bg(rgb(color)));
        }
        let page = GlassScrollView::vertical("shape-scroll", &self.vertical, px(352.))
            .content(px(520.), column);
        let mut board = div().relative().w(px(520.)).h(px(352.)).child(page);
        for (x, material) in [
            (100., GlassMaterial::Clear),
            (260., GlassMaterial::Regular),
            (420., GlassMaterial::Frosted),
        ] {
            // The Windows default-shape test needs the original 76 × 72 pt
            // capsule. Center the circle in a square on the viewport midline.
            let width = if circles { 72. } else { 76. };
            board = board.child(
                div()
                    .absolute()
                    .left(px(x - width / 2.))
                    .top(px(if circles { 140. } else { 136. }))
                    .w(px(width))
                    .h(px(72.))
                    .when_else(
                        circles,
                        |d| d.child(GlassShape::Circle.glass(material)),
                        |d| d.child(GlassSurface::default_shape(material)),
                    ),
            );
        }
        board
    }

    pub fn nested(&self, horizontal_page: bool) -> Div {
        fn bands(lengths: &[u16], vertical: bool, cross: f32) -> Div {
            let stack = div().flex().flex_none();
            let stack = if vertical {
                stack.flex_col()
            } else {
                stack.flex_row()
            };
            lengths
                .iter()
                .enumerate()
                .fold(stack, |stack, (i, &length)| {
                    let length = f32::from(length);
                    let (width, height) = if vertical {
                        (cross, length)
                    } else {
                        (length, cross)
                    };
                    stack.child(
                        div()
                            .flex_none()
                            .w(px(width))
                            .h(px(height))
                            .bg(rgb(COLORS[i])),
                    )
                })
        }
        let column = GlassScrollView::vertical("inner-column", &self.vertical, px(144.))
            .content(px(180.), bands(&[31, 44, 24, 49, 37, 39], true, 180.));
        let rail = GlassScrollView::horizontal("inner-rail", &self.horizontal, px(180.))
            .content(px(144.), bands(&[47, 78, 52, 42, 41], false, 144.));
        let backdrop = if horizontal_page {
            bands(&[51, 83, 68, 95, 72, 73, 79, 59], false, 352.)
        } else {
            bands(&[51, 33, 68, 45, 52, 73, 39, 51], true, 520.)
        };
        let content = backdrop
            .relative()
            .child(div().absolute().left(px(24.)).top(px(104.)).child(column))
            .child(div().absolute().left(px(252.)).top(px(104.)).child(rail));
        let (page, cross) = if horizontal_page {
            (
                GlassScrollView::horizontal("outer-page", &self.outer, px(520.)),
                352.,
            )
        } else {
            (
                GlassScrollView::vertical("outer-page", &self.outer, px(352.)),
                520.,
            )
        };
        let page = page.content(px(cross), content);
        let mut board = div().relative().w(px(520.)).h(px(352.)).child(page);
        for x in [44., 274.] {
            board = board.child(
                div()
                    .absolute()
                    .left(px(x))
                    .top(px(143.))
                    .w(px(112.))
                    .h(px(40.))
                    .child(GlassSurface::new(GlassMaterial::Regular, px(20.))),
            );
        }
        board
    }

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

use glassloom::{
    GlassGrid, GlassGridRow, GlassScrollAnchor, GlassScrollReader, GlassScrollView,
    gpui::{Div, MouseButton, Window, WindowAppearance, div, prelude::*, px, rgb, size},
};

pub const STAGES: [&str; 5] = ["initial", "center", "end", "leading", "restored"];

#[derive(Default)]
pub struct Study {
    pub stage: usize,
    readers: [GlassScrollReader; 4],
}

pub fn color(index: usize) -> u32 {
    let v = (index * 397 % 1331) as u32;
    let channel = |n: u32| 24 + n % 11 * 20;
    (channel(v) << 16) | (channel(v / 11) << 8) | channel(v / 121)
}

fn at(x: f32, y: f32) -> Div {
    div().absolute().left(px(x)).top(px(y))
}

impl Study {
    pub fn advance(&mut self) {
        self.stage = (self.stage + 1) % STAGES.len();
        use GlassScrollAnchor::*;
        let (i, anchor) = match self.stage {
            1 => (61, Center),
            2 => (1249, End),
            3 => (12, Start),
            _ => (0, Start),
        };
        for reader in &self.readers {
            reader.scroll_to(i, anchor);
        }
    }

    pub fn render(&self, window: &Window) -> Div {
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let stage = STAGES[self.stage];
        let mut page = div()
            .size_full()
            .relative()
            .bg(rgb(if dark { 0x292929 } else { 0xf0f0f0 }));
        for ((name, x, y, horizontal, lanes), reader) in [
            ("v", 24., 36., false, 1),
            ("vg", 84., 36., false, 3),
            ("h", 244., 36., true, 1),
            ("hg", 244., 92., true, 3),
        ]
        .into_iter()
        .zip(&self.readers)
        {
            let strip = if horizontal {
                GlassScrollView::horizontal(name, reader, px(256.))
            } else {
                GlassScrollView::vertical(name, reader, px(256.))
            };
            let cells = strip.lanes(lanes).gap(px(8.)).items(
                1250,
                size(px(40.), px(40.)),
                move |i, _, _| {
                    println!("build {stage} {name} {i}");
                    div()
                        .size_full()
                        .bg(rgb(color(i)))
                        .on_mouse_down(MouseButton::Left, move |_, _, _| println!("hit {name} {i}"))
                },
            );
            page = page.child(at(x, y).child(cells));
        }
        let cell = |i| div().w_full().h(px(28.)).bg(rgb(color(i)));
        page.child(
            at(244., 244.).child(
                GlassGrid::new(3)
                    .gap(px(8.))
                    .w(px(256.))
                    .row(
                        GlassGridRow::new()
                            .cell(cell(1))
                            .cell(cell(2))
                            .cell(cell(3)),
                    )
                    .row(GlassGridRow::new().span(2, cell(4)).cell(cell(5))),
            ),
        )
    }
}

use glassloom::{
    GlassGeometryReader, GlassViewThatFits,
    gpui::{Div, MouseButton, Window, WindowAppearance, div, prelude::*, px, rgb, size},
};

pub const STEPS: &str = include_str!("../../../../reference/interaction/adaptive.steps");
const BLUE: u32 = 0x2673ff;
const MINT: u32 = 0x1fcc80;
const CORAL: u32 = 0xff4040;

fn rect(x: f32, y: f32, w: f32, h: f32) -> Div {
    div().absolute().left(px(x)).top(px(y)).w(px(w)).h(px(h))
}

fn options(fit: GlassViewThatFits, axis: &'static str) -> GlassViewThatFits {
    let tile = move |name: &'static str, color, width, height| {
        div()
            .w(px(width))
            .h(px(height))
            .bg(rgb(color))
            .on_mouse_down(MouseButton::Left, move |_, _, cx| {
                println!("adaptive hit {axis}-{name}");
                cx.stop_propagation();
            })
    };
    // Mix declared and intrinsic alternatives. The final tile can overflow.
    fit.fixed(size(px(240.), px(52.)), move || {
        tile("wide", BLUE, 240., 52.)
    })
    .child(tile("medium", MINT, 144., 32.))
    .fixed(size(px(72.), px(20.)), move || {
        tile("small", CORAL, 72., 20.)
    })
}

pub fn study(window: &Window, step: usize) -> Div {
    let mut fields = STEPS.lines().nth(step).unwrap().split_whitespace().skip(1);
    let [w, h, x, y, width] =
        std::array::from_fn(|_| fields.next().unwrap().parse::<f32>().unwrap());
    let dark = matches!(
        window.appearance(),
        WindowAppearance::Dark | WindowAppearance::VibrantDark
    );
    let stage = GlassGeometryReader::new(move |stage| {
        let inner = GlassGeometryReader::new(move |g| {
            let local = g.local();
            let relative = g.relative_to(stage);
            let global = g.frame;
            let width = f32::from(local.size.width);
            div()
                .relative()
                .size_full()
                .bg(rgb(if dark { 0x575757 } else { 0xc2c2c2 }))
                .child(
                    rect(
                        f32::from(local.origin.x) + 12.,
                        f32::from(local.origin.y) + 12.,
                        width / 2.,
                        12.,
                    )
                    .bg(rgb(MINT)),
                )
                .child(
                    rect(relative.origin.y.into(), 32., relative.origin.x.into(), 12.)
                        .bg(rgb(CORAL)),
                )
                .child(
                    rect(
                        (global.origin.y / 4.).into(),
                        52.,
                        global.origin.x.into(),
                        12.,
                    )
                    .bg(rgb(BLUE)),
                )
                .child(
                    rect(
                        12.,
                        f32::from(local.size.height) - 12.,
                        width - 24.,
                        1. / g.scale_factor,
                    )
                    .bg(rgb(0xffffff)),
                )
        });
        div()
            .relative()
            .size_full()
            .bg(rgb(if dark { 0x424242 } else { 0xd6d6d6 }))
            .child(rect(x, y, width, 96.).child(inner))
    });
    div()
        .relative()
        .size_full()
        .bg(rgb(if dark { 0x292929 } else { 0xf0f0f0 }))
        .child(
            rect(292. - w / 2., 46., w, 40.)
                .child(options(GlassViewThatFits::horizontal(), "width")),
        )
        .child(
            rect(104., 156. - h / 2., 96., h)
                .child(options(GlassViewThatFits::vertical(), "height")),
        )
        .child(
            rect(432. - w / 2., 156. - h / 2., w, h)
                .child(options(GlassViewThatFits::both(), "both")),
        )
        .child(rect(32., 208., 520., 132.).child(stage))
}

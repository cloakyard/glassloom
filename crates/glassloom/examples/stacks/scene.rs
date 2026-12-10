use glassloom::{
    GlassLayers, GlassMaterial, GlassStack, GlassSurface,
    gpui::{Div, Window, WindowAppearance, div, prelude::*, px, rgb},
};

fn tile(color: u32, w: f32, h: f32) -> Div {
    div().flex_none().w(px(w)).h(px(h)).bg(rgb(color))
}

fn target(name: &'static str, color: u32, w: f32, h: f32) -> Div {
    tile(color, w, h).on_mouse_down(glassloom::gpui::MouseButton::Left, move |_, _, cx| {
        println!("stack hit {name}");
        cx.stop_propagation();
    })
}

fn frame(x: f32, y: f32, w: f32, h: f32) -> Div {
    div()
        .absolute()
        .left(px(x))
        .top(px(y))
        .w(px(w))
        .h(px(h))
        .flex()
        .items_center()
        .justify_center()
}

pub fn study(window: &Window, compact: bool) -> Div {
    let dark = matches!(
        window.appearance(),
        WindowAppearance::Dark | WindowAppearance::VibrantDark
    );
    let (coral, mint, blue) = (0xff4040, 0x1fcc80, 0x2673ff);
    let row = GlassStack::horizontal()
        .w_full()
        .gap(px(8.))
        .when(compact, |row| row.flex_row_reverse())
        .child(tile(coral, 36., 16.))
        .spacer(px(12.))
        .child(tile(mint, 28., 28.))
        .spacer(px(24.))
        .child(tile(blue, 40., 20.));
    let aligned = GlassStack::horizontal()
        .gap(px(10.))
        .map(|row| {
            if compact {
                row.items_start()
            } else {
                row.items_end()
            }
        })
        .child(tile(blue, 24., 16.))
        .child(tile(coral, 40., 32.))
        .child(tile(mint, 32., 24.));
    let separated = GlassStack::horizontal()
        .gap(px(10.))
        .h_full()
        .child(tile(coral, 28., 24.))
        .divider()
        .child(tile(blue, 28., 24.));
    let column = GlassStack::vertical()
        .gap(px(6.))
        .size_full()
        .map(|col| {
            if compact {
                col.items_start()
            } else {
                col.items_end()
            }
        })
        .child(tile(mint, 24., 20.))
        .spacer(px(8.))
        .child(tile(coral, 44., 16.))
        .divider()
        .child(tile(blue, 32., 18.));
    let layers = GlassLayers::new()
        .size_full()
        .child(GlassSurface::new(GlassMaterial::Regular, px(20.)))
        .child(
            GlassStack::vertical()
                .gap(px(0.))
                .w(px(416.))
                .h_full()
                .spacer(px(0.))
                .divider()
                .spacer(px(0.)),
        )
        .child(
            GlassLayers::new()
                .w(px(80.))
                .h(px(72.))
                .overflow_hidden()
                .child(target("coral", coral, 104., 32.))
                .child(target("blue", blue, 44., 88.))
                .child(target("mint", mint, 20., 20.)),
        );
    div()
        .relative()
        .size_full()
        .bg(rgb(if dark { 0x292929 } else { 0xf0f0f0 }))
        .child(frame(24., 32., if compact { 172. } else { 320. }, 32.).child(row))
        .child(frame(24., 80., 320., 40.).child(aligned))
        .child(frame(24., 138., 320., 40.).child(separated))
        .child(frame(384., 32., 112., 146.).child(column))
        .child(frame(0., 196., 520., 156.).bg(rgb(0x1f5c75)))
        .child(frame(24., 212., 472., 116.).child(layers))
}

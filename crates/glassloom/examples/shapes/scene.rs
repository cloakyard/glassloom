use glassloom::{
    GlassMaterial, GlassShape, GlassSurface,
    gpui::{
        Bounds, Div, MouseButton, Window, WindowAppearance, div, point, prelude::*, px, rgb, size,
    },
};

// Independent test colors for fixed radii, a near-square default and solid corners.
fn curves(continuous: bool) -> Div {
    let mut board = div().relative().size_full();
    for (i, (left, width, color)) in [
        (0., 180., 0x666666),
        (180., 160., 0x923274),
        (340., 180., 0xe29d2d),
    ]
    .into_iter()
    .enumerate()
    {
        board = board.child(
            div()
                .absolute()
                .left(px(left))
                .top_0()
                .w(px(width))
                .h_full()
                .bg(rgb(color)),
        );
        let lens = |r| GlassSurface::new(GlassMaterial::Regular, px(r)).continuous_corners(true);
        for (y, w, h, surface) in [
            (64., 128., 64., lens(16.)),
            (
                172.,
                76.,
                72.,
                GlassSurface::default_shape(GlassMaterial::Regular),
            ),
            (288., 128., 64., lens([16., 24., 32.][i]).opaque(true)),
        ] {
            board = board.child(
                div()
                    .absolute()
                    .left(px(100. + 160. * i as f32 - w / 2.))
                    .top(px(y - h / 2.))
                    .w(px(w))
                    .h(px(h))
                    .child(surface.continuous_corners(continuous)),
            );
        }
    }
    board
}

pub fn study(window: &Window, state: usize) -> Div {
    if state >= 3 {
        return curves(state == 3);
    }
    let dark = matches!(
        window.appearance(),
        WindowAppearance::Dark | WindowAppearance::VibrantDark
    );
    let tall = state == 1;
    let (w, h) = if tall { (64., 88.) } else { (128., 64.) };
    let uneven = GlassShape::UnevenRoundedRectangle {
        top_left: px(30.),
        top_right: px(4.),
        bottom_right: px(14.),
        bottom_left: px(0.),
    };
    let (coral, mint, blue) = (0xff4040, 0x1fcc80, 0x2673ff);
    let tiles = [
        ("rectangle", GlassShape::Rectangle, coral),
        ("rounded", GlassShape::RoundedRectangle(px(22.)), mint),
        (
            "uneven",
            if tall { uneven.mirrored() } else { uneven },
            blue,
        ),
        ("circle", GlassShape::Circle, blue),
        ("ellipse", GlassShape::Ellipse, coral),
        ("capsule", GlassShape::Capsule, mint),
    ];
    let frame = move |i: usize| {
        Bounds::centered_at(
            point(
                px(100. + 160. * (i % 3) as f32),
                px([64., 164., 288.][i / 3]),
            ),
            size(px(w), px(h)),
        )
    };
    let cell = |i| {
        let b = frame(i);
        div()
            .absolute()
            .left(b.origin.x)
            .top(b.origin.y)
            .w(b.size.width)
            .h(b.size.height)
    };
    let mut board = div()
        .relative()
        .size_full()
        .bg(rgb(if dark { 0x292929 } else { 0xf0f0f0 }));
    for (i, (_, shape, color)) in tiles.iter().copied().enumerate() {
        let canvas = if state == 2 {
            shape.stroke_border(rgb(color), px(4.))
        } else {
            shape.fill(rgb(color))
        };
        board = board.child(cell(i).child(canvas));
    }
    board
        .child(
            div()
                .absolute()
                .top(px(224.))
                .left_0()
                .w_full()
                .h(px(128.))
                .bg(rgb(0x1f5c75)),
        )
        .child(cell(6).child(GlassSurface::default_shape(GlassMaterial::Regular)))
        .child(cell(7).child(GlassShape::Capsule.glass(GlassMaterial::Regular).unwrap()))
        .child(cell(8).child(GlassShape::Circle.glass(GlassMaterial::Regular).unwrap()))
        .on_mouse_down(MouseButton::Left, move |e, _, _| {
            // The study fills the content viewport, whose origin is (0, 0).
            let hit = tiles
                .iter()
                .enumerate()
                .find(|(i, (_, shape, _))| shape.contains(frame(*i), e.position))
                .map_or("background", |(_, (name, _, _))| *name);
            println!("shape hit {hit}");
        })
}

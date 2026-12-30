use glassloom::{
    GlassCalibration, GlassMaterial, GlassShape, GlassSurface,
    gpui::{
        Bounds, Div, MouseButton, Window, WindowAppearance, canvas, div, point, prelude::*, px,
        rgb, size,
    },
};

// Independent test colors for fixed radii, a near-square default and solid corners.
pub const SHIFTS: [i32; 6] = [-40, -20, 0, 20, 40, -40];
pub const STATES: usize = 5 + 2 * SHIFTS.len();

pub fn motion(step: usize) -> Div {
    curves(true, Some(SHIFTS[step]), true, None)
}

pub const FRACTIONAL_STATES: usize = 33;

/// Move the default lens itself, keeping the stepped artwork and clipping fixed.
pub fn fractional(step: usize, first_axis: usize, horizontal_split: bool) -> Div {
    let quarter = match step {
        0..=8 => step as i32,
        9..=24 => 16 - step as i32,
        _ => step as i32 - 32,
    };
    let offset = quarter as f32 / 4.;
    curves(
        true,
        Some(0),
        true,
        Some((offset, first_axis, horizontal_split)),
    )
    // A unique client pixel identifies the presented step even on the return leg.
    .child(
        div()
            .absolute()
            .left(px(8.))
            .top(px(240.))
            .size(px(12.))
            .bg(rgb(0x4000c0 | ((step as u32 * 6 + 16) << 8))),
    )
}

fn curves(
    continuous: bool,
    shift: Option<i32>,
    clipped: bool,
    offset: Option<(f32, usize, bool)>,
) -> Div {
    let mut board = div().relative().size_full();
    for (i, (left, width, color)) in [
        (0., 180., 0x666666),
        (180., 160., 0x923274),
        (340., 180., 0xe29d2d),
    ]
    .into_iter()
    .enumerate()
    {
        let block = |x, y, w, h, color| {
            div()
                .absolute()
                .left(px(x))
                .top(px(y))
                .w(px(w))
                .h(px(h))
                .bg(rgb(color))
        };
        if let Some(dx) = shift {
            let split = 100. + 160. * i as f32 + dx as f32;
            let (a, b) = [
                (0x2c2c2c, 0xb2b2b2),
                (0x923274, 0xe29d2d),
                (0x1f5c75, 0xe9dfcf),
            ][i];
            board = if matches!(offset, Some((_, _, true))) {
                board
                    .child(block(left, 0., width, 172., a))
                    .child(block(left, 172., width, 52., b))
            } else {
                board
                    .child(block(left, 0., split - left, 224., a))
                    .child(block(split, 0., left + width - split, 224., b))
            };
            board = board.child(block(
                left,
                224.,
                width,
                128.,
                [0x303030, 0x999999, 0xe5e5e5][i],
            ));
        } else {
            board = board.child(block(left, 0., width, 352., color));
        }
    }
    for i in 0..3 {
        let lens = |r| GlassSurface::new(GlassMaterial::Regular, px(r)).continuous_corners(true);
        for (y, w, h, surface) in [
            (64., 128., 64., lens(16.)),
            (
                172.,
                76.,
                72.,
                GlassSurface::default_shape(GlassMaterial::Regular),
            ),
            (
                288.,
                128.,
                64.,
                lens([16., 24., 32.][i]).opaque(shift.is_none()),
            ),
        ] {
            let surface = surface.continuous_corners(continuous);
            if y == 172.
                && let Some((delta, first_axis, _)) = offset
            {
                // A layout box rounds the origin to a device pixel. Give the
                // renderer the actual subpixel bounds used by a moving lens.
                let axis = (i + first_axis) % 3;
                let dx = if axis == 1 { 0. } else { delta };
                let dy = if axis == 0 { 0. } else { delta };
                let origin = point(
                    px(100. + 160. * i as f32 - w / 2. + dx),
                    px(y - h / 2. + dy),
                );
                board = board.child(
                    canvas(
                        |_, _, _| (),
                        move |b, _, window, cx| {
                            let frame = Bounds::new(b.origin + origin, size(px(w), px(h)));
                            let profile = GlassCalibration::for_window(window, cx);
                            surface.paint_with_calibration(frame, window, &profile);
                        },
                    )
                    .absolute()
                    .size_full(),
                );
                continue;
            }
            if clipped && y == 64. {
                // Clip the trailing 24 points while preserving the full lens geometry.
                board = board.child(
                    div()
                        .absolute()
                        .left(px(100. + 160. * i as f32 - w / 2.))
                        .top(px(y - h / 2.))
                        .w(px(w - 24.))
                        .h(px(h))
                        .overflow_hidden()
                        .child(div().w(px(w)).h(px(h)).flex_none().child(surface)),
                );
                continue;
            }
            board = board.child(
                div()
                    .absolute()
                    .left(px(100. + 160. * i as f32 - w / 2.))
                    .top(px(y - h / 2.))
                    .w(px(w))
                    .h(px(h))
                    .child(surface),
            );
        }
    }
    if clipped {
        // A later opaque sibling crosses both the lens and its clipped edge.
        for x in [100., 260., 420.] {
            board = board.child(
                div()
                    .absolute()
                    .left(px(x - 48.))
                    .top(px(72.))
                    .w(px(112.))
                    .h(px(4.))
                    .bg(rgb(0x31915d)),
            );
        }
    }
    board
}

pub fn study(window: &Window, state: usize) -> Div {
    if state >= 5 {
        let step = state - 5;
        return curves(
            step < SHIFTS.len(),
            Some(SHIFTS[step % SHIFTS.len()]),
            false,
            None,
        );
    }
    if state >= 3 {
        return curves(state == 3, None, false, None);
    }
    let dark = matches!(
        window.appearance(),
        WindowAppearance::Dark | WindowAppearance::VibrantDark
    );
    tiles(state, dark)
}

/// Reuse the shape board on a controlled light or dark backdrop.
/// This changes the top six tiles only, leaving system appearance alone.
pub fn tiles(state: usize, dark: bool) -> Div {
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
        .child(cell(7).child(GlassShape::Capsule.glass(GlassMaterial::Regular)))
        .child(cell(8).child(GlassShape::Circle.glass(GlassMaterial::Regular)))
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

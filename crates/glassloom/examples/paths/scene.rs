use glassloom::{
    GlassCanvas, GlassContainerShape, GlassGeometryReader, GlassPath,
    gpui::{
        Bounds, Div, FillRule, MouseButton, Pixels, Point, Window, WindowAppearance, div, point,
        prelude::*, px, rgb, size,
    },
};

pub const STATES: [&str; 4] = ["standard", "offset", "reversed", "restored"];
const BLUE: u32 = 0x2673ff;
const MINT: u32 = 0x1fcc80;
const CORAL: u32 = 0xff4040;

fn p(x: f32, y: f32) -> Point<Pixels> {
    point(px(x), px(y))
}
fn rect(x: f32, y: f32, w: f32, h: f32) -> Bounds<Pixels> {
    Bounds::new(p(x, y), size(px(w), px(h)))
}

fn panel(index: usize, radius: f32, inset: f32, inner: f32) -> impl IntoElement {
    GlassGeometryReader::new(move |g| {
        let shape = GlassContainerShape::new(g, px(radius));
        let content = div()
            .size_full()
            .rounded(px(radius))
            .bg(rgb(BLUE))
            .p(px(inset));
        match index {
            0 => content.child(shape.relative(rgb(MINT))),
            1 => content.child(shape.concentric(rgb(MINT))),
            _ => content.child(GlassGeometryReader::new(move |g| {
                let nested = GlassContainerShape::new(g, px(26.));
                div()
                    .size_full()
                    .rounded(px(26.))
                    .bg(rgb(MINT))
                    .p(px(inner))
                    .child(nested.relative(rgb(CORAL)))
            })),
        }
    })
}

fn target(even: bool, reversed: bool) -> impl IntoElement {
    let mut path = GlassPath::new();
    path.move_to(p(12., 68.));
    path.cubic_to(p(12., 0.), p(148., 0.), p(148., 68.));
    path.quad_to(p(142., 120.), p(80., 120.));
    path.quad_to(p(18., 120.), p(12., 68.));
    path.close();
    let (a, b) = if reversed { (106., 54.) } else { (54., 106.) };
    path.move_to(p(a, 46.));
    path.line_to(p(b, 46.));
    path.line_to(p(b, 90.));
    path.line_to(p(a, 90.));
    path.close();
    let (name, color, rule) = if even {
        ("even", MINT, FillRule::EvenOdd)
    } else {
        ("winding", BLUE, FillRule::NonZero)
    };
    GlassGeometryReader::new(move |g| {
        let painted = path.clone();
        div()
            .size_full()
            .child(GlassCanvas::new(move |draw, _| {
                draw.fill(&painted, rgb(color), rule)
            }))
            .on_mouse_down(MouseButton::Left, move |event, _, cx| {
                let inside = path.contains(event.position - g.frame.origin, rule);
                println!(
                    "path hit {name}-{}",
                    if inside { "inside" } else { "outside" }
                );
                cx.stop_propagation();
            })
    })
}

pub fn panels(w: &Window, state: usize) -> Div {
    let shifted = STATES[state] == "offset";
    let reversed = STATES[state] == "reversed";
    let (radius, inset, inner) = if shifted {
        (48., 18., 14.)
    } else if reversed {
        (20., 24., 6.)
    } else {
        (38., 8., 6.)
    };
    let frame = |x, y, h| div().absolute().left(px(x)).top(px(y)).w(px(160.)).h(px(h));
    let dark = matches!(
        w.appearance(),
        WindowAppearance::Dark | WindowAppearance::VibrantDark
    );
    div()
        .relative()
        .size_full()
        .bg(rgb(if dark { 0x292929 } else { 0xf0f0f0 }))
        .children(
            [24., 200., 376.]
                .into_iter()
                .enumerate()
                .map(|(index, x)| frame(x, 40., 128.).child(panel(index, radius, inset, inner))),
        )
}

pub fn study(w: &Window, state: usize) -> Div {
    let shifted = STATES[state] == "offset";
    let reversed = STATES[state] == "reversed";
    let drawing = GlassCanvas::new(move |draw, _| {
        let a = GlassPath::rect(rect(8., 14., 96., 72.));
        let b = GlassPath::rect(rect(50., 48., 102., 78.));
        draw.clipped(rect(22., 22., 116., 90.), |clip| {
            clip.translated(if shifted { p(24., -16.) } else { p(-6., 4.) }, |layer| {
                if !reversed {
                    layer.fill(&a, rgb(BLUE), FillRule::NonZero);
                }
                layer.fill(&b, rgb(MINT), FillRule::NonZero);
                if reversed {
                    layer.fill(&a, rgb(BLUE), FillRule::NonZero);
                }
            });
        });
        let mut curve = GlassPath::new();
        curve.move_to(p(6., 112.));
        curve.cubic_to(p(48., 4.), p(102., 132.), p(154., 26.));
        draw.stroke(&curve, rgb(CORAL), px(if reversed { 12. } else { 6. }));
    });
    let frame = |x, y, h| div().absolute().left(px(x)).top(px(y)).w(px(160.)).h(px(h));
    panels(w, state)
        .child(frame(24., 192., 136.).child(target(false, reversed)))
        .child(frame(200., 192., 136.).child(target(true, reversed)))
        .child(frame(376., 192., 136.).child(drawing))
}

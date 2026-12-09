use glassloom::{
    GlassColor, GlassImage, GlassSurface,
    gpui::{App, Div, Window, WindowAppearance, div, point, prelude::*, px, rgb},
};

pub const STATES: [&str; 6] = ["center", "start", "end", "overflow", "glass", "restored"];
pub const GLASS: usize = 4;

pub struct Artwork {
    original: GlassImage,
    retina: GlassImage,
    templates: [[GlassImage; 2]; 2],
}

impl Artwork {
    pub fn new(cx: &mut App) -> Self {
        let bytes = include_bytes!("coast.rgba");
        let original = GlassImage::from_rgba8(64, 40, 1., bytes.to_vec(), cx).unwrap();
        let retina = GlassImage::from_rgba8(64, 40, 2., bytes.to_vec(), cx).unwrap();
        let templates = [0x8946bd, 0xf0b559].map(|hex| {
            let mut ink = rgb(hex);
            let opaque = original.tinted(ink, cx);
            ink.a = 0.5;
            [opaque, original.tinted(ink, cx)]
        });
        Self {
            original,
            retina,
            templates,
        }
    }

    pub fn scene(&self, window: &Window, state: usize, strength: f32) -> Div {
        let name = STATES[state];
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let templates = &self.templates[usize::from(dark)];
        let anchor = match name {
            "start" => 0.,
            "end" => 1.,
            _ => 0.5,
        };
        let slot = |x, y, width, height, image: GlassImage| {
            let image = image.aligned(point(anchor, anchor));
            let frame = div()
                .absolute()
                .left(px(x))
                .top(px(y))
                .w(px(width))
                .h(px(height))
                .flex()
                .bg(GlassColor::adaptive(0xd7dce4, 0x303847).resolve(window));
            let frame = match name {
                "start" => frame.items_start().justify_start(),
                "end" => frame.items_end().justify_end(),
                _ => frame.items_center().justify_center(),
            };
            frame.child(if name == "overflow" {
                image
            } else {
                image.clipped()
            })
        };
        let panel = slot(384., 268., 152., 64., self.original.clone().resizable()).when(
            name == "glass",
            |tile| {
                tile.child(
                    div()
                        .absolute()
                        .left(px(40.))
                        .top(px(16.))
                        .w(px(72.))
                        .h(px(32.))
                        .child(GlassSurface::default_shape_at_strength(strength)),
                )
            },
        );
        div()
            .relative()
            .size_full()
            .bg(GlassColor::adaptive(0xeef1f8, 0x192336).resolve(window))
            .child(slot(24., 28., 152., 80., self.original.clone()))
            .child(slot(204., 28., 152., 80., self.retina.clone()))
            .child(slot(
                384.,
                28.,
                152.,
                80.,
                self.original.clone().resizable(),
            ))
            .child(slot(
                24.,
                136.,
                152.,
                72.,
                self.original.clone().scaled_to_fit(),
            ))
            .child(slot(
                232.,
                124.,
                96.,
                96.,
                self.original.clone().scaled_to_fill(),
            ))
            .child(slot(
                384.,
                136.,
                152.,
                72.,
                self.original.clone().scaled_to_fill(),
            ))
            .child(slot(24., 268., 152., 64., templates[0].clone().resizable()))
            .child(slot(
                204.,
                268.,
                152.,
                64.,
                templates[1].clone().resizable(),
            ))
            .child(panel)
    }
}

/// Stationary lenses on three independent optical targets. The same 140 × 30
/// source fills each row, so only the lens dimensions vary between rows.
pub struct RefractionChart(GlassImage);

impl RefractionChart {
    pub const STATES: [&'static str; 6] =
        ["bare", "clear", "quarter", "regular", "frosted", "return"];

    pub fn new(cx: &mut App) -> Self {
        let pixels = include_bytes!("refraction.rgba");
        Self(GlassImage::from_rgba8(140, 30, 1., pixels.to_vec(), cx).unwrap())
    }

    pub fn scene(&self, step: usize) -> Div {
        let strength = [None, Some(0.), Some(0.25), Some(0.5), Some(1.), Some(0.)][step];
        let mut chart = div().relative().size_full();
        for (y, width, height) in [(60., 72., 32.), (180., 104., 48.), (300., 140., 64.)] {
            chart = chart.child(
                div()
                    .absolute()
                    .top(px(y - 60.))
                    .w(px(560.))
                    .h(px(120.))
                    .child(self.0.clone().resizable()),
            );
            if let Some(strength) = strength {
                for x in [96., 280., 464.] {
                    chart = chart.child(
                        div()
                            .absolute()
                            .left(px(x - width / 2.))
                            .top(px(y - height / 2.))
                            .w(px(width))
                            .h(px(height))
                            .child(GlassSurface::default_shape_at_strength(strength)),
                    );
                }
            }
        }
        chart
    }
}

//! Identical pairs of live material rows. Only the first row carries ink.
//! The same artwork, travel and masks drive the native capture tools.
use glassloom::{
    GlassMaterialSurface, GlassMaterialThickness,
    gpui::{
        self, Context, FontWeight, Render, RenderImage, Window, WindowAppearance, div, img,
        prelude::*, px, rgb,
    },
};
use std::{fs, path::Path, sync::Arc};

pub type Images = [(&'static str, Arc<RenderImage>); 4];

pub fn load(cx: &gpui::App, source: &Path) -> Images {
    ["coffee", "camera", "rocket", "chelsea"].map(|name| {
        let bytes = fs::read(source.join(format!("{name}.png"))).unwrap();
        let image = gpui::Image::from_bytes(gpui::ImageFormat::Png, bytes)
            .to_image_data(cx.svg_renderer())
            .unwrap();
        (name, image)
    })
}

#[derive(Default)]
pub struct Scene {
    pub name: &'static str,
    pub high: bool,
    pub solid: bool,
    pub n: u32,
    pub dark: bool,
    photo: Option<Arc<RenderImage>>,
    pub offset: f32,
    mask: Option<bool>,
}

impl Scene {
    pub fn frame(n: u32, images: &Images) -> Self {
        let step = n.saturating_sub(2);
        let stamp = step + 1;
        let dark = step >= 64;
        let (name, high, solid) = [
            ("coffee", false, false),
            ("split", false, false),
            ("camera", true, false),
            ("camera", false, false),
            ("rocket", false, true),
            ("rocket", false, false),
            ("chelsea", true, true),
            ("chelsea", false, false),
        ][(step / 8 % 8) as usize];
        let photo = images
            .iter()
            .find(|(key, _)| *key == name)
            .map(|(_, image)| image.clone());
        let phase = stamp as f64 * std::f64::consts::PI;
        let offset = match &photo {
            Some(image) => (1. - (phase / 45.).cos()) * (image.size(0).width.0 - 160) as f64 / 2.,
            None => 80. + 30. * (phase * 2. / 41.).sin(),
        }
        .round() as f32;

        Self {
            n: stamp,
            name,
            high,
            solid,
            dark,
            photo,
            offset,
            mask: (n < 2).then_some(n == 1),
        }
    }
}

impl Render for Scene {
    fn render(&mut self, w: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let mut chart = div().relative().size_full();
        for row in [0, 1] {
            let top = px(80. * row as f32);
            for (i, thickness) in GlassMaterialThickness::ALL.into_iter().enumerate() {
                let mut panel = div()
                    .absolute()
                    .overflow_hidden()
                    .top(top)
                    .left(px(160. * i as f32))
                    .w(px(160.))
                    .h(px(80.));
                if let Some(reverse) = self.mask {
                    panel = panel.bg(rgb(if reverse { 0xffffff } else { 0 }));
                } else if let Some(photo) = &self.photo {
                    let dims = photo.size(0);
                    panel = panel.child(
                        img(photo.clone())
                            .absolute()
                            .left(px(-self.offset))
                            .top(px(-((dims.height.0 - 80) / 2) as f32))
                            .w(px(dims.width.0 as f32))
                            .h(px(dims.height.0 as f32)),
                    );
                } else {
                    panel = panel
                        .bg(rgb(0xffffff))
                        .child(div().absolute().h_full().w(px(self.offset)).bg(rgb(0)));
                }
                let appearance = if self.dark {
                    WindowAppearance::Dark
                } else {
                    WindowAppearance::Light
                };
                let surface = GlassMaterialSurface::new(thickness, px(16.))
                    .appearance(appearance)
                    .protect_text(true);
                // Metal exercises the live window observer. Other native
                // captures exercise the developer settings in the same view.
                #[cfg(not(target_os = "macos"))]
                let surface = surface.increased_contrast(self.high).opaque(self.solid);
                let mut face = div()
                    .absolute()
                    .top(px(8.))
                    .left(px(8.))
                    .w(px(144.))
                    .h(px(64.));
                if self.mask.is_none() {
                    face = face.child(surface);
                }
                if row == 0 {
                    let ink = surface.foreground(w);
                    for (y, text, font, weight, color) in [
                        (12., "Day trip", 15., FontWeight::SEMIBOLD, ink.primary),
                        (32., "Today", 13., FontWeight::MEDIUM, ink.secondary),
                    ] {
                        let color = self
                            .mask
                            .map(|reverse| rgb(if reverse { 0 } else { 0xffffff }))
                            .unwrap_or(color);
                        face = face.child(
                            div()
                                .absolute()
                                .top(px(y))
                                .w_full()
                                .text_center()
                                .text_size(px(font))
                                .line_height(px(20.))
                                .font_weight(weight)
                                .text_color(color)
                                .child(text),
                        );
                    }
                }
                chart = chart.child(panel.child(face));
            }
            for bit in 0..16 {
                chart = chart.child(
                    div()
                        .absolute()
                        .top(top)
                        .left(px(4. * bit as f32))
                        .size(px(4.))
                        .bg(rgb(if self.n & (1 << bit) != 0 {
                            0xffffff
                        } else {
                            0
                        })),
                );
            }
        }
        chart
    }
}

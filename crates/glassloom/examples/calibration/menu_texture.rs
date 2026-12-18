//! Shared by the calibration workbench and the paired SwiftUI/Metal probe.
use glassloom::gpui::{self, App, Div, RenderImage, div, img, prelude::*, px};
use std::{collections::HashMap, path::Path, sync::Arc};

pub const NAMES: [&str; 4] = ["Stripes", "Shift 7 pt", "Coffee", "Text"];

#[derive(Default)]
pub struct Textures {
    images: HashMap<&'static str, Result<Arc<RenderImage>, String>>,
    means: HashMap<(&'static str, usize), gpui::Rgba>,
}

impl Textures {
    // Keep one copy of each source even when the user changes scenes repeatedly.
    // The SwiftUI reference uses this same center crop at two pixels per point.
    pub fn card(
        &mut self,
        root: &Path,
        scene: usize,
        dark: bool,
        cx: &App,
    ) -> Result<Card, String> {
        let file = match scene {
            0 | 1 => "stripes",
            2 => "coffee",
            3 if dark => "page-dark",
            3 => "page-light",
            _ => return Err("Unknown menu texture".into()),
        };
        let image = self
            .images
            .entry(file)
            .or_insert_with(|| {
                let path = root.join(format!("reference/groups/{file}.png"));
                let bytes = std::fs::read(&path).map_err(|e| format!("{file}.png · {e}"))?;
                let image = gpui::Image::from_bytes(gpui::ImageFormat::Png, bytes)
                    .to_image_data(cx.svg_renderer())
                    .map_err(|e| format!("{file}.png · {e}"))?;
                let pixels = image.size(0);
                if pixels.width.0 < 508 || pixels.height.0 < 360 {
                    return Err(format!("{file}.png is too small for the menu crop"));
                }
                Ok(image)
            })
            .clone()?;
        Ok(Card { file, scene, image })
    }

    /// The menu covers (41, 2) through (198, 167) in the fixture card.
    /// Average that crop once per source and offset, in encoded sRGB like
    /// the solid host model. Never read the window or sample live glass.
    pub fn panel_color(&mut self, card: &Card) -> gpui::Rgba {
        *self
            .means
            .entry((card.file, card.scene))
            .or_insert_with(|| {
                let (x, y, w, _) = card.bounds();
                let left = (2. * (41. - x)) as usize;
                let top = (2. * (2. - y)) as usize;
                let stride = (2. * w) as usize;
                // GPUI stores these opaque PNGs as BGRA.
                let data = card.image.as_bytes(0).expect("decoded PNG frame");
                let mut sum = [0u32; 3];
                for row in top..top + 330 {
                    let start = 4 * (stride * row + left);
                    for pixel in data[start..start + 314 * 4].chunks_exact(4) {
                        for i in 0..3 {
                            sum[i] += pixel[2 - i] as u32;
                        }
                    }
                }
                let [r, g, b] = sum.map(|v| v as f32 / (314. * 330. * 255.));
                gpui::Rgba { r, g, b, a: 1. }
            })
    }
}

#[derive(Clone)]
pub struct Card {
    file: &'static str,
    scene: usize,
    image: Arc<RenderImage>,
}

impl Card {
    fn bounds(&self) -> (f32, f32, f32, f32) {
        let pixels = self.image.size(0);
        let w = pixels.width.0 as f32 * 0.5;
        let h = pixels.height.0 as f32 * 0.5;
        let shift = if self.scene == 1 { 7. } else { 0. };
        (120. - w / 2. - shift, 90. - h / 2., w, h)
    }

    pub fn element(self) -> Div {
        let (left, top, w, h) = self.bounds();
        div()
            .relative()
            .overflow_hidden()
            .w(px(240.))
            .h(px(180.))
            .flex_none()
            .child(
                img(self.image)
                    .absolute()
                    .left(px(left))
                    .top(px(top))
                    .w(px(w))
                    .h(px(h)),
            )
    }
}

//! Decoded sRGB artwork with independent asset density and display scale.
use gpui::{
    App, AppContext, Bounds, ContentMask, Entity, ObjectFit, Pixels, Point, RenderImage, Rgba,
    Size, Window, canvas, point, prelude::*, px, size,
};
use image::{Frame, RgbaImage};
use std::sync::Arc;

struct Bitmap(Arc<RenderImage>);

fn bitmap(pixels: RgbaImage, cx: &mut App) -> Entity<Bitmap> {
    cx.new(|cx| {
        cx.on_release(|bitmap: &mut Bitmap, cx| {
            let image = bitmap.0.clone();
            cx.defer(move |cx| cx.drop_image(image, None));
        })
        .detach();
        Bitmap(Arc::new(RenderImage::new([Frame::new(pixels)])))
    })
}

fn decode(
    width: u32,
    height: u32,
    scale: f32,
    mut bytes: Vec<u8>,
) -> Option<(Size<Pixels>, RgbaImage)> {
    let count = (width as usize)
        .checked_mul(height as usize)?
        .checked_mul(4)?;
    let natural = size(width as f32 / scale, height as f32 / scale);
    if width == 0
        || height == 0
        || width > i32::MAX as u32
        || height > i32::MAX as u32
        || !scale.is_finite()
        || scale <= 0.
        || !natural.width.is_finite()
        || !natural.height.is_finite()
        || bytes.len() != count
    {
        return None;
    }
    for pixel in bytes.chunks_exact_mut(4) {
        pixel.swap(0, 2);
    }
    Some((natural.map(px), RgbaImage::from_raw(width, height, bytes)?))
}

/// A reusable, single-frame bitmap. Clones share their pixels and GPU image.
#[derive(Clone, IntoElement)]
pub struct GlassImage {
    data: Entity<Bitmap>,
    natural: Size<Pixels>,
    fit: Option<&'static ObjectFit>,
    anchor: Point<f32>,
    clip: bool,
}

impl GlassImage {
    /// Accept exactly four straight-alpha sRGB bytes per pixel in RGBA order.
    /// A 64 × 40 bitmap with asset scale 2 occupies 32 × 20 logical points.
    pub fn from_rgba8(
        width: u32,
        height: u32,
        scale: f32,
        bytes: Vec<u8>,
        cx: &mut App,
    ) -> Option<Self> {
        let (natural, pixels) = decode(width, height, scale, bytes)?;
        Some(Self {
            data: bitmap(pixels, cx),
            natural,
            fit: None,
            anchor: point(0.5, 0.5),
            clip: false,
        })
    }

    pub fn intrinsic_size(&self) -> Size<Pixels> {
        self.natural
    }

    /// Stretch both axes to the sized parent.
    pub fn resizable(mut self) -> Self {
        self.fit = Some(&ObjectFit::Fill);
        self
    }

    /// Fit the entire image inside the sized parent, preserving its aspect ratio.
    pub fn scaled_to_fit(mut self) -> Self {
        self.fit = Some(&ObjectFit::Contain);
        self
    }

    /// Cover the sized parent, preserving the aspect ratio. Use `.clipped()` to crop overhang.
    pub fn scaled_to_fill(mut self) -> Self {
        self.fit = Some(&ObjectFit::Cover);
        self
    }

    /// Place unused space or crop a resized image at a physical anchor in 0..=1.
    /// The default is centered. (0, 0) is the upper left.
    pub fn aligned(mut self, anchor: Point<f32>) -> Self {
        let fraction = |v: f32| if v.is_finite() { v.clamp(0., 1.) } else { 0.5 };
        self.anchor = point(fraction(anchor.x), fraction(anchor.y));
        self
    }

    /// Clip the artwork to its layout bounds, intersecting any ancestor clip.
    pub fn clipped(mut self) -> Self {
        self.clip = true;
        self
    }

    /// Prepare a template of the bitmap with a constant tint and the original alpha mask.
    /// Keep the returned image in view state and clone it for subsequent draws.
    pub fn tinted(&self, tint: Rgba, cx: &mut App) -> Self {
        let original = &self.data.read(cx).0;
        let dimensions = original.size(0);
        let byte = |v: f32| (v.clamp(0., 1.) * 255.).round() as u8;
        let color = [byte(tint.b), byte(tint.g), byte(tint.r), byte(tint.a)];
        let mut bytes = original.as_bytes(0).unwrap().to_vec();
        for pixel in bytes.chunks_exact_mut(4) {
            let alpha = (u16::from(pixel[3]) * u16::from(color[3]) + 127) / 255;
            pixel.copy_from_slice(&[color[0], color[1], color[2], alpha as u8]);
        }
        let pixels =
            RgbaImage::from_raw(dimensions.width.0 as u32, dimensions.height.0 as u32, bytes)
                .unwrap();
        Self {
            data: bitmap(pixels, cx),
            ..self.clone()
        }
    }
}

impl RenderOnce for GlassImage {
    fn render(self, _: &mut Window, _: &mut App) -> impl IntoElement {
        let face = canvas(
            |_, _, _| (),
            move |bounds, _, w, cx| {
                if bounds.size.width <= px(0.) || bounds.size.height <= px(0.) {
                    return;
                }
                let image = self.data.read(cx).0.clone();
                let draw_size = self.fit.map_or(self.natural, |fit| {
                    fit.get_bounds(bounds, image.size(0)).size
                });
                let space = bounds.size - draw_size;
                let origin = bounds.origin
                    + point(space.width * self.anchor.x, space.height * self.anchor.y);
                let dest = Bounds::new(origin, draw_size);
                w.with_content_mask(self.clip.then_some(ContentMask { bounds }), |w| {
                    #[cfg(gpui_accesskit)]
                    let _ = w.paint_image(dest, dest, Default::default(), image, 0, false);
                    #[cfg(not(gpui_accesskit))]
                    let _ = w.paint_image(dest, Default::default(), image, 0, false);
                });
            },
        );
        if self.fit.is_some() {
            face.size_full()
        } else {
            face.flex_none()
                .w(self.natural.width)
                .h(self.natural.height)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn decoder_rejects_ambiguous_dimensions_and_strides() {
        for (w, h, scale, len) in [
            (0, 1, 1., 0),
            (1, 0, 1., 0),
            (2, 1, 2., 7),
            (1, 1, 2., 5),
            (1, 1, 0., 4),
            (1, 1, -1., 4),
            (1, 1, f32::NAN, 4),
            (1, 1, f32::INFINITY, 4),
            (u32::MAX, u32::MAX, 1., 0),
        ] {
            assert!(decode(w, h, scale, vec![0; len]).is_none());
        }
    }

    #[test]
    fn decoder_preserves_straight_alpha_and_fractional_asset_density() {
        let (natural, bgra) = decode(
            3,
            1,
            1.5,
            vec![19, 23, 71, 0, 50, 60, 70, 128, 250, 2, 8, 255],
        )
        .unwrap();
        assert_eq!(natural, size(px(2.), px(1. / 1.5)));
        assert_eq!(
            bgra.into_raw(),
            [71, 23, 19, 0, 70, 60, 50, 128, 8, 2, 250, 255]
        );
    }
}

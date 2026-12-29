//! Decoded sRGB artwork with independent asset density and display scale.
use gpui::{
    App, AppContext, Bounds, ContentMask, Context, Entity, ObjectFit, Pixels, Point, RenderImage,
    Rgba, Size, Task, Window, canvas, point, prelude::*, px, size,
};
use image::{Frame, RgbaImage};
use std::{io, sync::Arc};

// Lazily retain one center crop per source bitmap, shared by all its reviews.
// Cropping the destination rectangle alone leaves the sprite's corners outside
// the visible tile. A square source lets every GPU backend clip the same mask.
struct Bitmap(Arc<RenderImage>, Option<Entity<Bitmap>>);

fn square_crop(width: u32, height: u32, bytes: &[u8]) -> RgbaImage {
    let source = image::ImageBuffer::<image::Rgba<u8>, _>::from_raw(width, height, bytes).unwrap();
    let side = width.min(height);
    let crop =
        image::imageops::crop_imm(&source, (width - side) / 2, (height - side) / 2, side, side);
    // A 64 pt tile at up to 3×. Keep small bitmaps at native resolution.
    if side > 192 {
        image::imageops::thumbnail(&*crop, 192, 192)
    } else {
        let x = (width - side) / 2;
        let y = (height - side) / 2;
        RgbaImage::from_fn(side, side, |i, j| *source.get_pixel(x + i, y + j))
    }
}

fn bitmap(pixels: RgbaImage, cx: &mut App) -> Entity<Bitmap> {
    cx.new(|cx| {
        cx.on_release(|bitmap: &mut Bitmap, cx| {
            let image = bitmap.0.clone();
            cx.defer(move |cx| cx.drop_image(image, None));
        })
        .detach();
        Bitmap(Arc::new(RenderImage::new([Frame::new(pixels)])), None)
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

fn tint_bgra(source: &[u8], [b, g, r, a]: [u8; 4]) -> Vec<u8> {
    // RenderImage stores complete straight-alpha pixels. Build the output
    // directly from the mask and reuse its allocation when flattening.
    let (pixels, tail) = source.as_chunks::<4>();
    debug_assert!(tail.is_empty());
    pixels
        .iter()
        .map(|&[_, _, _, mask]| {
            let alpha = if a == 255 {
                mask
            } else {
                ((u16::from(mask) * u16::from(a) + 127) / 255) as u8
            };
            [b, g, r, alpha]
        })
        .collect::<Vec<_>>()
        .into_flattened()
}

/// A reusable, single-frame bitmap. Clones share their pixels and GPU image.
#[derive(Clone, IntoElement)]
pub struct GlassImage {
    data: Entity<Bitmap>,
    natural: Size<Pixels>,
    fit: Option<&'static ObjectFit>,
    anchor: Point<f32>,
    clip: bool,
    tile: bool,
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
        Some(
            GlassImageData::from_rgba8(width, height, scale, bytes)
                .ok()?
                .into_image(cx),
        )
    }

    pub(crate) fn preview_tile(mut self) -> Self {
        self.tile = true;
        self.resizable()
    }

    fn tile_source(&self, cx: &mut App) -> Entity<Bitmap> {
        let source = self.data.read(cx);
        let size = source.0.size(0);
        if size.width == size.height {
            return self.data.clone();
        }
        if let Some(tile) = &source.1 {
            return tile.clone();
        }
        let pixels = square_crop(
            size.width.0 as u32,
            size.height.0 as u32,
            source.0.as_bytes(0).unwrap(),
        );
        let tile = bitmap(pixels, cx);
        self.data
            .update(cx, |source, _| source.1 = Some(tile.clone()));
        tile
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
        let bytes = tint_bgra(original.as_bytes(0).unwrap(), color);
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
    fn render(mut self, _: &mut Window, cx: &mut App) -> impl IntoElement {
        if self.tile {
            self.data = self.tile_source(cx);
        }
        let radius = if self.tile { px(16.) } else { px(0.) };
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
                    let _ = w.paint_image(dest, dest, radius.into(), image, 0, false);
                    #[cfg(not(gpui_accesskit))]
                    let _ = w.paint_image(dest, radius.into(), image, 0, false);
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

/// Decoded and validated pixels ready to move from a worker to the UI.
pub struct GlassImageData {
    natural: Size<Pixels>,
    pixels: RgbaImage,
}

impl GlassImageData {
    pub fn from_rgba8(width: u32, height: u32, scale: f32, bytes: Vec<u8>) -> io::Result<Self> {
        let (natural, pixels) = decode(width, height, scale, bytes).ok_or_else(|| {
            io::Error::new(
                io::ErrorKind::InvalidData,
                "Invalid image dimensions, scale or RGBA data",
            )
        })?;
        Ok(Self { natural, pixels })
    }

    /// Decode the first frame using the image formats enabled by the app.
    /// Reject oversized dimensions before allocating the full output.
    pub fn from_encoded(bytes: &[u8], scale: f32) -> io::Result<Self> {
        let mut reader = image::ImageReader::new(io::Cursor::new(bytes)).with_guessed_format()?;
        let mut limits = image::Limits::default();
        limits.max_image_width = Some(4096);
        limits.max_image_height = Some(4096);
        limits.max_alloc = Some(128 * 1024 * 1024);
        reader.limits(limits);
        let pixels = reader
            .decode()
            .map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?
            .into_rgba8();
        Self::from_rgba8(pixels.width(), pixels.height(), scale, pixels.into_raw())
    }

    pub fn into_image(self, cx: &mut App) -> GlassImage {
        GlassImage {
            data: bitmap(self.pixels, cx),
            natural: self.natural,
            fit: None,
            anchor: point(0.5, 0.5),
            clip: false,
            tile: false,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum GlassImagePhase {
    #[default]
    Empty,
    Loading,
    Ready,
    Failed,
    Cancelled,
}

/// A latest-request-wins image loader. Observe the entity for phase changes.
/// The default view draws the retained image fitted to its parent. For custom
/// placeholders or cropping, read the phase and clone [Self::image] instead.
#[derive(Default)]
pub struct GlassAsyncImage {
    image: Option<GlassImage>,
    phase: GlassImagePhase,
    error: Option<io::Error>,
    generation: u64,
    pending: Option<Task<()>>,
}

impl GlassAsyncImage {
    pub fn phase(&self) -> GlassImagePhase {
        self.phase
    }
    pub fn image(&self) -> Option<&GlassImage> {
        self.image.as_ref()
    }
    pub fn error(&self) -> Option<&io::Error> {
        self.error.as_ref()
    }

    /// Replace any previous request and clear its image. Supply a future
    /// that reads or generates pixels on the background executor.
    pub fn load(
        &mut self,
        source: impl Future<Output = io::Result<GlassImageData>> + Send + 'static,
        cx: &mut Context<Self>,
    ) {
        self.image = None;
        self.start(source, cx);
    }

    /// Keep the previous image until a replacement succeeds. Ignore a
    /// second refresh while busy. Use load for an explicit replacement.
    pub fn refresh(
        &mut self,
        source: impl Future<Output = io::Result<GlassImageData>> + Send + 'static,
        cx: &mut Context<Self>,
    ) -> bool {
        if self.pending.is_some() {
            return false;
        }
        self.start(source, cx);
        true
    }

    /// Cancel a pending request, forget any image or error and return to
    /// [GlassImagePhase::Empty]. Unlike [Self::cancel], this clears the
    /// previous image even when no request is running.
    pub fn clear(&mut self, cx: &mut Context<Self>) {
        if self.phase == GlassImagePhase::Empty {
            return;
        }
        self.generation = self.generation.wrapping_add(1);
        self.pending = None;
        self.image = None;
        self.error = None;
        self.phase = GlassImagePhase::Empty;
        cx.notify();
    }

    pub fn cancel(&mut self, cx: &mut Context<Self>) {
        if self.pending.take().is_some() {
            self.generation = self.generation.wrapping_add(1);
            self.phase = GlassImagePhase::Cancelled;
            cx.notify();
        }
    }

    fn start(
        &mut self,
        source: impl Future<Output = io::Result<GlassImageData>> + Send + 'static,
        cx: &mut Context<Self>,
    ) {
        self.generation = self.generation.wrapping_add(1);
        let request = self.generation;
        self.phase = GlassImagePhase::Loading;
        self.error = None;
        let work = cx.background_executor().spawn(source);
        self.pending = Some(cx.spawn(async move |weak, cx| {
            let result = work.await;
            let _ = weak.update(cx, |s, cx| {
                if s.generation != request {
                    return;
                }
                s.pending = None;
                match result {
                    Ok(data) => {
                        s.image = Some(data.into_image(cx));
                        s.phase = GlassImagePhase::Ready;
                    }
                    Err(err) => {
                        s.error = Some(err);
                        s.phase = GlassImagePhase::Failed;
                    }
                }
                cx.notify();
            });
        }));
        cx.notify();
    }
}

impl Render for GlassAsyncImage {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        gpui::div()
            .size_full()
            .children(self.image.clone().map(GlassImage::scaled_to_fit))
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn preview_crop_centers_both_orientations_and_bounds_output() {
        let wide = [1, 2, 3, 4, 5, 6, 7, 8].map(|p| [p, 20, 30, 100]);
        for (w, h, expected) in [(4, 2, [2, 3, 6, 7]), (2, 4, [3, 4, 5, 6])] {
            let tile = super::square_crop(w, h, wide.as_flattened());
            assert_eq!(tile.dimensions(), (2, 2));
            assert_eq!(
                tile.into_raw(),
                expected.map(|p| [p, 20, 30, 100]).as_flattened()
            );
        }
        let high = super::square_crop(400, 300, &vec![255; 400 * 300 * 4]);
        assert_eq!(high.dimensions(), (192, 192));
        assert!(high.as_raw().iter().all(|&p| p == 255));
    }

    use super::*;

    #[test]
    fn tint_preserves_bgra_and_rounds_every_alpha_pair() {
        // Start one byte into the allocation and end on an odd pixel count.
        let mut bytes = vec![0];
        for mask in (0..=u8::MAX).chain([127]) {
            bytes.extend_from_slice(&[255 - mask, 22, 91, mask]);
        }
        for a in 0..=u8::MAX {
            let tinted = tint_bgra(&bytes[1..], [13, 62, 201, a]);
            assert_eq!(tinted.len(), bytes.len() - 1);
            for (src, dst) in bytes[1..].chunks_exact(4).zip(tinted.chunks_exact(4)) {
                let expected = (f64::from(src[3]) * f64::from(a) / 255.).round() as u8;
                assert_eq!(dst, [13, 62, 201, expected]);
            }
        }
    }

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

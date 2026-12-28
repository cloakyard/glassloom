//! Adaptive sRGB fills and cached, multi-stop perceptual gradients.
mod mesh;
use gpui::{
    App, Bounds, ContentMask, Global, Pixels, Point, RenderImage, Rgba, Window, WindowAppearance,
    canvas, div, point, prelude::*, rgb, size,
};
use image::{Frame, RgbaImage};
pub use mesh::{GlassMeshError, GlassMeshGradient};
use std::{collections::VecDeque, sync::Arc};

/// An sRGB color that can resolve differently in light and dark windows.
#[derive(Clone, Copy, Debug, PartialEq, IntoElement)]
pub struct GlassColor {
    light: Rgba,
    dark: Rgba,
}

impl GlassColor {
    /// An opaque 0xRRGGBB color in both appearances.
    pub fn rgb(hex: u32) -> Self {
        Self::adaptive(hex, hex)
    }

    /// Two 0xRRGGBB colors, resolved on each render.
    pub fn adaptive(light: u32, dark: u32) -> Self {
        Self {
            light: rgb(light),
            dark: rgb(dark),
        }
    }

    /// Multiply both alphas by a fraction in 0..=1.
    pub fn opacity(mut self, amount: f32) -> Self {
        let amount = finite(amount).clamp(0., 1.);
        self.light.a *= amount;
        self.dark.a *= amount;
        self
    }

    pub fn resolve(self, window: &Window) -> Rgba {
        self.in_appearance(window.appearance())
    }

    fn in_appearance(self, appearance: WindowAppearance) -> Rgba {
        match appearance {
            WindowAppearance::Dark | WindowAppearance::VibrantDark => self.dark,
            _ => self.light,
        }
    }
}

impl RenderOnce for GlassColor {
    fn render(self, window: &mut Window, _: &mut App) -> impl IntoElement {
        div().size_full().bg(self.resolve(window))
    }
}

fn finite(v: f32) -> f32 {
    if v.is_finite() { v } else { 0. }
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum Geometry {
    Linear(Point<f32>, Point<f32>),
    Radial(Point<f32>, f32, f32),
    Angular(Point<f32>, f32, f32),
}

/// A fill for a bounded parent. Coordinates are fractions of its size, from
/// the top left. Stops are sorted by location and clamped to the unit interval.
/// An empty gradient is clear. A single stop fills the entire rectangle.
#[derive(IntoElement)]
pub struct GlassGradient {
    geometry: Geometry,
    stops: Vec<(f32, GlassColor)>,
}

impl GlassGradient {
    fn new(geometry: Geometry, stops: impl IntoIterator<Item = (f32, GlassColor)>) -> Self {
        let mut stops: Vec<_> = stops
            .into_iter()
            .map(|(t, c)| (finite(t).clamp(0., 1.), c))
            .collect();
        stops.sort_by(|a, b| a.0.total_cmp(&b.0));
        Self { geometry, stops }
    }

    /// Extend the first and last colors beyond the line segment.
    pub fn linear(
        start: Point<f32>,
        end: Point<f32>,
        stops: impl IntoIterator<Item = (f32, GlassColor)>,
    ) -> Self {
        Self::new(Geometry::Linear(start, end), stops)
    }

    /// Circular radii in logical pixels, independent of the frame's aspect ratio.
    pub fn radial(
        center: Point<f32>,
        start: Pixels,
        end: Pixels,
        stops: impl IntoIterator<Item = (f32, GlassColor)>,
    ) -> Self {
        Self::new(
            Geometry::Radial(
                center,
                finite(start.into()).max(0.),
                finite(end.into()).max(0.),
            ),
            stops,
        )
    }

    /// Clockwise degrees in unit coordinates from the positive x axis.
    /// Use a sweep of up to 360°. The frame stretches the unit circle.
    /// Each endpoint color fills half of any remaining gap.
    pub fn angular(
        center: Point<f32>,
        start_degrees: f32,
        sweep_degrees: f32,
        stops: impl IntoIterator<Item = (f32, GlassColor)>,
    ) -> Self {
        Self::new(
            Geometry::Angular(
                center,
                finite(start_degrees).rem_euclid(360.),
                finite(sweep_degrees).clamp(0., 360.),
            ),
            stops,
        )
    }
}

// Oklab is a linear transform of cube-root LMS. The forward and inverse
// transforms cancel when interpolating, including with premultiplied alpha.
#[derive(Clone, Copy)]
struct Sample([f32; 4]);

impl Sample {
    fn new(c: Rgba) -> Self {
        let [r, g, b] = [c.r, c.g, c.b].map(|v| {
            if v <= 0.04045 {
                v / 12.92
            } else {
                ((v + 0.055) / 1.055).powf(2.4)
            }
        });
        let l = 0.41222146 * r + 0.53633255 * g + 0.051445995 * b;
        let m = 0.2119035 * r + 0.6806995 * g + 0.10739696 * b;
        let s = 0.08830246 * r + 0.28171885 * g + 0.6299787 * b;
        Self([l.cbrt() * c.a, m.cbrt() * c.a, s.cbrt() * c.a, c.a])
    }

    fn lerp(self, other: Self, t: f32) -> Self {
        Self(std::array::from_fn(|i| {
            self.0[i] + (other.0[i] - self.0[i]) * t
        }))
    }

    fn mix(self, other: Self, t: f32) -> [u8; 4] {
        let [l, m, s, a] = self.lerp(other, t).0;
        if a <= 0. {
            return [0; 4];
        }
        let [l, m, s] = [l, m, s].map(|v| (v / a).powi(3));
        let r = 4.0767417 * l - 3.3077116 * m + 0.23096994 * s;
        let g = -1.268438 * l + 2.6097574 * m - 0.3413194 * s;
        let b = -0.0041960863 * l - 0.7034186 * m + 1.7076147 * s;
        let encode = |v: f32| {
            let v = if v <= 0.0031308 {
                12.92 * v
            } else {
                1.055 * v.powf(1. / 2.4) - 0.055
            };
            (v * 255.).round() as u8
        };
        // Both pinned GPUI sprite atlases accept straight-alpha BGRA.
        [encode(b), encode(g), encode(r), (a * 255.).round() as u8]
    }
}

const STEPS: usize = 2048;
fn ramp(stops: &[(f32, Rgba)]) -> Vec<[u8; 4]> {
    let stops: Vec<_> = stops.iter().map(|&(t, c)| (t, Sample::new(c))).collect();
    let mut index = 0;
    (0..=STEPS)
        .map(|i| {
            let t = i as f32 / STEPS as f32;
            while index + 1 < stops.len() && stops[index + 1].0 <= t {
                index += 1;
            }
            let (a, first) = stops[index];
            let (b, last) = stops.get(index + 1).copied().unwrap_or((a, first));
            first.mix(
                last,
                if b > a {
                    ((t - a) / (b - a)).clamp(0., 1.)
                } else {
                    0.
                },
            )
        })
        .collect()
}

#[derive(PartialEq)]
enum Fill {
    Ramp(Geometry, Vec<(f32, Rgba)>),
    Mesh {
        columns: usize,
        vertices: Vec<(Point<f32>, Rgba)>,
    },
}

#[derive(PartialEq)]
struct Raster {
    fill: Fill,
    logical: [f32; 2],
    width: u32,
    height: u32,
}

impl Raster {
    fn image(&self) -> Arc<RenderImage> {
        let mut pixels = RgbaImage::new(self.width, self.height);
        match &self.fill {
            Fill::Ramp(geometry, stops) => self.paint_ramp(*geometry, stops, &mut pixels),
            Fill::Mesh { columns, vertices } => mesh::paint(*columns, vertices, &mut pixels),
        }
        // A bilinear sample at the edge of a magnified atlas tile can pick
        // up an unrelated neighbor. Replicate the outermost texels and draw
        // the extra texel on each side outside the content mask.
        if matches!(self.fill, Fill::Mesh { .. }) {
            pixels = RgbaImage::from_fn(self.width + 2, self.height + 2, |x, y| {
                *pixels.get_pixel(x.clamp(1, self.width) - 1, y.clamp(1, self.height) - 1)
            });
        }
        Arc::new(RenderImage::new([Frame::new(pixels)]))
    }

    fn paint_ramp(&self, geometry: Geometry, stops: &[(f32, Rgba)], pixels: &mut RgbaImage) {
        let colors = ramp(stops);
        let [w, h] = self.logical;
        let dx = w / self.width as f32;
        let dy = h / self.height as f32;
        let px = |i: usize| (i as f32 + 0.5) * dx;
        let py = |j: usize| (j as f32 + 0.5) * dy;
        let at = |p: Point<f32>| (finite(p.x) * w, finite(p.y) * h);
        let color = |t: f32| colors[(t.clamp(0., 1.) * STEPS as f32).round() as usize];
        let width = self.width as usize;
        let pixels = pixels.as_chunks_mut::<4>().0;
        match geometry {
            Geometry::Linear(a, b) => {
                let (x, y) = at(a);
                let (u, v) = at(b);
                let (u, v) = (u - x, v - y);
                let denom = (u * u + v * v).max(f32::EPSILON);
                // An axis-aligned gradient has only one distinct row or column.
                let col = |i: usize| (px(i) - x) * u;
                let row = |j: usize| (py(j) - y) * v;
                let mut rows = pixels.chunks_exact_mut(width);
                if v == 0. {
                    let first = rows.next().unwrap();
                    for (i, pixel) in first.iter_mut().enumerate() {
                        *pixel = color(col(i) / denom);
                    }
                    for line in rows {
                        line.copy_from_slice(first);
                    }
                } else if u == 0. {
                    for (j, line) in rows.enumerate() {
                        line.fill(color(row(j) / denom));
                    }
                } else {
                    Self::draw(pixels, width, col, row, |i, j| color((i + j) / denom));
                }
            }
            Geometry::Radial(center, start, end) => {
                let (x, y) = at(center);
                Self::draw(
                    pixels,
                    width,
                    |i| px(i) - x,
                    |j| py(j) - y,
                    |u, v| {
                        let radius = u.hypot(v);
                        color(if start == end {
                            f32::from(radius >= end)
                        } else {
                            (radius - start) / (end - start)
                        })
                    },
                );
            }
            Geometry::Angular(center, start, sweep) => {
                let (x, y) = at(center);
                // Native sweeps use the unit rectangle, even when the two
                // axes differ in length. A narrow blend closes the seam.
                let first = Sample::new(stops[0].1);
                let last = Sample::new(stops.last().unwrap().1);
                const SEAM: f32 = 360. / 256.;
                if sweep == 0. {
                    pixels.fill(colors[0]);
                    return;
                }
                let seam = 180. + sweep * 0.5;
                Self::draw(
                    pixels,
                    width,
                    |i| (px(i) - x) / w,
                    |j| (py(j) - y) / h,
                    |u, v| {
                        let angle = Self::wrap_turn(v.atan2(u).to_degrees() - start);
                        let distance = Self::wrap_turn(angle - seam + 180.) - 180.;
                        if distance.abs() < SEAM * 0.5 {
                            last.mix(first, 0.5 + distance / SEAM)
                        } else if angle >= seam {
                            colors[0]
                        } else {
                            colors[((angle / sweep).min(1.) * STEPS as f32).round() as usize]
                        }
                    },
                );
            }
        }
    }

    // Project each axis independently. Reuse the column coordinates
    // while preserving each original multiply and divide before rounding.
    fn draw(
        pixels: &mut [[u8; 4]],
        width: usize,
        col: impl Fn(usize) -> f32,
        row: impl Fn(usize) -> f32,
        mix: impl Fn(f32, f32) -> [u8; 4],
    ) {
        let columns: Vec<_> = (0..width).map(col).collect();
        for (j, line) in pixels.chunks_exact_mut(width).enumerate() {
            let y = row(j);
            for (pixel, &x) in line.iter_mut().zip(&columns) {
                *pixel = mix(x, y);
            }
        }
    }

    // atan2 minus the normalized start is in [-540°, 180°]. The shifted
    // seam distance is in [-180°, 360°]. Keep the two additions separate
    // to preserve the rounding of rem_euclid for angles just below -360°.
    fn wrap_turn(angle: f32) -> f32 {
        let angle = if angle <= -360. {
            angle + 360.
        } else if angle >= 360. {
            angle - 360.
        } else {
            angle
        };
        if angle < 0. { angle + 360. } else { angle }
    }

    fn bytes(&self) -> usize {
        let pad = if matches!(self.fill, Fill::Mesh { .. }) {
            2
        } else {
            0
        };
        (self.width + pad) as usize * (self.height + pad) as usize * 4
    }
}

#[derive(Default)]
struct Cache {
    entries: VecDeque<(Raster, Arc<RenderImage>)>,
    bytes: usize,
}
impl Global for Cache {}

impl Cache {
    fn get(key: Raster, cx: &mut App) -> Arc<RenderImage> {
        let cache = cx.default_global::<Self>();
        if let Some(i) = cache.entries.iter().position(|(k, _)| k == &key) {
            let entry = cache.entries.remove(i).unwrap();
            let image = entry.1.clone();
            cache.entries.push_back(entry);
            return image;
        }
        let image = key.image();
        let mut evicted = Vec::new();
        while cache.entries.len() >= 64 || cache.bytes + key.bytes() > 16 * 1024 * 1024 {
            let Some((old, data)) = cache.entries.pop_front() else {
                break;
            };
            cache.bytes -= old.bytes();
            evicted.push(data);
        }
        cache.bytes += key.bytes();
        cache.entries.push_back((key, image.clone()));
        // Do not invalidate sprites already queued for the current frame.
        if !evicted.is_empty() {
            cx.defer(move |cx| {
                for old in evicted {
                    cx.drop_image(old, None);
                }
            });
        }
        image
    }
}

impl RenderOnce for GlassGradient {
    fn render(self, window: &mut Window, _: &mut App) -> impl IntoElement {
        let stops: Vec<_> = self
            .stops
            .into_iter()
            .map(|(t, c)| (t, c.resolve(window)))
            .collect();
        surface(Fill::Ramp(self.geometry, stops), 2048)
    }
}

fn surface(fill: Fill, limit: u32) -> impl IntoElement {
    canvas(
        |_, _, _| (),
        move |bounds, _, w, cx| {
            let logical = [f32::from(bounds.size.width), f32::from(bounds.size.height)];
            if matches!(&fill, Fill::Ramp(_,s) if s.is_empty())
                || logical.iter().any(|&v| v <= 0. || !v.is_finite())
            {
                return;
            }
            // Limit memory and atlas dimensions for oversized windows.
            let mesh = matches!(fill, Fill::Mesh { .. });
            let cap = if mesh { limit.min(2046) } else { limit } as f32;
            let mut scale = w.scale_factor();
            if mesh {
                scale = scale.min(cap / logical[0].max(logical[1]));
            }
            let [width, height] = logical.map(|v| (v * scale).round().clamp(1., cap) as u32);
            let dest = if mesh {
                let dx = bounds.size.width / width as f32;
                let dy = bounds.size.height / height as f32;
                Bounds::new(
                    bounds.origin - point(dx, dy),
                    bounds.size + size(dx * 2., dy * 2.),
                )
            } else {
                bounds
            };
            let image = Cache::get(
                Raster {
                    fill,
                    logical,
                    width,
                    height,
                },
                cx,
            );
            w.with_content_mask(mesh.then_some(ContentMask { bounds }), |w| {
                #[cfg(gpui_accesskit)]
                let _ = w.paint_image(bounds, dest, Default::default(), image, 0, false);
                #[cfg(not(gpui_accesskit))]
                let _ = w.paint_image(dest, Default::default(), image, 0, false);
            });
        },
    )
    .size_full()
}

#[cfg(test)]
mod tests {
    use super::*;
    use gpui::{point, px};

    #[test]
    fn resolves_appearance_and_multiplies_opacity() {
        let color = GlassColor::adaptive(0xff0000, 0x0000ff)
            .opacity(0.5)
            .opacity(0.25);
        assert_eq!(color.in_appearance(WindowAppearance::Light).r, 1.);
        let dark = color.in_appearance(WindowAppearance::VibrantDark);
        assert_eq!((dark.b, dark.a), (1., 0.125));
        assert_eq!(color.opacity(f32::NAN).light.a, 0.);
    }

    #[test]
    fn premultiplication_preserves_hue_at_transparent_end() {
        let clear = GlassColor::rgb(0xff0000).opacity(0.).light;
        let table = ramp(&[(0., clear), (1., rgb(0x0000ff))]);
        assert_eq!(table[0], [0; 4]);
        assert_eq!(table[STEPS / 2], [255, 0, 0, 128]);
        assert_eq!(table[STEPS], [255, 0, 0, 255]);
    }

    #[test]
    fn stable_duplicate_stops_create_a_hard_edge() {
        let blue = GlassColor::rgb(0x0000ff);
        let red = GlassColor::rgb(0xff0000);
        let gradient = GlassGradient::radial(
            point(0.5, 0.5),
            px(0.),
            px(10.),
            [(1.5, red), (0.5, blue), (0.5, red), (-1., blue)],
        );
        let stops: Vec<_> = gradient
            .stops
            .into_iter()
            .map(|(t, c)| (t, c.light))
            .collect();
        assert_eq!((stops[0].0, stops[3].0), (0., 1.));
        let table = ramp(&stops);
        assert_eq!(table[STEPS / 2 - 1], [255, 0, 0, 255]);
        assert_eq!(table[STEPS / 2], [0, 0, 255, 255]);
    }

    #[test]
    fn color_conversion_matches_the_measured_perceptual_midpoint() {
        let table = ramp(&[(0., rgb(0x2454ed)), (1., rgb(0x17beb7))]);
        let [b, g, r, a] = table[STEPS / 2];
        assert!(r < 5 && g.abs_diff(143) <= 2 && b.abs_diff(214) <= 2 && a == 255);
    }

    #[test]
    fn degenerate_segment_and_one_stop_fill_the_whole_image() {
        let raster = Raster {
            fill: Fill::Ramp(
                Geometry::Linear(point(0., 0.), point(0., 0.)),
                vec![(0.25, rgb(0xff0000))],
            ),
            logical: [4., 3.],
            width: 8,
            height: 6,
        };
        assert_eq!(
            raster.image().as_bytes(0).unwrap(),
            [0, 0, 255, 255].repeat(48)
        );
    }

    #[test]
    fn linear_rows_match_per_pixel_projection_at_fractional_centers() {
        let stops = vec![
            (0., rgb(0x2454ed)),
            (0.5, rgb(0x17beb7)),
            (0.5, rgb(0xff6040)),
            (1., rgb(0xf1ff0c)),
        ];
        let colors = ramp(&stops);
        for (u, v) in [(0., 7.), (-9., 0.), (9., 7.), (0., 0.)] {
            let raster = Raster {
                fill: Fill::Ramp(
                    Geometry::Linear(point(0.5, 0.5), point(0.5 + u / 18., 0.5 + v / 14.)),
                    stops.clone(),
                ),
                logical: [18., 14.],
                width: 17,
                height: 13,
            };
            let image = raster.image();
            for (i, pixel) in image.as_bytes(0).unwrap().chunks_exact(4).enumerate() {
                let x = ((i % 17) as f32 + 0.5) * (18. / 17.) - 9.;
                let y = ((i / 17) as f32 + 0.5) * (14. / 13.) - 7.;
                let t = (x * u + y * v) / (u * u + v * v).max(f32::EPSILON);
                assert_eq!(
                    pixel,
                    colors[(t.clamp(0., 1.) * STEPS as f32).round() as usize]
                );
            }
        }
    }

    #[test]
    fn wrapped_angles_match_both_sides_of_the_seam() {
        for i in -540 * 256..=360 * 256 {
            let angle = i as f32 / 256.;
            for value in [angle.next_down(), angle, angle.next_up()] {
                assert_eq!(Raster::wrap_turn(value), value.rem_euclid(360.));
            }
        }
    }

    #[test]
    fn angular_seam_follows_the_unit_diagonal_of_a_wide_frame() {
        let raster = Raster {
            fill: Fill::Ramp(
                Geometry::Angular(point(0.5, 0.5), 315., 360.),
                vec![(0., rgb(0x0000ff)), (1., rgb(0xff0000))],
            ),
            logical: [160., 112.],
            width: 160,
            height: 112,
        };
        let image = raster.image();
        let pixels = image.as_bytes(0).unwrap();
        // At x = 120 the seam is near y = 28, not y = 16.
        let sample = |y: usize| &pixels[(y * 160 + 120) * 4..][..4];
        assert!(sample(25)[2] > 230 && sample(31)[0] > 230);
    }
}

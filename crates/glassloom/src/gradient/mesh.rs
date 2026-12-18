//! Inverse bilinear mapping for convex cells. Unlike a split into triangles,
//! the color field has no hidden diagonal through a four-color patch.
use super::{Fill, GlassColor, Sample};
use gpui::{App, Point, Rgba, Window, prelude::*};
use image::RgbaImage;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum GlassMeshError {
    Dimensions,
    InvalidPoint(usize),
    FoldedCell(usize),
}

/// Rectangular mesh in row-major order, with normalized control points.
/// The outside rows and columns lie on the unit square. Interior vertices
/// can move in both axes as long as every cell stays strictly convex.
#[derive(Clone, IntoElement)]
pub struct GlassMeshGradient {
    columns: usize,
    vertices: Vec<(Point<f32>, GlassColor)>,
    resolution: u32,
}

fn cross(a: Point<f64>, b: Point<f64>) -> f64 {
    a.x * b.y - a.y * b.x
}

fn precise(p: Point<f32>) -> Point<f64> {
    gpui::point(p.x as f64, p.y as f64)
}

fn cells(count: usize, columns: usize) -> impl Iterator<Item = [usize; 4]> {
    (0..count - columns)
        .filter(move |i| (i + 1) % columns != 0)
        .map(move |i| [i, i + 1, i + 1 + columns, i + columns])
}

impl GlassMeshGradient {
    pub fn new(
        columns: usize,
        rows: usize,
        vertices: impl IntoIterator<Item = (Point<f32>, GlassColor)>,
    ) -> Result<Self, GlassMeshError> {
        let vertices: Vec<_> = vertices.into_iter().collect();
        if columns < 2 || rows < 2 || columns.checked_mul(rows) != Some(vertices.len()) {
            return Err(GlassMeshError::Dimensions);
        }
        for (i, (p, _)) in vertices.iter().enumerate() {
            let (x, y) = (i % columns, i / columns);
            if !(0.0..=1.).contains(&p.x)
                || !(0.0..=1.).contains(&p.y)
                || (x == 0 && p.x != 0.)
                || (x + 1 == columns && p.x != 1.)
                || (y == 0 && p.y != 0.)
                || (y + 1 == rows && p.y != 1.)
            {
                return Err(GlassMeshError::InvalidPoint(i));
            }
        }
        for indices in cells(vertices.len(), columns) {
            let p = indices.map(|i| precise(vertices[i].0));
            for j in 0..4 {
                if cross(p[(j + 1) % 4] - p[j], p[(j + 3) % 4] - p[j]) <= 1e-10 {
                    return Err(GlassMeshError::FoldedCell(indices[0]));
                }
            }
        }
        Ok(Self {
            columns,
            vertices,
            resolution: 2048,
        })
    }

    /// Cap raster work for moving backgrounds. The final layout size is unchanged.
    pub fn max_raster_edge(mut self, pixels: u32) -> Self {
        self.resolution = pixels.clamp(1, 2048);
        self
    }
}

impl RenderOnce for GlassMeshGradient {
    fn render(self, w: &mut Window, _: &mut App) -> impl IntoElement {
        let vertices = self
            .vertices
            .into_iter()
            .map(|(p, c)| (p, c.resolve(w)))
            .collect();
        super::surface(
            Fill::Mesh {
                columns: self.columns,
                vertices,
            },
            self.resolution,
        )
    }
}

// p = b*u + c*v + d*u*v. Taking a cross product eliminates u. At the
// desired root the derivative is positive (the cell has positive Jacobian).
fn coordinates(p: Point<f64>, b: Point<f64>, c: Point<f64>, d: Point<f64>) -> Option<(f32, f32)> {
    let a = cross(d, c);
    let k = cross(b, c) + cross(p, d);
    let t = cross(p, b);
    let disc = k * k - 4. * a * t;
    if disc <= 0. {
        return None;
    }
    let v = if k >= 0. {
        -2. * t / (k + disc.sqrt())
    } else {
        (-k + disc.sqrt()) / (2. * a)
    };
    let e = b + d * v;
    let r = p - c * v;
    let u = if e.x.abs() > e.y.abs() {
        r.x / e.x
    } else {
        r.y / e.y
    };
    let inside = -1e-8..=1.00000001;
    (inside.contains(&u) && inside.contains(&v))
        .then(|| (u.clamp(0., 1.) as f32, v.clamp(0., 1.) as f32))
}

pub(super) fn paint(columns: usize, vertices: &[(Point<f32>, Rgba)], pixels: &mut RgbaImage) {
    let (width, height) = pixels.dimensions();
    let points: Vec<_> = vertices
        .iter()
        .map(|&(p, c)| (precise(p), Sample::new(c)))
        .collect();
    for indices in cells(points.len(), columns) {
        let corners = indices.map(|i| points[i].0);
        let [a, top, far, left] = corners;
        let (b, c, d) = (top - a, left - a, far - top - left + a);
        let [tl, tr, br, bl] = indices.map(|i| points[i].1);
        let range = |axis: fn(Point<f64>) -> f64, n: u32| {
            let values = corners.map(axis);
            let min = values.into_iter().fold(1., f64::min);
            let max = values.into_iter().fold(0., f64::max);
            (min * n as f64).floor() as u32..(max * n as f64).ceil() as u32
        };
        let xs = range(|p| p.x, width);
        for y in range(|p| p.y, height) {
            for x in xs.clone() {
                let at = gpui::point(
                    (x as f64 + 0.5) / width as f64,
                    (y as f64 + 0.5) / height as f64,
                );
                if let Some((u, v)) = coordinates(at - a, b, c, d) {
                    pixels.get_pixel_mut(x, y).0 = tl.lerp(tr, u).mix(bl.lerp(br, u), v);
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use gpui::{point, rgb};

    #[test]
    fn shared_edges_and_moving_vertices_fill_every_pixel() {
        for center in [point(0.5, 0.5), point(0.21, 0.36), point(0.78, 0.44)] {
            let mut vertices: Vec<_> = (0..9)
                .map(|i| {
                    (
                        point((i % 3) as f32 * 0.5, (i / 3) as f32 * 0.5),
                        rgb(0x008080),
                    )
                })
                .collect();
            vertices[4] = (center, rgb(0xf04060));
            let mut image = RgbaImage::new(101, 57);
            paint(3, &vertices, &mut image);
            assert!(image.pixels().all(|p| p.0[3] == 255));
            let c = image.get_pixel((center.x * 101.) as u32, (center.y * 57.) as u32);
            assert!(c.0[2] > 225 && c.0[1] < 80, "{c:?}");
        }
    }

    #[test]
    fn transparent_mesh_corner_never_dyes_its_neighbors() {
        let mut transparent = rgb(0x00ff00);
        transparent.a = 0.;
        let mut image = RgbaImage::new(3, 3);
        paint(
            2,
            &[
                (point(0., 0.), transparent),
                (point(1., 0.), rgb(0xff0000)),
                (point(0., 1.), rgb(0xff0000)),
                (point(1., 1.), rgb(0xff0000)),
            ],
            &mut image,
        );
        assert_eq!(image.get_pixel(1, 1).0, [0, 0, 255, 191]);
    }
}

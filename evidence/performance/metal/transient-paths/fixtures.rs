// Paths are assembled directly so the test isolates upload, clip and paint.
// Mirror only the private fields used by the production uploader.
use super::*;
use gpui::{ColorSpace, linear_color_stop, linear_gradient};
use metal::MTLResourceOptions;
#[cfg(compact)]
use std::mem::size_of_val;

#[derive(Clone)]
pub(super) struct Vertex {
    pub xy_position: Point<ScaledPixels>,
    pub st_position: Point<f32>,
}
pub(super) struct Path<P: Clone + std::fmt::Debug + Default + PartialEq> {
    pub order: u32,
    pub vertices: Vec<Vertex>,
    pub color: Background,
    bounds: Bounds<P>,
    mask: Bounds<P>,
}
impl Path<ScaledPixels> {
    pub fn clipped_bounds(&self) -> Bounds<ScaledPixels> {
        self.bounds.intersect(&self.mask)
    }
}

pub(super) fn paths(viewport: Size<DevicePixels>, second: bool) -> Vec<Path<ScaledPixels>> {
    let gradients = std::env::args().nth(1).as_deref() == Some("--gradients");
    let w = viewport.width.0 as f32;
    let h = viewport.height.0 as f32;
    let bounds = Bounds::new(point(px(0.), px(0.)), size(px(w), px(h))).scale(1.);
    let vertex = |x: f32, y, u, v| Vertex {
        xy_position: point(px(w * if second { 1. - x } else { x }), px(h * y)).scale(1.),
        st_position: point(u, v),
    };
    let mut paths = vec![
        Path {
            order: 0,
            vertices: vec![
                vertex(0.071, 0.14, 0., 1.),
                vertex(0.768, 0.28, 0., 1.),
                vertex(0.167, 0.87, 0., 1.),
            ],
            color: rgba(0x1875ceff).into(),
            bounds,
            mask: bounds,
        },
        Path {
            order: 1,
            vertices: vec![
                vertex(0.146, 0.58, 0., 0.),
                vertex(0.881, 0.03, 0.5, 0.),
                vertex(0.837, 0.96, 1., 1.),
            ],
            color: rgba(0xea7d3ba0).into(),
            bounds,
            mask: bounds,
        },
    ];
    if gradients {
        paths[0].mask = Bounds::new(
            point(px(0.2 * w), px(0.17 * h)),
            size(px(0.6 * w), px(0.6 * h)),
        )
        .scale(1.);
        paths[1].mask = Bounds::new(
            point(px(0.15 * w), px(0.22 * h)),
            size(px(0.7 * w), px(0.7 * h)),
        )
        .scale(1.);
        paths[0].color = linear_gradient(
            134.,
            linear_color_stop(rgba(0xee90b5ff), 0.25),
            linear_color_stop(rgba(0x16673aff), 0.7),
        );
        paths[1].color = linear_gradient(
            66.,
            linear_color_stop(rgba(0x683ecb20), 0.1),
            linear_color_stop(rgba(0xca7c24e0), 0.85),
        )
        .color_space(ColorSpace::Oklab);
        // A path can contribute zero vertices. Its successor must still
        // address the correct style. Extend the first path to two triangles.
        paths[0].vertices.extend([
            vertex(0.768, 0.28, 0., 1.),
            vertex(0.81, 0.61, 0., 1.),
            vertex(0.167, 0.87, 0., 1.),
        ]);
        paths.insert(
            1,
            Path {
                order: 0,
                vertices: vec![],
                color: rgba(0x00ffaa77).into(),
                bounds,
                mask: bounds,
            },
        );
    }
    paths
}

pub(super) fn buffer(device: &Device, paths: &[Path<ScaledPixels>]) -> InstanceBuffer {
    const AT: usize = 256;
    let count = paths.iter().map(|p| p.vertices.len()).sum::<usize>();
    let vertices_end = AT + count * size_of::<PathRasterizationVertex>();
    #[cfg(compact)]
    let end = {
        assert_eq!(size_of::<PathRasterizationVertex>(), 20);
        assert_eq!(size_of::<PathRasterizationStyle>(), 88);
        vertices_end.next_multiple_of(256) + 88 * paths.len()
    };
    #[cfg(not(compact))]
    let end = {
        assert_eq!(size_of::<PathRasterizationVertex>(), 104);
        vertices_end
    };
    let sprite_offset = end.next_multiple_of(AT);
    let capacity = sprite_offset + AT;
    let mut b = InstanceBuffer {
        metal_buffer: device.new_buffer(capacity as u64, MTLResourceOptions::StorageModeManaged),
        size: end - 1,
    };
    let base = b.metal_buffer.contents().cast::<u8>();
    // The CPU exclusively owns all capacity bytes until command encoding.
    unsafe { base.write_bytes(0xa5, capacity) };
    // One byte short and overflow must reject the entire upload before
    // writing any geometry or style. The draw itself later fits exactly.
    assert!(glass_paths::vertices(paths, &mut b, AT).is_none());
    b.size = end;
    assert!(glass_paths::vertices(paths, &mut b, usize::MAX).is_none());
    #[cfg(compact)]
    {
        assert!(glass_paths::vertices(paths, &mut b, usize::MAX - (vertices_end - AT)).is_none());
        assert_eq!(glass_paths::vertices(&[], &mut b, AT), Some((0, AT, AT)));
    }
    let clear = |start, n| {
        unsafe { std::slice::from_raw_parts(base.add(start), n) }
            .iter()
            .all(|v| *v == 0xa5)
    };
    // The composite must remain disjoint from both streams.
    b.size = sprite_offset + size_of::<PathSprite>() - 1;
    assert!(glass_paths::sprites(paths, &mut b, sprite_offset).is_none());
    assert!(clear(0, capacity));
    b.size += 1;
    assert_eq!(
        glass_paths::sprites(paths, &mut b, sprite_offset),
        Some((1, sprite_offset + size_of::<PathSprite>()))
    );
    assert!(clear(0, sprite_offset));
    unsafe { base.write_bytes(0xa5, capacity) };
    b.size = end;
    #[cfg(compact)]
    {
        let styles = vertices_end.next_multiple_of(256);
        assert_eq!(
            glass_paths::vertices(paths, &mut b, AT),
            Some((count, styles, end))
        );
        assert!(clear(vertices_end, styles - vertices_end));
        // Compare the encoded bytes without interpreting arbitrary buffer
        // contents as enum discriminants. Both repr(C) layouts are fully
        // initialized. The 72-byte Background includes an explicit pad.
        let bytes = unsafe { std::slice::from_raw_parts(base, capacity) };
        let mut cursor = AT;
        for (index, path) in paths.iter().enumerate() {
            let style = PathRasterizationStyle {
                color: path.color,
                bounds: path.clipped_bounds(),
            };
            let expected = unsafe {
                std::slice::from_raw_parts(
                    std::ptr::from_ref(&style).cast::<u8>(),
                    size_of_val(&style),
                )
            };
            let start = styles + index * expected.len();
            assert_eq!(&bytes[start..start + expected.len()], expected);
            for v in &path.vertices {
                let vertex = PathRasterizationVertex {
                    xy_position: v.xy_position,
                    st_position: v.st_position,
                    style_index: index as u32,
                };
                let expected = unsafe {
                    std::slice::from_raw_parts(
                        std::ptr::from_ref(&vertex).cast::<u8>(),
                        size_of_val(&vertex),
                    )
                };
                assert_eq!(&bytes[cursor..cursor + expected.len()], expected);
                cursor += expected.len();
            }
        }
        assert_eq!(cursor, vertices_end);
        assert!(clear(0, AT) && clear(end, capacity - end));
        unsafe { base.write_bytes(0xa5, capacity) };
    }
    b
}

// CPU-only upload checks for two larger batches. The second matches the
// chart counts using synthetic vertices and uneven path lengths.
#[cfg(compact)]
pub(super) fn check_batches(device: &Device) {
    let mut examples = paths(size(DevicePixels(513), DevicePixels(351)), false);
    let mut first = examples.remove(0);
    let last = examples.pop().unwrap();
    let vertex = first.vertices[0].clone();
    first.vertices.resize(189, vertex.clone());
    let exact = buffer(device, &[first, last]);
    assert_eq!(exact.size, 256 + 192 * 20 + 2 * 88);
    let mut batch = Vec::new();
    for order in 0..68 {
        let mut shape = paths(size(DevicePixels(513), DevicePixels(351)), false).remove(0);
        shape.order = order;
        shape.color = rgba(0x11334480 + order).into();
        shape.vertices.resize(
            match order {
                0 => 3,
                67 => 1179,
                _ => 591,
            },
            vertex.clone(),
        );
        batch.push(shape);
    }
    let dense = buffer(device, &batch);
    assert_eq!(dense.size - 256, 809824);
}

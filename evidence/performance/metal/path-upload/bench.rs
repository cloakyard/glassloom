// Compile against the GPUI and Metal types from the release probe. Only
// Path's private input fields are mirrored. No window or command submission.
use gpui::{Background, Bounds, ContentMask, Point, ScaledPixels, point, px, rgba, size};
use metal::{Device, MTLResourceOptions};
use std::hint::black_box;
use std::mem::{self, size_of};
use std::time::Instant;

// INSERT_TYPES

struct Vertex {
    xy_position: Point<ScaledPixels>,
    st_position: Point<f32>,
    _mask: ContentMask<ScaledPixels>,
}
struct Path<P: Clone + std::fmt::Debug + Default + PartialEq> {
    order: u32,
    vertices: Vec<Vertex>,
    bounds: Bounds<P>,
    content_mask: ContentMask<P>,
    color: Background,
}
impl Path<ScaledPixels> {
    fn clipped_bounds(&self) -> Bounds<ScaledPixels> {
        self.bounds.intersect(&self.content_mask.bounds)
    }
}

mod glass_paths;
const AT: usize = 256;
const COLOR: u8 = 0xa5;

fn make_paths(count: usize, points: usize, mixed: bool) -> Vec<Path<ScaledPixels>> {
    (0..count)
        .map(|i| {
            let x = if mixed { i % 3 } else { i } as f32 * 16.;
            let bounds = Bounds::new(point(px(x), px(1.25)), size(px(14.), px(42.))).scale(2.);
            let clip = Bounds::new(point(px(x + 1.), px(2.)), size(px(13.), px(19.))).scale(2.);
            let mask = ContentMask { bounds: clip };
            let vertices = (0..points)
                .map(|j| Vertex {
                    xy_position: point(px(x + (j % 12) as f32), px((j % 30) as f32)).scale(2.),
                    st_position: point((j % 7) as f32, (j % 3) as f32 * 0.5),
                    _mask: mask.clone(),
                })
                .collect();
            Path {
                order: if mixed { i as u32 } else { 0 },
                vertices,
                bounds,
                content_mask: mask,
                color: rgba(0x4383fa80 + i as u32).into(),
            }
        })
        .collect()
}

fn before(paths: &[Path<ScaledPixels>], buffer: &mut InstanceBuffer) -> (usize, usize, usize) {
    let first_path = &paths[0];
    // INSERT_VERTICES
    let vertex_end = AT + vertices_bytes_len;
    let offset = vertex_end.next_multiple_of(256);
    // INSERT_SPRITES
    let sprite_bytes_len = std::mem::size_of_val(sprites.as_slice());
    let end = offset + sprite_bytes_len;
    assert!(end <= buffer.size);
    unsafe {
        let base = buffer.metal_buffer.contents().cast::<u8>();
        std::ptr::copy_nonoverlapping(vertices.as_ptr().cast(), base.add(AT), vertices_bytes_len);
        std::ptr::copy_nonoverlapping(sprites.as_ptr().cast(), base.add(offset), sprite_bytes_len);
    }
    (vertices.len(), sprites.len(), end)
}

fn after(paths: &[Path<ScaledPixels>], buffer: &mut InstanceBuffer) -> (usize, usize, usize) {
    let (n, vertex_end) = glass_paths::vertices(paths, buffer, AT).unwrap();
    let (m, end) = glass_paths::sprites(paths, buffer, vertex_end.next_multiple_of(256)).unwrap();
    (n, m, end)
}

fn fill(buffer: &mut InstanceBuffer) {
    unsafe {
        buffer
            .metal_buffer
            .contents()
            .write_bytes(COLOR, buffer.size)
    };
}
fn inspect(buffer: &InstanceBuffer) -> &[u8] {
    unsafe { std::slice::from_raw_parts(buffer.metal_buffer.contents().cast(), buffer.size) }
}

fn check(paths: &[Path<ScaledPixels>], b: &mut InstanceBuffer) -> (usize, usize) {
    let full = b.size;
    fill(b);
    let dims = before(paths, b);
    let reference = inspect(b).to_vec();
    fill(b);
    b.size = dims.2;
    assert_eq!(after(paths, b), dims);
    b.size = full;
    assert!(reference == inspect(b));
    let vertex_bytes = dims.0 * size_of::<PathRasterizationVertex>();
    let sprites = dims.1 * size_of::<PathSprite>();
    let start = dims.2 - sprites;

    fill(b);
    b.size = AT + vertex_bytes - 1;
    assert!(glass_paths::vertices(paths, b, AT).is_none());
    b.size = dims.2 - 1;
    assert!(glass_paths::sprites(paths, b, start).is_none());
    b.size = full;
    assert!(glass_paths::vertices(paths, b, usize::MAX).is_none());
    assert!(glass_paths::sprites(paths, b, usize::MAX).is_none());
    assert!(inspect(b).iter().all(|&v| v == COLOR));
    (vertex_bytes, sprites)
}

fn main() {
    let device = Device::system_default().unwrap();
    let capacity = 2 * 1024 * 1024;
    let mut b = InstanceBuffer {
        metal_buffer: device.new_buffer(capacity as u64, MTLResourceOptions::StorageModeManaged),
        size: capacity,
    };
    assert_eq!(glass_paths::vertices(&[], &mut b, AT), Some((0, AT)));
    assert_eq!(glass_paths::sprites(&[], &mut b, AT), Some((0, AT)));
    check(&make_paths(1, 0, false), &mut b);
    eprintln!(
        "{} · {} bytes/vertex · {} bytes/sprite",
        device.name(),
        size_of::<PathRasterizationVertex>(),
        size_of::<PathSprite>()
    );
    println!("case,round,repeats,vertex_bytes,sprite_bytes,before_ns,after_ns");
    for (label, n, verts, mixed) in [
        ("triangle", 1, 3, false),
        ("curve", 1, 192, false),
        ("indicator", 8, 36, false),
        ("toolbar", 24, 96, false),
        ("overlap", 24, 96, true),
        ("dense", 64, 192, true),
    ] {
        let paths = make_paths(n, verts, mixed);
        let (v, s) = check(&paths, &mut b);
        let repeats = (1_500_000 / (n * verts)).clamp(64, 100_000);
        for round in 0..14 {
            let mut times = [0; 2];
            for i in [round % 2, 1 - round % 2] {
                let f = if i == 0 { before } else { after };
                let start = Instant::now();
                for _ in 0..repeats {
                    black_box(f(black_box(&paths), black_box(&mut b)));
                }
                times[i] = start.elapsed().as_nanos();
                black_box(inspect(&b));
            }
            if round >= 2 {
                println!(
                    "{label},{},{repeats},{v},{s},{},{}",
                    round - 1,
                    times[0],
                    times[1]
                );
            }
        }
    }
}

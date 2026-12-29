// The driver inserts both snapshot methods and the new entry type verbatim.
#![allow(dead_code)]
mod glass_region;
use glass_region::{Lens, Pass};
use metal::{CommandBufferRef, CommandQueue, Device, MTLPixelFormat, Texture, TextureRef};
use objc::rc::autoreleasepool;
use std::{cell::Cell, time::Instant};

struct Counted(Device, Cell<u32>);
impl Counted {
    fn new_texture(&self, desc: &metal::TextureDescriptorRef) -> Texture {
        self.1.set(self.1.get() + 1);
        self.0.new_texture(desc)
    }
}

// ENTRY
struct Old {
    device: Counted,
    glass_backdrops: Vec<Texture>,
}
impl Old {
    // BEFORE
}

struct New {
    device: Counted,
    glass_backdrops: Vec<GlassBackdrop>,
}
impl New {
    // AFTER
}

trait Pool {
    fn take(
        &mut self,
        source: &TextureRef,
        commands: &CommandBufferRef,
        viewport: [u32; 2],
        pass: &Pass,
    ) -> (&TextureRef, [f32; 2]);
    fn textures(&self) -> impl Iterator<Item = &Texture>;
    fn news(&self) -> u32;
}

impl Pool for Old {
    fn take(
        &mut self,
        src: &TextureRef,
        cb: &CommandBufferRef,
        _: [u32; 2],
        pass: &Pass,
    ) -> (&TextureRef, [f32; 2]) {
        self.snapshot_backdrop(src, cb, pass)
    }
    fn textures(&self) -> impl Iterator<Item = &Texture> {
        self.glass_backdrops.iter()
    }
    fn news(&self) -> u32 {
        self.device.1.get()
    }
}
impl Pool for New {
    fn take(
        &mut self,
        src: &TextureRef,
        cb: &CommandBufferRef,
        size: [u32; 2],
        pass: &Pass,
    ) -> (&TextureRef, [f32; 2]) {
        self.snapshot_backdrop(src, cb, size, pass)
    }
    fn textures(&self) -> impl Iterator<Item = &Texture> {
        self.glass_backdrops.iter().map(|t| &t.texture)
    }
    fn news(&self) -> u32 {
        self.device.1.get()
    }
}

fn pools(gpu: &Device) -> (Old, New) {
    let device = || Counted(gpu.clone(), Cell::default());
    (
        Old {
            device: device(),
            glass_backdrops: vec![],
        },
        New {
            device: device(),
            glass_backdrops: vec![],
        },
    )
}

const VIEW: [u32; 2] = [1920, 1088];
fn lens(view: [u32; 2], slot: u32, frost: f32, offset: f32) -> Pass {
    let w = (96 + 64 * slot) as f32;
    let q = Lens {
        bounds: [
            (view[0] as f32 - w) / 2. + offset,
            view[1] as f32 / 2. - 48.,
            w,
            96.,
        ],
        scale: 2.,
        bend: if frost == 0. { -8. } else { 90. },
        frost,
        strength: if frost == 0. { 0. } else { 0.5 },
        radius: 48.,
        flags: 0,
        single: true,
        standard: false,
        inactive: false,
        contrast: false,
        shadow: false,
    };
    let mut p = glass_region::plan(view, std::iter::once(q)).next().unwrap();
    // Force a full alignment test even though the planner now trims both axes.
    if view[0] % 16 == 0 && view[1] % 16 == 0 {
        p.blit = p.copy;
    }
    p
}

fn source(gpu: &Device, view: [u32; 2], format: MTLPixelFormat, phase: u8) -> Texture {
    let [w, h] = view.map(u64::from);
    let desc = metal::TextureDescriptor::new();
    desc.set_width(w);
    desc.set_height(h);
    desc.set_storage_mode(metal::MTLStorageMode::Shared);
    desc.set_pixel_format(format);
    let source = gpu.new_texture(&desc);
    let bytes: Vec<u8> = (0..w * h * 4)
        .map(|i| ((i / 3 + i / 701 + i / 110041) as u8).wrapping_add(phase))
        .collect();
    source.replace_region(
        metal::MTLRegion::new_2d(0, 0, w, h),
        0,
        bytes.as_ptr().cast(),
        w * 4,
    );
    source
}
fn submit(command: &CommandBufferRef) {
    command.commit();
    command.wait_until_completed();
    assert_eq!(command.status(), metal::MTLCommandBufferStatus::Completed);
}

fn pixels(
    pool: &mut impl Pool,
    gpu: &Device,
    queue: &CommandQueue,
    source: &TextureRef,
    view: [u32; 2],
    p: &Pass,
) -> Vec<u8> {
    let cb = queue.new_command_buffer();
    let (texture, origin) = pool.take(source, cb, view, p);
    let [x, y, w, h] = p.copy;
    assert_eq!(origin, [x as f32, y as f32]);
    assert_eq!((texture.width(), texture.height()), (w as u64, h as u64));
    assert_eq!(texture.pixel_format(), source.pixel_format());
    assert!(texture.mipmap_level_count() >= p.mip_levels as u64);
    // Aligned snapshots fill the complete chain. For a partial blit read
    // a central tile inside the valid area, away from the untouched margins.
    let blit = cb.new_blit_command_encoder();
    let mut buffers = vec![];
    for level in 0..p.mip_levels {
        let (w, h) = (u64::from(w >> level), u64::from(h >> level));
        let (x, y, w, h) = if p.copy == p.blit {
            (0, 0, w, h)
        } else {
            (w / 2 - 2, h / 2 - 2, 4, 4)
        };
        let stride = (w * 4).next_multiple_of(256);
        let buffer = gpu.new_buffer(stride * h, metal::MTLResourceOptions::StorageModeShared);
        blit.copy_from_texture_to_buffer(
            texture,
            0,
            level.into(),
            metal::MTLOrigin { x, y, z: 0 },
            metal::MTLSize::new(w, h, 1),
            &buffer,
            0,
            stride,
            stride * h,
            metal::MTLBlitOption::None,
        );
        buffers.push((buffer, stride, w));
    }
    blit.end_encoding();
    submit(cb);
    let mut bytes = vec![];
    for (buffer, stride, w) in buffers {
        // The buffer is shared, GPU writes have completed and stride includes padding.
        let data = unsafe {
            std::slice::from_raw_parts(buffer.contents().cast::<u8>(), buffer.length() as usize)
        };
        for row in data.chunks_exact(stride as usize) {
            bytes.extend_from_slice(&row[..w as usize * 4]);
        }
    }
    assert!(bytes.iter().any(|&v| v != bytes[0]));
    assert!(
        pool.textures().map(|t| t.width() * t.height()).sum::<u64>()
            <= u64::from(view[0]) * u64::from(view[1])
    );
    bytes
}

fn verify(gpu: &Device, queue: &CommandQueue) {
    let (mut old, mut new) = pools(gpu);
    let mut checked = 0;
    let mut levels = 0;
    let mut count = 0;
    let mut check = |new: &mut New, src: &TextureRef, size: [u32; 2], p: &Pass| {
        if size[0] % 16 == 0 && size[1] % 16 == 0 {
            assert_eq!(p.blit, p.copy);
        }
        let a = pixels(&mut old, gpu, queue, src, size, p);
        let b = pixels(new, gpu, queue, src, size, p);
        assert!(a == b);
        assert!(new.textures().count() <= 8);
        checked += a.len();
        levels += p.mip_levels;
        count += 1;
        b
    };
    let bgra = MTLPixelFormat::BGRA8Unorm;
    let a = source(gpu, VIEW, bgra, 0);
    let b = source(gpu, VIEW, bgra, 141);
    // Grow the mip chain, then keep it for Clear. Change the source and origin.
    let clear = lens(VIEW, 0, 0., 0.);
    assert_eq!(clear.mip_levels, 1);
    let initial = check(&mut new, &a, VIEW, &clear);
    check(&mut new, &a, VIEW, &lens(VIEW, 0, 12., 0.));
    let changed = check(&mut new, &b, VIEW, &lens(VIEW, 0, 0., 38.));
    assert!(initial != changed);
    assert_eq!((new.news(), new.textures().count()), (2, 1));
    // A same-size source with a different pixel format needs a separate texture.
    let rgba = source(gpu, VIEW, MTLPixelFormat::RGBA8Unorm, 80);
    check(&mut new, &rgba, VIEW, &clear);
    assert_eq!(new.news(), 3);
    for slot in 1..8 {
        check(&mut new, &a, VIEW, &lens(VIEW, slot, 12., 0.));
    }
    assert_eq!(new.textures().count(), 8);
    // Promote a middle entry. Evict only the oldest on the next miss.
    for slot in [1, 0, 1] {
        check(&mut new, &b, VIEW, &lens(VIEW, slot, 12., -30.));
    }
    assert_eq!(new.news(), 11);
    assert!(
        new.textures()
            .map(|t| t.width())
            .eq([320, 384, 448, 512, 576, 640, 192, 256])
    );
    // Same size hit after shrinking to a 256 x 192 drawable must shed every other entry.
    let small = [256, 192];
    check(
        &mut new,
        &source(gpu, small, bgra, 11),
        small,
        &lens(small, 1, 12., 0.),
    );
    assert_eq!((new.news(), new.textures().count()), (11, 1));
    let odd = [831, 639];
    let p = lens(odd, 0, 12., 0.);
    assert_ne!(p.copy, p.blit);
    let first = check(&mut new, &source(gpu, odd, bgra, 80), odd, &p);
    let next = check(&mut new, &source(gpu, odd, bgra, 110), odd, &p);
    assert!(first != next);
    // Replace the entire visible row. The transient slot must never pin
    // old sizes indefinitely when the next scene also fits the pool.
    let (_, mut next_row) = pools(gpu);
    for (start, misses) in [(0, 8), (8, 8), (8, 6), (8, 2), (8, 0)] {
        let news = next_row.news();
        for index in start..start + 8 {
            autoreleasepool(|| {
                check(&mut next_row, &a, VIEW, &lens(VIEW, index, 12., 6.));
            });
        }
        assert_eq!(next_row.news() - news, misses);
        assert_eq!(next_row.textures().count(), 8);
    }
    assert!(
        next_row
            .textures()
            .map(|t| t.width())
            .eq((8..16).map(|i| 192 + 64 * i))
    );
    // A long sequence of unique widths cannot retain the original row.
    let wide = [3840, 2160];
    let chart = source(gpu, wide, bgra, 42);
    let (_, mut stream) = pools(gpu);
    for index in 0..32 {
        autoreleasepool(|| {
            check(&mut stream, &chart, wide, &lens(wide, index, 12., 0.));
        });
        assert_eq!(stream.news(), index + 1);
    }
    assert_eq!(stream.textures().count(), 8);
    assert!(stream.textures().all(|t| t.width() >= 192 + 64 * 8));
    println!("verified {count} {levels} {checked}");
}

// Measure CPU encoding only. Drain the GPU outside each timed interval.
fn time(
    pool: &mut impl Pool,
    q: &CommandQueue,
    src: &TextureRef,
    passes: &[Pass],
    batch: usize,
) -> (u128, u32, u64) {
    let n = pool.news();
    let mut elapsed = 0;
    for frame in passes.chunks_exact(batch) {
        elapsed += autoreleasepool(|| {
            let cb = q.new_command_buffer();
            let start = Instant::now();
            for p in frame {
                pool.take(src, cb, VIEW, p);
            }
            let ns = start.elapsed().as_nanos();
            submit(cb);
            ns
        });
    }
    (
        elapsed,
        pool.news() - n,
        pool.textures().map(|t| t.allocated_size()).sum(),
    )
}

fn main() {
    let gpu = Device::system_default().expect("Metal required");
    let queue = gpu.new_command_queue();
    println!("{}", gpu.name());
    autoreleasepool(|| verify(&gpu, &queue));
    if std::env::args().any(|a| a == "--verify") {
        return;
    }
    let src = source(&gpu, VIEW, MTLPixelFormat::BGRA8Unorm, 11);
    for sizes in [1, 4, 5, 6, 8, 9, 10, 12, 16] {
        let (mut old, mut new) = pools(&gpu);
        let passes: Vec<_> = (0..sizes * (96 / sizes))
            .map(|i| lens(VIEW, i % sizes, 12., (i % 12) as f32 * 2.))
            .collect();
        let batch = if std::env::args().any(|a| a == "--bulk") {
            passes.len()
        } else {
            sizes as usize
        };
        for n in 0..24 {
            let mut before = || time(&mut old, &queue, &src, &passes, batch);
            let mut after = || time(&mut new, &queue, &src, &passes, batch);
            let (a, b) = if n % 2 == 0 {
                (before(), after())
            } else {
                let b = after();
                (before(), b)
            };
            if n >= 4 {
                println!(
                    "pair {sizes} {} {} {} {} {} {} {} {}",
                    n % 2,
                    passes.len(),
                    a.0,
                    b.0,
                    a.1,
                    b.1,
                    a.2,
                    b.2
                );
            }
        }
    }
}

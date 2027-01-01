//! Offscreen Vulkan A/B replay of the actual prepared Linux glass pass.
//! Run scripts/compare-linux --regions. No window, swapchain or compositor.
use gpui::{Bounds, ContentMask, ScaledPixels as Px, point, size};
use gpui_wgpu::wgpu;
use serde_json::json;
use std::time::{Duration, Instant};

// Use the renderer, shader includes and wgpu revision from the live port.
// Compare full and bounded snapshots, then isolate the final full-window blit.
include!("../../../.deps/gpui/crates/gpui_renderer_wgpu/src/liquid_glass.rs");

type Extent = (u32, u32);

#[test]
fn only_the_first_tint_reserves_a_turn_for_follow_up_input() {
    use gpui::GlassPreparation as Request;
    let pending = Warmup::new(gpu::TextureFormat::Rgba8Unorm, true, Request::SURFACE);
    let slot = pending.surface.as_ref().unwrap();
    let start = || *slot.first_tint.lock().unwrap();
    Warmup::presented(Some(&pending), None, Some(Request::SURFACE));
    assert_eq!(start(), None);
    let tint = Some(Request::SURFACE | Request::REVEAL);
    Warmup::presented(Some(&pending), None, tint);
    let first = start().unwrap();
    Warmup::presented(Some(&pending), None, tint);
    assert_eq!(start(), Some(first));
    Warmup::presented(Some(&pending), None, Some(Request::SURFACE)); // dismissed
    assert_eq!(start(), None);
    Warmup::presented(Some(&pending), None, tint);
    Warmup::presented(Some(&pending), None, None); // strength changed without another request
    assert_eq!(start(), None);

    let hardware = Warmup::new(gpu::TextureFormat::Rgba8Unorm, false, Request::LIFTED);
    Warmup::presented(Some(&hardware), None, tint);
    assert!(hardware.surface.is_none());
}

#[test]
fn standalone_shader_cannot_receive_web_bevels_or_positive_zoom() {
    let mut item = lens((64, 64), 0., 0., 1., 0.5);
    for vertical in [false, true] {
        item.vertical = vertical;
        for depth in [-3., 0., 0.2] {
            item.diameters[2] = depth;
            assert_eq!(standalone(&item), depth <= 0.);
            assert_eq!(material(&item)[19] as u32 & 28, 0);
        }
    }
}

#[test]
fn concurrent_reveals_and_lift_completion_claim_one_surface_draw() {
    use std::sync::Barrier;
    use std::thread;

    let warmup = Warmup::new(
        gpu::TextureFormat::Rgba8Unorm,
        true,
        gpui::GlassPreparation::LIFTED,
    );
    let slot = warmup.surface.as_ref().unwrap();
    let start = &Barrier::new(4);
    let claimed = thread::scope(|scope| {
        let handles = [true, false, false, false].map(|finish| {
            scope.spawn(move || {
                start.wait();
                if finish {
                    slot.finish_lift()
                } else {
                    slot.request()
                }
            })
        });
        handles
            .into_iter()
            .map(|handle| usize::from(handle.join().unwrap()))
            .sum::<usize>()
    });
    assert_eq!(claimed, 1);
    assert!(!slot.request());
}

fn rect(x: f32, y: f32, w: f32, h: f32) -> Bounds<Px> {
    Bounds::new(point(Px(x), Px(y)), size(Px(w), Px(h)))
}

fn lens((w, h): Extent, x: f32, y: f32, scale: f32, strength: f32) -> GlassBackdrop {
    let viewport = rect(0., 0., w as f32, h as f32);
    let frost = if strength <= 0.5 {
        0.45 + 15.1 * strength
    } else {
        8. + 44. * (strength - 0.5)
    };
    GlassBackdrop {
        order: 0,
        bounds: rect(x, y, 29. * scale, 22. * scale),
        content_mask: ContentMask { bounds: viewport },
        viewport,
        radius: 11. * scale,
        scale,
        bend: -3. * scale,
        frost: frost * scale,
        strength,
        brightness: 0.,
        finish: Default::default(),
        group_edge: Default::default(),
        shape_flags: 0,
        shape_radii: [0.; 4],
        center_offset: 0.,
        spacing: 0.,
        members: 1,
        vertical: false,
        diameters: [0.; 3],
        button: false,
        dark: false,
        increased_contrast: false,
        inactive: false,
        opacity: 1.,
    }
}

fn pixels(regions: &[Region]) -> u64 {
    regions
        .iter()
        .map(|r| u64::from(r.right - r.x) * u64::from(r.bottom - r.y))
        .sum()
}

struct Probe {
    device: gpu::Device,
    queue: gpu::Queue,
}

impl Probe {
    fn finish(&self, encoder: gpu::CommandEncoder) {
        let index = self.queue.submit([encoder.finish()]).unwrap();
        self.device
            .poll(gpu::PollType::Wait {
                submission_index: Some(index),
                timeout: Some(Duration::from_secs(30)),
            })
            .unwrap();
    }

    fn read(&self, target: &gpu::Texture) -> Vec<u8> {
        let pitch = (target.width() * 4).next_multiple_of(gpu::COPY_BYTES_PER_ROW_ALIGNMENT);
        let buffer = self.device.create_buffer(&gpu::BufferDescriptor {
            label: None,
            size: u64::from(pitch) * u64::from(target.height()),
            usage: gpu::BufferUsages::COPY_DST | gpu::BufferUsages::MAP_READ,
            mapped_at_creation: false,
        });
        let mut encoder = self.device.create_command_encoder(&Default::default());
        encoder.copy_texture_to_buffer(
            target.as_image_copy(),
            gpu::TexelCopyBufferInfo {
                buffer: &buffer,
                layout: gpu::TexelCopyBufferLayout {
                    offset: 0,
                    bytes_per_row: Some(pitch),
                    rows_per_image: None,
                },
            },
            target.size(),
        );
        self.finish(encoder);
        let data = self.map_read(&buffer);
        let width = target.width() as usize * 4;
        if width == pitch as usize {
            return data.to_vec();
        }
        let mut image = Vec::with_capacity(width * target.height() as usize);
        for row in data.chunks_exact(pitch as usize) {
            image.extend_from_slice(&row[..width]);
        }
        image
    }

    fn map_read(&self, buffer: &gpu::Buffer) -> gpu::BufferView {
        buffer
            .slice(..)
            .map_async(gpu::MapMode::Read, |r| r.unwrap());
        self.device
            .poll(gpu::PollType::Wait {
                submission_index: None,
                timeout: Some(Duration::from_secs(30)),
            })
            .unwrap();
        buffer.slice(..).get_mapped_range().unwrap()
    }

    // Resolve both paths together after the last frame. Keep query readback
    // outside the timed commands. Each sample has two ticks per path.
    fn elapsed_ns(&self, queries: &gpu::QuerySet, samples: usize) -> [Vec<u64>; 2] {
        let count = (4 * samples) as u32;
        let size = u64::from(count) * 8;
        let buffer = |usage| {
            self.device.create_buffer(&gpu::BufferDescriptor {
                label: Some("backdrop timing"),
                size,
                usage,
                mapped_at_creation: false,
            })
        };
        let resolved = buffer(gpu::BufferUsages::QUERY_RESOLVE | gpu::BufferUsages::COPY_SRC);
        let staged = buffer(gpu::BufferUsages::COPY_DST | gpu::BufferUsages::MAP_READ);
        let mut encoder = self.device.create_command_encoder(&Default::default());
        encoder.resolve_query_set(queries, 0..count, &resolved, 0);
        encoder.copy_buffer_to_buffer(&resolved, 0, &staged, 0, size);
        self.finish(encoder);
        let bytes = self.map_read(&staged);
        let ticks: &[u64] = bytemuck::cast_slice(&bytes);
        let period = f64::from(self.queue.get_timestamp_period());
        [0, 2].map(|i| {
            ticks
                .chunks_exact(4)
                .filter_map(|frame| {
                    // A reset or an unresolved pair cannot yield a duration.
                    (frame[i + 1] > frame[i])
                        .then(|| ((frame[i + 1] - frame[i]) as f64 * period).round() as u64)
                })
                .collect()
        })
    }

    fn frame(&self, dims: Extent, format: gpu::TextureFormat) -> gpu::TextureView {
        self.device
            .create_texture(&gpu::TextureDescriptor {
                label: Some("readable frame"),
                size: gpu::Extent3d {
                    width: dims.0,
                    height: dims.1,
                    depth_or_array_layers: 1,
                },
                mip_level_count: 1,
                sample_count: 1,
                dimension: gpu::TextureDimension::D2,
                format,
                texture_binding_view_dimension: None,
                view_formats: &[],
                usage: gpu::TextureUsages::RENDER_ATTACHMENT
                    | gpu::TextureUsages::TEXTURE_BINDING
                    | gpu::TextureUsages::COPY_SRC
                    | gpu::TextureUsages::COPY_DST,
            })
            .create_view(&Default::default())
    }

    // Count live suballocations. Vulkan can keep empty blocks in reserve
    // after a resize, so reserved capacity is not a measure of live images.
    fn live_allocations(&self) -> (usize, u64) {
        let report = self
            .device
            .generate_allocator_report()
            .expect("Vulkan allocator report");
        (report.allocations.len(), report.total_allocated_bytes)
    }

    // Compare one prepared draw per snapshot with the exact same inputs
    // submitted as a GPUI backdrop range. Alternate which path goes first.
    fn check_batches(
        &self,
        layout: &str,
        dims: Extent,
        count: usize,
        samples: usize,
    ) -> serde_json::Value {
        let (w, h) = dims;
        let format = gpu::TextureFormat::Bgra8Unorm;
        let mixed = layout == "mixed";
        let shared = layout == "shared";
        let mut serial = GlassTarget::for_format(&self.device, format, mixed, None);
        let mut batched = GlassTarget::for_format(&self.device, format, mixed, Some(&serial));
        let scene = self.frame(dims, format);
        let mut input = vec![0; (w * h * 4) as usize];
        for (i, pixel) in input.chunks_exact_mut(4).enumerate() {
            let i = i as u32;
            let v = (i ^ (i / w)).wrapping_mul(0x9e3779b9);
            pixel.copy_from_slice(&[v as u8, (v >> 10) as u8, (v >> 20) as u8, 255]);
        }
        let mut times = [Vec::with_capacity(samples), Vec::with_capacity(samples)];
        let queries = self
            .device
            .features()
            .contains(gpu::Features::TIMESTAMP_QUERY_INSIDE_ENCODERS)
            .then(|| {
                self.device.create_query_set(&gpu::QuerySetDescriptor {
                    label: Some("ordered glass batches"),
                    ty: gpu::QueryType::Timestamp,
                    count: (4 * samples) as u32,
                })
            });
        let mut totals = [[0u64; 4]; 2];
        // Match the native frame study's 48 pt controls and 84 pt row pitch.
        let pitch = if layout == "sparse" { 110. } else { 56. };
        let cols = count.min(8);
        let rows = count.div_ceil(cols);
        let members = if shared { cols } else { 1 };
        let width = pitch * (cols - 1) as f32 + 48.;
        let n = count / members;
        // Break the mixed primitive stream at a nonzero slot. The second
        // range also crosses a material page and a scheduling window.
        let singles: Vec<_> = (0..n).map(|i| i..i + 1).collect();
        let cut = if mixed { 3 } else { 0 };
        let ranges = [0..cut, cut..n];
        let paths = [singles.as_slice(), &ranges[usize::from(!mixed)..]];
        for frame in 0..samples + 2 {
            let scale = if mixed { [1., 1.5, 2.][frame % 3] } else { 2. };
            let mut lenses = Vec::with_capacity(n);
            for i in (0..count).step_by(members) {
                let x = (w as f32 - scale * width) * 0.5
                    + (i % cols) as f32 * pitch * scale
                    + (frame % 8) as f32 * 0.5;
                let y = (h as f32 - scale * (84. * (rows - 1) as f32 + 48.)) * 0.5
                    + (i / cols) as f32 * 84. * scale;
                let mut g = lens(dims, x, y, scale, 0.5);
                g.bounds = rect(
                    x,
                    y,
                    if shared { width * scale } else { 48. * scale },
                    48. * scale,
                );
                g.bend = 45. * scale;
                g.radius = 24. * scale;
                g.spacing = -scale;
                if shared {
                    g.members = members as u8;
                    g.center_offset = (width - 48.) * 0.5 * scale;
                    g.spacing = 32. * scale;
                } else if mixed {
                    // Mixed depths and pipelines. The clip changes even on
                    // identical material slots. Include fully clipped paints.
                    g = lens(
                        dims,
                        (i % 8) as f32 * 41.25 - 3.75,
                        (i / 8) as f32 * 28.5,
                        scale,
                        [0., 0.5, 0.5, 1.][i % 4],
                    );
                    g.opacity = if i % 3 == 0 { 0.6 } else { 1. };
                    g.button = i % 11 == 1;
                    g.increased_contrast = i % 13 == 0;
                    if i % 8 == 2 {
                        // Small joined circles with changing orientation,
                        // reflection, shadow and fractional clipping.
                        g.vertical = i % 16 == 2;
                        g.dark = frame % 2 == 1;
                        let (width, height) = if g.vertical { (18., 60.) } else { (60., 18.) };
                        let origin = g.bounds.origin;
                        g.bounds = rect(origin.x.0, origin.y.0, width * scale, height * scale);
                        g.members = 3;
                        g.radius = 9. * scale;
                        g.center_offset = 21. * scale;
                        g.spacing = 12. * scale;
                        g.bend = [12., 45., 65.][(i / 8) % 3] * scale;
                        g.group_edge = gpui::GlassGroupEdge::new(1., 1.)
                            .with_shadow(1.)
                            .with_diffusion(1.);
                    }
                    if i % 5 == 0 {
                        g.content_mask.bounds = rect((frame % 7) as f32 * 30., 0., 114.5, 135.);
                    }
                }
                lenses.push(g);
            }
            if mixed && frame % 2 == 1 {
                lenses.reverse();
            }
            let mut reference = None;
            for path in [frame % 2, 1 - frame % 2] {
                let target = if path == 0 { &mut serial } else { &mut batched };
                target.prepare_frame(&self.device, &self.queue, dims, true, &lenses);
                if path == 0 {
                    // Retain the wider pre-batching margin for the control.
                    // The two paths still read the same material uniforms.
                    for (index, g) in lenses.iter().enumerate().filter(|(_, g)| g.members > 1) {
                        let page = &mut target.materials[index / PAGE_SLOTS];
                        page.footprints[index % PAGE_SLOTS] =
                            Footprint::from_lens(sampling::Lens::from(&material(g)), dims);
                    }
                }
                self.queue.write_texture(
                    scene.texture().as_image_copy(),
                    &input,
                    gpu::TexelCopyBufferLayout {
                        offset: 0,
                        bytes_per_row: Some(4 * w),
                        rows_per_image: None,
                    },
                    scene.texture().size(),
                );
                self.finish(self.device.create_command_encoder(&Default::default()));
                let stamp = queries
                    .as_ref()
                    .filter(|_| frame >= 2)
                    .map(|set| (set, ((frame - 2) * 4 + path * 2) as u32));
                let start = Instant::now();
                let mut encoder = self.device.create_command_encoder(&Default::default());
                if let Some((set, index)) = stamp {
                    encoder.write_timestamp(set, index);
                }
                for r in paths[path] {
                    target.draw_prepared(&mut encoder, &scene, r.start, &lenses[r.clone()]);
                }
                if let Some((set, index)) = stamp {
                    encoder.write_timestamp(set, index + 1);
                }
                let commands = encoder.finish();
                let nanos = start.elapsed().as_nanos() as u64;
                let id = self.queue.submit([commands]).unwrap();
                self.device
                    .poll(gpu::PollType::Wait {
                        submission_index: Some(id),
                        timeout: Some(Duration::from_secs(30)),
                    })
                    .unwrap();
                let actual = self.read(scene.texture());
                if let Some(expected) = &reference {
                    assert!(
                        &actual == expected,
                        "batch changed pixels in {layout} {dims:?}, frame {frame}"
                    );
                } else {
                    assert!(actual != input, "missing lenses");
                    reference = Some(actual);
                }
                if frame < 2 {
                    continue;
                }
                times[path].push(nanos);
                for r in paths[path] {
                    target.prepared_batches(r.start, &lenses[r.clone()], |batch| {
                        let work = &mut totals[path];
                        work[0] += batch.iter().map(|d| d.read.levels).max().unwrap() as u64;
                        for draw in batch {
                            if let Some((base, filters)) = draw.read.regions().split_first() {
                                work[1] += 1;
                                work[2] += base.pixels();
                                work[3] += pixels(filters);
                            }
                        }
                    });
                }
            }
            input.rotate_left(4);
        }
        for (original, optimized) in totals[0].iter().zip(totals[1]) {
            assert!(optimized <= *original, "more work in {layout}: {totals:?}");
        }
        if layout == "sparse" {
            assert!(totals[1][0] < totals[0][0]);
        }
        if (layout == "toolbar" && count > 1) || shared {
            assert!(totals[1][2] < totals[0][2] && totals[1][3] < totals[0][3]);
        }
        let mut device_times = queries
            .as_ref()
            .map(|set| self.elapsed_ns(set, samples))
            .unwrap_or_default();
        let summarize = |ns: &mut [u64]| {
            if ns.len() != samples {
                return (None, None);
            }
            ns.sort_unstable();
            let median = (ns[(samples - 1) / 2] as f64 + ns[samples / 2] as f64) / 2000.;
            let p95 = (samples >= 20).then(|| ns[(samples * 95).div_ceil(100) - 1] as f64 / 1000.);
            (Some(median), p95)
        };
        let results = [0, 1].map(|path| {
            let (encode, encode_tail) = summarize(&mut times[path]);
            let (vulkan, vulkan_tail) = summarize(&mut device_times[path]);
            let [passes, copies, base, filtered] = totals[path];
            json!({
                "passes": passes, "copies": copies, "base_pixels": base, "filtered_pixels": filtered,
                "median_encode_us": encode, "p95_encode_us": encode_tail,
                "median_vulkan_us": vulkan, "p95_vulkan_us": vulkan_tail
            })
        });
        json!({"layout":layout,"extent":dims,"controls":count,"lenses":n,"matching_frames":samples+2,
            "serial":results[0],"batched":results[1]})
    }

    fn check_storage(&self) -> serde_json::Value {
        let mut glass =
            GlassTarget::for_format(&self.device, gpu::TextureFormat::Bgra8Unorm, false, None);
        let baseline = self.live_allocations();
        let extent = (3840, 2160);
        // Isolate the snapshot itself, without a scene, swapchain or uniforms.
        glass.ensure_images(&self.device, extent, true, 1);
        let clear = self.live_allocations().1 - baseline.1;
        glass.ensure_images(&self.device, extent, true, MAX_LEVELS as u32);
        let full = self.live_allocations().1 - baseline.1;
        assert!(clear > 0 && clear <= full);
        glass.release_frame();
        assert_eq!(
            self.live_allocations(),
            baseline,
            "snapshot remained allocated"
        );
        json!({"extent": extent, "base_bytes": clear, "full_bytes": full})
    }

    // Read back the real direct and intermediate paths against a full
    // five-level snapshot. In particular, rotating a non-square frame
    // must invalidate sampling coordinates even for identical uniforms.
    fn check_lifecycle(&self, cycles: usize) -> serde_json::Value {
        let format = gpu::TextureFormat::Bgra8Unorm;
        let mut live = GlassTarget::for_format(&self.device, format, false, None);
        let mut reference = GlassTarget::for_format(&self.device, format, false, Some(&live));
        let wide = (131, 79);
        let tall = (79, 131);
        let mut frames = 0;
        let mut observed = Vec::new();
        let mut compiled = None;
        // Flush device initialization uploads before measuring an idle queue.
        self.finish(self.device.create_command_encoder(&Default::default()));
        let idle = self.live_allocations();
        for cycle in 0..cycles {
            let direct = cycle % 2 == 0;
            let mut previous_buffer = None;
            let mut previous_texture = None;
            // Cover the entire mip chain, reuse it going down, and release
            // the extra levels on resize. The deeper lens comes last.
            for (step, (extent, strength, levels)) in [
                (wide, 0., 1),
                (wide, 0.05, 2),
                (wide, 0.2, 3),
                (wide, 0.5, 4),
                (wide, 1., 5),
                (wide, 0., 5),
                (tall, 0., 1),
                (tall, 0., 1),
            ]
            .into_iter()
            .enumerate()
            {
                let (w, h) = extent;
                let direct = if step == 7 { !direct } else { direct };
                let frame = self.frame(extent, format);
                let source: Vec<u8> = (0..w * h)
                    .flat_map(|i| {
                        let v = (i ^ (frames + 1) * 127).wrapping_mul(0x9e3779b9);
                        [v as u8, (v >> 10) as u8, (v >> 20) as u8, 255]
                    })
                    .collect();
                self.queue.write_texture(
                    frame.texture().as_image_copy(),
                    &source,
                    gpu::TexelCopyBufferLayout {
                        offset: 0,
                        bytes_per_row: Some(4 * w),
                        rows_per_image: None,
                    },
                    frame.texture().size(),
                );
                let lenses = [
                    lens(extent, 29.25, 19.5, 1., 0.),
                    lens(extent, 45., 29., 1., strength),
                ];
                // Leave the second slot unused on resize, then restore it.
                let lenses = &lenses[..if step == 6 { 1 } else { 2 }];
                let uploaded =
                    live.prepare_frame(&self.device, &self.queue, extent, direct, lenses);
                let snapshot = live.snapshot();
                assert_eq!(snapshot.texture.mip_level_count(), levels);
                if cycle == 0 {
                    observed.push(snapshot.texture.mip_level_count());
                }
                assert_eq!(snapshot.mips.len() + 1, levels as usize);
                assert_eq!(live.intermediate.is_none(), direct);
                if let Some(buffer) = &previous_buffer {
                    assert_eq!(buffer, &live.materials[0].buffer);
                    assert_eq!(uploaded, if step < 6 { MATERIAL_BYTES } else { 0 });
                    let reused = previous_texture.as_ref() == Some(&snapshot.texture);
                    assert_eq!(reused, step == 5 || step == 7);
                }
                previous_buffer = Some(live.materials[0].buffer.clone());
                previous_texture = Some(snapshot.texture.clone());

                // Seed the fallback from the same source as the direct path.
                let output = self.frame(extent, format);
                let scene = live.target(&frame);
                let mut encoder = self.device.create_command_encoder(&Default::default());
                if !direct {
                    let seed = group(&self.device, &live.copy, &frame, &live.sampler, None);
                    let mut paint = pass(
                        &mut encoder,
                        scene,
                        gpu::LoadOp::Clear(gpu::Color::TRANSPARENT),
                    );
                    paint.set_pipeline(&live.copy);
                    paint.set_bind_group(0, &seed, &[]);
                    paint.draw(0..3, 0..1);
                }
                reference.ensure_images(&self.device, extent, true, MAX_LEVELS as u32);
                encoder.copy_texture_to_texture(
                    frame.texture().as_image_copy(),
                    output.texture().as_image_copy(),
                    frame.texture().size(),
                );
                for g in lenses {
                    reference.draw_regions(
                        &self.device,
                        &mut encoder,
                        &output,
                        g,
                        &material(g),
                        &full_regions(w, h),
                    );
                }
                live.draw_prepared(&mut encoder, scene, 0, lenses);
                live.present(&mut encoder, &frame);
                self.finish(encoder);
                let actual = self.read(frame.texture());
                assert!(actual != source, "missing glass at {cycle}/{step}");
                assert!(
                    actual == self.read(output.texture()),
                    "stale frame at {cycle}/{step}"
                );
                frames += 1;
            }
            drop((previous_buffer, previous_texture));
            live.release_frame();
            reference.release_frame();
            // Both readbacks have completed. Every dismissal must restore
            // the initial allocation count and bytes on this device.
            assert_eq!(
                self.live_allocations(),
                idle,
                "live allocations after cycle {cycle}"
            );
            assert!(
                live.snapshot.is_none() && live.intermediate.is_none() && live.materials.is_empty()
            );
            let pipeline = live.lens.get().unwrap();
            assert_eq!(compiled.get_or_insert_with(|| pipeline.clone()), pipeline);
        }
        let (count, bytes) = idle;
        json!({"cycles": cycles, "matching_frames": frames, "levels": observed,
               "idle_allocations": count, "idle_bytes": bytes})
    }

    // Reuse a deep snapshot across both flat finishes, then restore blur.
    // Match the D3D11 plate geometry and vary the input to expose stale texels.
    fn check_flat(&self) -> serde_json::Value {
        let dims @ (w, h) = (256, 192);
        let format = gpu::TextureFormat::Bgra8Unorm;
        let mut live = GlassTarget::for_format(&self.device, format, false, None);
        let reference = GlassTarget::new(&self.device, dims, format, true, false, Some(&live));
        let frame = self.frame(dims, format);
        let full = self.frame(dims, format);
        let mut plate = lens(dims, 80.5, 48.25, 2., 0.);
        plate.bounds = rect(80.5, 48.25, 96., 96.);
        plate.radius = 48.;
        plate.members = 0;
        plate.bend = 0.;
        plate.brightness = 0.87;
        plate.finish.saturation = 1.;
        let mut runs = Vec::new();
        for (strength, frost, levels) in [
            (0.9951, 27., 5),
            (1., 27., 1),
            (0.47, 0., 1),
            (0.47, 27., 5),
        ] {
            plate.strength = strength;
            plate.frost = frost;
            let lenses = std::slice::from_ref(&plate);
            live.prepare_frame(&self.device, &self.queue, dims, true, lenses);
            let read = live.materials[0].footprints[0];
            assert_eq!(read.levels, levels);
            let input: Vec<u8> = (0..w * h)
                .flat_map(|i| {
                    let v = (i % w + 3 * (i / w) + runs.len() as u32 * 41) as u8;
                    [v, 255 - v, v, 255]
                })
                .collect();
            for scene in [&frame, &full] {
                self.queue.write_texture(
                    scene.texture().as_image_copy(),
                    &input,
                    gpu::TexelCopyBufferLayout {
                        offset: 0,
                        bytes_per_row: Some(4 * w),
                        rows_per_image: None,
                    },
                    scene.texture().size(),
                );
            }
            let mut encoder = self.device.create_command_encoder(&Default::default());
            reference.draw_regions(
                &self.device,
                &mut encoder,
                &full,
                &plate,
                &material(&plate),
                &full_regions(w, h),
            );
            live.draw_prepared(&mut encoder, &frame, 0, lenses);
            self.finish(encoder);
            let actual = self.read(frame.texture());
            assert!(
                actual != input && actual == self.read(full.texture()),
                "plate {strength}/{frost}"
            );
            let base = read.regions[0];
            if levels == 1 {
                assert_eq!(
                    [base.x, base.y, base.right, base.bottom],
                    [76, 44, 181, 149]
                );
                // Both draws use the same shader. Check the unfiltered center independently.
                let center = 4 * (96 * w as usize + 128);
                for i in center..center + 3 {
                    let expected =
                        f32::from(input[i]) * (1. - strength) + 255. * plate.brightness * strength;
                    assert!(actual[i].abs_diff(expected.round() as u8) <= 1);
                }
            }
            runs.push(json!({"strength":strength,"frost":frost,"levels":levels,"base_pixels":base.pixels()}));
        }
        json!(runs)
    }

    // Keep the old bounded, four-level pass as the control. Both paths
    // render directly, use the same pipeline and wait for queue completion.
    // Compare uniform and sampling-region reuse against rebuilding both.
    // Both paths use the same regions, textures, pipeline and draw order.
    fn compare_materials(&self, strength: f32) -> serde_json::Value {
        let dims = (433, 197);
        let (w, h) = dims;
        let format = gpu::TextureFormat::Bgra8Unorm;
        let mut target = GlassTarget::new(&self.device, dims, format, true, true, None);
        let scene = self.frame(dims, format);
        let input: Vec<u8> = (0..w * h)
            .flat_map(|i| {
                let x = ((i % w + 3 * (i / w)) % 256) as u8;
                [x, 255 - x, x, 255]
            })
            .collect();
        let mut lenses: Vec<_> = (0..24)
            .map(|i| {
                lens(
                    dims,
                    28. + (i % 8) as f32 * 52.,
                    24. + (i / 8) as f32 * 44.,
                    1.,
                    strength,
                )
            })
            .collect();
        let mut timings = Vec::new();
        let mut bindings = Vec::new();
        let mut buffer = None;
        // Warm up four frames. Measure 32 stationary or single-slider frames,
        // then cross a page boundary, switch pipeline, reorder and shrink.
        for frame in 0..40 {
            match frame {
                36 => {
                    for i in 0..10 {
                        let mut g = lens(dims, 20. + i as f32 * 43., 172., 1., 0.5);
                        g.button = i == 0;
                        lenses.push(g);
                    }
                }
                37 => lenses.reverse(),
                38 => lenses.truncate(3),
                39 => lenses[0].inactive = true,
                _ if frame % 2 == 1 => lenses[7].bounds.origin.x.0 += 0.5,
                _ => {}
            }
            let mut result = None;
            let mut times = [0; 2];
            for path in [frame % 2, 1 - frame % 2] {
                self.queue.write_texture(
                    scene.texture().as_image_copy(),
                    &input,
                    gpu::TexelCopyBufferLayout {
                        offset: 0,
                        bytes_per_row: Some(4 * w),
                        rows_per_image: Some(h),
                    },
                    scene.texture().size(),
                );
                self.finish(self.device.create_command_encoder(&Default::default()));
                let start = Instant::now();
                let mut encoder = self.device.create_command_encoder(&Default::default());
                let uploaded = if path == 1 {
                    target.prepare_frame(&self.device, &self.queue, dims, true, &lenses)
                } else {
                    0
                };
                for (i, g) in lenses.iter().enumerate() {
                    if path == 0 {
                        target.draw(&self.device, &mut encoder, &scene, g);
                    } else {
                        target.draw_prepared(&mut encoder, &scene, i, std::slice::from_ref(g));
                    }
                }
                let commands = encoder.finish();
                times[path] = start.elapsed().as_micros() as u64;
                let id = self.queue.submit([commands]).unwrap();
                self.device
                    .poll(gpu::PollType::Wait {
                        submission_index: Some(id),
                        timeout: Some(Duration::from_secs(30)),
                    })
                    .unwrap();
                if path == 1 {
                    assert_eq!(target.materials.len(), lenses.len().div_ceil(PAGE_SLOTS));
                    let page = &target.materials[0];
                    if frame == 0 {
                        buffer = Some(page.buffer.clone());
                        bindings = page.bindings.clone();
                    } else if frame < 36 {
                        assert_eq!(uploaded, if frame % 2 == 0 { 0 } else { MATERIAL_BYTES });
                        assert_eq!(buffer.as_ref().unwrap(), &page.buffer);
                        assert_eq!(bindings, page.bindings);
                    }
                }
                let pixels = self.read(scene.texture());
                if let Some(previous) = result {
                    assert!(pixels == previous, "stale uniform at frame {frame}");
                } else {
                    assert!(pixels != input);
                }
                result = Some(pixels);
            }
            if (4..36).contains(&frame) {
                timings.push(times);
            }
        }
        json!({"strength":strength, "size":dims,"controls":24,"matching_frames":40,
            "stationary_bytes":0,"single_change_bytes":MATERIAL_BYTES,"paired_encode_us":timings})
    }

    fn compare_mips(&self, scale: f32, strength: f32) -> serde_json::Value {
        let dims = (1920, 1080);
        let (w, h) = dims;
        let format = gpu::TextureFormat::Bgra8Unorm;
        let target = GlassTarget::new(&self.device, dims, format, true, false, None);
        let view = self.frame(dims, format);
        let bytes: Vec<u8> = (0..w * h)
            .flat_map(|i| {
                let v = ((i % w + 3 * (i / w)) % 256) as u8;
                [v, 255 - v, v, 255]
            })
            .collect();
        let mut pairs = Vec::new();
        let mut work = [[0u64; 2]; 2];
        for frame in 0..36 {
            let lenses = std::array::from_fn::<_, 8, _>(|i| {
                let x = 960. + (i as f32 - 3.5) * 56. * scale + (frame % 12) as f32 * 0.5;
                let mut g = lens(dims, x, 540.25, scale, strength);
                let r = 24. * scale;
                g.bounds = rect(x - r, 540.25 - r, 2. * r, 2. * r);
                g.radius = r;
                g.bend = 45. * scale;
                g
            });
            let mut elapsed = [0; 2];
            let mut reference = None;
            for path in [frame % 2, 1 - frame % 2] {
                self.queue.write_texture(
                    view.texture().as_image_copy(),
                    &bytes,
                    gpu::TexelCopyBufferLayout {
                        offset: 0,
                        bytes_per_row: Some(w * 4),
                        rows_per_image: None,
                    },
                    view.texture().size(),
                );
                self.finish(self.device.create_command_encoder(&Default::default()));
                let start = Instant::now();
                let mut encoder = self.device.create_command_encoder(&Default::default());
                for g in &lenses {
                    if path == 0 {
                        let params = material(g);
                        let regions = backdrop_regions(
                            sampling::Lens::from(&params),
                            w,
                            h,
                            target.snapshot().mips.len(),
                        );
                        target.draw_regions(
                            &self.device,
                            &mut encoder,
                            &view,
                            g,
                            &params,
                            &regions,
                        );
                    } else {
                        target.draw(&self.device, &mut encoder, &view, g);
                    }
                }
                self.finish(encoder);
                elapsed[path] = start.elapsed().as_micros() as u64;
                if frame < 4 {
                    let actual = self.read(view.texture());
                    assert!(actual != bytes, "invisible lens");
                    if let Some(expected) = &reference {
                        assert!(&actual == expected, "depth-dependent pixels");
                    }
                    reference = Some(actual);
                }
            }
            if frame >= 4 {
                for g in &lenses {
                    let sample = sampling::Lens::from(&material(g));
                    for (path, depth) in
                        [target.snapshot().mips.len(), sample.sampled_mip() as usize]
                            .into_iter()
                            .enumerate()
                    {
                        let levels = backdrop_regions(sample, w, h, depth);
                        work[path][0] += pixels(&levels[..1]);
                        work[path][1] += pixels(&levels[1..]);
                    }
                }
                pairs.push(elapsed);
            }
        }
        json!({"size":dims,"scale":scale,"strength":strength,"controls":8,"matching_frames":4,
               "copied_and_filtered_pixels":work,"paired_us":pairs})
    }

    // Serialize all three paths, including queue submission and the CPU wait.
    // The first two still pay for the full-window blit.
    fn compare(&self, dims: Extent, scale: f32) -> serde_json::Value {
        let (w, h) = dims;
        let format = gpu::TextureFormat::Bgra8Unorm;
        let fallback = GlassTarget::new(&self.device, dims, format, false, false, None);
        let direct = GlassTarget::new(&self.device, dims, format, true, false, None);
        let view = self.frame(dims, format);
        let cx = w as f32 / 2.;
        let cy = h as f32 / 2.;
        let mut panel = lens(dims, cx - 140. * scale, cy + 16. * scale, scale, 0.5);
        panel.bounds = rect(
            cx - 140. * scale,
            cy + 16. * scale,
            280. * scale,
            44. * scale,
        );
        panel.radius = 22. * scale;
        panel.bend = 45. * scale;
        let mut trials = Vec::new();
        let entire = full_regions(w, h);
        for i in 0..36 {
            let offset = ((i % 12) as f32 - 5.5) * 10.;
            let thumb = lens(
                dims,
                cx + (offset - 14.5) * scale,
                cy - 21. * scale,
                scale,
                0.5,
            );
            let mut times = [0u64; 3];
            // Exercise every permutation. The bounded path is the control for both comparisons.
            let order = [
                [0, 1, 2],
                [2, 1, 0],
                [2, 0, 1],
                [1, 0, 2],
                [0, 2, 1],
                [1, 2, 0],
            ][i % 6];
            for mode in order {
                let target = if mode == 2 { &direct } else { &fallback };
                let scene = target.target(&view);
                let start = Instant::now();
                let mut encoder = self.device.create_command_encoder(&Default::default());
                drop(pass(
                    &mut encoder,
                    scene,
                    gpu::LoadOp::Clear(gpu::Color {
                        r: 0.18,
                        g: 0.46,
                        b: 0.62,
                        a: 1.,
                    }),
                ));
                for glass in [&thumb, &panel] {
                    if mode == 0 {
                        target.draw_regions(
                            &self.device,
                            &mut encoder,
                            scene,
                            glass,
                            &material(glass),
                            &entire,
                        );
                    } else {
                        target.draw(&self.device, &mut encoder, scene, glass);
                    }
                }
                target.present(&mut encoder, &view);
                self.finish(encoder);
                times[mode] = start.elapsed().as_micros() as u64;
            }
            if i >= 4 {
                let regions = [&thumb, &panel].map(|g| {
                    let sample = sampling::Lens::from(&material(g));
                    backdrop_regions(
                        sample,
                        w,
                        h,
                        fallback
                            .snapshot()
                            .mips
                            .len()
                            .min(sample.sampled_mip() as usize),
                    )
                });
                let boxes = regions.map(|levels| {
                    let r = levels[0];
                    [r.x, r.y, r.right - r.x, r.bottom - r.y]
                });
                trials.push(json!({"full_us":times[0],"bounded_us":times[1],
                    "full_first": i%2 == 0, "order":order, "direct_us":times[2], "offset_pt":offset, "boxes":boxes,
                    "copied":regions.iter().map(|r|pixels(&r[..1])).sum::<u64>(),
                    "downsampled":regions.iter().map(|r|pixels(&r[1..])).sum::<u64>()}));
            }
        }
        json!({"size":dims,"scale":scale,"full_copied":2*pixels(&entire[..1]),
               "full_downsampled":2*pixels(&entire[1..]),"trials":trials})
    }

    fn check_preparation(&self) {
        use gpui::GlassPreparation as Request;
        use std::sync::Arc;
        let format = gpu::TextureFormat::Rgba8Unorm;
        // The menu can open before the worker publishes the lens, between
        // its two submissions, or after both. Keep each ordering deterministic.
        for input in 0..=2 {
            let warmup = Warmup::new(format, true, Request::LIFTED | Request::SURFACE);
            let mut live = GlassTarget::new(&self.device, (16, 16), format, false, true, None);
            warmup.share_pipelines(&mut live);
            let surface = live.ordinary.as_ref().unwrap();
            // A pending window and its live target must observe the same
            // tint deadline, including when the next frame dismisses it.
            Warmup::presented(
                Some(&warmup),
                None,
                Some(Request::SURFACE | Request::REVEAL),
            );
            assert!(surface.first_tint.lock().unwrap().is_some());
            Warmup::presented(None, Some(&live), None);
            assert!(surface.first_tint.lock().unwrap().is_none());
            let lifted = live.lifted.as_ref().unwrap();
            assert!(warmup.ready().is_none() && lifted.get().is_none());
            if input == 0 {
                live.submit_probe(&self.device, &self.queue, false);
            }
            warmup.prepare(&self.device, &self.queue);
            let ready = warmup.ready().unwrap();
            assert!(lifted.get().is_some());
            assert_eq!(surface.pipeline.get().is_some(), input == 0);
            let next = GlassTarget::new(&self.device, (48, 32), format, true, true, Some(ready));
            assert!(Arc::ptr_eq(lifted, next.lifted.as_ref().unwrap()));
            assert!(Arc::ptr_eq(surface, next.ordinary.as_ref().unwrap()));
            if input == 1 {
                live.submit_probe(&self.device, &self.queue, false);
            }
            assert_eq!(
                warmup.prepare_remaining(&self.device, &self.queue),
                input == 2
            );
            if input == 2 {
                live.submit_probe(&self.device, &self.queue, false);
            }
            assert!(surface.pipeline.get().is_some());
            assert!(live.lens.get().is_none() && ready.lens.get().is_none());
        }
    }

    fn check_late_requests(&self) {
        use gpui::GlassPreparation as Request;
        use std::sync::Arc;
        let format = gpu::TextureFormat::Rgba8Unorm;
        // A newly visible menu can join the worker even after a live frame
        // has taken its slots. Later requests must reuse those same slots.
        for before_handoff in [true, false] {
            let warm = Warmup::new(format, true, Request::LIFTED);
            let mut live = GlassTarget::new(&self.device, (16, 16), format, false, true, None);
            warm.share_pipelines(&mut live);
            if before_handoff {
                assert!(Warmup::additional_surface(format, Some(&warm), None).is_none());
            }
            warm.prepare(&self.device, &self.queue);
            assert!(Warmup::additional_surface(format, None, Some(&live)).is_none());
            assert!(warm.prepare_remaining(&self.device, &self.queue));
            assert!(!warm.prepare_remaining(&self.device, &self.queue));
            assert!(live.ordinary.as_ref().unwrap().pipeline.get().is_some());
            assert!(Warmup::additional_surface(format, None, Some(&live)).is_none());
        }
        for pending in [true, false] {
            let warm = Warmup::new(format, true, Request::LIFTED);
            let first = warm.prepare(&self.device, &self.queue);
            assert!(!warm.prepare_remaining(&self.device, &self.queue));
            let live = GlassTarget::new(&self.device, (64, 48), format, true, true, Some(first));
            let request = |format| {
                Warmup::additional_surface(
                    format,
                    pending.then_some(&warm),
                    (!pending).then_some(&live),
                )
            };
            assert!(request(gpu::TextureFormat::Bgra8Unorm).is_none());
            let followup = request(format).unwrap();
            assert!(request(format).is_none());
            let resized =
                GlassTarget::new(&self.device, (32, 64), format, false, true, Some(&live));
            let followup_slot = followup.surface.as_ref().unwrap();
            Warmup::presented(
                pending.then_some(&warm),
                (!pending).then_some(&live),
                Some(Request::SURFACE | Request::REVEAL),
            );
            assert!(followup_slot.first_tint.lock().unwrap().is_some());
            Warmup::presented(None, Some(&resized), Some(Request::SURFACE));
            assert!(followup_slot.first_tint.lock().unwrap().is_none());
            let target = followup.prepare(&self.device, &self.queue);
            assert!(target.lifted.is_none() && target.lens.get().is_none());
            let surface = resized.ordinary.as_ref().unwrap();
            assert!(Arc::ptr_eq(surface, target.ordinary.as_ref().unwrap()));
            assert!(surface.pipeline.get().is_some());
            assert!(Warmup::additional_surface(format, None, Some(&resized)).is_none());
        }
    }

    fn check(&self, dims: Extent, ordinary: bool) -> serde_json::Value {
        let (w, h) = dims;
        let format = gpu::TextureFormat::Rgba8Unorm;
        let reference = GlassTarget::new(&self.device, dims, format, false, false, None);
        let kind = if ordinary {
            gpui::GlassPreparation::SURFACE
        } else {
            gpui::GlassPreparation::LIFTED
        };
        let warmup = Warmup::new(format, true, kind);
        // Simulate the first ordinary frame arriving before the worker hands
        // off its target. Its slot must see the same compiled pipeline.
        let mut early = GlassTarget::new(&self.device, dims, format, false, true, None);
        warmup.share_pipelines(&mut early);
        let warm = warmup.prepare(&self.device, &self.queue);
        assert!(!warmup.prepare_remaining(&self.device, &self.queue));
        assert_eq!(warm.lifted.is_some(), !ordinary);
        assert!(warm.lens.get().is_none());
        assert_eq!(
            early.ordinary.as_ref().unwrap().pipeline.get().is_some(),
            ordinary
        );
        let mut bounded = if ordinary {
            early
        } else {
            GlassTarget::new(&self.device, dims, format, false, true, Some(warm))
        };
        let mut direct = GlassTarget::new(&self.device, dims, format, true, true, Some(&bounded));
        assert_eq!(bounded.lifted.is_some(), !ordinary);
        assert_eq!(direct.lifted.is_some(), !ordinary);
        assert!(reference.lifted.is_none());
        let frame = self.frame(dims, format);
        let blit = self.frame(dims, format);
        let a = reference.target(&blit);
        let b = &bounded.target(&blit).clone();
        let c = &frame;
        assert!(
            std::ptr::eq(direct.target(&frame), &frame)
                && !std::ptr::eq(bounded.target(&blit), &blit)
        );
        let input = self.device.create_texture(&gpu::TextureDescriptor {
            label: None,
            size: frame.texture().size(),
            mip_level_count: 1,
            sample_count: 1,
            dimension: gpu::TextureDimension::D2,
            format,
            texture_binding_view_dimension: None,
            view_formats: &[],
            usage: gpu::TextureUsages::TEXTURE_BINDING | gpu::TextureUsages::COPY_DST,
        });
        let mut changed = 0;
        let mut comparisons = 0;
        let mut finish_comparisons = 0;
        let mut inward = 0;
        let mut transposed = 0;
        for i in 0..if ordinary { 30 } else { 16 } {
            let calibrated = (21..27).contains(&i);
            let scale = [1., 1.5, 2.][i % 3];
            let x = [-7.25, w as f32 * 0.38, w as f32 - 11.75, w as f32 * 0.63][i % 4];
            let y = [h as f32 * 0.5, -2.25, h as f32 - 13.25, h as f32 * 0.72][(i / 4) % 4];
            // Leave the whole reflection visible in the calibration sweep.
            let (x, y) = if calibrated {
                (w as f32 * 0.4, h as f32 * 0.45)
            } else {
                (x, y)
            };
            let mut thumb = lens(dims, x, y, scale, [0., 0.5, 1., 0.35][(i / 4 + i) % 4]);
            thumb.dark = i % 2 == 0;
            thumb.bend = -[0.25, 3., 5.25, 2.25][i % 4] * scale;
            thumb.brightness = [0., 0.025, -0.04, 0.][i % 4];
            thumb.opacity = if i % 3 == 0 { 0.7 } else { 1. };
            let strength = if calibrated {
                [0., 0.5, 1.][i % 3]
            } else if ordinary {
                (i.min(20) as f32) / 20.
            } else {
                0.5
            };
            let mut panel = lens(dims, x - 50., y - 10., scale, strength);
            panel.bounds = rect(x - 50., y - 10., 124. * scale, 44. * scale);
            panel.bend = 45. * scale;
            // Exercise every standalone strength before switching to a group,
            // a button and an inactive panel on the same target.
            let fallback = !ordinary || i >= 27;
            // Switch the same target to high contrast while the general
            // pipeline takes over for grouped, button and inactive lenses.
            panel.increased_contrast = (27..30).contains(&i);
            thumb.increased_contrast = panel.increased_contrast;
            if calibrated {
                let finish = gpui::GlassFinish {
                    rim_width: [0.5, 1.5][i % 2],
                    highlight: [1.25, 0.][i % 2],
                    halo: [0., 1.4][i % 2],
                    saturation: [0.6, 1.2][i % 2],
                };
                panel.finish = finish;
                thumb.finish = finish;
            }
            panel.button = fallback && i % 3 == 1;
            panel.dark = i % 2 == 1;
            if !fallback {
                panel.spacing = if i % 3 == 0 { 0. } else { -1. };
                panel.radius = [22., 11., 6.5][i % 3] * scale;
                panel.brightness = [0., -0.05, 0.1][i % 3];
                panel.opacity = if i % 4 == 0 { 0.7 } else { 1. };
            }
            if fallback && i % 3 == 0 {
                panel.members = 3;
                panel.group_edge = gpui::GlassGroupEdge::new(1., 1.)
                    .with_shadow(1.)
                    .with_diffusion(1.);
                if i == 6 {
                    // Shadow support alone determines this snapshot's reach.
                    panel.bend = 0.;
                    panel.frost = 0.;
                }
                panel.center_offset = 40. * scale;
                panel.spacing = 12. * scale;
            }
            if fallback && i % 3 == 2 {
                panel.inactive = true;
                panel.frost = 32. * scale;
                panel.bend = 0.;
            }
            if !calibrated && i % 2 == 1 {
                panel.content_mask.bounds = rect(x - 3., y - 4., 20. * scale, 20. * scale);
            }
            if ordinary {
                assert_eq!(
                    GlassTarget::ordinary_scene(std::slice::from_ref(&panel)),
                    !fallback
                );
                assert_eq!(
                    GlassTarget::ordinary_scene(&[panel.clone(), thumb.clone()]),
                    !fallback
                );
            }
            // A new high-frequency backdrop every trial exposes stale texels
            // from earlier lenses, including those outside the final clip.
            let bytes: Vec<u8> = (0..w * h)
                .flat_map(|n| {
                    let hash = (n ^ ((i as u32 + 1) * 173)).wrapping_mul(0x9e3779b9);
                    [hash as u8, (hash >> 10) as u8, (hash >> 20) as u8, 255]
                })
                .collect();
            self.queue.write_texture(
                input.as_image_copy(),
                &bytes,
                gpu::TexelCopyBufferLayout {
                    offset: 0,
                    bytes_per_row: Some(w * 4),
                    rows_per_image: None,
                },
                input.size(),
            );
            let mut encoder = self.device.create_command_encoder(&Default::default());
            for (target, scene) in [(&reference, a), (&bounded, b), (&direct, c)] {
                let seed = group(
                    &self.device,
                    &target.copy,
                    &input.create_view(&Default::default()),
                    &target.sampler,
                    None,
                );
                let mut background = pass(
                    &mut encoder,
                    scene,
                    gpu::LoadOp::Clear(gpu::Color::TRANSPARENT),
                );
                background.set_pipeline(&target.copy);
                background.set_bind_group(0, &seed, &[]);
                background.draw(0..3, 0..1);
            }
            self.finish(encoder);
            let mut previous = bytes;
            // A third lens reads the freshly painted pair. Exercise both
            // directions of the sampling bound at all three display scales.
            let extra = if calibrated {
                let mut capsule = lens(dims, x, y, scale, 0.5);
                capsule.bend = 45. * scale;
                capsule.bounds = rect(x - 35.25, y - 7.75, 92. * scale, 22. * scale);
                capsule.finish = panel.finish;
                capsule.dark = panel.dark;
                if capsule.dark {
                    capsule.content_mask.bounds = rect(x - 40., y - 12., 65., 54.);
                }
                let params = material(&capsule);
                let sample = sampling::Lens::from(&params);
                let levels = backdrop_regions(
                    sample,
                    w,
                    h,
                    bounded
                        .snapshot()
                        .mips
                        .len()
                        .min(sample.sampled_mip() as usize),
                );
                assert!(pixels(&levels) < pixels(&full_regions(w, h)));
                Some(capsule)
            } else if ordinary && fallback {
                let mut button = lens(dims, x, y, scale, 0.5);
                button.vertical = true;
                button.button = true;
                button.bend = 6. * scale;
                button.bounds = rect(w as f32 * 0.61, 4., 22. * scale, h as f32 - 8.);
                Some(button)
            } else {
                None
            };
            let mut lenses = vec![thumb, panel];
            lenses.extend(extra);
            bounded.prepare_frame(&self.device, &self.queue, dims, false, &lenses);
            direct.prepare_frame(&self.device, &self.queue, dims, true, &lenses);
            for (index, glass) in lenses.iter().enumerate() {
                let mut encoder = self.device.create_command_encoder(&Default::default());
                reference.draw_regions(
                    &self.device,
                    &mut encoder,
                    a,
                    glass,
                    &material(glass),
                    &full_regions(w, h),
                );
                bounded.draw_prepared(&mut encoder, b, index, std::slice::from_ref(glass));
                bounded.present(&mut encoder, &blit);
                direct.draw_prepared(&mut encoder, c, index, std::slice::from_ref(glass));
                direct.present(&mut encoder, &frame);
                self.finish(encoder);
                let expected = self.read(a.texture());
                for (label, view) in [("bounded", b), ("blit", &blit), ("direct", &frame)] {
                    let actual = self.read(view.texture());
                    let mismatches = expected.iter().zip(&actual).filter(|(x, y)| x != y).count();
                    assert_eq!(mismatches, 0, "{label} {dims:?} trial {i}, {glass:?}");
                }
                if index == 2 {
                    assert!(expected != previous, "invisible sampling check");
                    if glass.vertical {
                        transposed += 1;
                    } else {
                        inward += 1;
                    }
                } else if calibrated {
                    assert!(expected != previous, "invisible calibrated lens");
                    finish_comparisons += 1;
                }
                if expected != previous {
                    changed += 1;
                }
                previous = expected;
                comparisons += 1;
            }
            if ordinary && !fallback {
                // A lifted thumb following an ordinary panel must reuse its shader.
                assert!(bounded.lens.get().is_none() && direct.lens.get().is_none());
            }
        }
        // The mixed scene must also exercise lazy fallback after the warm-up.
        if w >= 360 {
            assert!(bounded.lens.get().is_some() && direct.lens.get().is_some());
        }
        if ordinary {
            assert!(bounded.ordinary.as_ref().unwrap().pipeline.get().is_some());
            assert!(direct.ordinary.as_ref().unwrap().pipeline.get().is_some());
        }
        assert!(changed > 0);
        json!({"size":dims,"comparisons":comparisons,"direct_comparisons":comparisons,
            "finish_comparisons":finish_comparisons,"inward":inward,"transposed":transposed,
            "different_channels":0,"changed_images":changed})
    }
}

fn main() {
    let instance = gpu::Instance::new(gpu::InstanceDescriptor {
        backends: gpu::Backends::VULKAN,
        flags: Default::default(),
        backend_options: Default::default(),
        memory_budget_thresholds: Default::default(),
        display: None,
    });
    let adapter = pollster::block_on(instance.request_adapter(&Default::default())).unwrap();
    let mut descriptor = gpu::DeviceDescriptor::default();
    let timing = gpu::Features::TIMESTAMP_QUERY | gpu::Features::TIMESTAMP_QUERY_INSIDE_ENCODERS;
    if std::env::args().nth(1).as_deref() == Some("--batches")
        && adapter.features().contains(timing)
    {
        descriptor.required_features = timing;
    }
    let (device, queue) = pollster::block_on(adapter.request_device(&descriptor)).unwrap();
    let probe = Probe { device, queue };
    if std::env::args().nth(1).as_deref() == Some("--flat") {
        println!(
            "{}",
            json!({"adapter":adapter.get_info().name,"runs":probe.check_flat()})
        );
        return;
    }
    if std::env::args().nth(1).as_deref() == Some("--lifecycle") {
        println!(
            "{}",
            json!({"adapter":adapter.get_info().name, "snapshot":probe.check_storage(),
                   "lifecycle":probe.check_lifecycle(100)})
        );
        return;
    }
    if std::env::args().nth(1).as_deref() == Some("--batches") {
        let samples = std::env::args().nth(2).map_or(4, |s| s.parse().unwrap());
        assert!((1..=144).contains(&samples));
        let mut runs = vec![
            probe.check_batches("mixed", (373, 179), 39, samples),
            probe.check_batches("sparse", (1920, 1080), 8, samples),
        ];
        for extent in [(1920, 1080), (3840, 2160)] {
            for count in [1, 8, 24] {
                runs.push(probe.check_batches("toolbar", extent, count, samples));
            }
            runs.push(probe.check_batches("shared", extent, 24, samples));
        }
        println!(
            "{}",
            json!({"adapter":adapter.get_info().name,"samples":samples,"runs":runs})
        );
        return;
    }
    if std::env::args().nth(1).as_deref() == Some("--materials") {
        let runs = [0.5, 1.].map(|s| probe.compare_materials(s));
        println!(
            "{}",
            serde_json::to_string_pretty(&json!({"adapter":adapter.get_info().name,
              "backend":format!("{:?}",adapter.get_info().backend),"runs":runs}))
            .unwrap()
        );
        return;
    }
    if std::env::args().nth(1).as_deref() == Some("--mips") {
        let runs = [(1., 0.), (2., 0.), (1., 0.5), (2., 0.5)]
            .map(|(scale, strength)| probe.compare_mips(scale, strength));
        println!(
            "{}",
            serde_json::to_string_pretty(&json!({"adapter":adapter.get_info().name,
            "backend":format!("{:?}",adapter.get_info().backend),"runs":runs}))
            .unwrap()
        );
        return;
    }
    probe.check_lifecycle(2);
    probe.check_preparation();
    probe.check_late_requests();
    let views = [
        (1, 67),
        (73, 1),
        (13, 11),
        (360, 200),
        (721, 401),
        (1031, 577),
    ]
    .map(|s| probe.check(s, false));
    let ordinary = [(360, 200), (721, 401), (1031, 577)].map(|s| probe.check(s, true));
    let timings = [
        ((360, 200), 1.),
        ((720, 400), 2.),
        ((1280, 720), 1.),
        ((1920, 1080), 2.),
    ]
    .map(|(dims, scale)| probe.compare(dims, scale));
    println!(
        "{}",
        serde_json::to_string_pretty(&json!({"adapter":adapter.get_info().name,
            "backend":format!("{:?}",adapter.get_info().backend),"checks":views,"ordinary_checks":ordinary,"timings":timings}))
        .unwrap()
    );
}

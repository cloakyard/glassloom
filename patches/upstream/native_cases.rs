fn fixture_lens(width: i32, height: i32) -> gpui::GlassBackdrop {
    let bounds = solid_quad(0., 0., width as f32, height as f32, gpui::red()).bounds;
    gpui::GlassBackdrop {
        order: 0,
        viewport: bounds,
        bounds: solid_quad(16., 12., 128., 72., gpui::red()).bounds,
        content_mask: ContentMask { bounds },
        radius: 30.,
        scale: 1.,
        bend: 8.,
        frost: 6.,
        strength: 0.5,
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
        inactive: false,
        increased_contrast: false,
        dark: false,
        opacity: 1.,
    }
}

// This supplemental case covers two adjacent backdrop reads, a fresh depth
// prepass after each read, per-lens opacity and resizing the reusable snapshot.
#[test]
fn glassloom_nested_and_resized() -> Result<()> {
    let mut renderer = MetalHeadlessRenderer::new()?;
    let mut baseline = None;
    for (width, height) in [(160, 96), (211, 113), (160, 96)] {
        let size = device_size(width, height);
        let lens = fixture_lens(width, height);
        let mut scene = Scene::default();
        scene.push_layer();
        for i in 0..14 {
            let color = if i % 2 == 0 {
                gpui::red()
            } else {
                gpui::blue()
            };
            scene.insert_primitive(solid_quad((i * 16) as f32, 0., 16., height as f32, color));
        }
        scene.insert_primitive(lens.clone());
        scene.pop_layer();
        scene.finish();
        let first = renderer.render_scene_to_image(&scene, size)?;
        if width == 160 {
            if let Some(ref image) = baseline {
                assert!(
                    image == &first,
                    "stale pixels after restoring original size"
                );
            }
            baseline = Some(first.clone());
        }

        let mut draw = |alpha: f32| -> Result<image::RgbaImage> {
            let mut nested = Scene::default();
            nested.replay(0..scene.len(), &scene);
            let mut second = lens.clone();
            second.opacity = alpha;
            second.content_mask.bounds = solid_quad(48., 8., 40., 80., gpui::red()).bounds;
            nested.insert_primitive(second);
            // This opaque paint lies outside the last scissor.
            nested.insert_primitive(solid_quad(128., 0., 8., 12., gpui::rgb(0x00ff00).into()));
            nested.finish();
            renderer.render_scene_to_image(&nested, size)
        };
        let full = draw(1.)?;
        let half = draw(0.5)?;
        let hidden = draw(0.)?;
        let mut changed = 0;
        for (x, y, pixel) in first.enumerate_pixels() {
            if (128..136).contains(&x) && y < 12 {
                for image in [&full, &half, &hidden] {
                    assert_pixel(image, x, y, [0, 255, 0, 255]);
                }
                continue;
            }
            assert_pixel(&hidden, x, y, pixel.0);
            if !(48..88).contains(&x) || !(12..84).contains(&y) {
                assert_pixel(&full, x, y, pixel.0);
                assert_pixel(&half, x, y, pixel.0);
                continue;
            }
            let next = full.get_pixel(x, y).0;
            changed += usize::from((0..3).any(|i| pixel[i].abs_diff(next[i]) > 3));
            let mixed = std::array::from_fn(|i| pixel[i].midpoint(next[i]));
            assert_pixel(&half, x, y, mixed);
        }
        assert!(changed > 500, "the second lens read stale content");
    }
    Ok(())
}

fn stripe_scene(width: i32, height: i32, step: i32) -> Scene {
    let mut scene = Scene::default();
    scene.push_layer();
    for x in 0..(width / 13 + 2) {
        let color = if x % 2 == 0 {
            gpui::red()
        } else {
            gpui::blue()
        };
        scene.insert_primitive(solid_quad(
            (x * 13 - step % 13) as f32,
            0.,
            13.,
            height as f32,
            color,
        ));
    }
    for y in (0..height).step_by(47) {
        scene.insert_primitive(solid_quad(
            0.,
            y as f32,
            width as f32,
            11.,
            gpui::rgb(0x00ff00).into(),
        ));
    }
    for index in 0..8 {
        let mut lens = fixture_lens(width, height);
        let x = 128.25 + (index % 4) as f32 * 176. + step as f32 * 0.75;
        let y = 104.5 + (index / 4) as f32 * 224.;
        lens.bounds = solid_quad(x, y, 96., 52., gpui::red()).bounds;
        lens.radius = 26.;
        if step != 0 {
            match index {
                0 => {
                    lens.strength = 0.;
                    lens.frost = 0.;
                }
                1 => {
                    lens.frost = 13.;
                    lens.strength = 1.;
                }
                2 => {
                    lens.button = true;
                    lens.frost = 0.5;
                }
                3 => {
                    lens.inactive = true;
                    lens.frost = 2.;
                }
                4 => {
                    lens.content_mask.bounds = solid_quad(x + 28., y, 30., 52., gpui::red()).bounds;
                }
                5 => {
                    lens.members = 0;
                    lens.frost = 12.;
                }
                6 => {
                    lens.increased_contrast = true;
                }
                _ => {
                    lens.bounds.origin.x.0 -= 114.;
                } // overlaps the previous lens
            }
        }
        scene.insert_primitive(lens);
    }
    scene.pop_layer();
    scene.finish();
    scene
}

#[test]
fn glassloom_cropped_copies_match_full_frame() -> Result<()> {
    let mut reference = MetalHeadlessRenderer::new()?;
    let mut candidate = MetalHeadlessRenderer::new()?;
    for (width, height, step) in [
        (1024, 576, 0),
        (1024, 576, 5),
        (1023, 577, 9),
        (768, 432, 7),
        (1032, 576, 21),
        (609, 387, 14),
        (1001, 589, 1),
        (1024, 576, 85),
        (799, 533, 93),
        (1024, 576, 23),
        (1024, 576, 0),
    ] {
        let scene = stripe_scene(width, height, step);
        let size = device_size(width, height);
        if reference.renderer.glass.is_none() {
            reference.render_scene_to_image(&scene, size)?;
            reference.renderer.glass.as_mut().unwrap().full_copy = true;
        }
        let expected = reference.render_scene_to_image(&scene, size)?;
        let actual = candidate.render_scene_to_image(&scene, size)?;
        let before = reference.renderer.glass.as_ref().unwrap().transfers;
        let after = candidate.renderer.glass.as_ref().unwrap().transfers;
        let max = expected
            .as_raw()
            .iter()
            .zip(actual.as_raw())
            .map(|(a, b)| a.abs_diff(*b))
            .max()
            .unwrap();
        eprintln!(
            "glass-copies {width}x{height} step {step} before {before:?} after {after:?} max {max}"
        );
        assert!(max <= 3, "stale or incorrectly aligned crop");
        assert_eq!(before[0], 8);
        assert!(after[1] <= before[1] && after[2] <= before[2]);
        if step == 0 {
            assert!(after[0] < before[0] && after[1] < before[1] / 4 && after[2] < before[2] / 4);
        }
    }
    if let Some(path) = std::env::var_os("GLASSLOOM_METAL_PROFILE") {
        let mut rows =
            String::from("width,height,step,pair,full_first,full_gpu_us,cropped_gpu_us\n");
        for (width, height, step) in [(1024, 576, 0), (1024, 576, 5), (1023, 577, 9)] {
            let scene = stripe_scene(width, height, step);
            let size = device_size(width, height);
            let renderers = [&mut reference, &mut candidate];
            // Allow eight warm-up pairs. Alternate submission order and wait
            // for one complete frame so samples omit readback and presentation.
            for pair in 0..72 {
                let mut us = [0.; 2];
                for i in [pair % 2, 1 - pair % 2] {
                    let buffer = renderers[i].renderer.render_scene(&scene, size)?;
                    buffer.waitUntilCompleted();
                    assert!(buffer.status() == MTLCommandBufferStatus::Completed);
                    let start = buffer.GPUStartTime();
                    let end = buffer.GPUEndTime();
                    anyhow::ensure!(start > 0. && end >= start, "GPU timestamps unavailable");
                    us[i] = (end - start) * 1e6;
                }
                if pair >= 8 {
                    rows.push_str(&format!(
                        "{width},{height},{step},{},{},{:.3},{:.3}\n",
                        pair - 8,
                        pair % 2 == 0,
                        us[0],
                        us[1]
                    ));
                }
            }
        }
        std::fs::write(path, rows)?;
    }
    Ok(())
}

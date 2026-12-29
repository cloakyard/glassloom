// This supplemental case covers two adjacent backdrop reads, a fresh depth
// prepass after each read, per-lens opacity and resizing the reusable snapshot.
#[test]
fn glassloom_nested_and_resized() -> Result<()> {
    let mut renderer = MetalHeadlessRenderer::new()?;
    let mut baseline = None;
    for (width, height) in [(160, 96), (211, 113), (160, 96)] {
        let size = device_size(width, height);
        let bounds = solid_quad(0., 0., width as f32, height as f32, gpui::red()).bounds;
        let lens = gpui::GlassBackdrop {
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
        };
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

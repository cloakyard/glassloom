// Included in the upstream wgpu renderer's test module. Exercise the actual
// render passes and read back pixels instead of testing only the sort keys.
#[test]
fn glassloom_ordered_backdrop() -> anyhow::Result<()> {
    let mut renderer = WgpuHeadlessRenderer::new()?;
    #[cfg(target_os = "macos")]
    assert_eq!(renderer.context.adapter.get_info().backend, wgpu::Backend::Metal);
    let mut scene = Scene::default();
    let size = device_size(160, 96);
    let mut first = None;
    for offset in [0, 9, 0] {
        scene.clear();
        scene.push_layer();
        for x in 0..11 {
            let color = if x % 2 == 0 {
                gpui::red()
            } else {
                gpui::blue()
            };
            scene.insert_primitive(solid_quad((x * 16 - offset) as f32, 0., 16., 96., color));
        }
        let viewport = solid_quad(0., 0., 160., 96., gpui::red()).bounds;
        let lens = gpui::GlassBackdrop {
            order: 0,
            viewport,
            bounds: solid_quad(16., 12., 128., 72., gpui::red()).bounds,
            content_mask: ContentMask { bounds: viewport },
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
        scene.insert_primitive(lens);
        scene.pop_layer();
        scene.finish();
        let exposed = renderer.render_scene_to_image(&scene, size)?;
        let inside = exposed.get_pixel(64, 48).0;
        assert!(
            inside[0] > 10 && inside[2] > 10 && inside[1] < 245,
            "no glass at stripe boundary: {inside:?}"
        );
        assert_pixel(&exposed, 4, 48, RED);
        if let Some(start) = first {
            if offset == 0 {
                assert_pixel(&exposed, 64, 48, start);
            } else {
                assert!(
                    inside.iter().zip(start).any(|(a, b)| a.abs_diff(b) > 3),
                    "stale backdrop after moving content: {start:?} -> {inside:?}"
                );
            }
        } else {
            first = Some(inside);
        }

        // Replay the original layer, then place a bright opaque sibling after
        // the lens. Both touching the rim and crossing it can leak through
        // an eager opaque prepass, even outside the sibling's own bounds.
        for left in [144, 80] {
            let mut overlap = Scene::default();
            overlap.replay(0..scene.len(), &scene);
            overlap.insert_primitive(solid_quad(
                left as f32,
                0.,
                80.,
                96.,
                gpui::rgb(0x00ff00).into(),
            ));
            overlap.finish();
            let image = renderer.render_scene_to_image(&overlap, size)?;
            assert_pixel(&image, left, 48, [0, 255, 0, 255]);
            for y in 0..96 {
                for x in 0..left {
                    assert_pixel(&image, x, y, exposed.get_pixel(x, y).0);
                }
            }
            if let Some(dir) = std::env::var_os("GLASSLOOM_CAPTURE_DIR") {
                let dir = std::path::PathBuf::from(dir);
                exposed.save(dir.join(format!("glass-{offset}.png")))?;
                image.save(dir.join(format!("glass-{offset}-sibling-{left}.png")))?;
            }
        }
    }
    scene.clear();
    assert!(scene.backdrops.is_empty());
    scene.insert_primitive(solid_quad(0., 0., 160., 96., gpui::blue()));
    scene.finish();
    let plain = renderer.render_scene_to_image(&scene, size)?;
    assert_pixel(&plain, 64, 48, BLUE);
    Ok(())
}

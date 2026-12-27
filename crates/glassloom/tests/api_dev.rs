//! Compile as a consumer with only the Glassloom dependency.
use glassloom::{
    GlassMaterial, GlassPairMotion, GlassPairSpring, GlassSearch, GlassSecureField, GlassSurface,
    GlassTextEditor, GlassTextField,
    gpui::{App, AppContext, Window, px, rgb},
};
use std::time::Duration;

#[test]
fn continuous_sliders_can_opt_in_to_touch_pickup_and_momentum() {
    let _ = glassloom::GlassSlider::new("position", "Position", 0.0..=1.0, 0.25, |_, _, _| {})
        .touch_pickup(true)
        .touch_momentum(true)
        .on_editing_change(|_, _, _| {});
}

// Type-check both construction and changes to live entities without opening
// a window. All color and entity types must come from the installed renderer.
#[allow(dead_code)]
fn configure_editors(window: &mut Window, cx: &mut App) {
    let (_, ink) = GlassSurface::new(GlassMaterial::Clear, px(16.)).with_foreground_over(
        rgb(0x72bab1),
        window,
        cx,
    );
    let (_, _) = GlassSurface::new(GlassMaterial::Regular, px(16.)).with_foreground_over_samples(
        &[rgb(0x193342), rgb(0x72bab1)],
        window,
        cx,
    );
    macro_rules! editor {
        ($kind:ty) => {{
            let field = cx.new(|cx| {
                <$kind>::new("Title", window, cx)
                    .placeholder_color(ink)
                    .focus_ring(false)
            });
            field.update(cx, |field, cx| {
                field.set_placeholder_color(None, cx);
                field.set_focus_ring(true, cx);
            });
        }};
    }
    editor!(GlassTextField);
    editor!(GlassSecureField);
    editor!(GlassTextEditor);
    editor!(GlassSearch);
}

#[test]
fn tab_motion_keeps_the_hosts_layout_and_selection() {
    use glassloom::{GlassTab, GlassTabMotion, GlassTabView, gpui::div};
    assert_eq!(GlassTabMotion::default(), GlassTabMotion::Automatic);
    let tabs = GlassTabView::new("views", 2usize, |_, _, _| unreachable!())
        .tab(GlassTab::new(1, "Map", div))
        .tab(GlassTab::new(2, "Notes", div))
        .tab_motion(GlassTabMotion::Touch);
    assert!(tabs.bar_layout().is_none());
    let dock = tabs.bar_metrics(Default::default());
    let layout = dock.bar_layout().unwrap();
    let dock = dock.tab_motion(GlassTabMotion::Pointer);
    assert_eq!(dock.visible_selection(), Some(&2));
    assert_eq!(dock.bar_layout(), Some(layout));
}

#[test]
fn adjusting_tab_springs_preserves_host_selection_and_content_inset() {
    use glassloom::{GlassTab, GlassTabElasticity, GlassTabView, gpui::div};
    let tabs = GlassTabView::new("tabs", 2usize, |_, _, _| unreachable!())
        .tab(GlassTab::new(1, "Map", div))
        .tab(GlassTab::new(2, "Saved places", div))
        .bar_metrics(Default::default());
    let inset = tabs.bar_layout().unwrap().content_inset;
    let adjusted = tabs.tab_elasticity(GlassTabElasticity {
        follow_duration: Duration::ZERO,
        plate_travel: px(6.),
        ..Default::default()
    });
    assert_eq!(adjusted.visible_selection(), Some(&2));
    assert_eq!(adjusted.bar_layout().unwrap().content_inset, inset);
}

#[test]
fn repeated_toolbar_commands_keep_the_last_valid_destination() {
    for duration in [Duration::ZERO, Duration::from_millis(280)] {
        let spring = GlassPairSpring {
            duration,
            reversal_impulse: 0.25,
        };
        let mut pair = GlassPairMotion::with_spring(px(8.), spring);
        for step in [4., 4., -2.] {
            pair.set_target(pair.target() + px(step));
        }
        pair.set_target(px(f32::NAN));
        pair.finish();
        assert_eq!(pair.target(), px(14.));
    }
}

#[test]
fn one_outline_drives_drawing_and_hit_testing_during_a_reversal() {
    let mut lens = glassloom::GlassMorph::default();
    let start = std::time::Instant::now();
    let turn = start + Duration::from_millis(100);
    let bar = lens.sample(160., 52., 26., start, false).unwrap();
    assert!(!bar.active);
    assert!(lens.sample(70., 70., 8., start, false).unwrap().active);
    let current: glassloom::GlassMorphFrame = lens.sample(160., 52., 26., turn, false).unwrap();
    assert!(current.active && current.width < bar.width && current.height > bar.height);
    assert!(current.radius > 8. && current.radius < bar.radius);
    assert_eq!(lens.sample(160., 52., 26., turn, true), Some(bar));
}

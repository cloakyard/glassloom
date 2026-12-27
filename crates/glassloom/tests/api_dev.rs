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

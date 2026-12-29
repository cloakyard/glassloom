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

#[allow(dead_code)]
fn configure_adaptive_material(window: &mut Window, cx: &mut App) {
    use glassloom::{GlassAdaptiveMaterial, GlassButton, GlassMaterialHistory, GlassMenu};
    GlassAdaptiveMaterial::Enabled.apply(cx);
    let mut history = GlassMaterialHistory::default();
    let samples = [rgb(0x595959), rgb(0x72bab1)];
    let (_, _) = GlassSurface::new(GlassMaterial::Regular, px(16.))
        .adaptive_material(true)
        .with_material_over_samples(&samples, &mut history, window, cx);
    let _ = GlassButton::new("pin", "Pin", |_, _| {})
        .opaque_backdrop(samples[0])
        .adaptive_material(false);
    let _ = GlassMenu::new("tools", "Tools")
        .opaque_backdrop(samples[1])
        .opaque_trigger_backdrop(samples[0])
        .adaptive_material(true);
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

#[test]
fn a_navigation_press_raises_only_the_drawn_search_plate() {
    use glassloom::{
        GlassNavigationPressure, GlassNavigationPressureFrame, GlassTabSearch, GlassTabSearchStage,
        GlassTabSearchTarget,
        gpui::{Bounds, point, size},
    };
    let now = std::time::Instant::now();
    let pane = Bounds::new(point(px(0.), px(0.)), size(px(402.), px(874.)));
    let tabs = GlassTabSearch::default()
        .sample(GlassTabSearchStage::Tabs, pane, now, false)
        .unwrap();
    let mut press = GlassNavigationPressure::default();
    assert!(press.press(tabs.field.size, now));
    let held = now + Duration::from_millis(160);
    let frame: GlassNavigationPressureFrame = press.sample(held, false);
    assert!(frame.active && frame.scale > 1. && frame.tint > 0.);
    let raised = tabs.pressed_field_plate(frame.scale);
    assert!(raised.size.width > tabs.field.size.width);
    let outside = point(raised.origin.x + px(1.), raised.center().y);
    assert_ne!(tabs.hit_test(outside), Some(GlassTabSearchTarget::Search));
    press.cancel(held);
    let rest = press.sample(held + Duration::from_secs(1), false);
    assert_eq!(tabs.pressed_field_plate(rest.scale), tabs.field_plate);
    assert!(!rest.active);
}

#[test]
fn a_single_tab_search_controller_can_follow_a_resizable_pane() {
    use glassloom::{
        GlassTabSearch, GlassTabSearchFrame, GlassTabSearchStage as Stage,
        GlassTabSearchTarget as Target,
        gpui::{Bounds, point, size},
    };
    let mut dock = GlassTabSearch::default();
    let now = std::time::Instant::now();
    let pane = |w| Bounds::new(point(px(16.), px(8.)), size(px(w), px(874.)));
    let tabs: GlassTabSearchFrame = dock.sample(Stage::Tabs, pane(402.), now, false).unwrap();
    let action = tabs.hit_test(tabs.field.center()).unwrap();
    assert_eq!(action, Target::Search);
    let selected = dock.sample(action.stage(), pane(402.), now, true).unwrap();
    assert_eq!(selected.stage, Stage::Selected);
    let focus = selected.hit_test(selected.field.center()).unwrap();
    assert_eq!(focus, Target::Field);
    let wide = dock.sample(focus.stage(), pane(820.), now, true).unwrap();
    assert!(wide.wide && wide.close.is_none());
    assert_eq!(wide.field.size.width, px(280.));
    dock.wide_close = true;
    let desktop = dock.sample(wide.stage, pane(820.), now, false).unwrap();
    let close = desktop.hit_test(desktop.close.unwrap().center()).unwrap();
    assert_eq!(close, Target::Close);
    assert_eq!(close.stage(), Stage::Tabs);
    dock.compact = true;
    let bottom = dock.sample(close.stage(), pane(820.), now, true).unwrap();
    assert!(!bottom.wide);
    assert_eq!(bottom.rail.origin, tabs.rail.origin);
}

#[test]
fn measured_tracks_work_in_stacks_and_ragged_grids() {
    use glassloom::{
        GlassScrollAnchor, GlassScrollReader, GlassScrollView, GlassTrackSizes,
        gpui::{div, prelude::*},
    };

    let rows = GlassTrackSizes::new([48., 72., 80.].map(px));
    assert_eq!(rows.len(), 3);
    assert!(!rows.is_empty());
    let reader = GlassScrollReader::new();
    let _animate: fn(&GlassScrollReader, usize, GlassScrollAnchor, &App) =
        GlassScrollReader::scroll_to_animated;
    reader.scroll_to(6, GlassScrollAnchor::Nearest);
    let _grid = GlassScrollView::vertical("notes", &reader, px(160.))
        .lanes(3)
        .gap(px(8.))
        .variable_items(7, px(96.), rows.clone(), |index, _, _| {
            div().size_full().child(format!("Note {}", index + 1))
        });
    let strip = GlassScrollReader::new();
    let _stack = GlassScrollView::horizontal("strip", &strip, px(160.)).variable_items(
        rows.len(),
        px(96.),
        rows,
        |_, _, _| div(),
    );
    strip.stop();
}

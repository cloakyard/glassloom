// The browser test consumes the same interrupted Search sequence. Field
// edges were sampled in CSS pixels, progress is dimensionless.
use glassloom::{
    GlassLayoutDirection, GlassTabSearch, GlassTabSearchStage as Stage,
    gpui::{Bounds, point, px, size},
};
use std::time::{Duration, Instant};

#[derive(serde::Deserialize)]
struct Step {
    ms: f64,
    action: String,
    fold: f32,
    editing: f32,
    phone: [f32; 2],
    pad: [f32; 2],
}

#[test]
fn interrupted_search_matches_web_in_both_directions() {
    let trace: Vec<Step> = serde_json::from_str(include_str!("tab-search.json")).unwrap();
    assert_eq!(trace.len(), 10);
    let start = Instant::now();
    for (width, height) in [(402., 874.), (820., 1180.)] {
        let bounds = Bounds::new(point(px(0.), px(0.)), size(px(width), px(height)));
        for rtl in [false, true] {
            let mut controller = GlassTabSearch::default();
            if rtl {
                controller.direction = GlassLayoutDirection::RightToLeft;
            }
            controller
                .sample(Stage::Tabs, bounds, start, false)
                .unwrap();
            controller
                .sample(Stage::Selected, bounds, start, false)
                .unwrap();
            for step in &trace {
                let time = start + Duration::from_secs_f64(step.ms / 1000.);
                let stage = match step.action.as_str() {
                    "select" => Stage::Selected,
                    "focus" => Stage::Editing,
                    "close" => Stage::Tabs,
                    action => panic!("Unknown action {action}"),
                };
                let frame = controller.sample(stage, bounds, time, false).unwrap();
                assert_eq!(frame.stage, stage);
                assert!(
                    (frame.fold - step.fold).abs() < 1e-5
                        && (frame.editing - step.editing).abs() < 1e-5,
                    "Changed momentum at {} ms",
                    step.ms
                );
                let [left, right] = if width == 402. { step.phone } else { step.pad };
                let (left, right) = if rtl {
                    (width - right, width - left)
                } else {
                    (left, right)
                };
                assert!(
                    (f32::from(frame.field.left()) - left).abs() < 0.05
                        && (f32::from(frame.field.right()) - right).abs() < 0.05,
                    "Field mismatch at {} ms for width {width}",
                    step.ms
                );
            }
            let end = controller
                .sample(Stage::Tabs, bounds, start + Duration::from_secs(2), false)
                .unwrap();
            assert!(!end.active);
            assert_eq!((end.fold, end.editing), (0., 0.));
        }
    }
}

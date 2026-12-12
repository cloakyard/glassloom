//! Exercise the development API independently of the published 0.1.0 consumer.
use glassloom::{
    GlassCalibration, GlassParameter, GlassSliderThumb, GlassSliderThumbFrame, GlassSurface,
    gpui::{App, Bounds, Hsla, Pixels, Point, Window},
};
use std::time::{Duration, Instant};

#[test]
fn a_saved_drag_can_be_repainted_after_release() {
    use glassloom::gpui::px;

    let start = Instant::now();
    let mut thumb = GlassSliderThumb::default();
    thumb.press_at(px(20.), start);
    thumb.move_at(px(65.), start + Duration::from_millis(200));
    let turn = start + Duration::from_millis(225);
    let frame: GlassSliderThumbFrame = thumb.sample_at(turn, false);
    thumb.release_at(turn);
    let settled = thumb.sample_at(turn + Duration::from_secs(1), false);

    let defaults = GlassCalibration::default();
    let mut flat = defaults;
    flat.set(GlassParameter::ThumbStretch, 0.).unwrap();
    assert!(frame.size(&defaults).width > frame.size(&flat).width);
    assert_eq!(settled.size(&defaults), settled.size(&flat));
    let _: fn(
        GlassSliderThumbFrame,
        Point<Pixels>,
        Hsla,
        GlassSurface,
        &mut Window,
        &GlassCalibration,
    ) = GlassSliderThumbFrame::paint;
}

#[test]
fn calibration_profiles_are_validated_and_portable() {
    let original = GlassCalibration::default();
    let mut tuned = original;
    for &key in GlassParameter::ALL {
        let limits = key.range();
        assert!(limits.contains(&original.value(key)));
        for invalid in [
            f32::NAN,
            f32::INFINITY,
            f32::NEG_INFINITY,
            limits.start() - 1.,
            limits.end() + 1.,
        ] {
            assert!(tuned.set(key, invalid).is_err());
            assert_eq!(tuned.value(key), original.value(key));
        }
        tuned.set(key, *limits.start()).unwrap();
        tuned.set(key, *limits.end()).unwrap();
    }
    assert_eq!(
        tuned.to_string().parse::<GlassCalibration>().unwrap(),
        tuned
    );
    let partial = "glassloom-calibration-v1\nfrost.scale=0.75\n";
    let loaded: GlassCalibration = partial.parse().unwrap();
    assert_eq!(loaded.value(GlassParameter::FrostScale), 0.75);
    for parameter in [
        GlassParameter::RefractionScale,
        GlassParameter::RimWidthScale,
        GlassParameter::HighlightScale,
        GlassParameter::HaloScale,
        GlassParameter::Saturation,
    ] {
        assert_eq!(loaded.value(parameter), 1.);
    }
    for extra in [
        "frost.scale=1",
        "unknown=1",
        "brightness=NaN",
        "brightness=65",
        "rim.width.scale=0",
        "brightness",
    ] {
        assert!(
            format!("{partial}{extra}")
                .parse::<GlassCalibration>()
                .is_err()
        );
    }
    assert!(
        "glassloom-calibration-v2"
            .parse::<GlassCalibration>()
            .is_err()
    );
    let _: fn(GlassSurface, Bounds<Pixels>, &mut Window, &GlassCalibration) =
        GlassSurface::paint_with_calibration;
    let _: fn(
        &GlassSliderThumb,
        Point<Pixels>,
        Hsla,
        GlassSurface,
        bool,
        &mut Window,
        &GlassCalibration,
    ) = GlassSliderThumb::paint_with_calibration;
    let _: fn(GlassCalibration, &mut App) = GlassCalibration::apply;
    let _: fn(&App) -> &GlassCalibration = GlassCalibration::current;
}

//! Exercise the development API independently of the published 0.1.0 consumer.
use glassloom::{
    GlassCalibration, GlassParameter, GlassSliderThumb, GlassSliderThumbFrame, GlassSurface,
    GlassSwitchFrame, GlassSwitchMotion, GlassSwitchThumb,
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
        GlassParameter::GroupRefractionScale,
        GlassParameter::GroupFrostScale,
        GlassParameter::GroupSaturationScale,
        GlassParameter::GroupHaloScale,
        GlassParameter::GroupHighlightScale,
        GlassParameter::GroupRimWidthScale,
        GlassParameter::InactiveRefractionScale,
        GlassParameter::RimWidthScale,
        GlassParameter::HighlightScale,
        GlassParameter::HaloScale,
        GlassParameter::Saturation,
    ] {
        assert_eq!(loaded.value(parameter), 1.);
    }
    for parameter in [
        GlassParameter::GroupEdgeFalloff,
        GlassParameter::GroupEdgeFilter,
        GlassParameter::GroupEdgeDiffusion,
        GlassParameter::GroupShadow,
    ] {
        assert_eq!(loaded.value(parameter), 0.);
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

#[test]
fn switch_motion_preserves_turns_and_distinguishes_reduced_from_instant() {
    use GlassSwitchMotion::{Glass, Instant as Jump, Slide};
    use glassloom::gpui::{px, size};

    let origin = Instant::now();
    let at = |ms| origin + Duration::from_millis(ms);
    let profile = GlassCalibration::default();
    let mut edited = profile;
    edited.set(GlassParameter::SwitchGrowth, 1.25).unwrap();
    let rest = size(px(32.), px(20.));
    for motion in [Glass, Slide, Jump] {
        let mut thumb = GlassSwitchThumb::new(false, origin);
        thumb.press_at(false, origin, motion);
        thumb.drag_at(true, at(400), motion);
        let turn: GlassSwitchFrame = thumb.sample_at(at(490));
        assert_eq!(turn.offset() == px(9.), motion == Jump);
        if motion == Glass {
            assert!(turn.size(&profile).width > px(52.));
            assert_eq!(turn.size(&edited).width, turn.size(&profile).width + px(5.));
        } else {
            assert_eq!(turn.size(&edited), rest);
        }
        thumb.drag_at(false, at(490), motion);
        if motion != Jump {
            assert_eq!(thumb.sample_at(at(490)), turn);
        }
        let checkpoint = thumb;
        thumb.release_at(false, at(560), motion);
        let held = checkpoint.sample_at(at(560));
        let released = thumb.sample_at(at(560));
        // The thumb stays continuous across release in all three modes.
        // The pressed track fades with glass and clears immediately otherwise.
        assert_eq!(released.offset(), held.offset());
        assert_eq!(released.size(&edited), held.size(&edited));
        assert_eq!(released == held, motion == Glass);
        assert_eq!(thumb.sample_at(at(1300)).size(&edited), rest);
        assert_eq!(thumb.sample_at(at(1300)).offset(), px(-9.));
        thumb.press_at(false, at(1400), motion);
        thumb.drag_at(true, at(1800), motion);
        thumb.release_at(true, at(1900), motion);
        assert_eq!(thumb.sample_at(at(2600)).offset(), px(9.));
        assert_eq!(
            checkpoint.sample_at(at(490)).offset(),
            if motion == Jump {
                px(-9.)
            } else {
                turn.offset()
            }
        );
    }
    let _: fn(GlassSwitchFrame, Point<Pixels>, &mut Window, &GlassCalibration) =
        GlassSwitchFrame::paint;
}

#[test]
fn appearance_profiles_share_edits_without_discarding_local_changes() {
    use GlassParameter::*;
    use glassloom::{GlassProfiles, gpui::WindowAppearance::*};
    let v1 = "glassloom-calibration-v1\ngroup.edge.filter=0.5\n";
    let mut pair: GlassProfiles = v1.parse().unwrap();
    assert_eq!(pair, GlassProfiles::uniform(v1.parse().unwrap()));
    assert_eq!(pair.to_string(), pair.light.to_string());
    pair.for_appearance_mut(VibrantDark)
        .set(GroupEdgeFilter, 1.)
        .unwrap();
    pair.for_appearance_mut(Light)
        .set(GroupEdgeFilter, 0.25)
        .unwrap();
    pair.set(GroupEdgeFalloff, 1.).unwrap();
    for appearance in [Light, VibrantLight, Dark, VibrantDark] {
        let profile = pair.for_appearance(appearance);
        assert_eq!(profile.value(GroupEdgeFalloff), 1.);
        assert_eq!(
            profile.value(GroupEdgeFilter),
            if matches!(appearance, Dark | VibrantDark) {
                1.
            } else {
                0.25
            }
        );
    }
    let before = pair;
    assert!(pair.set(GroupEdgeFilter, f32::NAN).is_err());
    assert_eq!(pair, before);
    let text = pair.to_string();
    assert!(text.starts_with("glassloom-calibration-v2\n"));
    assert_eq!(text.parse::<GlassProfiles>().unwrap(), pair);
    assert!(text.parse::<GlassCalibration>().is_err());
    pair.set(GroupEdgeFilter, 0.).unwrap();
    assert_eq!(pair.to_string(), pair.light.to_string());
    let _: fn(&App) -> &GlassProfiles = GlassProfiles::current;
    let _: fn(GlassProfiles, &mut App) = GlassProfiles::apply;
    let _: for<'a> fn(&Window, &'a App) -> &'a GlassCalibration = GlassCalibration::for_window;
}

#[test]
fn scoped_settings_validate_each_destination_and_reject_ambiguous_files() {
    use glassloom::GlassProfiles;
    let header = "glassloom-calibration-v2\n";
    let profiles: GlassProfiles = format!("{header}dark.group.edge.filter=1\nfrost.scale=0.9\n")
        .parse()
        .unwrap();
    assert_eq!(profiles.light.value(GlassParameter::GroupEdgeFilter), 0.);
    assert_eq!(profiles.dark.value(GlassParameter::GroupEdgeFilter), 1.);
    assert_eq!(profiles.dark.value(GlassParameter::FrostScale), 0.9);
    for invalid in [
        "light.frost.scale=1\nfrost.scale=0.8",
        "brightness=0\ndark.brightness=1",
        "light.brightness=1\nlight.brightness=1",
        "dark.group.edge.filter=1.1",
        "dark.brightness=inf",
        "light.dark.brightness=0",
        "normal.frost.scale=1",
        "dark.unknown=1",
        "light.frost.scale",
    ] {
        assert!(
            format!("{header}{invalid}")
                .parse::<GlassProfiles>()
                .is_err(),
            "{invalid}"
        );
    }
    assert!(
        "glassloom-calibration-v1\nlight.frost.scale=1"
            .parse::<GlassProfiles>()
            .is_err()
    );
    assert!("glassloom-calibration-v3".parse::<GlassProfiles>().is_err());
}

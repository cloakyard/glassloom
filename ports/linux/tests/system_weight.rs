//! Exercise the Linux system alias with a controlled fallback stack.
use gpui::{Font, FontWeight, PlatformTextSystem, TextSystem};
use gpui_wgpu::CosmicTextSystem;
use std::{borrow::Cow, sync::Arc};

fn check_faces(fonts: Vec<Cow<'static, [u8]>>, weights: &[FontWeight]) {
    let platform = Arc::new(CosmicTextSystem::new_without_system_fonts(
        "Absent UI Family",
    ));
    let text = TextSystem::new(platform.clone());
    text.add_fonts(fonts).unwrap();
    let face = |weight| {
        let request = Font {
            weight,
            ..Font::default()
        };
        let id = text.resolve_font(&request);
        let (actual, _) = platform.font_weight_and_style(id).unwrap();
        assert_eq!(actual, weight);
        let layout = platform.layout_line(
            "Day trip",
            gpui::px(15.),
            &[gpui::FontRun {
                font_id: id,
                len: 8,
            }],
        );
        assert!(!layout.runs.is_empty() && layout.runs.iter().all(|run| run.font_id == id));
        println!(
            "Requested {} resolved {} width {}",
            weight.0,
            actual.0,
            f32::from(layout.width)
        );
        (id, layout.width)
    };
    let baseline: Vec<_> = weights.iter().copied().map(face).collect();
    for pair in baseline.windows(2) {
        assert_ne!(pair[0].0, pair[1].0);
        assert_ne!(pair[0].1, pair[1].1);
    }
    // Invalidate the family lookup, then request in reverse. No new IDs or
    // fallback to regular should occur for the previously resolved family.
    text.add_fonts(vec![]).unwrap();
    for (weight, expected) in weights.iter().zip(baseline).rev() {
        assert_eq!(face(*weight), expected);
    }
}

#[test]
fn system_alias_preserves_static_semibold() {
    check_faces(
        vec![
            Cow::Borrowed(include_bytes!(
                "../../../.deps/zed-linux/assets/fonts/ibm-plex-sans/IBMPlexSans-Regular.ttf"
            )),
            Cow::Borrowed(include_bytes!(
                "../../../.deps/zed-linux/assets/fonts/ibm-plex-sans/IBMPlexSans-SemiBold.ttf"
            )),
        ],
        &[FontWeight::NORMAL, FontWeight::SEMIBOLD],
    );
}

#[test]
#[ignore = "requires the installed Ubuntu variable face"]
fn system_alias_preserves_variable_weights() {
    let font = std::fs::read("/usr/share/fonts/truetype/ubuntu/Ubuntu[wdth,wght].ttf").unwrap();
    check_faces(
        vec![Cow::Owned(font)],
        &[
            FontWeight::NORMAL,
            FontWeight::MEDIUM,
            FontWeight::SEMIBOLD,
            FontWeight::BOLD,
        ],
    );
}

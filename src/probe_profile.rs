//! The comparison scripts snapshot the workbench file once per run. Keep
//! environment access in the probes so it never affects a consumer app.
pub(crate) fn install(cx: &mut gpui::App) {
    #[cfg(gpui_accesskit)]
    if std::env::var_os("GLASS_PREFERENCES").is_some() {
        // Swap only the finish while the same live surface or drag is in view.
        let mut saved = None;
        cx.observe_keystrokes(move |event, _, cx| {
            if event.keystroke.key == "k" {
                let mut profile = *glassloom::GlassProfiles::current(cx);
                if let Some(original) = saved.take() {
                    profile = original;
                } else {
                    saved = Some(profile);
                    profile
                        .set(glassloom::GlassParameter::Saturation, 0.)
                        .unwrap();
                    profile
                        .set(glassloom::GlassParameter::RimWidthScale, 0.75)
                        .unwrap();
                }
                profile.apply(cx);
            }
        })
        .detach();
    }
    if let Some(text) = std::env::var_os("GLASSLOOM_PROBE_PROFILE") {
        let profile = text
            .to_str()
            .expect("profile must be UTF-8")
            .parse::<glassloom::GlassProfiles>()
            .expect("invalid calibration profile");
        profile.apply(cx);
        eprintln!("Applied Glassloom calibration\n{profile}");
    }
}

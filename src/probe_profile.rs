//! The comparison scripts snapshot the workbench file once per run. Keep
//! environment access in the probes so it never affects a consumer app.
pub(crate) fn install(cx: &mut gpui::App) {
    if let Some(text) = std::env::var_os("GLASSLOOM_PROBE_PROFILE") {
        let profile = text
            .to_str()
            .expect("profile must be UTF-8")
            .parse::<glassloom::GlassCalibration>()
            .expect("invalid calibration profile");
        profile.apply(cx);
        eprintln!("Applied Glassloom calibration\n{profile}");
    }
}

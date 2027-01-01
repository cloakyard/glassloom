//! Check the application-wide profile without opening a window.
//! cargo run --locked -p glassloom --example control_presentation

use glassloom::{
    GlassControlPresentation as Profile, GlassRowSize, GlassTabMotion, gpui::Application,
};

fn main() {
    #[cfg(gpui_accesskit)]
    let app: Application = gpui_linux::headless();
    #[cfg(not(gpui_accesskit))]
    let app = Application::headless();
    app.run(|cx| {
        assert_eq!(Profile::current(cx), Profile::Desktop);
        for (profile, rows, motion) in [
            (Profile::Touch, GlassRowSize::Touch, GlassTabMotion::Touch),
            (
                Profile::Desktop,
                GlassRowSize::Desktop,
                GlassTabMotion::Automatic,
            ),
            (Profile::Touch, GlassRowSize::Touch, GlassTabMotion::Touch),
        ] {
            profile.apply(cx);
            profile.apply(cx);
            let active = Profile::current(cx);
            assert_eq!(active, profile);
            assert_eq!(active.row_size(), rows);
            assert_eq!(active.tab_motion(), motion);
            println!("{active:?} rows {rows:?}, tab motion {motion:?}");
        }
        // There are no windows to close to terminate GPUI's headless event loop.
        std::process::exit(0);
    });
}

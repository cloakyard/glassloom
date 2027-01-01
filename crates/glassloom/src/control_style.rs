//! The system control face and the optional glass behind it have different
//! accessibility rules. A flat track never reads the backdrop.
use gpui::{Hsla, Window, rgb};

// A neutral inset face and tinted foreground for a shared glass plate.
// A picker and a destination bar differ in semantics, not in resting ink.
pub(crate) fn inset_selection(night: bool) -> (gpui::Rgba, gpui::Rgba) {
    let face = gpui::rgba(if night { 0x00000070 } else { 0xffffff88 });
    let accent = rgb(if night { 0x72caff } else { 0x0050b4 });
    (face, accent)
}

pub(crate) fn solid_track(window: &Window, opaque: bool, has_glass: bool) -> bool {
    opaque
        || (crate::reduced_transparency(window)
            && (has_glass || !crate::button::standard_contrast(window)))
}

#[cfg(target_os = "macos")]
pub(crate) fn system_color(dark: bool, ring: bool) -> u32 {
    unsafe extern "C" {
        fn gpg_picker_color(dark: bool, ring: bool) -> u32;
    }
    unsafe { gpg_picker_color(dark, ring) }
}

// A selected checkbox and picker segment use the same system accent.
// Adjust only the default blue. Preserve custom accents verbatim.
pub(crate) fn selection(dark: bool) -> Hsla {
    #[cfg(target_os = "macos")]
    {
        let color = system_color(dark, false);
        if color != 0x007affff {
            return gpui::rgba(color).into();
        }
    }
    rgb(match (macos_26(), dark) {
        (true, true) => 0x077dff,
        (true, false) => 0x0077f9,
        (false, true) => 0x117dff,
        (false, false) => 0x0277f8,
    })
    .into()
}

// The 26 and 27 SwiftUI captures differ in point geometry and how much
// of the accent survives disabling. Never infer the OS from display scale.
pub(crate) fn macos_26() -> bool {
    matches!(macos_version(), Some((26, _)))
}

pub(crate) fn macos_version() -> Option<(u32, u32)> {
    #[cfg(target_os = "macos")]
    {
        unsafe extern "C" {
            fn gpg_macos_control_version(major: *mut u32, minor: *mut u32);
        }
        static VERSION: std::sync::OnceLock<(u32, u32)> = std::sync::OnceLock::new();
        Some(*VERSION.get_or_init(|| {
            let (mut major, mut minor) = (0, 0);
            // Both output pointers are local and the bridge retains neither.
            unsafe { gpg_macos_control_version(&mut major, &mut minor) };
            (major, minor)
        }))
    }
    #[cfg(not(target_os = "macos"))]
    None
}

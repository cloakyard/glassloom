//! The system control face and the optional glass behind it have different
//! accessibility rules. A flat track never reads the backdrop.
use gpui::{Hsla, Window, rgb};

pub(crate) fn solid_track(window: &Window, opaque: bool, has_glass: bool) -> bool {
    opaque
        || (crate::reduced_transparency(window)
            && (has_glass || !crate::button::standard_contrast(window)))
}

// A selected checkbox and picker segment use the same system accent.
// Adjust only the default blue. Preserve custom accents verbatim.
pub(crate) fn selection(dark: bool) -> Hsla {
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    {
        let color = crate::picker_access::system_color(dark, false);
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
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    {
        unsafe extern "C" {
            fn gpg_macos_26() -> bool;
        }
        static IS_26: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
        *IS_26.get_or_init(|| unsafe { gpg_macos_26() })
    }
    #[cfg(any(not(target_os = "macos"), gpui_accesskit))]
    false
}

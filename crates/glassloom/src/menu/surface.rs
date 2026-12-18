use crate::{GlassCalibration, GlassParameter, GlassSurface, Lens};
use gpui::{App, BoxShadow, Div, Window, canvas, div, point, prelude::*, px, rgba};

/// The material, edge and shadow of a menu panel, without any interaction.
/// Use the same value for a [super::GlassMenu] and a custom preview.
/// Layout, command rows and focus remain the caller's responsibility.
#[derive(Clone, Copy, Debug)]
pub struct GlassMenuSurface {
    pub(super) opaque: bool,
    pub(super) backdrop: Option<gpui::Rgba>,
    pub(super) strength: f32,
}

impl Default for GlassMenuSurface {
    fn default() -> Self {
        Self {
            opaque: false,
            backdrop: None,
            strength: 0.5,
        }
    }
}

impl GlassMenuSurface {
    /// Set the material from Clear (0) through Regular (0.5) to Frosted (1).
    pub fn strength(mut self, value: f32) -> Self {
        self.strength = value;
        self
    }

    /// Request the solid fallback. System Reduce Transparency always takes precedence.
    pub fn opaque(mut self, value: bool) -> Self {
        self.opaque = value;
        self
    }

    /// Host color for solid panels. For a known texture, a representative
    /// sRGB color from the app's source artwork can approximate its tint.
    /// Omit the hint if the host is unknown.
    pub fn opaque_backdrop(mut self, color: gpui::Rgba) -> Self {
        self.backdrop = Some(color);
        self
    }

    /// Whether this window uses the solid material, including accessibility settings.
    pub fn is_opaque(self, window: &Window) -> bool {
        self.opaque || crate::reduced_transparency(window)
    }

    /// Create a panel at the current layout position. Size it or add children
    /// as with a normal GPUI div. Resolve the style again on each render.
    pub fn element(self, window: &Window, cx: &App) -> Div {
        self.panel(window, cx, |_| {})
    }

    pub(super) fn panel(
        self,
        window: &Window,
        cx: &App,
        before_paint: impl FnOnce(&mut Window) + 'static,
    ) -> Div {
        let profile = GlassCalibration::for_window(window, cx);
        let radius = px(profile.value(GlassParameter::MenuPanelRadius));
        let shadow = gpui::Rgba {
            a: profile.value(GlassParameter::MenuShadowOpacity),
            ..rgba(0)
        };
        div()
            .relative()
            .rounded(radius)
            .shadow(vec![BoxShadow {
                color: shadow.into(),
                offset: point(px(0.), px(9.)),
                blur_radius: px(20.),
                spread_radius: px(0.),
                #[cfg(gpui_accesskit)]
                inset: false,
            }])
            .child(
                canvas(
                    |_, _, _| (),
                    move |bounds, _, w, cx| {
                        before_paint(w);
                        GlassSurface::at_strength(self.strength, radius)
                            .opaque(self.opaque)
                            .paint_lens(
                                bounds,
                                Lens::Menu {
                                    backdrop: self.backdrop,
                                },
                                w,
                                GlassCalibration::for_window(w, cx),
                            );
                    },
                )
                .absolute()
                .inset_0()
                .size_full(),
            )
    }
}

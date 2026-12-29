use crate::{GlassCalibration, GlassParameter, GlassSurface, Lens};
use gpui::{App, BoxShadow, Div, Window, canvas, div, point, prelude::*, px, rgba};

/// The material, edge and shadow of a menu panel, without any interaction.
/// Use the same value for a [super::GlassMenu] and a custom preview.
/// Layout, command rows and focus remain the caller's responsibility.
#[derive(Clone, Copy, Debug)]
pub struct GlassMenuSurface {
    pub(super) opaque: bool,
    pub(super) adaptive_material: Option<bool>,
    pub(super) material_dark: Option<bool>,
    pub(super) backdrop: Option<gpui::Rgba>,
    pub(super) strength: f32,
    duration: Option<std::time::Duration>,
}

impl Default for GlassMenuSurface {
    fn default() -> Self {
        Self {
            opaque: false,
            adaptive_material: None,
            material_dark: None,
            backdrop: None,
            strength: 0.5,
            duration: None,
        }
    }
}

impl GlassMenuSurface {
    /// Override the opening time for all inputs, including settling. By
    /// default a desktop trigger opens at full size. Touch, point anchors
    /// and branches unfold over 400 ms. Reduce Motion always wins.
    pub fn reveal_duration(mut self, duration: std::time::Duration) -> Self {
        self.duration = Some(duration);
        self
    }

    pub(super) fn opening_time(
        self,
        touch: bool,
        point: bool,
        depth: usize,
    ) -> std::time::Duration {
        self.duration.unwrap_or(if touch || point || depth > 0 {
            std::time::Duration::from_millis(super::motion::REVEAL_MS)
        } else {
            std::time::Duration::ZERO
        })
    }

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

    /// Override [`crate::GlassAdaptiveMaterial`] for a panel with a known host.
    pub fn adaptive_material(mut self, enabled: bool) -> Self {
        self.adaptive_material = Some(enabled);
        self
    }

    /// Host color for solid or adaptive panels. For a known texture, a representative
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
        let mut style = self;
        style.material_dark = crate::GlassMaterialHistory::default().resolve(
            crate::can_sample_material(style.is_opaque(window))
                && crate::GlassAdaptiveMaterial::enabled(style.adaptive_material, cx),
            style.backdrop.as_slice(),
        );
        style.panel(window, cx, None, |_| {}).0
    }

    pub(super) fn profile<'a>(&self, window: &Window, cx: &'a App) -> &'a GlassCalibration {
        crate::GlassProfiles::current(cx).for_dark(
            self.material_dark
                .unwrap_or_else(|| crate::GlassProfiles::dark(window.appearance())),
        )
    }

    pub(super) fn panel(
        self,
        window: &Window,
        cx: &App,
        reveal: Option<super::motion::Reveal>,
        before_paint: impl FnOnce(&mut Window) + 'static,
    ) -> (Div, Option<bool>) {
        let profile = self.profile(window, cx);
        let radius = px(profile.value(GlassParameter::MenuPanelRadius));
        let shadow = gpui::Rgba {
            a: profile.value(GlassParameter::MenuShadowOpacity) * reveal.map_or(1., |f| f.shadow),
            ..rgba(0)
        };
        let shadow = BoxShadow {
            color: shadow.into(),
            offset: point(px(0.), px(9.)),
            blur_radius: px(20.),
            spread_radius: px(0.),
            #[cfg(gpui_accesskit)]
            inset: false,
        };
        // Resolve the material and the command text at the same reveal frame.
        let strength = reveal.map_or(self.strength, |f| self.strength * (0.4 + 0.6 * f.diffusion));
        let mut surface = GlassSurface::at_strength(strength, radius).opaque(self.opaque);
        surface.material_dark = self.material_dark;
        let lens = Lens::Menu {
            backdrop: self.backdrop,
        };
        let ink = self.material_dark.map(|_| {
            let (face, ink) =
                surface.pair_samples(self.backdrop.as_slice(), rgba(0), lens, window, cx);
            surface = face;
            ink
        });
        let panel = div()
            .relative()
            .rounded(radius)
            .when_some(ink, |panel, ink| panel.text_color(ink))
            .child(
                canvas(
                    |_, _, _| (),
                    move |bounds, _, w, cx| {
                        before_paint(w);
                        let (bounds, radius) = if let Some(frame) = reveal {
                            let bounds = frame.bounds(bounds);
                            (bounds, frame.radius(bounds, radius))
                        } else {
                            (bounds, radius)
                        };
                        if shadow.color.a > 0. {
                            #[cfg(gpui_accesskit)]
                            w.paint_drop_shadows(bounds, radius.into(), &[shadow]);
                            #[cfg(not(gpui_accesskit))]
                            w.paint_shadows(bounds, radius.into(), &[shadow]);
                        }
                        surface.radius = radius;
                        surface.paint_lens(bounds, lens, w, self.profile(w, cx));
                    },
                )
                .absolute()
                .inset_0()
                .size_full(),
            );
        (panel, ink.map(|color| color.r == 1.))
    }
}

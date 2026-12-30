use super::panel::ROW_RADIUS;
use crate::{GlassCalibration, GlassParameter, GlassSurface, Lens};
use gpui::{
    App, Bounds, BoxShadow, Div, Hsla, Pixels, Point, Window, canvas, div, point, prelude::*, px,
    rgba,
};

// A selected parent can meet the glass exactly at its outside edge.
// The backdrop blur averages away its local color. Carry that color a
// short distance into the facing rim while the two surfaces touch.
pub(super) struct EdgeLight {
    pub at: Point<Pixels>,
    pub height: Pixels,
    pub left: bool,
    pub tint: Hsla,
}

impl EdgeLight {
    fn side(&self, panel: Bounds<Pixels>) -> Pixels {
        if self.left {
            panel.right()
        } else {
            panel.left()
        }
    }

    fn calibrated(mut self, profile: &GlassCalibration) -> Option<Self> {
        use GlassParameter::*;
        if self.tint.a <= 0.
            || [SurfaceRefraction, RefractionScale, MenuRefractionScale]
                .into_iter()
                .any(|key| profile.value(key) == 0.)
        {
            return None;
        }
        let saturation = profile.value(Saturation) * profile.value(MenuSaturationScale);
        self.tint.s = (self.tint.s * saturation.min(2.)).min(1.);
        Some(self)
    }

    fn contact(&self, panel: Bounds<Pixels>, visible: Bounds<Pixels>) -> f32 {
        // Test the final anchor once. During reveal the moving rim can
        // approach from several points away, then overshoot the anchor.
        let side = self.side(panel);
        if (side - self.at.x).abs() > px(0.5) {
            return 0.;
        }
        let gap = if self.left {
            side - visible.right()
        } else {
            visible.left() - side
        };
        let t = (1. - gap / px(4.)).clamp(0., 1.);
        t * t * (3. - 2. * t)
    }

    fn strip(&self, panel: Bounds<Pixels>, radius: Pixels) -> Option<Bounds<Pixels>> {
        let side = self.side(panel);
        // Stay on the straight edges of both rounded rectangles, including
        // when the child is clamped to the bottom of a short window.
        let top = (self.at.y + px(ROW_RADIUS)).max(panel.top() + radius);
        let bottom = (self.at.y + self.height - px(ROW_RADIUS)).min(panel.bottom() - radius);
        let width = px(1.5).min(panel.size.width * 0.5);
        let x = if self.left { side - width } else { side };
        (bottom > top && width > px(0.))
            .then(|| Bounds::new(point(x, top), gpui::size(width, bottom - top)))
    }

    fn paint(self, target: Bounds<Pixels>, panel: Bounds<Pixels>, radius: Pixels, w: &mut Window) {
        let gain = self.contact(target, panel);
        if gain <= 0. {
            return;
        }
        let Some(strip) = self.strip(panel, radius) else {
            return;
        };
        let gradient = gpui::linear_gradient(
            if self.left { 270. } else { 90. },
            gpui::linear_color_stop(self.tint.opacity(gain), 0.),
            gpui::linear_color_stop(self.tint.opacity(0.), 1.),
        );
        w.paint_quad(gpui::fill(strip, gradient).corner_radii(strip.size.width * 0.5));
    }
}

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
        style.panel(window, cx, None, None, |_| {}).0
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
        light: Option<EdgeLight>,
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
                        let target = bounds;
                        let (bounds, radius) = if let Some(frame) = reveal {
                            let bounds = frame.bounds(bounds);
                            (bounds, frame.radius(bounds, radius))
                        } else {
                            (bounds, radius)
                        };
                        if shadow.color.a > 0. {
                            #[cfg(gpui_accesskit)]
                            w.paint_drop_shadows(
                                bounds,
                                radius.into(),
                                std::slice::from_ref(&shadow),
                            );
                            #[cfg(not(gpui_accesskit))]
                            w.paint_shadows(bounds, radius.into(), std::slice::from_ref(&shadow));
                        }
                        surface.radius = radius;
                        let profile = self.profile(w, cx);
                        if !surface.paint_lens(bounds, lens, w, profile)
                            || !crate::button::standard_contrast(w)
                        {
                            return;
                        }
                        if let Some(light) = light
                            && w.is_window_active()
                            && let Some(light) = light.calibrated(profile)
                        {
                            light.paint(target, bounds, radius, w);
                        }
                        if shadow.color.a > 0. {
                            // One physical pixel outside the glass. The rim
                            // belongs to the shadow, so it follows the reveal
                            // and does not change the panel's layout or hits.
                            let scale = w.scale_factor();
                            let edge = px(1. / scale);
                            let outline = gpui::Rgba {
                                a: (shadow.color.a * 2.5).min(1.) * (scale * 0.5).min(1.),
                                ..rgba(0)
                            };
                            w.paint_quad(
                                gpui::outline(bounds.dilate(edge), outline, Default::default())
                                    .corner_radii(radius + edge)
                                    .border_widths(edge),
                            );
                        }
                    },
                )
                .absolute()
                .inset_0()
                .size_full(),
            );
        (panel, ink.map(|color| color.r == 1.))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use gpui::size;
    use std::time::Duration;

    fn child() -> Bounds<Pixels> {
        Bounds::new(point(px(40.), px(20.)), size(px(106.), px(100.)))
    }

    fn edge(left: bool) -> EdgeLight {
        EdgeLight {
            at: point(
                if left {
                    child().right()
                } else {
                    child().left()
                },
                px(45.),
            ),
            height: px(24.),
            left,
            tint: rgba(0xb2765280).into(),
        }
    }

    #[test]
    fn facing_rim_avoids_row_corners_and_clipped_children() {
        let panel = child();
        for left in [true, false] {
            let mut light = edge(left);
            let strip = light.strip(panel, px(12.)).unwrap();
            assert_eq!(strip.size, size(px(1.5), px(10.)));
            assert_eq!(strip.top(), px(52.));
            assert_eq!(light.side(strip), light.side(panel));
            light.at.y = px(96.);
            assert_eq!(light.strip(panel, px(12.)).unwrap().bottom(), px(108.));
            light.at.y = px(105.);
            assert!(light.strip(panel, px(12.)).is_none());
            light.at.x += px(2.);
            assert_eq!(light.contact(panel, panel), 0.);
        }
    }

    #[test]
    fn contact_fades_in_on_both_sides_without_a_second_flash_at_overshoot() {
        use super::super::motion::{REVEAL_MS, Reveal};
        let panel = child();
        for left in [true, false] {
            let light = edge(left);
            let mut source = Bounds::new(light.at, size(px(0.), light.height));
            source.origin.x += px(if left { -5. } else { 5. });
            let mut previous = 0.;
            for ms in (0..REVEAL_MS).step_by(5) {
                let frame = Reveal::sample(
                    source,
                    true,
                    left,
                    Duration::from_millis(ms),
                    Duration::from_millis(REVEAL_MS),
                )
                .unwrap();
                let gain = light.contact(panel, frame.bounds(panel))
                    * frame.label_opacity(panel, px(12.), light.height);
                assert!(
                    (previous..=previous + 0.22).contains(&gain),
                    "{ms} ms, {previous} → {gain}"
                );
                previous = gain;
            }
            assert_eq!(previous, 1.);
        }
    }

    #[test]
    fn rim_respects_the_accent_and_shared_and_local_optical_settings() {
        use GlassParameter::*;
        let mut profile = GlassCalibration::default();
        let tint = edge(false).tint;
        assert_eq!(edge(false).calibrated(&profile).unwrap().tint, tint);
        for key in [SurfaceRefraction, RefractionScale, MenuRefractionScale] {
            let mut off = profile;
            off.set(key, 0.).unwrap();
            assert!(edge(true).calibrated(&off).is_none());
        }
        profile.set(MenuSaturationScale, 0.5).unwrap();
        let result = edge(true).calibrated(&profile).unwrap().tint;
        assert_eq!(result.s, tint.s * 0.5);
        assert_eq!(result.a, tint.a);
        profile.set(Saturation, 0.).unwrap();
        assert_eq!(edge(true).calibrated(&profile).unwrap().tint.s, 0.);
        let mut hidden = edge(true);
        hidden.tint.a = 0.;
        assert!(hidden.calibrated(&profile).is_none());
    }
}

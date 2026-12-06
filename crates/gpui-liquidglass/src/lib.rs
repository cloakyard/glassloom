//! Liquid Glass surfaces for content painted in a GPUI window.
//! Add the surface to a sized, relative container before its foreground children.

mod button;
#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
mod button_access;
mod pair_motion;
pub use pair_motion::GlassPairMotion;
mod picker;
#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
mod picker_access;
pub use picker::GlassSegmentedPicker;
mod slider;
pub use button::GlassButton;
pub use gpui;
use gpui::{Axis, Bounds, Canvas, IntoElement, Pixels, Styled, Window, canvas, fill, px, rgb};
pub use slider::GlassSliderThumb;

/// Named positions on the glass strength scale.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassMaterial {
    Clear,
    Regular,
    /// Project preset calibrated against thick SwiftUI material over regular glass.
    Frosted,
}

impl GlassMaterial {
    pub const fn strength(self) -> f32 {
        match self {
            Self::Clear => 0.,
            Self::Regular => 0.5,
            Self::Frosted => 1.,
        }
    }
}

/// A decorative background. Input and accessibility belong to its host control.
#[derive(Clone, Copy, Debug)]
pub struct GlassSurface {
    strength: f32,
    radius: Pixels,
    opaque: bool,
    refracts: bool,
    axis: Axis,
    diameters: [Pixels; 3],
    members: u8,
    gap: Pixels,
    spacing: Pixels,
}

struct GroupGeometry {
    length: Pixels,
    cross: Pixels,
    gap: Pixels,
    offset: Pixels,
    radius: Pixels,
}

impl GlassSurface {
    pub fn new(material: GlassMaterial, radius: Pixels) -> Self {
        Self::at_strength(material.strength(), radius)
    }

    /// Set an app-controlled strength from 0 (Clear) through 0.5 (Regular) to 1 (Frosted).
    /// Out-of-range values clamp to the endpoints. NaN selects Regular.
    pub fn at_strength(value: f32, radius: Pixels) -> Self {
        let strength = if value.is_nan() {
            0.5
        } else {
            value.clamp(0., 1.)
        };
        Self {
            strength,
            radius,
            opaque: false,
            refracts: true,
            axis: Axis::Horizontal,
            diameters: [Pixels::ZERO; 3],
            members: 1,
            gap: Pixels::ZERO,
            spacing: Pixels::ZERO,
        }
    }

    /// Select a solid background matching the window appearance, for example for reduced transparency.
    pub fn opaque(mut self, enabled: bool) -> Self {
        self.opaque = enabled;
        self
    }

    /// Fill a horizontal pair of equal members inside the host bounds, sampling the backdrop once.
    /// `gap` is the edge-to-edge layout distance (negative values overlap). `spacing` is the
    /// blending range. The host positions its two controls independently over this background.
    pub fn horizontal_pair(self, gap: Pixels, spacing: Pixels) -> Self {
        self.horizontal_group(2, gap, spacing)
    }

    /// Share one backdrop across a row of equal members with a uniform edge gap.
    /// Zero members paint nothing. One member fills the entire host.
    pub fn horizontal_group(mut self, members: u8, gap: Pixels, spacing: Pixels) -> Self {
        let finite = |value: Pixels| {
            if f32::from(value).is_finite() {
                value
            } else {
                Pixels::ZERO
            }
        };
        self.axis = Axis::Horizontal;
        self.diameters = [Pixels::ZERO; 3];
        self.members = members;
        self.gap = finite(gap);
        self.spacing = finite(spacing).max(Pixels::ZERO);
        self
    }

    /// Like horizontal_group, with equal members arranged from top to bottom.
    pub fn vertical_group(self, members: u8, gap: Pixels, spacing: Pixels) -> Self {
        Self {
            axis: Axis::Vertical,
            ..self.horizontal_group(members, gap, spacing)
        }
    }

    /// Center three circles across the axis and distribute leftover length into two equal gaps.
    /// The diameters override the corner radius. Invalid or undersized layouts paint nothing.
    pub fn circle_trio(self, axis: Axis, diameters: [Pixels; 3], spacing: Pixels) -> Self {
        let valid = diameters
            .iter()
            .all(|&d| f32::from(d).is_finite() && d > Pixels::ZERO);
        Self {
            axis,
            diameters,
            ..self.horizontal_group(if valid { 3 } else { 0 }, Pixels::ZERO, spacing)
        }
    }

    fn geometry(self, bounds: Bounds<Pixels>) -> Option<GroupGeometry> {
        let (length, cross) = match self.axis {
            Axis::Horizontal => (bounds.size.width, bounds.size.height),
            Axis::Vertical => (bounds.size.height, bounds.size.width),
        };
        if self.members == 0 || length <= Pixels::ZERO || cross <= Pixels::ZERO {
            return None;
        }
        if self.diameters[0] > Pixels::ZERO {
            let [a, b, c] = self.diameters;
            let largest = a.max(b).max(c);
            let gap = (length - (a + b + c)) * 0.5;
            return (largest <= cross && gap >= Pixels::ZERO).then_some(GroupGeometry {
                length,
                cross,
                gap,
                offset: Pixels::ZERO,
                radius: largest * 0.5,
            });
        }
        let count = f32::from(self.members);
        let member = (length - self.gap.max(-length) * (count - 1.)) / count;
        if member <= Pixels::ZERO {
            return None;
        }
        let offset = (length - member) * 0.5;
        Some(GroupGeometry {
            length: member,
            cross,
            gap: self.gap.max(-length),
            offset,
            radius: self.radius.clamp(Pixels::ZERO, member.min(cross) * 0.5),
        })
    }

    /// Toggle edge displacement in active windows. Inactive glass uses an unbent backdrop.
    pub fn refraction(mut self, enabled: bool) -> Self {
        self.refracts = enabled;
        self
    }

    /// Draw at the current paint position, sampling the scene painted so far.
    pub fn paint(self, bounds: Bounds<Pixels>, window: &mut Window) {
        self.paint_with_brightness(bounds, 0., window);
    }

    pub(crate) fn paint_with_brightness(
        self,
        bounds: Bounds<Pixels>,
        brightness: f32,
        window: &mut Window,
    ) {
        let Some(geometry) = self.geometry(bounds) else {
            return;
        };
        let active = window.is_window_active();
        let [clear_frost, regular_frost, frosted_frost] = if active {
            [0.45, 8., 30.]
        } else {
            [18., 12., 32.]
        };
        let frost = if self.strength <= 0.5 {
            clear_frost + (regular_frost - clear_frost) * (self.strength * 2.)
        } else {
            regular_frost + (frosted_frost - regular_frost) * (self.strength * 2. - 1.)
        };
        let bend = if self.refracts && active { 45. } else { 0. };
        if self.opaque
            || !window.try_paint_glass_layout(
                bounds,
                geometry.radius,
                px(frost),
                px(bend),
                self.strength,
                brightness,
                geometry.offset,
                self.spacing,
                self.members,
                self.axis == Axis::Vertical,
                self.diameters.map(f32::from),
            )
        {
            let dark = matches!(
                window.appearance(),
                gpui::WindowAppearance::Dark | gpui::WindowAppearance::VibrantDark
            );
            let solid = if dark { 0x303034 } else { 0xe5e9eb };
            let mut color = rgb(solid);
            for channel in [&mut color.r, &mut color.g, &mut color.b] {
                *channel = (*channel + brightness).clamp(0., 1.);
            }
            let mut start = Pixels::ZERO;
            for i in 0..self.members {
                let (len, breadth, radius) = if self.diameters[0] > Pixels::ZERO {
                    let d = self.diameters[usize::from(i)];
                    (d, d, d * 0.5)
                } else {
                    (geometry.length, geometry.cross, geometry.radius)
                };
                let inset = (geometry.cross - breadth) * 0.5;
                let (x, y, w, h) = match self.axis {
                    Axis::Horizontal => (start, inset, len, breadth),
                    Axis::Vertical => (inset, start, breadth, len),
                };
                let member = Bounds::new(bounds.origin + gpui::point(x, y), gpui::size(w, h));
                window.paint_quad(fill(member, color).corner_radii(radius));
                start += len + geometry.gap;
            }
        }
    }
}

impl IntoElement for GlassSurface {
    type Element = Canvas<()>;

    fn into_element(self) -> Self::Element {
        canvas(
            |_, _, _| (),
            move |bounds, _, window, _| self.paint(bounds, window),
        )
        .absolute()
        .inset_0()
        .size_full()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn host(w: f32, h: f32) -> Bounds<Pixels> {
        Bounds::new(Default::default(), gpui::size(px(w), px(h)))
    }

    #[test]
    fn layouts_preserve_edge_gaps_and_reject_invalid_circles() {
        let base = GlassSurface::new(GlassMaterial::Regular, px(20.));
        for (axis, bounds) in [
            (Axis::Vertical, host(60., 156.)),
            (Axis::Horizontal, host(156., 60.)),
        ] {
            let trio = base.circle_trio(axis, [36., 60., 44.].map(px), px(32.));
            let g = trio.geometry(bounds).unwrap();
            assert_eq!((g.gap, g.radius), (px(8.), px(30.)));
            assert!(trio.geometry(host(59., 59.)).is_none());
            assert_eq!(
                trio.horizontal_pair(px(8.), px(32.)).diameters,
                [Pixels::ZERO; 3]
            );
            for invalid in [-1., 0., f32::NAN, f32::INFINITY] {
                assert!(
                    base.circle_trio(axis, [36., invalid, 44.].map(px), px(32.))
                        .geometry(bounds)
                        .is_none()
                );
            }
        }
        let trio = base.circle_trio(Axis::Vertical, [36., 60., 44.].map(px), px(32.));
        assert!(trio.geometry(host(60., 139.)).is_none());
        assert!(trio.geometry(host(59., 156.)).is_none());
        assert_eq!(trio.geometry(host(60., 140.)).unwrap().gap, Pixels::ZERO);
    }

    #[test]
    fn uniform_groups_transpose_without_changing_their_spacing() {
        let base = GlassSurface::new(GlassMaterial::Regular, px(40.));
        for gap in [-8., 0., 8.] {
            let row = base
                .horizontal_group(3, px(gap), px(32.))
                .geometry(host(148., 44.))
                .unwrap();
            let column = base
                .vertical_group(3, px(gap), px(32.))
                .geometry(host(44., 148.))
                .unwrap();
            assert_eq!(
                (row.offset, row.length, row.radius),
                (column.offset, column.length, column.radius)
            );
            assert_eq!(column.length * 3. + column.gap * 2., px(148.));
            assert_eq!(column.radius, px(22.));
        }
    }

    #[test]
    fn strength_preserves_presets_and_bounds_untrusted_preferences() {
        for (preset, value) in [
            (GlassMaterial::Clear, 0.0),
            (GlassMaterial::Regular, 0.5),
            (GlassMaterial::Frosted, 1.0),
        ] {
            assert_eq!(GlassSurface::new(preset, px(38.)).strength, value);
        }
        for (input, expected) in [
            (-0.2, 0.),
            (0.37, 0.37),
            (1.4, 1.),
            (f32::NEG_INFINITY, 0.),
            (f32::INFINITY, 1.),
            (f32::NAN, 0.5),
        ] {
            assert_eq!(GlassSurface::at_strength(input, px(38.)).strength, expected);
        }
    }
}

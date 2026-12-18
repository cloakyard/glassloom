//! Geometry shared by tab layout queries and the rendered bar.
use super::*;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassTabBarMetrics {
    /// Space between the content and the bar.
    pub content_gap: Pixels,
    /// Inset on all four edges of the shared glass.
    pub padding: Pixels,
    /// Space between sections and before an inline accessory.
    pub section_gap: Pixels,
    /// Space between tabs inside one section.
    pub tab_gap: Pixels,
    /// Height of the row of selectable tabs, including the focus border.
    pub tab_height: Pixels,
    /// Height above the row when section labels are visible.
    pub header_height: Pixels,
    /// Space above the labels for an expanded accessory.
    pub accessory_height: Pixels,
    /// Radius of the shared background, before clipping to the bar.
    pub radius: Pixels,
    pub section_radius: Pixels,
    pub selection_radius: Pixels,
}

impl Default for GlassTabBarMetrics {
    fn default() -> Self {
        Self {
            content_gap: px(8.),
            padding: px(6.),
            section_gap: px(8.),
            tab_gap: px(3.),
            tab_height: px(32.),
            header_height: px(22.),
            accessory_height: px(40.),
            radius: px(16.),
            section_radius: px(11.),
            selection_radius: px(10.),
        }
    }
}

impl GlassTabBarMetrics {
    pub(super) fn resolved(self) -> Self {
        let default = Self::default();
        let extent = |v: Pixels, min, fallback| {
            if f32::from(v).is_finite() {
                v.max(px(min))
            } else {
                fallback
            }
        };
        Self {
            content_gap: extent(self.content_gap, 0., default.content_gap),
            padding: extent(self.padding, 0., default.padding),
            section_gap: extent(self.section_gap, 0., default.section_gap),
            tab_gap: extent(self.tab_gap, 0., default.tab_gap),
            tab_height: extent(self.tab_height, 22., default.tab_height),
            header_height: extent(self.header_height, 16., default.header_height),
            accessory_height: extent(self.accessory_height, 0., default.accessory_height),
            radius: extent(self.radius, 0., default.radius),
            section_radius: extent(self.section_radius, 0., default.section_radius),
            selection_radius: extent(self.selection_radius, 0., default.selection_radius),
        }
    }
}

/// Space reserved by a bottom bar, in logical pixels. When all tabs are hidden,
/// an accessory occupies its own row. An empty bar reserves no space.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassTabBarLayout {
    /// Height of the glass including its padding.
    pub height: Pixels,
    /// Total bottom inset including the gap above the glass.
    pub content_inset: Pixels,
    pub accessory: Option<GlassTabAccessoryPlacement>,
    pub header_height: Pixels,
}

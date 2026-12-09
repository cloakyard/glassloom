//! A row or column of equal circular buttons sharing one backdrop.
use crate::{GlassButton, GlassMaterial, GlassSurface};
use gpui::{App, Axis, ElementId, Pixels, Window, div, prelude::*, px};

/// Groups circular actions without merging their hit areas, focus or labels.
///
/// Use a stable group ID and distinct button IDs within it. A group paints a
/// single material, so set strength and opacity on the group. Use individual
/// surfaces instead when each button must sample the previous button's paint.
#[derive(IntoElement)]
pub struct GlassToolbarGroup {
    id: ElementId,
    diameter: Pixels,
    gap: Pixels,
    spacing: Pixels,
    axis: Axis,
    strength: f32,
    opaque: bool,
    toolbar_highlight: bool,
    buttons: Vec<GlassButton>,
}

impl GlassToolbarGroup {
    /// Start a horizontal Regular group with 8 pt gaps and a 32 pt blending range.
    pub fn new(id: impl Into<ElementId>, diameter: Pixels) -> Self {
        assert!(
            f32::from(diameter).is_finite() && diameter > px(0.),
            "expected a positive, finite diameter"
        );
        Self {
            id: id.into(),
            diameter,
            gap: px(8.),
            spacing: px(32.),
            axis: Axis::Horizontal,
            strength: GlassMaterial::Regular.strength(),
            opaque: false,
            toolbar_highlight: false,
            buttons: Vec::new(),
        }
    }

    pub fn axis(mut self, axis: Axis) -> Self {
        self.axis = axis;
        self
    }

    /// Edge distance. Negative gaps overlap with the later button on top.
    pub fn gap(mut self, gap: Pixels) -> Self {
        assert!(
            f32::from(gap).is_finite() && gap > -self.diameter,
            "button centers must advance"
        );
        self.gap = gap;
        self
    }

    /// Distance over which adjacent glass faces blend, independent of layout.
    pub fn spacing(mut self, spacing: Pixels) -> Self {
        self.spacing = spacing;
        self
    }

    pub fn strength(mut self, value: f32) -> Self {
        self.strength = value;
        self
    }

    pub fn opaque(mut self, opaque: bool) -> Self {
        self.opaque = opaque;
        self
    }

    /// Use the hover, held and release highlight of a macOS window toolbar item.
    /// A pair also expands slightly along its pressed edge, keeping its hit areas fixed.
    /// A press released outside its button still cancels the action.
    pub fn toolbar_highlight(mut self, enabled: bool) -> Self {
        self.toolbar_highlight = enabled;
        self
    }

    /// Add one independent action. A single surface supports up to 255 members.
    pub fn button(mut self, button: GlassButton) -> Self {
        assert!(
            self.buttons.len() < u8::MAX as usize,
            "too many toolbar buttons"
        );
        self.buttons.push(button);
        self
    }

    fn length(&self) -> Pixels {
        match self.buttons.len() {
            0 => px(0.),
            n => self.diameter + (self.diameter + self.gap) * (n - 1) as f32,
        }
    }
}

impl RenderOnce for GlassToolbarGroup {
    fn render(self, _: &mut Window, _: &mut App) -> impl IntoElement {
        let length = self.length();
        let count = self.buttons.len() as u8;
        let mut row = div()
            .id(self.id)
            .relative()
            .flex_none()
            .flex()
            .items_center();
        if count == 0 {
            return row.size(px(0.));
        }
        let axis = self.axis;
        let lift = (self.toolbar_highlight && count == 2)
            .then(crate::toolbar_highlight::PairLift::default);
        let surface =
            GlassSurface::at_strength(self.strength, self.diameter * 0.5).opaque(self.opaque);
        let surface = match axis {
            Axis::Horizontal => surface.horizontal_group(count, self.gap, self.spacing),
            Axis::Vertical => surface.vertical_group(count, self.gap, self.spacing),
        };
        row = match axis {
            Axis::Horizontal => row.w(length).h(self.diameter),
            Axis::Vertical => row.flex_col().w(self.diameter).h(length),
        };
        if let Some(lift) = lift.clone() {
            row = row.child(
                gpui::canvas(
                    |_, _, _| (),
                    move |bounds, _, window, _| surface.paint(lift.bounds(bounds, axis), window),
                )
                .absolute()
                .inset_0()
                .size_full(),
            );
        } else {
            row = row.child(surface);
        }
        for (index, mut button) in self.buttons.into_iter().enumerate() {
            button.toolbar_highlight = self.toolbar_highlight;
            button.toolbar_lift = lift.clone().map(|lift| (lift, index));
            let before = if index == 0 { px(0.) } else { self.gap };
            let slot = match self.axis {
                Axis::Horizontal => div().ml(before),
                Axis::Vertical => div().mt(before),
            };
            row = row.child(
                slot.flex_none()
                    .child(button.on_shared_circle(self.diameter)),
            );
        }
        row
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn button(id: usize) -> GlassButton {
        GlassButton::new(id, "Tool", |_, _| {})
    }

    #[test]
    fn group_uses_only_internal_gaps() {
        let mut group = GlassToolbarGroup::new("tools", px(48.));
        assert_eq!(group.length(), px(0.));
        group = group.button(button(0));
        assert_eq!(group.length(), px(48.));
        for i in 1..8 {
            group = group.button(button(i));
        }
        assert_eq!(group.length(), px(440.));
        let column = group.axis(Axis::Vertical).spacing(px(0.)).gap(px(-8.));
        assert_eq!(column.length(), px(328.));
    }

    #[test]
    #[should_panic(expected = "centers must advance")]
    fn coincident_centers_are_rejected() {
        GlassToolbarGroup::new("tools", px(48.)).gap(px(-48.));
    }

    #[test]
    #[should_panic(expected = "too many toolbar buttons")]
    fn count_cannot_wrap_to_zero() {
        let mut group = GlassToolbarGroup::new("tools", px(48.));
        for i in 0..=255 {
            group = group.button(button(i));
        }
    }
}

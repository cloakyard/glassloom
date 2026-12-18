//! A row or column of equal circular buttons sharing one glass surface.
use crate::{GlassButton, GlassLayoutDirection, toolbar::ToolbarMaterial};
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
    capsule_thickness: Option<Pixels>,
    axis: Axis,
    direction: GlassLayoutDirection,
    pub(crate) material: ToolbarMaterial,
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
            capsule_thickness: None,
            axis: Axis::Horizontal,
            direction: GlassLayoutDirection::default(),
            material: ToolbarMaterial::default(),
            toolbar_highlight: false,
            buttons: Vec::new(),
        }
    }

    /// Place horizontal buttons in reading order. Vertical groups keep their order.
    pub fn layout_direction(mut self, direction: GlassLayoutDirection) -> Self {
        self.direction = direction;
        self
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

    /// Paint one continuous capsule behind the buttons, including across the gaps.
    /// Thickness is measured across the row or column. Button diameter and gap
    /// still determine the hit areas. Blending distance only applies to circles.
    pub fn capsule(mut self, thickness: Pixels) -> Self {
        assert!(
            f32::from(thickness).is_finite() && thickness > px(0.),
            "expected a positive, finite capsule thickness"
        );
        self.capsule_thickness = Some(thickness);
        self
    }

    pub fn strength(mut self, value: f32) -> Self {
        self.material.strength = Some(value);
        self
    }

    pub fn opaque(mut self, opaque: bool) -> Self {
        self.material.opaque = opaque;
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
        let reverse = axis == Axis::Horizontal && self.direction.is_rtl();
        let lift = (self.toolbar_highlight && count == 2)
            .then(crate::toolbar_highlight::PairLift::default);
        let thickness = self.capsule_thickness.unwrap_or(self.diameter);
        let cross = thickness.max(self.diameter);
        let surface = self.material.face(self.diameter);
        row = match axis {
            Axis::Horizontal => row
                .w(length)
                .h(cross)
                .when(reverse, |el| el.flex_row_reverse()),
            Axis::Vertical => row.flex_col().w(cross).h(length),
        };
        let surface = match (self.capsule_thickness, axis) {
            (Some(_), _) => surface.continuous_corners(true),
            (None, Axis::Horizontal) => surface.horizontal_group(count, self.gap, self.spacing),
            (None, Axis::Vertical) => surface.vertical_group(count, self.gap, self.spacing),
        };
        let paint_lift = lift.clone();
        let capsule = self.capsule_thickness.is_some();
        let backdrop = gpui::canvas(
            |_, _, _| (),
            move |bounds, _, window, cx| {
                let bounds = paint_lift
                    .as_ref()
                    .map_or(bounds, |lift| lift.bounds(bounds, axis));
                let mut surface = surface;
                if capsule {
                    surface.radius = bounds.size.width.min(bounds.size.height) * 0.5;
                }
                surface.paint_with_calibration(
                    bounds,
                    window,
                    crate::GlassCalibration::for_window(window, cx),
                );
            },
        )
        .absolute();
        let inset = (cross - thickness) * 0.5;
        row = row.child(match axis {
            Axis::Horizontal => backdrop.left_0().top(inset).w_full().h(thickness),
            Axis::Vertical => backdrop.top_0().left(inset).h_full().w(thickness),
        });
        for (index, mut button) in self.buttons.into_iter().enumerate() {
            button.toolbar_highlight = self.toolbar_highlight;
            // GPUI traverses children in insertion order. Only the shared
            // lens needs a physical index to lift the pressed edge.
            button.toolbar_lift = lift
                .clone()
                .map(|lift| (lift, if reverse { 1 - index } else { index }));
            let before = if index == 0 { px(0.) } else { self.gap };
            let slot = match self.axis {
                Axis::Horizontal if reverse => div().mr(before),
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

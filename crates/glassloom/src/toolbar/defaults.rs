//! Named system actions for a content toolbar. An app owns its controllers
//! and handles the same actions as the View menu and its keyboard shortcuts.
use super::{GlassToolbar, ToolbarMaterial};
use crate::{
    GlassButton,
    commands::{CustomizeToolbar, ToggleInspector, ToggleSidebar},
};
use gpui::{AnyElement, IntoElement};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum GlassDefaultToolbarItem {
    Sidebar,
    Inspector,
    Customize,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum GlassToolbarPlacement {
    Leading,
    Trailing,
}

pub(super) struct DefaultSlot {
    role: GlassDefaultToolbarItem,
    pub(super) placement: GlassToolbarPlacement,
    replacement: Option<AnyElement>,
}

impl DefaultSlot {
    pub(super) fn render(self, material: ToolbarMaterial) -> AnyElement {
        if let Some(view) = self.replacement {
            return view;
        }
        let (id, label) = match self.role {
            GlassDefaultToolbarItem::Sidebar => ("glass-default-sidebar", "Sidebar"),
            GlassDefaultToolbarItem::Inspector => ("glass-default-inspector", "Inspector"),
            GlassDefaultToolbarItem::Customize => ("glass-default-customize", "Customize…"),
        };
        GlassButton::new(id, label, move |w, cx| {
            let action: Box<dyn gpui::Action> = match self.role {
                GlassDefaultToolbarItem::Sidebar => Box::new(ToggleSidebar),
                GlassDefaultToolbarItem::Inspector => Box::new(ToggleInspector),
                GlassDefaultToolbarItem::Customize => Box::new(CustomizeToolbar),
            };
            if w.is_action_available(action.as_ref(), cx) {
                w.dispatch_action(action, cx);
            }
        })
        .strength(material.strength())
        .opaque(material.opaque)
        .into_any_element()
    }
}

impl GlassToolbar {
    fn slot(&mut self, role: GlassDefaultToolbarItem) -> &mut DefaultSlot {
        if let Some(i) = self.defaults.iter().position(|s| s.role == role) {
            return &mut self.defaults[i];
        }
        let placement = match role {
            GlassDefaultToolbarItem::Sidebar => GlassToolbarPlacement::Leading,
            _ => GlassToolbarPlacement::Trailing,
        };
        self.defaults.push(DefaultSlot {
            role,
            placement,
            replacement: None,
        });
        self.defaults.last_mut().unwrap()
    }

    /// Add a built-in control once. Opt in only to actions your host handles.
    /// Repeated requests keep its current position and replacement.
    pub fn default_item(mut self, role: GlassDefaultToolbarItem) -> Self {
        self.slot(role);
        self
    }

    /// Move a role, including its replacement, to the logical edge.
    pub fn place_default(
        mut self,
        role: GlassDefaultToolbarItem,
        placement: GlassToolbarPlacement,
    ) -> Self {
        self.slot(role).placement = placement;
        self
    }

    /// Supply a custom control in the named slot without changing the View menu.
    pub fn replace_default(
        mut self,
        role: GlassDefaultToolbarItem,
        view: impl IntoElement,
    ) -> Self {
        self.slot(role).replacement = Some(view.into_any_element());
        self
    }

    /// Remove the slot and its replacement, leaving ordinary items untouched.
    pub fn remove_default(mut self, role: GlassDefaultToolbarItem) -> Self {
        self.defaults.retain(|s| s.role != role);
        self
    }

    pub fn default_placement(
        &self,
        role: GlassDefaultToolbarItem,
    ) -> Option<GlassToolbarPlacement> {
        self.defaults
            .iter()
            .find(|s| s.role == role)
            .map(|s| s.placement)
    }

    /// Material for built-in controls. Custom elements own their glass.
    pub fn strength(mut self, value: f32) -> Self {
        self.material.strength = Some(value);
        self
    }

    pub fn opaque(mut self, value: bool) -> Self {
        self.material.opaque = value;
        self
    }
}

//! One action definition drives the inline button and overflow command.
use super::ToolbarMaterial;
use crate::{
    GlassButton, GlassGeometryReader, GlassLayoutDirection, GlassMenu, GlassMenuItems, GlassSearch,
    GlassToolbarGroup, button::PressAction, menu::ToolbarMenu, search::SearchSlot,
};
use gpui::{
    AnyElement, App, ElementId, Entity, FocusHandle, FontWeight, Pixels, SharedString, Window, div,
    prelude::*, px,
};
use std::{collections::HashMap, rc::Rc};

/// A toolbar command with a stable ID, an accessible menu label and an inline icon.
/// Use distinct command IDs across the entire toolbar, including hidden groups.
pub struct GlassToolbarAction {
    id: ElementId,
    label: SharedString,
    icon: AnyElement,
    press: PressAction,
    focus: Option<FocusHandle>,
    disabled: bool,
}

impl GlassToolbarAction {
    pub fn new(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        icon: impl IntoElement,
        action: impl Fn(&mut Window, &mut App) + 'static,
    ) -> Self {
        Self {
            id: id.into(),
            label: label.into(),
            icon: icon.into_any_element(),
            press: Rc::new(action),
            focus: None,
            disabled: false,
        }
    }

    /// Use a stable host handle for programmatic focus while the button is inline.
    /// The overflow menu owns keyboard input while the command is hidden.
    pub fn track_focus(mut self, handle: &FocusHandle) -> Self {
        self.focus = Some(handle.clone());
        self
    }

    pub fn disabled(mut self, disabled: bool) -> Self {
        self.disabled = disabled;
        self
    }

    fn button(self, focus: Option<&FocusHandle>) -> GlassButton {
        let invoke = self.press;
        let button = GlassButton::new(self.id, self.label, move |w, cx| invoke(w, cx))
            .content(self.icon)
            .disabled(self.disabled);
        if let Some(focus) = focus.or(self.focus.as_ref()) {
            button.track_focus(focus)
        } else {
            button
        }
    }

    fn append(menu: GlassMenuItems, action: Self) -> GlassMenuItems {
        if action.disabled {
            menu.disabled_item(action.label)
        } else {
            let invoke = action.press;
            menu.item(action.label, move |w, cx| invoke(w, cx))
        }
    }
}

/// A group of independently operable icons that shares one glass capsule.
/// The whole group moves together when placed in an adaptive toolbar.
#[derive(IntoElement)]
pub struct GlassControlGroup {
    id: ElementId,
    actions: Vec<GlassToolbarAction>,
    direction: GlassLayoutDirection,
    priority: i32,
    label: Option<SharedString>,
    material: ToolbarMaterial,
}

impl GlassControlGroup {
    pub fn new(id: impl Into<ElementId>) -> Self {
        Self {
            id: id.into(),
            actions: vec![],
            direction: GlassLayoutDirection::default(),
            priority: 0,
            label: None,
            material: ToolbarMaterial::default(),
        }
    }

    /// Render a standalone row of text commands using each action’s label
    /// in place of its icon. Commands wrap together with their own hit areas
    /// when space runs out. The touch profile raises each minimum to 44 pt.
    /// Use a regular group inside a glass toolbar to retain icon placement.
    pub fn inline_labels(self) -> impl IntoElement {
        InlineLabels(self)
    }

    /// Set the standalone group direction. Adaptive toolbars supply their own direction.
    pub fn layout_direction(mut self, direction: GlassLayoutDirection) -> Self {
        self.direction = direction;
        self
    }

    pub fn action(mut self, action: GlassToolbarAction) -> Self {
        assert!(
            self.actions.len() < u8::MAX as usize,
            "too many control group actions"
        );
        self.actions.push(action);
        self
    }

    /// Override the overflow submenu title. By default the command labels
    /// are joined with " / ". A single command always appears at the top level.
    pub fn overflow_label(mut self, label: impl Into<SharedString>) -> Self {
        self.label = Some(label.into());
        self
    }

    fn append(self, menu: GlassMenuItems) -> GlassMenuItems {
        if self.actions.len() == 1 {
            return self
                .actions
                .into_iter()
                .fold(menu, GlassToolbarAction::append);
        }
        let label = self.label.unwrap_or_else(|| {
            self.actions
                .iter()
                .map(|a| a.label.as_ref())
                .collect::<Vec<&str>>()
                .join(" / ")
                .into()
        });
        menu.submenu(label, |items| {
            self.actions
                .into_iter()
                .fold(items, GlassToolbarAction::append)
        })
    }

    /// Higher priorities stay visible longer. Ties keep the earlier group.
    pub fn priority(mut self, priority: i32) -> Self {
        self.priority = priority;
        self
    }

    pub fn strength(mut self, strength: f32) -> Self {
        self.material.strength = Some(strength);
        self
    }

    pub fn opaque(mut self, opaque: bool) -> Self {
        self.material.opaque = opaque;
        self
    }

    fn inline(
        self,
        handles: &HashMap<ElementId, FocusHandle>,
        metrics: GlassToolbarMetrics,
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))] parent: Option<crate::windows_access::NodeId>,
    ) -> GlassToolbarGroup {
        let mut group = GlassToolbarGroup::new(self.id, metrics.diameter)
            .layout_direction(self.direction)
            .capsule(metrics.diameter)
            .gap(metrics.action_gap)
            .toolbar_highlight(true);
        group.material = self.material;
        for action in self.actions {
            let focus = handles.get(&action.id);
            let button = action.button(focus);
            #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
            let button = button.when_some(parent, GlassButton::windows_parent);
            group = group.button(button);
        }
        group
    }
}

#[derive(IntoElement)]
struct InlineLabels(GlassControlGroup);

impl RenderOnce for InlineLabels {
    fn render(self, window: &mut Window, _cx: &mut App) -> impl IntoElement {
        let group = self.0;
        let direction = group.direction;
        let dark = crate::GlassProfiles::dark(window.appearance());
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let parent = crate::windows_access::node_id(group.id.clone(), window, _cx);
        let row = div()
            .id(group.id)
            .flex()
            .flex_wrap()
            .max_w_full()
            .overflow_hidden()
            .when(direction.is_rtl(), |row| row.flex_row_reverse())
            .rounded(px(6.))
            .bg(gpui::rgba(if dark { 0xffffff12 } else { 0x00000014 }));
        #[cfg(gpui_accesskit)]
        let row = row.role(gpui::Role::Group);
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let row = {
            use crate::windows_access::*;
            row.relative().child(control(
                Some(parent),
                None,
                Node::new(Role::Group),
                None,
                |_, _, _| {},
            ))
        };
        row.children(group.actions.into_iter().map(|action| {
            let command = action.button(None).inline_label(direction);
            #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
            let command = command.windows_parent(parent);
            command
        }))
    }
}

/// Point dimensions used by both admission and painting of adaptive toolbar groups.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassToolbarMetrics {
    /// Diameter of each inline button and More. The bar adds 8 pt above and below.
    pub diameter: Pixels,
    /// Distance between neighboring button edges in the same capsule.
    pub action_gap: Pixels,
    /// Distance between groups without an explicit spacer.
    pub group_gap: Pixels,
    /// Minimum space for a flexible spacer between inline groups.
    pub flexible_gap: Pixels,
    /// Distance to More after a fixed gap or the default group gap.
    pub overflow_gap: Pixels,
    /// Minimum distance to More when a flexible spacer leads into overflow.
    pub flexible_overflow_gap: Pixels,
    /// Extra room required to dismiss More after a pane or Window::resize change.
    pub restore_margin: Pixels,
    /// Extra room during a window-manager resize, including dragging the edge.
    pub live_restore_margin: Pixels,
}

impl Default for GlassToolbarMetrics {
    fn default() -> Self {
        Self {
            diameter: px(36.),
            action_gap: px(9.),
            group_gap: px(16.),
            flexible_gap: px(14.),
            overflow_gap: px(8.),
            flexible_overflow_gap: px(7.),
            restore_margin: px(12.),
            live_restore_margin: px(0.),
        }
    }
}

impl RenderOnce for GlassControlGroup {
    fn render(self, _: &mut Window, _: &mut App) -> impl IntoElement {
        self.inline(
            &HashMap::new(),
            GlassToolbarMetrics::default(),
            #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
            None,
        )
    }
}

/// Space between successive toolbar groups. Flexible spacers share excess
/// width equally. Leading, trailing and orphaned spacers take no space.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum GlassToolbarSpacer {
    Fixed(Pixels),
    Flexible,
}

struct Slot {
    before: Option<GlassToolbarSpacer>,
    group: GlassControlGroup,
}

impl Slot {
    fn width(&self, metrics: GlassToolbarMetrics) -> Pixels {
        let gaps = self.group.actions.len() - 1;
        metrics.diameter + (metrics.diameter + metrics.action_gap) * gaps as f32
    }

    fn gap(&self, metrics: GlassToolbarMetrics) -> Pixels {
        match self.before {
            Some(GlassToolbarSpacer::Fixed(width)) => width,
            Some(GlassToolbarSpacer::Flexible) => metrics.flexible_gap,
            None => metrics.group_gap,
        }
    }

    fn flexible(&self) -> bool {
        self.before == Some(GlassToolbarSpacer::Flexible)
    }
}

struct Layout {
    visible: Vec<bool>,
    leading: Pixels,
    extra: Pixels,
    overflow_gap: Option<Pixels>,
    // Remember the width requirement, not the window width. A change to the
    // command set or title budget can make the old return threshold obsolete.
    collapsed_at: Option<Pixels>,
}

impl GlassAdaptiveToolbar {
    fn arrange(&self, available: Pixels, collapsed_at: Option<Pixels>) -> Layout {
        let slots = &self.slots;
        let m = self.metrics;
        let mut visible = vec![true; slots.len()];
        let mut width = px(0.);
        let mut flex = 0;
        for (i, slot) in slots.iter().enumerate() {
            width += slot.width(m);
            if i > 0 {
                width += slot.gap(m);
                flex += usize::from(!self.trailing && slot.flexible());
            }
        }
        // Reserve More once for commands that never appear inline. If a
        // group collapses it joins the same menu, with its own gap policy.
        let permanent = !self.overflow.is_empty();
        let mut overflow_gap = permanent.then_some(if slots.is_empty() {
            px(0.)
        } else {
            m.overflow_gap
        });
        let reserved = overflow_gap.map_or(px(0.), |gap| gap + m.diameter);
        let full = width + self.title_width + reserved;
        let margin = if collapsed_at == Some(full) {
            m.restore_margin
        } else {
            px(0.)
        };
        let collapse = !slots.is_empty() && full + margin > available;
        if collapse {
            // Only sort on overflow. Each removal subtracts one capsule and
            // its adjoining gap. Both ends of the visible range move inward.
            let mut removal: Vec<_> = (0..slots.len()).rev().collect();
            removal.sort_by_key(|&i| slots[i].group.priority);
            let (mut first, mut end) = (0, slots.len());
            for i in removal {
                visible[i] = false;
                width -= slots[i].width(m);
                while first < end && !visible[first] {
                    first += 1;
                }
                while first < end && !visible[end - 1] {
                    end -= 1;
                }
                if first == end {
                    width = m.diameter;
                    flex = 0;
                    overflow_gap = Some(px(0.));
                    break;
                }
                // When the first group goes, its successor loses the leading spacer.
                let orphan = &slots[i.max(first)];
                width -= orphan.gap(m);
                flex -= usize::from(!self.trailing && orphan.flexible());
                let stretch = slots.get(end).is_some_and(Slot::flexible);
                let gap = if stretch {
                    m.flexible_overflow_gap
                } else {
                    m.overflow_gap
                };
                let required = width + gap + m.diameter;
                if required + self.title_width <= available {
                    width = required;
                    flex += usize::from(stretch);
                    overflow_gap = Some(gap);
                    break;
                }
            }
        } else {
            width += reserved;
        }
        let rest = (available - width).max(px(0.));
        // During collapse the title and surviving groups stay put.
        // Even a fixed spacer before the hidden group yields its slack to More.
        let leading = if flex != 0 || (self.trailing && collapse) {
            rest.min(self.title_width)
        } else {
            rest
        };
        let share = (rest - leading) / flex.max(1) as f32;
        let stretch = visible
            .iter()
            .rposition(|&shown| shown)
            .and_then(|last| slots.get(last + 1))
            .is_some_and(Slot::flexible);
        Layout {
            visible,
            leading,
            extra: if self.trailing { px(0.) } else { share },
            overflow_gap: overflow_gap.map(|gap| {
                if collapse && (self.trailing || stretch) {
                    gap + share
                } else {
                    gap
                }
            }),
            collapsed_at: collapse.then_some(full),
        }
    }
}

enum Leading {
    Title(SharedString),
    Custom(AnyElement),
    Search(Entity<GlassSearch>),
}

/// A resizable content toolbar, 52 pt high by default. Render inside a bounded parent.
/// The leading slot gets its requested width before groups are admitted.
/// On very small windows it yields to the overflow control.
#[derive(IntoElement)]
pub struct GlassAdaptiveToolbar {
    id: ElementId,
    leading: Leading,
    direction: GlassLayoutDirection,
    leading_inset: Pixels,
    title_width: Pixels,
    metrics: GlassToolbarMetrics,
    slots: Vec<Slot>,
    overflow: Vec<GlassControlGroup>,
    next: Option<GlassToolbarSpacer>,
    trailing: bool,
    more: SharedString,
    overflow_focus: Option<FocusHandle>,
    collapse_target: Option<FocusHandle>,
    material: ToolbarMaterial,
}

impl super::GlassToolbar {
    /// A single-line window title with the same space reserved for short,
    /// long and translated strings. The 232 pt budget includes any leading
    /// inset. Use [Self::adaptive] for a custom budget or leading view.
    pub fn titled(
        id: impl Into<ElementId>,
        title: impl Into<SharedString>,
    ) -> GlassAdaptiveToolbar {
        GlassAdaptiveToolbar::new(id.into(), Leading::Title(title.into()), px(232.))
    }

    /// Host the same search editor across resizes. The requested width
    /// includes any leading inset. Groups overflow before the editor shrinks.
    /// Keep the entity alive and subscribe to [crate::GlassSearchSubmit].
    pub fn search(
        id: impl Into<ElementId>,
        search: &Entity<GlassSearch>,
        preferred_width: Pixels,
    ) -> GlassAdaptiveToolbar {
        GlassAdaptiveToolbar::new(id.into(), Leading::Search(search.clone()), preferred_width)
    }

    /// Supply a custom leading element and its requested width in points.
    pub fn adaptive(
        id: impl Into<ElementId>,
        leading: impl IntoElement,
        title_width: Pixels,
    ) -> GlassAdaptiveToolbar {
        GlassAdaptiveToolbar::new(
            id.into(),
            Leading::Custom(leading.into_any_element()),
            title_width,
        )
    }
}

impl GlassAdaptiveToolbar {
    fn new(id: ElementId, leading: Leading, title_width: Pixels) -> Self {
        assert!(f32::from(title_width).is_finite() && title_width >= px(0.));
        Self {
            id,
            leading,
            direction: GlassLayoutDirection::default(),
            leading_inset: px(0.),
            title_width,
            metrics: GlassToolbarMetrics::default(),
            slots: Vec::new(),
            overflow: Vec::new(),
            next: None,
            trailing: false,
            more: "More".into(),
            overflow_focus: None,
            collapse_target: None,
            material: ToolbarMaterial::default(),
        }
    }

    /// Arrange the title, groups, buttons and overflow menu in reading order.
    /// Admission priority, Tab order and command identities are unchanged.
    pub fn layout_direction(mut self, direction: GlassLayoutDirection) -> Self {
        self.direction = direction;
        self
    }

    /// Leave space inside the leading slot for window controls. Defaults
    /// to zero. The inset shrinks with the slot and never moves the groups.
    pub fn leading_inset(mut self, inset: Pixels) -> Self {
        assert!(f32::from(inset).is_finite() && inset >= px(0.));
        self.leading_inset = inset;
        self
    }

    pub fn group(mut self, group: GlassControlGroup) -> Self {
        if !group.actions.is_empty() {
            self.slots.push(Slot {
                before: self.next.take(),
                group,
            });
        }
        self
    }

    /// Append commands that stay in More at every width, after any displaced
    /// groups. One action becomes a row, multiple actions become a submenu.
    /// An empty group leaves the layout unchanged. Inline icons, spacers and
    /// priorities have no effect inside the menu.
    pub fn overflow_group(mut self, group: GlassControlGroup) -> Self {
        if !group.actions.is_empty() {
            self.overflow.push(group);
        }
        self
    }

    /// Set the dimensions for all inline groups and the overflow trigger.
    pub fn metrics(mut self, metrics: GlassToolbarMetrics) -> Self {
        assert!(metrics.diameter > px(0.) && f32::from(metrics.diameter).is_finite());
        for gap in [
            metrics.action_gap,
            metrics.group_gap,
            metrics.flexible_gap,
            metrics.overflow_gap,
            metrics.flexible_overflow_gap,
            metrics.restore_margin,
            metrics.live_restore_margin,
        ] {
            assert!(gap >= px(0.) && f32::from(gap).is_finite());
        }
        self.metrics = metrics;
        self
    }

    /// Set the space before the next nonempty group. The last request wins.
    pub fn spacer(mut self, spacer: GlassToolbarSpacer) -> Self {
        if let GlassToolbarSpacer::Fixed(w) = spacer {
            assert!(f32::from(w).is_finite() && w >= px(0.));
        }
        self.next = Some(spacer);
        self
    }

    /// Keep primary actions together at the trailing edge. A flexible spacer
    /// still expands when its following group moves into the overflow menu.
    pub fn trailing(mut self) -> Self {
        self.trailing = true;
        self
    }

    pub fn overflow_label(mut self, label: impl Into<SharedString>) -> Self {
        self.more = label.into();
        self
    }

    /// Supply one stable focus handle for More for the lifetime of this toolbar.
    /// The trigger is rendered only while at least one group is displaced.
    /// Hosts can observe it or focus it directly while it is visible.
    pub fn track_overflow_focus(mut self, handle: &FocusHandle) -> Self {
        self.overflow_focus = Some(handle.clone());
        self
    }

    /// Pass focus to a persistent host control when the focused command collapses.
    /// A window root outside the tab order keeps shortcuts active without selecting
    /// More. Expansion then leaves focus with the host. By default More takes focus
    /// and returns it to the same command when it becomes visible again.
    pub fn focus_on_collapse(mut self, handle: &FocusHandle) -> Self {
        self.collapse_target = Some(handle.clone());
        self
    }

    /// Override all inline surfaces, the overflow trigger and its menu.
    pub fn strength(mut self, strength: f32) -> Self {
        self.material.strength = Some(strength);
        self
    }

    pub fn opaque(mut self, opaque: bool) -> Self {
        self.material.opaque = opaque;
        self
    }
}

impl RenderOnce for GlassAdaptiveToolbar {
    fn render(self, _: &mut Window, _: &mut App) -> impl IntoElement {
        let bar = div()
            .id(self.id.clone())
            .w_full()
            .h(self.metrics.diameter + px(16.))
            .flex_none();
        #[cfg(gpui_accesskit)]
        let bar = bar.role(gpui::Role::Toolbar);
        bar.child(GlassGeometryReader::new(move |bounds| {
            Resolved(self, bounds.frame.size.width)
        }))
    }
}

#[derive(IntoElement)]
struct Resolved(GlassAdaptiveToolbar, Pixels);

#[derive(Clone, Copy, Default)]
struct Resize {
    widths: Option<(Pixels, Pixels)>,
    live: bool,
}

impl Resize {
    // Remember the source until the next width change. A hover or a focus
    // redraw at the same size must not change which commands fit.
    fn observe(&mut self, viewport: Pixels, bar: Pixels, requested: bool) -> bool {
        if let Some((old_viewport, old_bar)) = self.widths
            && bar != old_bar
        {
            self.live = viewport != old_viewport && !requested;
        }
        self.widths = Some((viewport, bar));
        self.live
    }
}

struct Focus {
    resize: Resize,
    inline: HashMap<ElementId, FocusHandle>,
    more: FocusHandle,
    displaced: Vec<Vec<ElementId>>,
    origin: Option<ElementId>,
    collapsed_at: Option<Pixels>,
}

impl RenderOnce for Resolved {
    fn render(self, window: &mut Window, cx: &mut App) -> impl IntoElement {
        let Self(mut bar, width) = self;
        let inset = (width - bar.metrics.diameter).clamp(px(0.), px(32.));
        let focus = window.use_keyed_state("adaptive-toolbar-focus", cx, |_, cx| Focus {
            resize: Resize::default(),
            more: bar
                .overflow_focus
                .clone()
                .unwrap_or_else(|| cx.focus_handle()),
            inline: HashMap::new(),
            displaced: Vec::new(),
            origin: None,
            collapsed_at: None,
        });
        let viewport = window.viewport_size().width;
        let requested = window.viewport_width_was_requested();
        let mut resize = focus.read(cx).resize;
        if resize.observe(viewport, width, requested) {
            bar.metrics.restore_margin = bar.metrics.live_restore_margin;
        }
        let layout = bar.arrange(width - inset, focus.read(cx).collapsed_at);
        let rtl = bar.direction.is_rtl();
        let mut tools = div()
            .relative()
            .flex_none()
            .flex()
            .items_center()
            // The enclosing pane may itself track focus. A press on a disabled
            // command or a spacer must not move the keyboard away from the
            // current command. Enabled children handle their own presses first.
            .on_mouse_down(gpui::MouseButton::Left, |_, w, _| w.prevent_default())
            .when(rtl, |el| el.flex_row_reverse());
        #[cfg(target_os = "macos")]
        if !bar.slots.is_empty() || !bar.overflow.is_empty() {
            tools = tools.child(super::titlebar::area());
        }
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let toolbar_id = crate::windows_access::node_id("adaptive-toolbar-uia", window, cx);
        let mut commands = GlassMenuItems::default();
        let displaced: Vec<Vec<_>> = bar
            .slots
            .iter()
            .zip(&layout.visible)
            .filter(|(_, show)| !**show)
            .map(|(slot, _)| &slot.group)
            .chain(&bar.overflow)
            .map(|group| group.actions.iter().map(|a| a.id.clone()).collect())
            .collect();
        let mut have_group = false;
        let mut restore = None;
        let mut fallback = None;
        let mut inline = HashMap::new();
        let state = focus.read(cx);
        let more = state.more.clone();
        let mut origin = state.origin.clone().filter(|_| more.is_focused(window));
        let menu = ToolbarMenu::new(&more, window, cx);
        // Resolve indices against the previous groups. A branch header is
        // not a command, so it leaves the original inline target intact.
        if displaced != focus.read(cx).displaced
            && let Some((row, child)) = menu.dismiss(window, cx)
            && more.is_focused(window)
            && let Some(group) = focus.read(cx).displaced.get(row)
            && let Some(id) = match child {
                Some(index) => group.get(index),
                None if group.len() == 1 => group.first(),
                None => None,
            }
        {
            origin = Some(id.clone());
        }
        let state = focus.read(cx);
        let mut focused_command_collapsed = false;
        let return_to_row = more.is_focused(window);
        // Changing an existing inline command to a permanent menu item is
        // also a collapse. Preserve its focus just like a width change.
        let regular = bar
            .slots
            .into_iter()
            .zip(layout.visible)
            .map(|(slot, show)| {
                let space = show.then(|| {
                    slot.gap(bar.metrics)
                        + if slot.flexible() {
                            layout.extra
                        } else {
                            px(0.)
                        }
                });
                (slot.group, space)
            });
        for (mut group, space) in regular.chain(bar.overflow.into_iter().map(|g| (g, None))) {
            if let Some(space) = space {
                for action in &group.actions {
                    let handle = action
                        .focus
                        .clone()
                        .or_else(|| state.inline.get(&action.id).cloned())
                        .unwrap_or_else(|| cx.focus_handle());
                    if return_to_row && !action.disabled {
                        let removing_more = layout.overflow_gap.is_none();
                        if removing_more && fallback.is_none() {
                            fallback = Some(handle.clone());
                        }
                        if origin.as_ref() == Some(&action.id)
                            || (removing_more
                                && restore.is_none()
                                && state.displaced.iter().flatten().any(|id| id == &action.id))
                        {
                            restore = Some(handle.clone());
                        }
                    }
                    inline.insert(action.id.clone(), handle);
                }
                if have_group {
                    tools = tools.child(div().flex_none().w(space));
                }
                group.material = bar.material.over(group.material);
                tools = tools.child(group.layout_direction(bar.direction).inline(
                    &inline,
                    bar.metrics,
                    #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
                    Some(toolbar_id),
                ));
                have_group = true;
            } else {
                for action in &group.actions {
                    if state
                        .inline
                        .get(&action.id)
                        .is_some_and(|h| h.is_focused(window))
                    {
                        origin = Some(action.id.clone());
                        focused_command_collapsed = true;
                    }
                }
                commands = group.append(commands);
            }
        }
        let restore = restore.or(fallback);
        if let Some(gap) = layout.overflow_gap {
            if gap > px(0.) {
                tools = tools.child(div().flex_none().w(gap));
            }
            tools = tools.child(
                GlassMenu::new("adaptive-toolbar-more", bar.more)
                    .layout_direction(bar.direction)
                    .toolbar_trigger(
                        bar.metrics.diameter,
                        bar.material,
                        menu,
                        commands,
                        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
                        toolbar_id,
                    ),
            );
        }
        if !focused_command_collapsed {
            // Actual removal is different from hiding in More. Reuse the
            // button traversal policy, including stops outside the toolbar.
            if let Some((_, handle)) = state
                .inline
                .iter()
                .find(|(id, handle)| handle.is_focused(window) && !inline.contains_key(*id))
            {
                GlassButton::prepare_removal(handle, window);
            } else if return_to_row && layout.overflow_gap.is_none() && restore.is_none() {
                GlassButton::prepare_removal(&more, window);
            }
        }
        focus.update(cx, |state, _| {
            state.resize = resize;
            state.inline = inline;
            state.displaced = displaced;
            // A permanent More can receive focus again before the next
            // render. Do not send that fresh press back to an old command.
            state.origin = if restore.is_some() { None } else { origin };
            state.collapsed_at = layout.collapsed_at;
        });
        if focused_command_collapsed {
            let target = bar
                .collapse_target
                .as_ref()
                .filter(|handle| handle.is_rendered(window))
                .unwrap_or(&more);
            crate::focus::focus(target, window, cx);
        } else if return_to_row && let Some(target) = restore {
            crate::focus::focus(&target, window, cx);
        }
        let padding = bar.leading_inset.min(layout.leading);
        let (left, right) = bar.direction.edges(inset * 0.375, inset * 0.25);
        let (start, end) = bar.direction.edges(padding, px(0.));
        let is_search = matches!(bar.leading, Leading::Search(_));
        let leading = match bar.leading {
            Leading::Search(search) => {
                let slot = SearchSlot {
                    width: layout.leading - padding,
                    height: bar.metrics.diameter,
                    material: bar.material,
                };
                search
                    .update(cx, |search, cx| search.content(window, cx, Some(slot)))
                    .into_any_element()
            }
            Leading::Custom(element) => element,
            Leading::Title(title) => {
                let size = px(15.);
                let weight = FontWeight::SEMIBOLD;
                let text = crate::label::fit_line(
                    window,
                    &title,
                    layout.leading - padding,
                    size,
                    Some(weight),
                );
                // Publish the logical title even when only a prefix fits.
                // The enclosing toolbar scopes this ID across windows and bars.
                let line = div()
                    .id("toolbar-title")
                    .relative()
                    .text_size(size)
                    .font_weight(weight)
                    .whitespace_nowrap()
                    .child(text);
                crate::label::accessible_text(line, title).into_any_element()
            }
        };
        let container = div()
            .size_full()
            .flex()
            .items_center()
            .when(rtl, |el| el.flex_row_reverse())
            .pl(left)
            .pr(right)
            .gap(inset * 0.375)
            .child(
                div()
                    .flex_none()
                    .w(layout.leading)
                    .pl(start)
                    .pr(end)
                    // The search editor clips its text internally. Its focus
                    // ring and deferred suggestions extend beyond this slot.
                    .when(!is_search, |el| {
                        el.overflow_hidden().when(rtl, |el| el.text_right())
                    })
                    .child(leading),
            );
        // The title, search editor or custom leading view publishes its own
        // peers. Keep it before the command group in UIA traversal order.
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let container = {
            use crate::windows_access::*;
            let mut node = Node::new(Role::Toolbar);
            node.set_orientation(gpui::windows_accesskit::Orientation::Horizontal);
            container
                .relative()
                .child(control(Some(toolbar_id), None, node, None, |_, _, _| {}))
        };
        container.child(tools)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn group(id: usize, count: usize) -> GlassControlGroup {
        (0..count).fold(GlassControlGroup::new(id), |group, n| {
            group.action(GlassToolbarAction::new(
                id * 10 + n,
                "Tool",
                div(),
                |_, _| {},
            ))
        })
    }

    #[test]
    fn shrinking_hides_add_first_and_expansion_waits_for_extra_space() {
        let toolbar = super::super::GlassToolbar::adaptive("tools", div(), px(232.))
            .trailing()
            .group(group(0, 2))
            .spacer(GlassToolbarSpacer::Flexible)
            .group(group(1, 3))
            .group(group(2, 1));
        let mut collapsed = None;
        for (index, width) in (350..=552).rev().chain(350..=552).enumerate() {
            let layout = toolbar.arrange(px(width as f32 - 32.), collapsed);
            let threshold = if index < 203 { 537 } else { 549 };
            assert_eq!(
                layout.visible,
                [width >= 388, width >= 529, width >= threshold],
                "{width}"
            );
            collapsed = layout.collapsed_at;
        }
        let layout = |width: f32| toolbar.arrange(px(width - 32.), None);
        assert_eq!(layout(529.).overflow_gap, Some(px(8.)));
        assert_eq!(layout(536.5).overflow_gap, Some(px(15.5)));
        assert_eq!(layout(529.).leading, layout(536.5).leading);
        assert_eq!(layout(528.5).overflow_gap, Some(px(147.5)));
        assert_eq!(layout(388.).overflow_gap, Some(px(7.)));
        assert_eq!(layout(387.5).visible, [false; 3]);
        assert_eq!(layout(360.).leading, layout(400.).leading);
        assert_eq!(layout(360.).overflow_gap, Some(px(60.)));
        assert_eq!(layout(200.).leading, px(132.));
        assert_eq!(layout(200.).overflow_gap, Some(px(0.)));
    }

    #[test]
    fn pane_reflow_and_programmed_widths_do_not_inherit_the_drag_policy() {
        let mut resize = Resize::default();
        let mut observe =
            |viewport, bar, requested| resize.observe(px(viewport), px(bar), requested);
        assert!(!observe(640., 540., false));
        assert!(observe(620., 520., false));
        assert!(observe(620., 520., false)); // focus redraw during drag
        assert!(!observe(620., 540., false)); // pane only
        assert!(observe(610., 530., false));
        assert!(!observe(620., 540., true)); // Window::resize
        assert!(!observe(620., 540., false)); // another paint at the same size
    }

    #[test]
    fn compact_metrics_and_return_margin_follow_the_current_command_set() {
        let metrics = GlassToolbarMetrics {
            diameter: px(28.),
            action_gap: px(4.),
            group_gap: px(12.),
            overflow_gap: px(2.),
            restore_margin: px(6.),
            ..Default::default()
        };
        let toolbar = super::super::GlassToolbar::adaptive("tools", div(), px(20.))
            .group(group(0, 2))
            .group(group(1, 1))
            .metrics(metrics);
        let narrow = toolbar.arrange(px(119.), None);
        assert_eq!(narrow.visible, [true, false]);
        assert_eq!(narrow.leading, px(29.));
        assert_eq!(
            toolbar.arrange(px(125.5), narrow.collapsed_at).visible,
            [true, false]
        );
        assert_eq!(
            toolbar.arrange(px(126.), narrow.collapsed_at).visible,
            [true, true]
        );
        // A shorter set can fit even if the previous toolbar needed More.
        let fewer = super::super::GlassToolbar::adaptive("tools", div(), px(20.))
            .metrics(metrics)
            .group(group(0, 2));
        assert_eq!(fewer.arrange(px(80.), narrow.collapsed_at).visible, [true]);
        let immediate = toolbar.metrics(GlassToolbarMetrics {
            restore_margin: px(0.),
            ..metrics
        });
        assert_eq!(
            immediate.arrange(px(120.), narrow.collapsed_at).visible,
            [true, true]
        );
    }

    #[test]
    fn permanent_commands_reserve_one_trigger_and_restore_only_the_inline_group() {
        let toolbar = super::super::GlassToolbar::adaptive("tools", div(), px(120.))
            .trailing()
            .group(group(0, 1))
            .overflow_group(group(1, 1))
            .overflow_group(group(2, 2));
        let wide = toolbar.arrange(px(500.), None);
        assert_eq!(wide.visible, [true]);
        assert_eq!(wide.leading, px(420.));
        assert_eq!(wide.overflow_gap, Some(px(8.)));
        assert!(wide.collapsed_at.is_none());
        assert_eq!(toolbar.arrange(px(200.), None).visible, [true]);
        let hidden = toolbar.arrange(px(199.5), None);
        assert_eq!(hidden.visible, [false]);
        assert_eq!(hidden.overflow_gap, Some(px(43.5)));
        assert_eq!(hidden.collapsed_at, Some(px(200.)));
        assert_eq!(
            toolbar.arrange(px(211.5), hidden.collapsed_at).visible,
            [false]
        );
        let restored = toolbar.arrange(px(212.), hidden.collapsed_at);
        assert_eq!(restored.visible, [true]);
        assert_eq!(restored.overflow_gap, Some(px(8.)));
        assert!(restored.collapsed_at.is_none());
    }

    #[test]
    fn permanent_menu_without_inline_actions_keeps_all_unused_width_for_the_title() {
        let bar = super::super::GlassToolbar::adaptive("tools", div(), px(120.))
            .overflow_group(group(0, 0));
        assert_eq!(bar.arrange(px(100.), None).overflow_gap, None);
        let bar = bar.overflow_group(group(1, 2)).trailing();
        let wide = bar.arrange(px(210.), None);
        assert_eq!(wide.leading, px(174.));
        assert_eq!(wide.overflow_gap, Some(px(0.)));
        assert!(wide.collapsed_at.is_none());
        let narrow = bar.arrange(px(36.), None);
        assert_eq!(narrow.leading, px(0.));
        assert_eq!(narrow.overflow_gap, Some(px(0.)));
    }

    #[test]
    fn priority_preserves_source_order_without_orphaned_space() {
        let toolbar = super::super::GlassToolbar::adaptive("tools", div(), px(0.))
            .group(group(0, 1).priority(5))
            .spacer(GlassToolbarSpacer::Fixed(px(100.)))
            .group(group(1, 2).priority(-1))
            .spacer(GlassToolbarSpacer::Fixed(px(7.)))
            .group(group(2, 0))
            .group(group(3, 1).priority(8));
        let layout = |width| toolbar.arrange(px(width), None);
        assert_eq!(layout(123.).visible, [true, false, true]);
        assert_eq!(layout(123.).leading, px(0.));
        assert_eq!(layout(122.).visible, [false, false, true]);
        assert_eq!(layout(80.).leading, px(0.));
        assert_eq!(layout(79.).visible, [false; 3]);
    }

    #[test]
    fn multiple_flexible_gaps_split_fractional_space_and_keep_the_trailing_edge() {
        let toolbar = super::super::GlassToolbar::adaptive("tools", div(), px(24.))
            .group(group(0, 2))
            .spacer(GlassToolbarSpacer::Flexible)
            .group(group(1, 2))
            .spacer(GlassToolbarSpacer::Flexible)
            .group(group(2, 2));
        let layout = |width| toolbar.arrange(px(width), None);
        assert_eq!(layout(320.5).extra, px(12.75));
        let reduced = layout(270.5);
        assert_eq!(reduced.visible, [true, true, false]);
        assert_eq!(reduced.extra, px(13.75));
        assert_eq!(reduced.overflow_gap, Some(px(20.75)));
    }
}

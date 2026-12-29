//! Define a command once. GPUI routes it through the focused window for
//! shortcuts, the system menu and an optional in-window glass menu.
use crate::{GlassMenu, GlassMenuItems};
use gpui::{Action, App, ElementId, KeyBinding, SharedString, Window};
use std::{cell::OnceCell, collections::HashSet, rc::Rc};

gpui::actions!(
    glassloom,
    [
        ToggleSidebar,
        ToggleInspector,
        ToggleToolbar,
        CustomizeToolbar,
        TakePhoto,
        ScanDocument,
        AddSketch,
        Undo,
        Redo,
        Cut,
        Copy,
        Paste,
        SelectAll
    ]
);

/// Menus can restore focus before activation, and toolbar handlers can disappear
/// after layout. Dispatch against the current destination in both cases.
pub(crate) fn dispatch_if_available(action: &dyn Action, w: &mut Window, cx: &mut App) {
    if w.is_action_available(action, cx) {
        w.dispatch_action(action.boxed_clone(), cx);
    }
}

/// A typed GPUI action with a menu caption and optional key equivalent.
/// Availability comes from the action handlers on the focused path.
#[derive(Clone)]
pub struct GlassCommand {
    title: SharedString,
    action: Rc<dyn Action>,
    shortcut: Option<(&'static str, KeyBinding)>,
    hint: OnceCell<SharedString>,
}

impl GlassCommand {
    pub fn new(title: impl Into<SharedString>, action: impl Action) -> Self {
        Self {
            title: title.into(),
            action: Rc::new(action),
            shortcut: None,
            hint: OnceCell::new(),
        }
    }

    /// One GPUI keystroke per OS family. Invalid binding syntax panics, as
    /// with GPUI's KeyBinding::new. Use the unshifted key with explicit modifiers.
    pub fn shortcut<A: Action + Clone>(
        title: impl Into<SharedString>,
        action: A,
        mac: &'static str,
        other: &'static str,
    ) -> Self {
        let key = if cfg!(target_os = "macos") {
            mac
        } else {
            other
        };
        let binding = KeyBinding::new(key, action.clone(), None);
        assert_eq!(
            binding.keystrokes().len(),
            1,
            "expected a single command shortcut"
        );
        Self {
            shortcut: Some((key, binding)),
            ..Self::new(title, action)
        }
    }

    pub fn title(&self) -> &str {
        &self.title
    }

    fn hint(&self) -> Option<SharedString> {
        let (key, _) = self.shortcut.as_ref()?;
        let hint = self.hint.get_or_init(|| {
            let mut label = String::with_capacity(key.len());
            for (index, part) in key.split('-').enumerate() {
                if index != 0 && !cfg!(target_os = "macos") {
                    label.push('+');
                }
                match part {
                    "cmd" => label.push('⌘'),
                    "ctrl" if cfg!(target_os = "macos") => label.push('⌃'),
                    "ctrl" => label.push_str("Ctrl"),
                    "alt" if cfg!(target_os = "macos") => label.push('⌥'),
                    "alt" => label.push_str("Alt"),
                    "shift" if cfg!(target_os = "macos") => label.push('⇧'),
                    "shift" => label.push_str("Shift"),
                    _ => label.extend(part.chars().flat_map(char::to_uppercase)),
                }
            }
            label.into()
        });
        Some(hint.clone())
    }
}

/// A named insertion point. An empty group keeps its place without
/// creating a separator. IDs are scoped to a single menu.
#[derive(Clone)]
pub struct GlassCommandGroup {
    id: SharedString,
    commands: Vec<GlassCommand>,
}

impl GlassCommandGroup {
    pub fn new(id: impl Into<SharedString>) -> Self {
        Self {
            id: id.into(),
            commands: vec![],
        }
    }

    pub fn item(mut self, command: GlassCommand) -> Self {
        self.commands.push(command);
        self
    }

    /// Desktop capture providers register only the actions available on the
    /// current device. Both the glass menu and the native menu use the same
    /// actions. Missing handlers leave a visible, disabled command.
    pub fn import_from_devices() -> Self {
        Self::new("import-from-devices")
            .item(GlassCommand::new("Take Photo", TakePhoto))
            .item(GlassCommand::new("Scan Document", ScanDocument))
            .item(GlassCommand::new("Add Sketch", AddSketch))
    }

    pub fn sidebar() -> Self {
        Self::new("sidebar").item(GlassCommand::shortcut(
            "Toggle Sidebar",
            ToggleSidebar,
            "ctrl-cmd-s",
            "ctrl-shift-s",
        ))
    }

    pub fn inspector() -> Self {
        Self::new("inspector").item(GlassCommand::shortcut(
            "Toggle Inspector",
            ToggleInspector,
            "ctrl-cmd-i",
            "ctrl-shift-i",
        ))
    }

    pub fn toolbar() -> Self {
        Self::new("toolbar")
            .item(GlassCommand::shortcut(
                "Toggle Toolbar",
                ToggleToolbar,
                "alt-cmd-t",
                "ctrl-shift-t",
            ))
            .item(GlassCommand::new("Customize Toolbar…", CustomizeToolbar))
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassCommandPlacement {
    Before,
    After,
    Replace,
}

#[derive(Debug, PartialEq, Eq)]
pub enum GlassCommandError {
    MissingGroup(SharedString),
    DuplicateGroup(SharedString),
    DuplicateMenu(SharedString),
    DuplicateShortcut(&'static str),
}

/// Top-level menu with standard or application-defined groups.
#[derive(Clone)]
pub struct GlassCommandMenu {
    title: SharedString,
    // Triggers are rebuilt on render. Share definitions and shortcut labels,
    // never the availability snapshot, which depends on the current focus.
    groups: Rc<Vec<GlassCommandGroup>>,
}

impl GlassCommandMenu {
    pub fn new(title: impl Into<SharedString>) -> Self {
        Self {
            title: title.into(),
            groups: Rc::default(),
        }
    }

    pub fn group(mut self, group: GlassCommandGroup) -> Self {
        Rc::make_mut(&mut self.groups).push(group);
        self
    }

    /// Insert next to an existing group, or replace its contents while
    /// preserving the original ID for subsequent contributions.
    pub fn place(
        mut self,
        anchor: &str,
        position: GlassCommandPlacement,
        group: GlassCommandGroup,
    ) -> Result<Self, GlassCommandError> {
        let index = self
            .groups
            .iter()
            .position(|g| g.id.as_ref() == anchor)
            .ok_or_else(|| GlassCommandError::MissingGroup(anchor.to_owned().into()))?;
        let groups = Rc::make_mut(&mut self.groups);
        match position {
            GlassCommandPlacement::Before => groups.insert(index, group),
            GlassCommandPlacement::After => groups.insert(index + 1, group),
            GlassCommandPlacement::Replace => groups[index].commands = group.commands,
        }
        Ok(self)
    }

    pub fn edit() -> Self {
        Self::new("Edit")
            .group(
                GlassCommandGroup::new("history")
                    .item(GlassCommand::shortcut("Undo", Undo, "cmd-z", "ctrl-z"))
                    .item(GlassCommand::shortcut(
                        "Redo",
                        Redo,
                        "shift-cmd-z",
                        "ctrl-shift-z",
                    )),
            )
            .group(
                GlassCommandGroup::new("clipboard")
                    .item(GlassCommand::shortcut("Cut", Cut, "cmd-x", "ctrl-x"))
                    .item(GlassCommand::shortcut("Copy", Copy, "cmd-c", "ctrl-c"))
                    .item(GlassCommand::shortcut("Paste", Paste, "cmd-v", "ctrl-v")),
            )
            .group(
                GlassCommandGroup::new("selection").item(GlassCommand::shortcut(
                    "Select All",
                    SelectAll,
                    "cmd-a",
                    "ctrl-a",
                )),
            )
    }

    pub fn view() -> Self {
        Self::new("View")
            .group(GlassCommandGroup::sidebar())
            .group(GlassCommandGroup::inspector())
            .group(GlassCommandGroup::toolbar())
    }

    pub fn title(&self) -> &str {
        &self.title
    }

    pub fn commands(&self) -> impl Iterator<Item = &GlassCommand> {
        self.groups.iter().flat_map(|g| g.commands.iter())
    }

    pub fn trigger(&self, id: impl Into<ElementId>) -> GlassMenu {
        GlassMenu::new(id, self.title.clone()).command_menu(self.clone())
    }

    pub(crate) fn items(&self, w: &Window, cx: &mut App) -> GlassMenuItems {
        let mut items = GlassMenuItems::default();
        for g in self.groups.iter() {
            items = items.separator();
            for cmd in &g.commands {
                items = if w.is_action_available(cmd.action.as_ref(), cx) {
                    let action = cmd.action.clone();
                    items.item(cmd.title.clone(), move |w, cx| {
                        dispatch_if_available(action.as_ref(), w, cx);
                    })
                } else {
                    items.disabled_item(cmd.title.clone())
                }
                .hint(cmd.hint());
            }
        }
        items
    }

    #[cfg(target_os = "macos")]
    pub fn native_menu(&self) -> gpui::Menu {
        let mut items = vec![];
        for g in self.groups.iter().filter(|g| !g.commands.is_empty()) {
            if !items.is_empty() {
                items.push(gpui::MenuItem::separator());
            }
            items.extend(g.commands.iter().map(|cmd| gpui::MenuItem::Action {
                name: cmd.title.clone(),
                action: cmd.action.boxed_clone(),
                os_action: None,
            }));
        }
        gpui::Menu {
            name: self.title.clone(),
            items,
        }
    }
}

/// Validated application menu definitions. Install shortcuts once at app
/// startup. The host retains ownership of the native application menu.
#[derive(Clone)]
pub struct GlassCommands(Rc<[GlassCommandMenu]>);

impl GlassCommands {
    pub fn new(
        menus: impl IntoIterator<Item = GlassCommandMenu>,
    ) -> Result<Self, GlassCommandError> {
        let menus = menus.into_iter().collect::<Vec<_>>();
        let mut names = HashSet::new();
        let mut keys = HashSet::new();
        for menu in &menus {
            if !names.insert(menu.title.clone()) {
                return Err(GlassCommandError::DuplicateMenu(menu.title.clone()));
            }
            let mut ids = HashSet::new();
            for group in menu.groups.iter() {
                if !ids.insert(group.id.clone()) {
                    return Err(GlassCommandError::DuplicateGroup(group.id.clone()));
                }
            }
            for cmd in menu.commands() {
                if let Some((key, binding)) = &cmd.shortcut
                    && !keys.insert(binding.keystrokes()[0].inner())
                {
                    return Err(GlassCommandError::DuplicateShortcut(key));
                }
            }
        }
        Ok(Self(menus.into()))
    }

    pub fn menus(&self) -> &[GlassCommandMenu] {
        &self.0
    }

    pub fn bind_keys(&self, cx: &mut App) {
        cx.bind_keys(
            self.0
                .iter()
                .flat_map(GlassCommandMenu::commands)
                .filter_map(|cmd| cmd.shortcut.as_ref().map(|(_, binding)| binding.clone())),
        );
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn menu_clones_share_definitions_and_lazy_hints_until_edited() {
        let original = GlassCommandMenu::view();
        let shared = original.clone();
        assert!(Rc::ptr_eq(&original.groups, &shared.groups));
        let inspector = original.commands().nth(1).unwrap();
        assert!(inspector.hint.get().is_none());
        let hint = inspector.hint().unwrap();
        assert_eq!(
            hint.as_ref(),
            if cfg!(target_os = "macos") {
                "⌃⌘I"
            } else {
                "Ctrl+Shift+I"
            }
        );
        assert!(shared.commands().nth(1).unwrap().hint.get().is_some());
        assert!(shared.commands().last().unwrap().hint().is_none());

        let host = shared
            .place(
                "inspector",
                GlassCommandPlacement::Replace,
                GlassCommandGroup::new("hidden"),
            )
            .unwrap()
            .group(GlassCommandGroup::import_from_devices());
        assert!(!Rc::ptr_eq(&original.groups, &host.groups));
        assert_eq!(original.commands().count(), 4);
        assert_eq!(host.commands().count(), 6);
        assert_eq!(host.commands().nth(1).unwrap().title(), "Toggle Toolbar");
        assert_eq!(host.commands().last().unwrap().title(), "Add Sketch");
    }
}

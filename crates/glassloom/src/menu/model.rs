//! A menu tree and its open path, independent of layout and the input device.
use crate::button::PressAction;
use gpui::{App, SharedString, Window};
use std::{
    rc::Rc,
    time::{Duration, Instant},
};

#[derive(Clone)]
pub(super) enum Command {
    Invoke(PressAction),
    Branch(GlassMenuItems),
    Disabled,
}

#[derive(Clone)]
pub(super) struct Item {
    pub label: SharedString,
    pub hint: Option<SharedString>,
    pub command: Command,
    pub divider: bool,
}

impl Item {
    pub fn enabled(&self) -> bool {
        !matches!(self.command, Command::Disabled)
    }

    pub fn children(&self) -> Option<&[Self]> {
        match &self.command {
            Command::Branch(branch) => Some(&branch.items),
            _ => None,
        }
    }
}

/// Commands in a submenu. Build these with [`super::GlassMenu::submenu`].
/// All levels inherit the trigger's appearance and share its keyboard focus.
#[derive(Default, Clone)]
pub struct GlassMenuItems {
    // Repainting a popup, or handing its commands to another event listener,
    // can retain the same tree. Editing a clone detaches only this level.
    pub(super) items: Rc<Vec<Item>>,
    divider: bool,
}

impl GlassMenuItems {
    fn push(mut self, label: SharedString, command: Command) -> Self {
        let row = Item {
            label,
            hint: None,
            command,
            divider: std::mem::take(&mut self.divider),
        };
        if let Some(items) = Rc::get_mut(&mut self.items) {
            items.push(row);
        } else {
            // Cloning a Vec drops spare capacity. Leave space for this row
            // so a forked builder doesn't immediately reallocate the copy.
            let mut items = Vec::with_capacity(self.items.len() + 1);
            items.extend_from_slice(&self.items);
            items.push(row);
            self.items = Rc::new(items);
        }
        self
    }

    pub(crate) fn hint(mut self, hint: Option<SharedString>) -> Self {
        if let Some(item) = Rc::make_mut(&mut self.items).last_mut() {
            item.hint = hint;
        }
        self
    }

    /// Run the action after closing the entire menu.
    pub fn item(
        self,
        label: impl Into<SharedString>,
        action: impl Fn(&mut Window, &mut App) + 'static,
    ) -> Self {
        self.push(label.into(), Command::Invoke(Rc::new(action)))
    }

    /// Add a visible, unavailable command.
    pub fn disabled_item(self, label: impl Into<SharedString>) -> Self {
        self.push(label.into(), Command::Disabled)
    }

    /// Add another level. An empty submenu becomes a disabled row.
    pub fn submenu(self, label: impl Into<SharedString>, build: impl FnOnce(Self) -> Self) -> Self {
        let branch = build(Self::default());
        if branch.items.is_empty() {
            self.disabled_item(label)
        } else {
            self.push(label.into(), Command::Branch(branch))
        }
    }

    /// Insert one divider before the next command at this level.
    pub fn separator(mut self) -> Self {
        self.divider = !self.items.is_empty();
        self
    }
}

#[derive(Clone, Default, PartialEq, Debug)]
pub(super) struct Tracking {
    pub open: bool,
    // One index per open branch. Only the deepest panel has a free selection.
    pub path: Vec<usize>,
    pub active: Option<usize>,
    pub pressed: bool,
    // The last panel may be visible before the keyboard has entered it.
    pub preview: bool,
}

impl Tracking {
    pub fn opened(pressed: bool) -> Self {
        Self {
            open: true,
            pressed,
            ..Self::default()
        }
    }

    pub fn current<'a>(&self, mut items: &'a [Item]) -> Option<&'a [Item]> {
        for &i in &self.path {
            items = items.get(i)?.children()?;
        }
        Some(items)
    }

    pub fn valid(&self, root: &[Item]) -> bool {
        self.current(root).is_some_and(|items| {
            self.active
                .is_none_or(|i| items.get(i).is_some_and(Item::enabled))
        })
    }

    pub fn focus_depth(&self) -> usize {
        self.path.len() - usize::from(self.preview)
    }

    pub fn preview_branch(&mut self) {
        if let Some(index) = self.active.take() {
            self.path.push(index);
            self.preview = true;
        }
    }

    // A preview does not own arrow keys, typing or activation. Collapse
    // just the logical copy so Right can still enter the visible child.
    pub fn keyboard(&self) -> Self {
        let mut next = self.clone();
        // A handled navigation key takes over from the pointer. Releasing
        // the old button must not choose the row under it.
        next.pressed = false;
        if next.preview {
            next.back();
        }
        next
    }

    pub fn selected(&self, depth: usize) -> Option<usize> {
        if depth == self.path.len() {
            self.active
        } else {
            self.path.get(depth).copied()
        }
    }

    pub fn point(&mut self, depth: usize, index: Option<usize>, branch: bool) {
        if depth > self.path.len() || !self.open {
            return;
        }
        self.preview = false;
        if branch && self.path.get(depth).copied() == index {
            return;
        }
        self.path.truncate(depth);
        self.active = index;
        if branch && let Some(i) = self.active.take() {
            self.path.push(i);
        }
    }

    pub fn back(&mut self) -> bool {
        if let Some(i) = self.path.pop() {
            self.preview = false;
            self.active = Some(i);
            true
        } else {
            false
        }
    }

    pub fn enter(&mut self, items: &[Item]) -> bool {
        if let Some(i) = self.active
            && let Some(children) = items.get(i).and_then(Item::children)
        {
            self.path.push(i);
            self.active = children.iter().position(Item::enabled);
            true
        } else {
            false
        }
    }

    pub fn step(&mut self, items: &[Item], down: bool) {
        let enabled = |i: &usize| items[*i].enabled();
        let next = if down {
            (self.active.map_or(0, |i| i + 1)..items.len()).find(enabled)
        } else {
            (0..self.active.unwrap_or(items.len())).rev().find(enabled)
        };
        self.active = next.or(self.active);
    }
}

/// Prefix matching belongs to the current panel. Navigation, pointer
/// movement or closing the menu resets the prefix.
#[derive(Default)]
pub(super) struct Typeahead {
    prefix: String,
    last: Option<Instant>,
}

impl Typeahead {
    pub fn find(
        &mut self,
        items: &[Item],
        active: Option<usize>,
        key: &str,
        now: Instant,
    ) -> Option<usize> {
        let key = key.to_lowercase();
        if self
            .last
            .is_none_or(|last| now.saturating_duration_since(last) > Duration::from_millis(750))
        {
            self.prefix.clear();
        }
        self.last = Some(now);
        // Repeat the same letter to cycle through commands with that initial.
        if self.prefix == key {
            self.prefix.clear();
        }
        let start = if self.prefix.is_empty() {
            active.map_or(0, |i| i + 1)
        } else {
            active.unwrap_or(0)
        };
        self.prefix.push_str(&key);
        let found = (0..items.len())
            .map(|i| (i + start) % items.len())
            .find(|&i| {
                items[i].enabled() && items[i].label.to_lowercase().starts_with(&self.prefix)
            });
        if found.is_none() {
            self.prefix.clear();
        }
        found
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn layers() -> GlassMenuItems {
        GlassMenuItems::default()
            .disabled_item("Currents")
            .submenu("Style", |m| {
                m.separator()
                    .disabled_item("No fill")
                    .item("Ink", |_, _| {})
                    .separator()
                    .submenu("Weight", |m| {
                        m.item("Fine", |_, _| {})
                            .disabled_item("Medium")
                            .item("Heavy", |_, _| {})
                    })
            })
            .item("Soundings", |_, _| {})
            .submenu("Empty", |m| m)
    }

    #[test]
    fn entering_skips_disabled_rows_and_back_restores_the_parent() {
        let root = layers();
        let mut t = Tracking::opened(false);
        t.step(&root.items, true);
        assert!(t.enter(&root.items));
        let child = t.current(&root.items).unwrap();
        assert_eq!(t.active, Some(1));
        assert!(!child[0].divider && child[2].divider);
        assert!(!t.enter(child));
        t.step(child, true);
        assert!(t.enter(child));
        assert_eq!(t.path, [1, 2]);
        assert_eq!(t.active, Some(0));
        t.step(t.current(&root.items).unwrap(), true);
        assert_eq!(t.active, Some(2));
        assert!(t.back());
        assert_eq!((t.path.as_slice(), t.active), (&[1][..], Some(2)));
        assert!(t.back());
        assert_eq!(t.active, Some(1));
        assert!(!t.back());
    }

    #[test]
    fn keyboard_takeover_disarms_a_drag_without_moving_the_selection() {
        let mut drag = Tracking::opened(true);
        drag.point(0, Some(1), true);
        drag.point(1, Some(2), false);
        let keys = drag.keyboard();
        assert!(!keys.pressed);
        assert_eq!(keys.path, [1]);
        assert_eq!(keys.active, Some(2));
        // An ignored key never installs the candidate selection.
        assert!(drag.pressed);
    }

    #[test]
    fn moving_to_a_sibling_discards_the_subtree_but_keeps_drag_tracking() {
        let mut t = Tracking::opened(true);
        t.point(0, Some(1), true);
        t.point(1, Some(2), true);
        t.point(2, Some(0), false);
        assert_eq!(t.selected(0), Some(1));
        assert_eq!(t.selected(1), Some(2));
        assert_eq!(t.selected(2), Some(0));
        t.point(0, Some(2), false);
        assert!(t.pressed && t.path.is_empty());
        t.point(2, Some(0), false);
        assert_eq!(t.active, Some(2));
        t.point(0, None, false);
        assert!(t.active.is_none());
    }

    #[test]
    fn repaint_shares_the_tree_and_edits_detach_only_one_level() {
        let root = layers();
        let snapshot = root.clone().separator();
        assert!(Rc::ptr_eq(&root.items, &snapshot.items));
        let appended = snapshot.disabled_item("More");
        assert!(!Rc::ptr_eq(&root.items, &appended.items));
        assert!(std::ptr::eq(
            root.items[1].children().unwrap(),
            appended.items[1].children().unwrap()
        ));
        assert!(appended.items.last().unwrap().divider);
        let edited = root.clone().hint(Some("Shortcut".into()));
        assert!(root.items.last().unwrap().hint.is_none());
        assert_eq!(edited.items.last().unwrap().hint, Some("Shortcut".into()));
        assert!(!root.disabled_item("More").items.last().unwrap().divider);
    }

    #[test]
    fn disabling_a_snapshot_leaves_the_owner_live_until_its_last_reference_drops() {
        let token = Rc::new(());
        let weak = Rc::downgrade(&token);
        let owner = GlassMenuItems::default().item("Open", move |_, _| {
            let _ = &token;
        });
        let mut snapshot = owner.clone();
        Rc::make_mut(&mut snapshot.items)[0].command = Command::Disabled;
        assert!(!snapshot.items[0].enabled());
        assert!(owner.items[0].enabled());
        assert!(weak.upgrade().is_some());
        drop(owner);
        assert!(weak.upgrade().is_none());
    }

    #[test]
    fn invalidated_branch_and_empty_submenus_are_unavailable() {
        let mut root = layers();
        assert!(!root.items[3].enabled());
        let mut t = Tracking::opened(false);
        t.point(0, Some(1), true);
        t.point(1, Some(2), true);
        assert!(t.valid(&root.items));
        Rc::make_mut(&mut root.items)[1].command = Command::Disabled;
        assert!(!t.valid(&root.items));
        assert!(t.current(&root.items).is_none());
    }

    #[test]
    fn all_disabled_children_can_be_inspected_and_left() {
        let root = GlassMenuItems::default().submenu("Offline", |m| m.disabled_item("Retry"));
        let mut t = Tracking::opened(false);
        t.step(&root.items, true);
        assert!(t.enter(&root.items));
        assert_eq!(t.active, None);
        assert!(t.back());
        assert_eq!(t.active, Some(0));
    }

    #[test]
    fn preview_keeps_navigation_and_activation_in_the_parent() {
        let root = layers();
        let mut t = Tracking::opened(false);
        t.step(&root.items, true);
        t.preview_branch();
        assert!(t.valid(&root.items));
        assert_eq!(
            (t.focus_depth(), t.selected(0), t.selected(1)),
            (0, Some(1), None)
        );
        let mut down = t.keyboard();
        down.step(&root.items, true);
        assert_eq!((down.path, down.active), (vec![], Some(2)));
        let mut right = t.keyboard();
        assert!(right.enter(&root.items));
        assert_eq!((right.focus_depth(), right.active), (1, Some(1)));
        right.step(right.current(&root.items).unwrap(), true);
        right.preview_branch();
        assert_eq!(right.focus_depth(), 1);
        assert_eq!(right.path, [1, 2]);
        let mut left = right.keyboard();
        assert!(left.back());
        assert!(!left.preview && left.path.is_empty());
        assert_eq!(left.active, Some(1));
    }

    #[test]
    fn pointer_can_enter_or_replace_a_keyboard_preview() {
        let mut t = Tracking::opened(false);
        t.active = Some(1);
        t.preview_branch();
        let mut other = t.clone();
        t.point(1, Some(1), false);
        assert!(!t.preview && t.focus_depth() == 1 && t.active == Some(1));
        other.point(0, Some(2), false);
        assert!(!other.preview && other.path.is_empty() && other.active == Some(2));
    }

    #[test]
    fn prefix_search_cycles_skips_disabled_and_expires() {
        let root = layers().item("Élévation", |_, _| {});
        let mut search = Typeahead::default();
        let now = Instant::now();
        assert_eq!(search.find(&root.items, None, "C", now), None);
        assert_eq!(search.find(&root.items, None, "S", now), Some(1));
        assert_eq!(search.find(&root.items, Some(1), "s", now), Some(2));
        assert_eq!(search.find(&root.items, Some(2), "s", now), Some(1));
        assert_eq!(search.find(&root.items, Some(1), "o", now), Some(2));
        assert_eq!(
            search.find(&root.items, Some(2), "é", now + Duration::from_secs(1)),
            Some(4)
        );
        assert_eq!(search.find(&[], None, "s", now), None);
    }
}

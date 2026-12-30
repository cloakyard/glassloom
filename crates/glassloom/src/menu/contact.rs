//! The open menu owns a contact from first touch, before GPUI can turn it
//! into a click on a different command or the view behind a closed panel.
use super::{model::Item, *};
use gpui::{Bounds, Pixels, Point, TouchDragEvent, TouchPhase};

// Ancestor positions alone cannot distinguish two menus offering the same
// command, e.g. Set → Notes replaced in place by Kit → Notes. Keep only
// the branch identities, so editing siblings does not invalidate a press.
#[derive(PartialEq)]
struct Branch {
    index: usize,
    label: SharedString,
    hint: Option<SharedString>,
}

type BranchPath = Option<Rc<[Branch]>>;

fn descend<'a>(
    mut items: &'a [Item],
    path: &[usize],
    held: Option<&Row>,
) -> Option<(&'a [Item], BranchPath)> {
    if path.is_empty() {
        return held
            .is_none_or(|r| r.ancestors.is_none())
            .then_some((items, None));
    }
    let original = held.and_then(|row| row.ancestors.as_deref());
    if held.is_some() && original.is_none_or(|a| path.len() != a.len()) {
        return None;
    }
    // Only the first hit on a nested command allocates a path. Repainting
    // a held command checks its existing path without cloning the labels.
    let mut ancestors = Vec::new();
    for (level, &index) in path.iter().enumerate() {
        let item = items.get(index)?;
        items = item.children()?;
        if let Some(original) = original {
            let branch = &original[level];
            if branch.index != index || branch.label != item.label || branch.hint != item.hint {
                return None;
            }
        } else {
            ancestors.push(Branch {
                index,
                label: item.label.clone(),
                hint: item.hint.clone(),
            });
        }
    }
    let captured = if let Some(row) = held {
        row.ancestors.clone()
    } else {
        Some(ancestors.into())
    };
    Some((items, captured))
}

#[derive(PartialEq)]
struct Row {
    ancestors: BranchPath,
    index: usize,
    label: SharedString,
    hint: Option<SharedString>,
    branch: bool,
    bounds: Bounds<Pixels>,
}

// Only a pointer move can create this intent. Never turn an early down
// into a press, even if the same command appears beneath the pointer.
pub(super) struct EarlyHover {
    at: Point<Pixels>,
    depth: usize,
    row: Row,
}

impl EarlyHover {
    fn matches(&self, at: Point<Pixels>, depth: Option<usize>, row: Option<&Row>) -> bool {
        self.at == at && depth == Some(self.depth) && row == Some(&self.row)
    }
}

pub(super) struct MousePress {
    pub(super) depth: usize,
    row: Row,
}

#[derive(PartialEq)]
enum Motion {
    Pending,
    Scroll,
    Cancelled,
}

pub(super) struct Contact {
    start: Point<Pixels>,
    depth: Option<usize>,
    row: Option<Row>,
    offset: Pixels,
    motion: Motion,
}

impl Contact {
    fn retain_row(&mut self, current: Option<&Row>) {
        // Losing a command cannot be undone by a later redraw. The panel
        // still owns scrolling, even after this row becomes unavailable.
        if self.row.as_ref() != current {
            self.row = None;
        }
    }
}

impl State {
    pub(super) fn release_mouse(&mut self) -> bool {
        self.mouse = None;
        self.early_hover = None;
        std::mem::take(&mut self.tracking.pressed)
    }

    pub(super) fn revalidate_command(&mut self, items: &[Item]) {
        if let Some(press) = &self.mouse
            && self
                .row_at(
                    press.depth,
                    press.row.bounds.center(),
                    items,
                    Some(&press.row),
                )
                .as_ref()
                != Some(&press.row)
        {
            if self.tracking.path.len() == press.depth
                && self.tracking.active == Some(press.row.index)
            {
                self.tracking.active = None;
            }
            self.release_mouse();
        }

        let Some(mut touch) = self.contact.take() else {
            return;
        };
        if touch.motion == Motion::Pending
            && let Some(row) = &touch.row
            && let Some(depth) = touch.depth
        {
            let current = self.row_at(depth, touch.start, items, Some(row));
            touch.retain_row(current.as_ref());
        }
        self.contact = Some(touch);
    }

    pub(super) fn row_height(&self) -> Pixels {
        px(if self.touch_rows {
            44.
        } else {
            super::DESKTOP_ROW
        })
    }

    pub(super) fn held(&self, depth: usize, index: usize) -> bool {
        self.contact.as_ref().is_some_and(|touch| {
            touch.motion == Motion::Pending
                && touch.depth == Some(depth)
                && touch.row.as_ref().is_some_and(|r| r.index == index)
        })
    }

    pub(super) fn panel_at(&self, at: Point<Pixels>) -> Option<usize> {
        self.scrolls
            .iter()
            .rposition(|list| list.bounds().contains(&at))
    }

    // ScrollHandle measures the wrapper, including any preceding separator.
    // Use the actual button rectangle and respect clipping at both edges.
    fn row_at(
        &self,
        depth: usize,
        at: Point<Pixels>,
        items: &[Item],
        held: Option<&Row>,
    ) -> Option<Row> {
        // Still claim the contact and allow scrolling, but never promote a
        // press on an unpainted command into a tap when the label appears.
        if !self.reveals.get(depth)?.rows_visible {
            return None;
        }
        self.measured_row(depth, at, items, held)
    }

    fn measured_row(
        &self,
        depth: usize,
        at: Point<Pixels>,
        items: &[Item],
        held: Option<&Row>,
    ) -> Option<Row> {
        let list = self.scrolls.get(depth)?;
        let height = self.row_height();
        let (items, ancestors) = descend(items, self.tracking.path.get(..depth)?, held)?;
        let hit = |index: usize| {
            let item = items.get(index)?;
            let mut bounds = list.bounds_for_item(index)?;
            bounds.origin.y = bounds.bottom() + list.offset().y - height;
            bounds.size.height = height;
            (item.enabled() && bounds.contains(&at)).then(|| Row {
                ancestors: ancestors.clone(),
                index,
                label: item.label.clone(),
                hint: item.hint.clone(),
                branch: item.children().is_some(),
                bounds,
            })
        };
        // During a hold only the original slot is eligible. Avoid a scan
        // through the entire menu on each repaint.
        match held {
            Some(row) => hit(row.index),
            None => (0..items.len()).find_map(hit),
        }
    }

    // Run only after the first frame with visible labels has been painted.
    // Recheck the actual clipped hit, including scroll offsets and changed
    // command identity. Never synthesize movement from a parked cursor.
    pub(super) fn resume_hover(&mut self, items: &[Item], w: &Window, cx: &mut Context<Self>) {
        let Some(hover) = self.early_hover.take() else {
            return;
        };
        let depth = hover.depth;
        if self.contact.is_some() || !self.owns_input(w) || !self.tracking.open {
            return;
        }
        let at = w.mouse_position();
        let row = self.measured_row(depth, at, items, Some(&hover.row));
        if !hover.matches(at, self.panel_at(at), row.as_ref()) {
            return;
        }
        if self.reveals.get(depth).is_some_and(|r| !r.rows_visible) {
            self.early_hover = Some(hover);
            return;
        }
        let mut next = self.tracking.clone();
        next.point(depth, Some(hover.row.index), hover.row.branch);
        self.hover(depth, next, at, w, cx);
    }

    fn begin_contact(&mut self, start: Point<Pixels>, items: &[Item], cx: &mut Context<Self>) {
        self.early_hover = None;
        self.pending = None;
        self.aim = None;
        self.typeahead = Default::default();
        let depth = self.panel_at(start);
        self.contact = Some(Contact {
            start,
            depth,
            row: depth.and_then(|d| self.row_at(d, start, items, None)),
            offset: depth.map_or(px(0.), |d| self.scrolls[d].offset().y),
            motion: Motion::Pending,
        });
        cx.notify();
    }

    fn move_contact(&mut self, at: Point<Pixels>, cx: &mut Context<Self>) {
        let Some(mut touch) = self.contact.take() else {
            return;
        };
        let delta = at - touch.start;
        if touch.motion == Motion::Pending && f32::from(delta.x).hypot(f32::from(delta.y)) > 8. {
            // Never turn a drag back into a tap, even after returning to its origin.
            touch.motion = if delta.y.abs() >= delta.x.abs() {
                Motion::Scroll
            } else {
                Motion::Cancelled
            };
            if let Some(depth) = touch.depth {
                let mut next = self.tracking.clone();
                next.point(depth, None, false);
                self.set(next, cx);
            }
            cx.notify();
        }
        if touch.motion == Motion::Scroll
            && let Some(depth) = touch.depth
        {
            let list = &self.scrolls[depth];
            #[cfg(gpui_accesskit)]
            let max = list.max_offset().y;
            #[cfg(not(gpui_accesskit))]
            let max = list.max_offset().height;
            let offset = (touch.offset + delta.y).clamp(-max, px(0.));
            if offset != list.offset().y {
                list.set_offset(point(px(0.), offset));
                cx.notify();
            }
        }
        self.contact = Some(touch);
    }
}

// Revalidate against the current frame. Menu content, geometry and focus
// can all change while the finger is down.
fn finish(
    state: &Entity<State>,
    touch: Contact,
    at: Point<Pixels>,
    items: &[Item],
    w: &mut Window,
    cx: &mut App,
) {
    let s = state.read(cx);
    if touch.motion != Motion::Pending || touch.depth != s.panel_at(at) || !s.owns_input(w) {
        return;
    }
    let Some(depth) = touch.depth else {
        return close(state, w, cx);
    };
    let Some(row) = touch.row else { return };
    if s.row_at(depth, at, items, Some(&row)).as_ref() != Some(&row) {
        return;
    }
    let mut next = s.tracking.clone();
    next.point(depth, Some(row.index), false);
    let Some(current) = next.current(items) else {
        return;
    };
    if next.enter(current) {
        state.update(cx, |s, cx| s.navigate(next, cx));
    } else if let Command::Invoke(action) = &current[row.index].command {
        activate(state, action, w, cx);
    }
}

// Reuse the measured row bounds and normal command dispatch. The
// status bar can own the entire gesture, including release outside
// the menu. A plain click on the opener leaves the popup open.
#[cfg(target_os = "macos")]
impl GlassMenu {
    pub(crate) fn track_status_drag(
        &self,
        at: Point<Pixels>,
        end: bool,
        w: &mut Window,
        cx: &mut App,
    ) -> bool {
        let Some((state, _)) = &self.popup else {
            return false;
        };
        let s = state.read(cx);
        if !s.tracking.open || !s.tracking.pressed {
            return false;
        }
        let cancel = |s: &mut State, cx: &mut gpui::Context<State>| {
            s.release_mouse();
            if s.tracking.active.take().is_some() {
                cx.notify();
            }
        };
        if !s.owns_input(w) {
            state.update(cx, cancel);
            return false;
        }
        let items = &self.commands.items;
        let row = s
            .panel_at(at)
            .and_then(|depth| s.row_at(depth, at, items, None));
        let index = row.as_ref().map(|row| row.index);
        if end {
            let selected = s
                .mouse
                .as_ref()
                .is_some_and(|press| Some(&press.row) == row.as_ref())
                && s.tracking.active == index;
            if let Some(i) = index
                && selected
                && let Command::Invoke(action) = &items[i].command
            {
                activate(state, action, w, cx);
            } else {
                state.update(cx, cancel);
            }
            return false;
        }
        if s.tracking.active != index {
            state.update(cx, |s, cx| {
                let mut next = s.tracking.clone();
                next.point(0, index, false);
                s.set(next, cx);
                s.mouse = row.map(|row| MousePress { depth: 0, row });
            });
        }
        true
    }
}

pub(super) fn listen(state: Entity<State>, items: Rc<Vec<Item>>, w: &mut Window, cx: &App) {
    // Capture spans all panels, the gaps between them and the area
    // outside. A move without the button or a replacement press ends the
    // old drag. An enabled row may arm a fresh press during bubbling.
    let pressed = state.clone();
    // The final row layout exists before the opening glass exposes the
    // ink. Observe movement only during that short interval.
    let opening = state
        .read(cx)
        .reveals
        .last()
        .is_some_and(|r| !r.rows_visible)
        || state.read(cx).early_hover.is_some();
    let hover_items = opening.then(|| items.clone());
    let mut pointer = w.mouse_position();
    w.on_mouse_event(move |e: &gpui::MouseMoveEvent, phase, w, cx| {
        if !phase.capture() {
            return;
        }
        if e.pressed_button != Some(MouseButton::Left) && pressed.read(cx).tracking.pressed {
            pressed.update(cx, |s, _| s.release_mouse());
        }
        let at = e.position;
        if pointer == at {
            return;
        }
        pointer = at;
        let Some(items) = &hover_items else { return };
        pressed.update(cx, |s, _| {
            s.early_hover = None;
            if s.contact.is_none()
                && s.owns_input(w)
                && let Some(depth) = s.panel_at(at)
                && s.reveals.get(depth).is_some_and(|r| !r.rows_visible)
                && let Some(row) = s.measured_row(depth, at, items, None)
            {
                s.early_hover = Some(EarlyHover { at, depth, row });
            }
        });
    });
    if opening {
        let exit = state.clone();
        w.on_mouse_event(move |_: &gpui::MouseExitEvent, phase, _, cx| {
            if phase.capture() && exit.read(cx).early_hover.is_some() {
                exit.update(cx, |s, _| s.early_hover = None);
            }
        });
    }
    let previous = state.clone();
    let commands = items.clone();
    w.on_mouse_event(move |e: &gpui::MouseDownEvent, phase, w, cx| {
        if !phase.capture() {
            return;
        }
        // A direct contact owns the whole popup until lift or cancel.
        // Block both row presses and outside dismissal before dispatch.
        let s = previous.read(cx);
        if s.contact.is_some() && s.owns_input(w) {
            return PendingPress::protect_mouse(w, cx);
        }
        if e.button == MouseButton::Left {
            previous.update(cx, |s, _| {
                s.release_mouse();
                // Snapshot just the row under the original down. A drag
                // may still release on another row in an unchanged menu.
                s.mouse = s.panel_at(e.position).and_then(|depth| {
                    let row = s.row_at(depth, e.position, &commands, None)?;
                    Some(MousePress { depth, row })
                });
            });
        }
    });
    w.on_mouse_event(move |e: &TouchDragEvent, phase, w, cx| {
        let s = state.read(cx);
        if !phase.capture() || !s.tracking.open {
            return;
        }
        let at = e.position;
        if matches!(e.phase, TouchPhase::Started) {
            // A second, directional offer may belong to a gesture which
            // began before this popup existed. Only accept a fresh down.
            if at != e.start_position || !s.owns_input(w) {
                return;
            }
            if s.tracking.pressed {
                return PendingPress::protect_mouse(w, cx);
            }
            w.prevent_default();
            state.update(cx, |s, cx| s.begin_contact(at, &items, cx));
        } else {
            if s.contact
                .as_ref()
                .is_none_or(|c| c.start != e.start_position)
            {
                return;
            }
            let release = state.update(cx, |s, cx| {
                if !matches!(e.phase, TouchPhase::Cancelled) {
                    s.move_contact(at, cx);
                }
                if matches!(e.phase, TouchPhase::Moved) {
                    return None;
                }
                cx.notify();
                let touch = s.contact.take()?;
                matches!(e.phase, TouchPhase::Ended).then_some(touch)
            });
            if let Some(touch) = release {
                finish(&state, touch, at, &items, w, cx);
            }
        }
        cx.stop_propagation();
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_deferred_hover_requires_the_same_pointer_panel_and_row() {
        let at = point(px(25.), px(75.));
        let branch = || Row {
            ancestors: None,
            index: 2,
            label: "Weight".into(),
            hint: None,
            branch: true,
            bounds: Bounds::new(point(px(8.), px(64.)), gpui::size(px(92.), px(24.))),
        };
        let hover = EarlyHover {
            at,
            depth: 1,
            row: branch(),
        };
        assert!(hover.matches(at, Some(1), Some(&branch())));
        assert!(!hover.matches(point(at.x + px(1.), at.y), Some(1), Some(&branch())));
        assert!(!hover.matches(at, Some(2), Some(&branch())));
        assert!(!hover.matches(at, None, Some(&branch())));
        assert!(!hover.matches(at, Some(1), None));
        let mut scrolled = branch();
        scrolled.bounds.origin.y -= px(1.);
        for changed in [
            scrolled,
            Row {
                index: 1,
                ..branch()
            },
            Row {
                branch: false,
                ..branch()
            },
            Row {
                label: "Style".into(),
                ..branch()
            },
            Row {
                hint: Some("⌘W".into()),
                ..branch()
            },
        ] {
            assert!(!hover.matches(at, Some(1), Some(&changed)));
        }
    }

    #[test]
    fn held_child_keeps_its_ancestors_across_rebuilds_and_sibling_edits() {
        let tree = |parent: &'static str,
                    group: &'static str,
                    hint: &'static str,
                    sibling: &'static str| {
            GlassMenuItems::default()
                .submenu(parent, |menu| {
                    menu.submenu(group, |nested| nested.item("Notes", |_, _| {}))
                        .hint(Some(hint.into()))
                        .disabled_item(sibling)
                })
                .submenu(parent, |menu| {
                    menu.submenu(group, |nested| nested.item("Notes", |_, _| {}))
                        .hint(Some(hint.into()))
                })
        };
        let initial = tree("Set", "Files", "⌘F", "Map");
        let (_, ancestors) = descend(&initial.items, &[0, 0], None).unwrap();
        let held = Row {
            ancestors,
            index: 0,
            label: "Notes".into(),
            hint: None,
            branch: false,
            bounds: Bounds::default(),
        };
        let updated = tree("Set", "Files", "⌘F", "Tides");
        let (items, path) = descend(&updated.items, &[0, 0], Some(&held)).unwrap();
        assert_eq!(items[0].label, "Notes");
        assert!(Rc::ptr_eq(
            path.as_ref().unwrap(),
            held.ancestors.as_ref().unwrap()
        ));
        for changed in [
            tree("Kit", "Files", "⌘F", "Map"),
            tree("Set", "Folder", "⌘F", "Map"),
            tree("Set", "Files", "⌘K", "Map"),
        ] {
            assert!(descend(&changed.items, &[0, 0], Some(&held)).is_none());
        }
        for path in [&[1, 0][..], &[0], &[]] {
            assert!(descend(&initial.items, path, Some(&held)).is_none());
        }
        assert!(descend(&initial.items, &[], None).unwrap().1.is_none());
    }

    #[test]
    fn restored_command_needs_its_own_press() {
        let row = |label: &'static str| Row {
            ancestors: None,
            index: 1,
            label: label.into(),
            hint: None,
            branch: false,
            bounds: Bounds::default(),
        };
        let original = row("Contours");
        for other in [
            None,
            Some(row("Soundings")),
            Some(Row {
                branch: true,
                ..row("Contours")
            }),
        ] {
            let mut contact = Contact {
                start: Default::default(),
                depth: Some(0),
                row: Some(row("Contours")),
                offset: px(0.),
                motion: Motion::Pending,
            };
            contact.retain_row(Some(&original));
            assert!(contact.row.is_some());
            contact.retain_row(other.as_ref());
            contact.retain_row(Some(&original));
            assert!(contact.row.is_none());
            assert_eq!(contact.depth, Some(0));
            assert!(contact.motion == Motion::Pending);
        }
    }
}

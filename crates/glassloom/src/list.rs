//! Single-selection sidebar lists with stable row IDs, disclosure and fixed-height virtualization.
use crate::{GlassScrollAnchor, GlassScrollReader, GlassScrollView};
use gpui::{
    App, ElementId, FocusHandle, FontWeight, Hsla, KeyDownEvent, MouseButton, PathBuilder, Pixels,
    SharedString, Window, WindowAppearance, canvas, div, point, prelude::*, px, rgb, size,
};
use std::{collections::BTreeSet, rc::Rc};

const ROW: f32 = 32.;

/// Host-owned selection and disclosure state. Collapsing a branch preserves its descendants.
#[derive(Clone, Default, Debug, PartialEq, Eq)]
pub struct GlassListState {
    pub selection: Option<usize>,
    expanded: BTreeSet<usize>,
}

impl GlassListState {
    pub fn new(selection: Option<usize>) -> Self {
        Self {
            selection,
            ..Self::default()
        }
    }
    pub fn is_expanded(&self, id: usize) -> bool {
        self.expanded.contains(&id)
    }
    pub fn set_expanded(&mut self, id: usize, open: bool) {
        if open {
            self.expanded.insert(id);
        } else {
            self.expanded.remove(&id);
        }
    }

    fn step(&mut self, lines: &[Line], key: &str) -> Option<usize> {
        let current = lines
            .iter()
            .position(|line| line.id().is_some() && line.id() == self.selection);
        let index = match key {
            "up" => (0..current.unwrap_or(lines.len()))
                .rev()
                .find(|&i| lines[i].id().is_some())?,
            "down" => {
                (current.map_or(0, |i| i + 1)..lines.len()).find(|&i| lines[i].id().is_some())?
            }
            "left" | "right" => {
                let i = current?;
                let Line::Row {
                    row,
                    parent,
                    branch,
                    ..
                } = &lines[i]
                else {
                    return None;
                };
                let open = self.is_expanded(row.id);
                if *branch && open != (key == "right") {
                    self.set_expanded(row.id, !open);
                    return Some(i);
                }
                if key == "left" {
                    let parent = (*parent)?;
                    lines.iter().position(|line| line.id() == Some(parent))?
                } else {
                    // SwiftUI leaves an already open branch selected on Right.
                    return None;
                }
            }
            _ => return None,
        };
        self.selection = lines[index].id();
        Some(index)
    }
}

/// IDs must be unique across all sections and descendants. Use the same ID after moving a row.
pub struct GlassListRow {
    id: usize,
    label: SharedString,
    marker: Option<Hsla>,
    badge: usize,
    children: Vec<Self>,
}

impl GlassListRow {
    pub fn new(id: usize, label: impl Into<SharedString>) -> Self {
        Self {
            id,
            label: label.into(),
            marker: None,
            badge: 0,
            children: Vec::new(),
        }
    }
    pub fn marker(mut self, color: impl Into<Hsla>) -> Self {
        self.marker = Some(color.into());
        self
    }
    /// A zero count hides the badge.
    pub fn badge(mut self, count: usize) -> Self {
        self.badge = count;
        self
    }
    /// A nonempty set of children gives this row a disclosure control.
    pub fn children(mut self, rows: impl IntoIterator<Item = Self>) -> Self {
        self.children.extend(rows);
        self
    }
}

pub struct GlassListSection {
    title: SharedString,
    rows: Vec<GlassListRow>,
}

impl GlassListSection {
    pub fn new(title: impl Into<SharedString>) -> Self {
        Self {
            title: title.into(),
            rows: Vec::new(),
        }
    }
    pub fn rows(mut self, rows: impl IntoIterator<Item = GlassListRow>) -> Self {
        self.rows.extend(rows);
        self
    }
}

// Only a single section's heading describes the whole tree, even when filtered to no rows.
#[cfg(any(gpui_accesskit, target_os = "windows", test))]
fn tree_label(sections: &[GlassListSection]) -> Option<SharedString> {
    match sections {
        [section] if !section.title.trim().is_empty() => Some(section.title.clone()),
        _ => None,
    }
}

enum Line {
    Header(SharedString),
    Row {
        row: GlassListRow,
        depth: usize,
        parent: Option<usize>,
        branch: bool,
    },
}

impl Line {
    fn id(&self) -> Option<usize> {
        match self {
            Self::Header(_) => None,
            Self::Row { row, .. } => Some(row.id),
        }
    }
}

fn outline(sections: Vec<GlassListSection>, state: &GlassListState) -> Vec<Line> {
    fn visit(
        lines: &mut Vec<Line>,
        rows: Vec<GlassListRow>,
        state: &GlassListState,
        depth: usize,
        parent: Option<usize>,
    ) {
        for mut row in rows {
            let id = row.id;
            let children = std::mem::take(&mut row.children);
            lines.push(Line::Row {
                row,
                depth,
                parent,
                branch: !children.is_empty(),
            });
            if state.is_expanded(id) {
                visit(lines, children, state, depth + 1, Some(id));
            }
        }
    }
    let mut lines = Vec::new();
    for section in sections {
        if !section.title.is_empty() {
            lines.push(Line::Header(section.title));
        }
        visit(&mut lines, section.rows, state, 0, None);
    }
    lines
}

type RowMenu = Rc<dyn Fn(usize, gpui::Point<Pixels>, &mut Window, &mut App)>;
type Change = Rc<dyn Fn(GlassListState, &mut Window, &mut App)>;

/// A sidebar-style list. Keep the returned state in the host and notify it on change.
/// The default size is 248 by 352 logical pixels.
#[derive(IntoElement)]
pub struct GlassList {
    id: ElementId,
    state: GlassListState,
    sections: Vec<GlassListSection>,
    width: Pixels,
    height: Pixels,
    focus: Option<FocusHandle>,
    change: Change,
    row_menu: Option<RowMenu>,
}

impl GlassList {
    pub fn new(
        id: impl Into<ElementId>,
        state: &GlassListState,
        change: impl Fn(GlassListState, &mut Window, &mut App) + 'static,
    ) -> Self {
        Self {
            id: id.into(),
            state: state.clone(),
            sections: Vec::new(),
            width: px(248.),
            height: px(352.),
            focus: None,
            change: Rc::new(change),
            row_menu: None,
        }
    }
    /// Open commands for the row under a secondary click or for the selected row
    /// with Shift-F10. The callback receives a stable row ID and a window-relative anchor.
    pub fn on_context_menu(
        mut self,
        open: impl Fn(usize, gpui::Point<Pixels>, &mut Window, &mut App) + 'static,
    ) -> Self {
        self.row_menu = Some(Rc::new(open));
        self
    }
    pub fn section(mut self, section: GlassListSection) -> Self {
        self.sections.push(section);
        self
    }
    pub fn size(mut self, width: Pixels, height: Pixels) -> Self {
        self.width = width;
        self.height = height;
        self
    }
    pub fn track_focus(mut self, focus: &FocusHandle) -> Self {
        self.focus = Some(focus.clone());
        self
    }
}

fn chevron(open: bool, color: Hsla) -> impl IntoElement {
    canvas(
        |_, _, _| (),
        move |b, _, w, _| {
            let mut path = PathBuilder::stroke(px(1.55));
            let p = |x, y| b.center() + point(px(x), px(y));
            if open {
                path.move_to(p(-3.5, -1.5));
                path.line_to(p(0., 1.8));
                path.line_to(p(3.5, -1.5));
            } else {
                path.move_to(p(-1.2, -3.5));
                path.line_to(p(2., 0.));
                path.line_to(p(-1.2, 3.5));
            }
            if let Ok(path) = path.build() {
                w.paint_path(path, color);
            }
        },
    )
    .size(px(12.))
}

impl RenderOnce for GlassList {
    fn render(self, w: &mut Window, cx: &mut App) -> impl IntoElement {
        let retained = w.use_keyed_state(self.id.clone(), cx, |_, cx| {
            (
                self.focus
                    .unwrap_or_else(|| cx.focus_handle())
                    .tab_stop(true),
                GlassScrollReader::new(),
            )
        });
        let (focus, reader) = retained.read(cx).clone();
        let active = focus.is_focused(w) && w.is_window_active();
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let accent = if dark { 0x007aff } else { 0x0070f5 };
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let accent = {
            let system = crate::picker_access::system_color(dark, false) >> 8;
            if system == 0x007aff { accent } else { system }
        };
        #[cfg(target_os = "windows")]
        let tree_id = crate::windows_access::node_id(self.id.clone(), w, cx);
        #[cfg(any(gpui_accesskit, target_os = "windows"))]
        let label = tree_label(&self.sections);
        let lines = Rc::new(outline(self.sections, &self.state));
        let navigation = lines.clone();
        let state = Rc::new(self.state);
        let keys = state.clone();
        let change = self.change;
        let key_change = change.clone();
        let row_focus = focus.clone();
        let keyboard_menu = self.row_menu.clone();
        let selected_bounds = Rc::new(std::cell::Cell::new(None));
        let keyboard_bounds = selected_bounds.clone();
        let height = self.height;
        let items = GlassScrollView::vertical("rows", &reader, height).items_with_end_inset(
            lines.len(),
            size(self.width, px(ROW)),
            px(10.),
            move |index, _, _| {
                let Line::Row {
                    row, depth, branch, ..
                } = &lines[index]
                else {
                    let Line::Header(title) = &lines[index] else {
                        unreachable!()
                    };
                    let header = div()
                        .id("heading")
                        .size_full()
                        .pl(px(14.))
                        .pt(px(15.))
                        .text_color(rgb(if dark { 0x868687 } else { 0x9f9fa0 }))
                        .text_size(px(11.))
                        .line_height(px(14.))
                        .font_weight(FontWeight::SEMIBOLD)
                        .truncate()
                        .child(title.clone());
                    #[cfg(gpui_accesskit)]
                    let header = header.role(gpui::Role::Heading).aria_label(title.clone());
                    #[cfg(target_os = "windows")]
                    let header = {
                        use crate::windows_access::*;
                        let mut node = Node::new(Role::Heading);
                        node.set_label(title.to_string());
                        header.relative().child(control(
                            None,
                            Some(tree_id),
                            node,
                            None,
                            |_, _, _| {},
                        ))
                    };
                    return header.into_any_element();
                };
                let id = row.id;
                let selected = state.selection == Some(id);
                let highlighted = selected && active;
                let open = state.is_expanded(id);
                let indent = *depth as f32 * 12.;
                let ink = if highlighted {
                    0xffffff
                } else if dark {
                    0xececec
                } else {
                    0x434344
                };
                let secondary = if highlighted {
                    0xffffff
                } else if dark {
                    0xc1c1c2
                } else {
                    0x606061
                };
                let mut line = div()
                    .id(id)
                    .relative()
                    .flex()
                    .items_center()
                    .h_full()
                    .mx(px(10.))
                    .pl(px(15. + indent))
                    .pr(px(10.))
                    .gap(px(8.))
                    .rounded(px(8.))
                    .text_size(px(13.))
                    .line_height(px(16.))
                    .text_color(rgb(ink))
                    .when(selected, |el| {
                        el.bg(rgb(match (active, dark) {
                            (true, _) => accent,
                            (false, true) => 0x5f5f60,
                            (false, false) => 0xcacacb,
                        }))
                    })
                    .when_some(row.marker, |el, color| {
                        el.child(div().flex_none().size(px(12.)).rounded(px(3.)).bg(color))
                    })
                    .child(div().flex_1().min_w_0().truncate().child(row.label.clone()))
                    .when(row.badge != 0, |el| {
                        el.child(
                            div()
                                .flex_none()
                                .text_size(px(10.))
                                .font_weight(FontWeight::SEMIBOLD)
                                .text_color(rgb(secondary))
                                .child(row.badge.to_string()),
                        )
                    });
                if *branch {
                    let change = change.clone();
                    let state = state.clone();
                    let toggle = move |w: &mut Window, cx: &mut App| {
                        let mut next = (*state).clone();
                        next.set_expanded(id, !open);
                        change(next, w, cx);
                    };
                    #[cfg(gpui_accesskit)]
                    let accessible_toggle = toggle.clone();
                    let disclosure = div()
                        .id("disclose")
                        .absolute()
                        .left(px(1. + indent))
                        .top_0()
                        .w(px(14.))
                        .h_full()
                        .flex()
                        .items_center()
                        .justify_center()
                        .child(chevron(open, rgb(secondary).into()))
                        .on_mouse_down(MouseButton::Left, move |_, w, cx| {
                            w.prevent_default();
                            cx.stop_propagation();
                            toggle(w, cx);
                        });
                    #[cfg(gpui_accesskit)]
                    let disclosure = disclosure
                        .role(gpui::Role::Button)
                        // The pinned AT-SPI adapter does not forward the expanded flag.
                        .aria_label(format!(
                            "{} {}",
                            if open { "Collapse" } else { "Expand" },
                            row.label
                        ))
                        .aria_expanded(open)
                        .on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| {
                            accessible_toggle(w, cx)
                        });
                    line = line.child(disclosure);
                }
                let change = change.clone();
                let state = state.clone();
                let focus = row_focus.clone();
                let select = move |w: &mut Window, cx: &mut App| {
                    crate::focus::focus(&focus, w, cx);
                    let mut next = (*state).clone();
                    next.selection = Some(id);
                    change(next, w, cx);
                };
                #[cfg(gpui_accesskit)]
                let mut line = line
                    .role(gpui::Role::TreeItem)
                    .aria_label(row.label.clone())
                    .aria_selected(selected)
                    .when(*branch, |el| el.aria_expanded(open))
                    .when(selected, |el| el.aria_active_descendant())
                    .when(row.badge != 0, |el| {
                        el.aria_description(row.badge.to_string())
                    })
                    .on_a11y_action(gpui::AccessibleAction::Click, {
                        let select = select.clone();
                        move |_, w, cx| select(w, cx)
                    });
                #[cfg(target_os = "windows")]
                let mut line = {
                    use crate::windows_access::*;
                    let mut node = Node::new(Role::TreeItem);
                    node.set_label(row.label.to_string());
                    node.set_selected(selected);
                    node.add_action(Action::Click);
                    let activate = select.clone();
                    line.child(control(None, Some(tree_id), node, None, move |_, w, cx| {
                        activate(w, cx)
                    }))
                };
                if let Some(open_menu) = self.row_menu.clone() {
                    let list_focus = row_focus.clone();
                    line = line.on_mouse_down(MouseButton::Right, move |event, w, cx| {
                        w.prevent_default();
                        cx.stop_propagation();
                        crate::focus::focus(&list_focus, w, cx);
                        open_menu(id, event.position, w, cx);
                    });
                    if selected {
                        let anchor = selected_bounds.clone();
                        line = line.child(
                            canvas(
                                |_, _, _| (),
                                move |bounds, _, _, _| {
                                    anchor.set(Some((id, bounds.center())));
                                },
                            )
                            .absolute()
                            .inset_0()
                            .size_full(),
                        );
                    }
                }
                line.on_mouse_down(MouseButton::Left, move |_, w, cx| {
                    w.prevent_default();
                    cx.stop_propagation();
                    select(w, cx);
                })
                .into_any_element()
            },
        );
        let list = div()
            .relative()
            .id(self.id)
            .w(self.width)
            .h(height)
            .flex_none()
            .bg(rgb(if dark { 0x454546 } else { 0xdfdfe0 }))
            .track_focus(&focus)
            .tab_stop(true)
            .child(items);
        #[cfg(target_os = "windows")]
        let list = {
            use crate::windows_access::*;
            let mut node = Node::new(Role::Tree);
            if let Some(label) = &label {
                node.set_label(label.to_string());
            }
            node.add_action(Action::Focus);
            let handle = focus.clone();
            list.child(control(
                Some(tree_id),
                None,
                node,
                Some(handle.clone()),
                move |_, w, cx| crate::focus::focus(&handle, w, cx),
            ))
        };
        #[cfg(gpui_accesskit)]
        let list = list
            .role(gpui::Role::Tree)
            .when_some(label, |list, title| list.aria_label(title));
        list.on_key_down(move |event: &KeyDownEvent, w, cx| {
            if event.keystroke.key == "f10"
                && event.keystroke.modifiers == gpui::Modifiers::shift()
                && let Some(open) = &keyboard_menu
                && let Some((id, at)) = keyboard_bounds.get()
                && Some(id) == keys.selection
            {
                if !event.is_held {
                    open(id, at, w, cx);
                }
                w.prevent_default();
                cx.stop_propagation();
                return;
            }
            if event.keystroke.modifiers != Default::default() {
                return;
            }
            let mut next = (*keys).clone();
            if let Some(index) = next.step(&navigation, &event.keystroke.key) {
                let top = reader.vertical_offset();
                let y = px(index as f32 * ROW);
                if y < top {
                    reader.scroll_to(index, GlassScrollAnchor::Start);
                } else if y + px(ROW) > top + height {
                    reader.scroll_to(index, GlassScrollAnchor::End);
                }
                w.prevent_default();
                cx.stop_propagation();
                key_change(next, w, cx);
            }
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn lines(state: &GlassListState) -> Vec<Line> {
        outline(
            vec![
                GlassListSection::new("Favorites").rows([GlassListRow::new(1, "One")]),
                GlassListSection::new("Folders").rows([
                    GlassListRow::new(2, "Two").children([
                        GlassListRow::new(3, "Three").children([GlassListRow::new(4, "Four")]),
                        GlassListRow::new(5, "Five"),
                    ]),
                    GlassListRow::new(6, "Six"),
                ]),
            ],
            state,
        )
    }

    #[test]
    fn only_a_single_named_section_labels_the_tree() {
        let places = GlassListSection::new("Places");
        assert_eq!(tree_label(&[]), None);
        assert_eq!(tree_label(&[GlassListSection::new("  ")]), None);
        assert_eq!(
            tree_label(std::slice::from_ref(&places)).as_deref(),
            Some("Places")
        );
        let places = places.rows([GlassListRow::new(1, "Pine")]);
        assert_eq!(
            tree_label(std::slice::from_ref(&places)).as_deref(),
            Some("Places")
        );
        assert_eq!(
            tree_label(&[places, GlassListSection::new("Folders")]),
            None
        );
    }

    #[test]
    fn keyboard_skips_headers_and_stops_at_edges() {
        let mut state = GlassListState::default();
        for (key, expected) in [
            ("down", 1),
            ("up", 1),
            ("down", 2),
            ("down", 6),
            ("down", 6),
            ("up", 2),
            ("up", 1),
        ] {
            state.step(&lines(&state), key);
            assert_eq!(state.selection, Some(expected));
        }
        assert_eq!(state.step(&[], "down"), None);
        assert_eq!(state.step(&lines(&state), "right"), None);
    }

    #[test]
    fn hidden_selection_and_descendants_return_after_reopening() {
        let mut state = GlassListState::new(Some(4));
        state.set_expanded(2, true);
        state.set_expanded(3, true);
        let ids = |s: &GlassListState| lines(s).iter().filter_map(Line::id).collect::<Vec<_>>();
        assert_eq!(ids(&state), [1, 2, 3, 4, 5, 6]);
        state.set_expanded(2, false);
        assert_eq!(ids(&state), [1, 2, 6]);
        state.set_expanded(2, true);
        assert_eq!(state.selection, Some(4));
        assert_eq!(ids(&state), [1, 2, 3, 4, 5, 6]);
    }

    #[test]
    fn arrow_navigation_enters_and_leaves_a_branch() {
        let mut state = GlassListState::new(Some(2));
        for (key, selected, open) in [
            ("right", 2, true),
            ("right", 2, true),
            ("down", 3, true),
            ("left", 2, true),
            ("left", 2, false),
        ] {
            state.step(&lines(&state), key);
            assert_eq!(state.selection, Some(selected));
            assert_eq!(state.is_expanded(2), open);
        }
    }

    #[test]
    fn removing_a_selected_id_does_not_transfer_selection_to_its_replacement() {
        let mut state = GlassListState::new(Some(99));
        assert_eq!(state.step(&lines(&state), "left"), None);
        assert_eq!(state.selection, Some(99));
        state.step(&lines(&state), "down");
        assert_eq!(state.selection, Some(1));
    }
}

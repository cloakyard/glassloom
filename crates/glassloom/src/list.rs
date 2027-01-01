//! Single-selection sidebar lists with stable row IDs, disclosure and fixed-height virtualization.
use crate::{
    GlassRowSize, GlassScrollReader, GlassScrollView, GlassTextStyle,
    collection::tap::{RowMenu, Taps, Target},
};
use gpui::{
    App, ElementId, FocusHandle, Hsla, KeyDownEvent, MouseButton, PathBuilder, Pixels,
    SharedString, Window, WindowAppearance, canvas, div, point, prelude::*, px, rgb, size,
};
use std::{collections::BTreeSet, rc::Rc, sync::Arc};

const ROW: f32 = 32.;

/// Host-owned selection and disclosure state. Collapsing a branch preserves its descendants.
#[derive(Clone, Default, Debug, PartialEq, Eq)]
pub struct GlassListState {
    pub selection: Option<usize>,
    // Selection updates and renders share the expanded branches. Keep the
    // empty case allocation-free and preserve Send + Sync for host snapshots.
    expanded: Option<Arc<BTreeSet<usize>>>,
}

impl GlassListState {
    pub fn new(selection: Option<usize>) -> Self {
        Self {
            selection,
            ..Self::default()
        }
    }
    pub fn is_expanded(&self, id: usize) -> bool {
        self.expanded.as_ref().is_some_and(|ids| ids.contains(&id))
    }
    pub fn set_expanded(&mut self, id: usize, open: bool) {
        if !open && self.expanded.is_none() {
            return;
        }
        let shared = self.expanded.get_or_insert_with(Default::default);
        // A redundant accessibility request must not copy a shared tree.
        if Arc::strong_count(shared) > 1 && shared.contains(&id) == open {
            return;
        }
        if open {
            Arc::make_mut(shared).insert(id);
        } else if shared.len() == 1 && shared.contains(&id) {
            self.expanded = None;
        } else {
            Arc::make_mut(shared).remove(&id);
        }
    }

    fn step(&self, lines: &[Line], current: Option<usize>, key: &str) -> Option<(usize, Self)> {
        debug_assert!(current.is_none_or(|i| lines[i].id() == self.selection));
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
                    parent_line,
                    branch,
                    ..
                } = &lines[i]
                else {
                    return None;
                };
                let open = key == "right";
                if *branch && self.is_expanded(row.id) != open {
                    let mut next = self.clone();
                    next.set_expanded(row.id, open);
                    return Some((i, next));
                }
                if key == "left" {
                    (*parent_line)?
                } else {
                    // SwiftUI leaves an already open branch selected on Right.
                    return None;
                }
            }
            _ => return None,
        };
        let mut next = self.clone();
        next.selection = lines[index].id();
        Some((index, next))
    }
}

/// IDs must be unique across all sections and descendants. Use the same ID after moving a row.
pub struct GlassListRow {
    content: RowContent,
    children: Vec<Self>,
}

// A flattened row never retains its children. Keep the vector out of the
// projection shared by key handlers, visible cells and accessibility peers.
struct RowContent {
    id: usize,
    label: SharedString,
    marker: Option<Hsla>,
    badge: usize,
}

impl GlassListRow {
    pub fn new(id: usize, label: impl Into<SharedString>) -> Self {
        Self {
            content: RowContent {
                id,
                label: label.into(),
                marker: None,
                badge: 0,
            },
            children: Vec::new(),
        }
    }
    pub fn marker(mut self, color: impl Into<Hsla>) -> Self {
        self.content.marker = Some(color.into());
        self
    }
    /// A zero count hides the badge.
    pub fn badge(mut self, count: usize) -> Self {
        self.content.badge = count;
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
#[cfg(any(gpui_accesskit, target_os = "windows", target_os = "macos", test))]
fn tree_label(sections: &[GlassListSection]) -> Option<SharedString> {
    match sections {
        [section] if !section.title.trim().is_empty() => Some(section.title.clone()),
        _ => None,
    }
}

enum Line {
    Header(SharedString),
    Row {
        row: RowContent,
        depth: usize,
        parent_line: Option<usize>,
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

struct Projection {
    lines: Vec<Line>,
    // Display indices include headers. Recompute them for every projection,
    // so hidden or removed rows never inherit the previous selection.
    selected_line: Option<usize>,
    #[cfg(any(test, all(target_os = "macos", not(gpui_accesskit))))]
    accessible: AccessibleRows,
}

// AppKit numbers rows without their section headings. Keep both coordinate
// systems in sync while flattening the tree, including rows outside the viewport.
#[cfg(any(test, all(target_os = "macos", not(gpui_accesskit))))]
struct AccessibleRows {
    headings: Vec<usize>,
    indices: Vec<usize>,
    ids: Vec<usize>,
    selected: Option<[usize; 2]>,
}

fn outline(sections: Vec<GlassListSection>, state: &GlassListState) -> Projection {
    fn visit(
        projection: &mut Projection,
        rows: Vec<GlassListRow>,
        state: &GlassListState,
        depth: usize,
        parent_line: Option<usize>,
    ) {
        for GlassListRow {
            content: row,
            children,
        } in rows
        {
            let id = row.id;
            let line = projection.lines.len();
            if state.selection == Some(id) {
                projection.selected_line = Some(line);
                #[cfg(any(test, all(target_os = "macos", not(gpui_accesskit))))]
                {
                    let rows = &mut projection.accessible;
                    rows.selected = Some([rows.ids.len(), id]);
                }
            }
            #[cfg(any(test, all(target_os = "macos", not(gpui_accesskit))))]
            {
                let rows = &mut projection.accessible;
                rows.indices.push(line);
                rows.ids.push(id);
            }
            projection.lines.push(Line::Row {
                row,
                depth,
                parent_line,
                branch: !children.is_empty(),
            });
            if !children.is_empty() && state.is_expanded(id) {
                visit(projection, children, state, depth + 1, Some(line));
            }
        }
    }
    let roots: usize = sections.iter().map(|s| s.rows.len()).sum();
    let mut projection = Projection {
        lines: Vec::with_capacity(roots + sections.len()),
        selected_line: None,
        #[cfg(any(test, all(target_os = "macos", not(gpui_accesskit))))]
        accessible: AccessibleRows {
            headings: Vec::new(),
            indices: Vec::with_capacity(roots),
            ids: Vec::with_capacity(roots),
            selected: None,
        },
    };
    for section in sections {
        if !section.title.is_empty() {
            #[cfg(any(test, all(target_os = "macos", not(gpui_accesskit))))]
            projection.accessible.headings.push(projection.lines.len());
            projection.lines.push(Line::Header(section.title));
        }
        visit(&mut projection, section.rows, state, 0, None);
    }
    projection
}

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
    row_size: Option<GlassRowSize>,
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
            row_size: None,
            focus: None,
            change: Rc::new(change),
            row_menu: None,
        }
    }
    /// Long press or right-click a row to open commands. Shift-F10 targets the selected row.
    /// The callback receives a stable row ID and a window-relative anchor.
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
    /// Set the spacing of every virtualized row, including section headings.
    /// An explicit size takes priority over the application's control presentation.
    pub fn row_size(mut self, size: GlassRowSize) -> Self {
        self.row_size = Some(size);
        self
    }
    pub fn track_focus(mut self, focus: &FocusHandle) -> Self {
        self.focus = Some(focus.clone());
        self
    }
}

pub(crate) fn chevron(open: bool, color: Hsla) -> impl IntoElement {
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

struct Interaction {
    #[cfg(gpui_accesskit)]
    badge_family: std::cell::OnceCell<Option<gpui::SharedString>>,
    focus: FocusHandle,
    reader: GlassScrollReader,
    taps: Taps,
    row: f32,
    state: Rc<GlassListState>,
}

// Resolve each text color once per list. In particular, a secondary label
// that reads well over the sidebar may be too faint on an inactive selection.
struct SidebarColors {
    background: u32,
    selection: u32,
    primary: u32,
    secondary: u32,
    selected: u32,
}

impl SidebarColors {
    fn new(dark: bool, active: bool, reduced: bool, accent: Option<u32>) -> Self {
        let (background, selection) = if reduced {
            (
                if dark { 0x383838 } else { 0xf6f6f6 },
                crate::collection::opaque_selection(dark, active),
            )
        } else if cfg!(target_os = "macos") {
            // Center the opaque approximation between our cool and warm
            // SwiftUI sidebar samples. Keep active system accents unchanged.
            if dark {
                (0x484848, if active { 0x007aff } else { 0x626262 })
            } else {
                (0xe3e2e2, if active { 0x0070f5 } else { 0xcdcdcd })
            }
        } else if dark {
            (0x454546, if active { 0x007aff } else { 0x5f5f60 })
        } else {
            (0xdfdfe0, if active { 0x0070f5 } else { 0xcacacb })
        };
        let selection = accent
            .filter(|&color| active && color != 0x007aff)
            .unwrap_or(selection);
        let primary = if dark { 0xececec } else { 0x434344 };
        let secondary = if dark { 0xc1c1c2 } else { 0x606061 };
        // Preserve SwiftUI's white selected text wherever the fill allows it.
        let selected = if !active {
            primary
        } else if crate::calibration::luminance(rgb(selection)) <= 1.05 / 4.5 - 0.05 {
            0xffffff
        } else {
            0
        };
        Self {
            background,
            selection,
            primary,
            secondary,
            selected,
        }
    }
}

impl RenderOnce for GlassList {
    fn render(self, w: &mut Window, cx: &mut App) -> impl IntoElement {
        let row_size = crate::GlassControlPresentation::current(cx).resolve_rows(self.row_size);
        let row = row_size.extent(ROW);
        let row_height = px(row);
        let state = Rc::new(self.state);
        let retained = w.use_keyed_state(self.id.clone(), cx, |_, cx| Interaction {
            #[cfg(gpui_accesskit)]
            badge_family: Default::default(),
            focus: self
                .focus
                .unwrap_or_else(|| cx.focus_handle())
                .tab_stop(true),
            reader: GlassScrollReader::new(),
            taps: Taps::default(),
            row,
            state: state.clone(),
        });
        let (focus, reader, taps) = retained.update(cx, |live, _| {
            if live.state != state || live.row != row || !w.is_window_active() {
                live.taps.cancel();
            }
            live.reader.rescale_rows(live.row, row);
            live.row = row;
            live.state = state.clone();
            (live.focus.clone(), live.reader.clone(), live.taps.clone())
        });
        let disclosure_width = row_size.extent(14.);
        let targets = taps.clone();
        let active = focus.is_focused(w) && w.is_window_active();
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let accent = active.then(|| crate::picker_access::system_color(dark, false) >> 8);
        #[cfg(not(all(target_os = "macos", not(gpui_accesskit))))]
        let accent = None;
        let colors = SidebarColors::new(dark, active, crate::reduced_transparency(w), accent);
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let tree_id = crate::windows_access::node_id(self.id.clone(), w, cx);
        #[cfg(any(gpui_accesskit, target_os = "windows", target_os = "macos"))]
        let label = tree_label(&self.sections);
        let projection = outline(self.sections, &state);
        let selected_line = projection.selected_line;
        let lines = Rc::new(projection.lines);
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let outline = crate::outline_access::Outline::default();
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let peer = outline.clone();
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let headings = projection.accessible.headings;
        let navigation = lines.clone();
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
            size(self.width, row_height),
            px(10.),
            move |index, _w, _cx| {
                let Line::Row {
                    row, depth, branch, ..
                } = &lines[index]
                else {
                    let Line::Header(title) = &lines[index] else {
                        unreachable!()
                    };
                    let header = GlassTextStyle::SUBHEADLINE
                        .emphasized()
                        .apply(div())
                        .id("heading")
                        .size_full()
                        .pl(px(14.))
                        .pt(px(15.))
                        .text_color(rgb(colors.secondary))
                        .truncate()
                        .child(title.clone());
                    #[cfg(gpui_accesskit)]
                    let header = header.role(gpui::Role::Heading).aria_label(title.clone());
                    #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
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
                    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                    let header = header.relative().child(
                        outline.part(crate::outline_access::Part::Heading(index), title.clone()),
                    );
                    return header.into_any_element();
                };
                let id = row.id;
                #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
                let row_id = crate::windows_access::node_id(("sidebar-row", id), _w, _cx);
                let selected = state.selection == Some(id);
                let open = *branch && state.is_expanded(id);
                let indent = *depth as f32 * 12.;
                let (ink, secondary) = if selected {
                    (colors.selected, colors.selected)
                } else {
                    (colors.primary, colors.secondary)
                };
                let row_change = change.clone();
                let current = state.clone();
                let handle = row_focus.clone();
                let select = move |w: &mut Window, cx: &mut App| {
                    crate::focus::focus(&handle, w, cx);
                    let mut next = (*current).clone();
                    next.selection = Some(id);
                    row_change(next, w, cx);
                };
                let touch = select.clone();
                let mut line = GlassTextStyle::BODY
                    .metrics(div())
                    .id(id)
                    .relative()
                    .flex()
                    .items_center()
                    .h_full()
                    .mx(px(10.))
                    .pl(px(1. + disclosure_width + indent))
                    .pr(px(10.))
                    .gap(px(8.))
                    .rounded(px(8.))
                    .text_color(rgb(ink))
                    .when(selected, |el| el.bg(rgb(colors.selection)))
                    .child(targets.region(Target::Row(id), move |_, w, cx| touch(w, cx)))
                    .when_some(row.marker, |el, color| {
                        el.child(div().flex_none().size(px(12.)).rounded(px(3.)).bg(color))
                    })
                    .child(div().flex_1().min_w_0().truncate().child(row.label.clone()))
                    .when(row.badge != 0, |el| {
                        let badge = GlassTextStyle::FOOTNOTE.emphasized().apply(div());
                        // Resolve once, only for visible badges using the system face.
                        #[cfg(gpui_accesskit)]
                        let badge = if _w.text_style().font_family.as_ref() == ".SystemUIFont" {
                            let family = retained
                                .read(_cx)
                                .badge_family
                                .get_or_init(|| GlassTextStyle::linux_family(_cx, true));
                            badge.when_some(family.clone(), |el, family| el.font_family(family))
                        } else {
                            badge
                        };
                        el.child(
                            badge
                                .flex_none()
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
                    #[cfg(any(gpui_accesskit, target_os = "windows"))]
                    let accessible_label =
                        format!("{} {}", if open { "Collapse" } else { "Expand" }, row.label);
                    #[cfg(any(gpui_accesskit, target_os = "windows"))]
                    let accessible_toggle = toggle.clone();
                    let touch = toggle.clone();
                    let disclosure = div()
                        .id("disclose")
                        .absolute()
                        .left(px(1. + indent))
                        .top_0()
                        .w(px(disclosure_width))
                        .h_full()
                        .flex()
                        .items_center()
                        .justify_center()
                        .child(chevron(open, rgb(secondary).into()))
                        .child(
                            targets
                                .region(Target::Disclosure(id, open), move |_, w, cx| touch(w, cx)),
                        )
                        .on_mouse_down(MouseButton::Left, move |_, w, cx| {
                            if w.is_touch_tap() {
                                return;
                            }
                            w.prevent_default();
                            cx.stop_propagation();
                            toggle(w, cx);
                        });
                    #[cfg(gpui_accesskit)]
                    let disclosure = disclosure
                        .role(gpui::Role::Button)
                        // The pinned AT-SPI adapter does not forward the expanded flag.
                        .aria_label(accessible_label)
                        .aria_expanded(open)
                        .on_a11y_action(gpui::AccessibleAction::Click, move |_, w, cx| {
                            accessible_toggle(w, cx)
                        });
                    #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
                    let disclosure = {
                        // The pinned UIA adapter lacks ExpandCollapsePattern.
                        // Keep the painted button operable independently of selection.
                        use crate::windows_access::*;
                        let mut node = Node::new(Role::Button);
                        node.set_label(accessible_label);
                        node.add_action(Action::Click);
                        disclosure.child(control(
                            None,
                            Some(row_id),
                            node,
                            None,
                            move |request, w, cx| {
                                if request.action == Action::Click {
                                    accessible_toggle(w, cx)
                                }
                            },
                        ))
                    };
                    line = line.child(disclosure);
                }
                #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
                let mut line = line.child(outline.part(
                    crate::outline_access::Part::Row {
                        index: index - headings.partition_point(|&i| i < index),
                        menu: self.row_menu.is_some(),
                    },
                    row.label.clone(),
                ));
                #[cfg(gpui_accesskit)]
                let mut line = line
                    .role(gpui::Role::TreeItem)
                    .aria_label(row.label.clone())
                    .aria_selected(selected)
                    .when(*branch, |el| el.aria_expanded(open))
                    // A focused window root is also an ancestor of this row.
                    // Only the list itself should delegate focus to a child.
                    .when(selected && active, |el| el.aria_active_descendant())
                    .when(row.badge != 0, |el| {
                        el.aria_description(row.badge.to_string())
                    })
                    .on_a11y_action(gpui::AccessibleAction::Click, {
                        let select = select.clone();
                        move |_, w, cx| select(w, cx)
                    });
                #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
                let mut line = {
                    use crate::windows_access::*;
                    let mut node = Node::new(Role::TreeItem);
                    node.set_label(row.label.to_string());
                    node.set_selected(selected);
                    if *branch {
                        node.set_expanded(open);
                    }
                    if row.badge != 0 {
                        node.set_description(row.badge.to_string());
                    }
                    node.add_action(Action::Click);
                    let activate = select.clone();
                    line.child(control(
                        Some(row_id),
                        Some(tree_id),
                        node,
                        None,
                        move |request, w, cx| {
                            if request.action == Action::Click {
                                activate(w, cx)
                            }
                        },
                    ))
                };
                if let Some(open_menu) = self.row_menu.clone() {
                    line =
                        line.child(targets.hold(id, px(0.), row_focus.clone(), open_menu.clone()));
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
                    if w.is_touch_tap() {
                        return;
                    }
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
            .bg(rgb(colors.background))
            .track_focus(&focus)
            .tab_stop(true)
            .child(taps.reset_on_input())
            .child(items);
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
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
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let list = {
            use crate::outline_access::{Request, Row, Rows};
            let model = navigation.clone();
            let state = keys.clone();
            let ids = Rc::new(projection.accessible.ids);
            let indices = Rc::new(projection.accessible.indices);
            let slots = indices.clone();
            let selected = crate::outline_access::Selection::Single(projection.accessible.selected);
            let rows = Rows::new(ids, selected, move |index| {
                let Line::Row {
                    row, depth, branch, ..
                } = &model[indices[index]]
                else {
                    unreachable!()
                };
                let selected = state.selection == Some(row.id);
                Row {
                    title: row.label.clone(),
                    badge: row.badge,
                    level: *depth,
                    focused: selected,
                    expanded: branch.then(|| state.is_expanded(row.id)),
                }
            });
            let viewport = reader.clone();
            let menu = keyboard_menu.clone();
            let change = key_change.clone();
            let current = keys.clone();
            list.child(peer.publish(
                label.unwrap_or_default(),
                rows,
                active,
                move |request, w, cx| {
                    if let Request::Navigate { index, select, .. } = request {
                        viewport.reveal_row(slots[index], row_height, height);
                        w.refresh();
                        if !select {
                            return;
                        }
                    }
                    crate::focus::focus(&focus, w, cx);
                    let mut next = (*current).clone();
                    match request {
                        Request::Focus | Request::Sort(_) => return,
                        Request::Navigate { id, .. } => next.selection = Some(id),
                        Request::Disclose(id, open) => next.set_expanded(id, open),
                        Request::Menu(id, at) => {
                            if let Some(menu) = &menu {
                                menu(id, at, w, cx);
                            }
                            return;
                        }
                    }
                    if next != *current {
                        change(next, w, cx);
                    }
                },
            ))
        };
        list.on_key_down(move |event: &KeyDownEvent, w, cx| {
            taps.cancel();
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
            if let Some((index, next)) = keys.step(&navigation, selected_line, &event.keystroke.key)
            {
                reader.reveal_row(index, row_height, height);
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

    #[test]
    fn sidebar_headings_badges_and_selected_rows_keep_readable_contrast() {
        let check = |ink, fill| {
            let light = |value| crate::calibration::luminance(rgb(value)) + 0.05;
            let (a, b) = (light(ink), light(fill));
            assert!(a.max(b) / a.min(b) >= 4.5, "{ink:06x} over {fill:06x}");
        };
        for dark in [false, true] {
            for reduced in [false, true] {
                for active in [false, true] {
                    let c = SidebarColors::new(dark, active, reduced, None);
                    check(c.primary, c.background);
                    check(c.secondary, c.background);
                    check(c.selected, c.selection);
                    for accent in [0, 0x007aff, 0xffcc00, 0xffffff] {
                        let custom = SidebarColors::new(dark, active, reduced, Some(accent));
                        let expected = if active && accent != 0x007aff {
                            accent
                        } else {
                            c.selection
                        };
                        assert_eq!(custom.selection, expected);
                        check(custom.selected, custom.selection);
                    }
                }
            }
        }
    }

    #[cfg(target_os = "macos")]
    #[test]
    fn sidebar_neutrals_cover_the_two_standard_mac_appearances() {
        let within_three = |actual: u32, expected: u32| {
            for shift in [16, 8, 0] {
                assert!(((actual >> shift) & 255).abs_diff((expected >> shift) & 255) <= 3);
            }
        };
        for (dark, background, inactive, active) in [
            (false, 0xe0e0e1, 0xcbcbcc, 0x0070f5),
            (false, 0xe6e5e4, 0xd0cfce, 0x0070f5),
            (true, 0x454546, 0x5f5f60, 0x007aff),
            (true, 0x4b4a4a, 0x656464, 0x007aff),
        ] {
            let idle = SidebarColors::new(dark, false, false, None);
            within_three(idle.background, background);
            within_three(idle.selection, inactive);
            assert_eq!(
                SidebarColors::new(dark, true, false, None).selection,
                active
            );
        }
    }

    fn projection(state: &GlassListState) -> Projection {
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

    fn step(state: &mut GlassListState, key: &str) -> Option<usize> {
        let p = projection(state);
        let (index, next) = state.step(&p.lines, p.selected_line, key)?;
        *state = next;
        Some(index)
    }

    #[test]
    fn accessible_indices_exclude_headings_and_collapsed_descendants() {
        let mut state = GlassListState::new(Some(4));
        state.set_expanded(3, true);
        for open in [false, true, false, true] {
            state.set_expanded(2, open);
            let Projection {
                lines,
                accessible,
                selected_line,
            } = projection(&state);
            assert_eq!(selected_line, open.then_some(5));
            assert_eq!(accessible.headings, [0, 2]);
            assert_eq!(accessible.selected, open.then_some([3, 4]));
            let expected: Vec<_> = lines.iter().filter_map(Line::id).collect();
            assert_eq!(accessible.ids, expected);
            assert_eq!(accessible.indices.len(), expected.len());
            for (index, &line) in accessible.indices.iter().enumerate() {
                assert_eq!(lines[line].id(), Some(expected[index]));
                assert_eq!(
                    line - accessible.headings.partition_point(|&h| h < line),
                    index
                );
            }
        }
        assert_eq!(state.selection, Some(4));
    }

    #[test]
    fn only_a_single_named_section_labels_the_tree() {
        let places = GlassListSection::new("Places");
        assert_eq!(tree_label(&[]), None);
        assert_eq!(tree_label(&[GlassListSection::new("  ")]), None);
        assert_eq!(
            tree_label(std::slice::from_ref(&places)),
            Some("Places".into())
        );
        let places = places.rows([GlassListRow::new(1, "Pine")]);
        assert_eq!(
            tree_label(std::slice::from_ref(&places)),
            Some("Places".into())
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
            step(&mut state, key);
            assert_eq!(state.selection, Some(expected));
        }
        assert_eq!(state.step(&[], None, "down"), None);
        assert_eq!(step(&mut state, "right"), None);
    }

    #[test]
    fn hidden_selection_and_descendants_return_after_reopening() {
        let mut state = GlassListState::new(Some(4));
        state.set_expanded(2, true);
        state.set_expanded(3, true);
        let ids = |s: &GlassListState| {
            projection(s)
                .lines
                .iter()
                .filter_map(Line::id)
                .collect::<Vec<_>>()
        };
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
            step(&mut state, key);
            assert_eq!(state.selection, Some(selected));
            assert_eq!(state.is_expanded(2), open);
        }
    }

    #[test]
    fn selection_shares_expansion_until_disclosure_changes_it() {
        fn check_thread_traits<T: Send + Sync>() {}
        check_thread_traits::<GlassListState>();
        let mut state = GlassListState::new(Some(2));
        state.set_expanded(2, true);
        let mut next = state.clone();
        assert_eq!(step(&mut next, "down"), Some(4));
        assert_eq!(next.selection, Some(3));
        next.set_expanded(2, true);
        next.set_expanded(3, false);
        assert!(Arc::ptr_eq(
            next.expanded.as_ref().unwrap(),
            state.expanded.as_ref().unwrap()
        ));
        assert_eq!(step(&mut next, "right"), Some(4));
        assert!(next.is_expanded(3));
        assert!(!state.is_expanded(3));
        assert_eq!(state.selection, Some(2));
        next.set_expanded(2, false);
        assert!(state.is_expanded(2));
        assert!(next.is_expanded(3));
        next.set_expanded(3, false);
        assert_eq!(next, GlassListState::new(Some(3)));
    }

    #[test]
    fn keyboard_uses_current_line_and_parent_after_reorder_and_reparenting() {
        let mut state = GlassListState::new(Some(4));
        state.set_expanded(2, true);
        state.set_expanded(3, true);
        assert_eq!(projection(&state).selected_line, Some(5));
        let p = outline(
            vec![
                GlassListSection::new("Empty"),
                GlassListSection::new("New").rows([
                    GlassListRow::new(8, "Eight"),
                    GlassListRow::new(2, "Two").children([GlassListRow::new(4, "Four")]),
                ]),
                GlassListSection::new("End"),
            ],
            &state,
        );
        assert_eq!(p.selected_line, Some(4));
        let (index, next) = state.step(&p.lines, p.selected_line, "left").unwrap();
        assert_eq!((index, next.selection), (3, Some(2)));
        assert_eq!(state.selection, Some(4));
        state.set_expanded(2, false);
        state.selection = Some(4);
        assert_eq!(step(&mut state, "up"), Some(4));
        assert_eq!(state.selection, Some(6));
    }

    #[test]
    fn removing_a_selected_id_does_not_transfer_selection_to_its_replacement() {
        let mut state = GlassListState::new(Some(99));
        assert_eq!(step(&mut state, "left"), None);
        assert_eq!(state.selection, Some(99));
        step(&mut state, "down");
        assert_eq!(state.selection, Some(1));
    }
}

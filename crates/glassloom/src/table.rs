//! A virtualized desktop table with a fixed header and hierarchical rows.
mod columns;
mod editor;
mod gesture;
mod model;
pub use editor::EditTablePosition;
use editor::TableEditor;
#[cfg(test)]
use gesture::RowDrag;
use gesture::{Drag, Resize, ThumbDrag};
#[cfg(test)]
mod tests;
mod views;
use crate::{
    GlassRowSize, GlassScrollReader, GlassScrollView,
    collection::tap::{RowMenu, Taps, Target},
    focus,
};
use gpui::{
    App, CursorStyle, ElementId, Entity, FocusHandle, FontWeight, KeyDownEvent, Modifiers,
    MouseButton, MouseMoveEvent, MouseUpEvent, Pixels, Point, SharedString, Window,
    WindowAppearance, canvas, div, point, prelude::*, px, rgb, size,
};
use model::Slot;
pub use model::{
    GlassDisclosureTableRow, GlassTableColumn, GlassTableData, GlassTableGroupMove, GlassTableMove,
    GlassTableMoveDirection, GlassTablePosition, GlassTableRow, GlassTableSelection,
    GlassTableState, GlassTableWidthRange,
};
use std::rc::Rc;

const HEADER: f32 = 28.;
const TOP: f32 = 5.;
const ROW: f32 = 24.;
const LEFT: f32 = 10.;
const RIGHT: f32 = 27.;
const END: f32 = 10.;

#[derive(Clone, Copy, PartialEq)]
struct Layout {
    row: f32,
    header: f32,
    disclosure: f32,
}

impl Layout {
    fn new(size: GlassRowSize, height: Pixels) -> Self {
        // Keep a valid body even in a host sized for a single desktop header.
        let available = (f32::from(height) - TOP - 1.).max(HEADER);
        Self {
            row: size.extent(ROW),
            header: size.extent(HEADER).min(available),
            disclosure: size.extent(15.),
        }
    }

    // Reveal the moved block if it fits. Count visible descendants between
    // siblings, and inspect at most one viewport on either side of the cursor.
    fn move_target(
        self,
        ids: &[usize],
        state: &GlassTableState,
        cursor: usize,
        body: Pixels,
        offset: Pixels,
    ) -> usize {
        let selected = state.selection();
        let capacity = (f32::from(body) / self.row).floor() as usize;
        if !(2..=capacity).contains(&selected.len()) || !selected.contains(&ids[cursor]) {
            return cursor;
        }
        let start = cursor.saturating_sub(capacity - 1);
        let end = cursor.saturating_add(capacity).min(ids.len());
        let mut first = cursor;
        let mut last = cursor;
        let mut found = 0;
        for (i, id) in ids.iter().enumerate().take(end).skip(start) {
            if selected.contains(id) {
                first = first.min(i);
                last = last.max(i);
                found += 1;
            }
        }
        if found != selected.len() || last - first >= capacity {
            cursor
        } else if px(first as f32 * self.row) < offset {
            first
        } else {
            last
        }
    }

    fn limit(self, count: usize, body: Pixels) -> Pixels {
        let rows = px(self.row * count as f32);
        if rows <= body {
            px(0.)
        } else {
            rows + px(END) - body
        }
    }
}

type Change = Rc<dyn Fn(GlassTableState, &mut Window, &mut App)>;
type MoveRows = Rc<dyn Fn(GlassTableGroupMove, &mut Window, &mut App)>;

struct MoveRow {
    groups: bool,
    submit: MoveRows,
}

/// Render a table backed by a persistent data snapshot and a host-owned state.
/// Store the changed state in the host and notify the view before the next frame.
/// Use a stable table ID. Only the visible rows build their cell contents.
#[derive(IntoElement)]
pub struct GlassTable {
    id: ElementId,
    label: SharedString,
    data: GlassTableData,
    state: GlassTableState,
    width: Pixels,
    height: Pixels,
    row_size: Option<GlassRowSize>,
    focus: Option<FocusHandle>,
    multiple: bool,
    reorderable: bool,
    position_editor: bool,
    width_editor: bool,
    menu: Option<RowMenu>,
    on_move: Option<MoveRow>,
    change: Change,
}

impl GlassTable {
    pub fn new(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        data: &GlassTableData,
        state: &GlassTableState,
        change: impl Fn(GlassTableState, &mut Window, &mut App) + 'static,
    ) -> Self {
        Self {
            id: id.into(),
            label: label.into(),
            data: data.clone(),
            state: state.clone(),
            width: px(560.),
            height: px(264.),
            row_size: None,
            focus: None,
            multiple: false,
            reorderable: false,
            position_editor: false,
            width_editor: false,
            menu: None,
            on_move: None,
            change: Rc::new(change),
        }
    }

    pub fn size(mut self, width: Pixels, height: Pixels) -> Self {
        assert!(
            width > px(LEFT + RIGHT)
                && height > px(HEADER + TOP)
                && f32::from(width).is_finite()
                && f32::from(height).is_finite(),
            "invalid table dimensions"
        );
        self.width = width;
        self.height = height;
        self
    }

    /// Set row, header and disclosure spacing without changing the table extent.
    /// An explicit size takes priority over the application's control presentation.
    pub fn row_size(mut self, size: GlassRowSize) -> Self {
        self.row_size = Some(size);
        self
    }

    /// Current widths of visible columns in display order, after fitting to this table.
    pub fn column_widths(&self) -> Vec<Pixels> {
        self.data
            .fitted_columns(&self.state, self.width - px(LEFT + RIGHT))
            .iter()
            .map(|s| s.width)
            .collect()
    }

    pub fn track_focus(mut self, focus: &FocusHandle) -> Self {
        self.focus = Some(focus.clone());
        self
    }

    /// Enable Shift ranges and Command (Control on Linux and Windows) toggles.
    pub fn multiple_selection(mut self, enabled: bool) -> Self {
        self.multiple = enabled;
        self
    }

    /// Allow header drags and keyboard column moves. F6 focuses a header.
    /// Use Left/Right to navigate, Alt with an arrow or Home/End to move,
    /// Return to sort, and Escape or Down to return to the rows.
    pub fn reorderable_columns(mut self, enabled: bool) -> Self {
        self.reorderable = enabled;
        self
    }

    /// Let F2 on a focused header, a secondary click, a long press or
    /// a divider tap open an exact width field. F6 enters the headers.
    /// This option is independent of [Self::reorderable_columns].
    pub fn width_editor(mut self, enabled: bool) -> Self {
        self.width_editor = enabled;
        self
    }

    /// Let Return and [EditTablePosition] open a one-based position
    /// field. Requires [Self::on_move_rows]. The host still decides
    /// whether to apply the single request on submission.
    pub fn position_editor(mut self, enabled: bool) -> Self {
        self.position_editor = enabled;
        self
    }

    /// Enable single-row reordering within one sibling group. Drag a row
    /// with the mouse, use the trailing grip in touch spacing, or press
    /// Alt-Up/Down with one selected row. Reordering is suspended
    /// while sorted. Apply the request to the host data and notify the view.
    pub fn on_move(
        mut self,
        handler: impl Fn(GlassTableMove, &mut Window, &mut App) + 'static,
    ) -> Self {
        self.on_move = Some(MoveRow {
            groups: false,
            submit: Rc::new(move |request, w, cx| {
                if let [row] = request.rows.as_slice() {
                    handler(
                        GlassTableMove {
                            row: *row,
                            parent: request.parent,
                            before: request.before,
                        },
                        w,
                        cx,
                    );
                }
            }),
        });
        self
    }

    /// Receive one request for a single row or a whole sibling selection.
    /// With [Self::multiple_selection], dragging a selected row carries the
    /// selection and Alt-Up/Down shifts a contiguous group. This replaces
    /// [Self::on_move]. Call [GlassTableData::move_rows] and notify the host
    /// to accept. Selection, cursor and anchor remain keyed by row ID.
    /// The next paint reveals the moved selection if it fits. Keeping the
    /// same data snapshot rejects the drop and restores its scroll origin.
    pub fn on_move_rows(
        mut self,
        handler: impl Fn(GlassTableGroupMove, &mut Window, &mut App) + 'static,
    ) -> Self {
        self.on_move = Some(MoveRow {
            groups: true,
            submit: Rc::new(handler),
        });
        self
    }

    /// Open a host-supplied menu with a long press, secondary click or Shift-F10.
    pub fn on_context_menu(
        mut self,
        show: impl Fn(usize, Point<Pixels>, &mut Window, &mut App) + 'static,
    ) -> Self {
        self.menu = Some(Rc::new(show));
        self
    }
}

// Reconcile an input request only after the host supplies the next projection.
// The selected row can move to a different index or the host can reject it.
struct PendingMove {
    cursor: usize,
    source: GlassTableData,
    drag_origin: Option<Pixels>,
}

struct Interaction {
    bounds: gpui::Bounds<Pixels>,
    layout: Layout,
    taps: Taps,
    focus: FocusHandle,
    reader: GlassScrollReader,
    pending_resize: Option<gesture::TouchResize>,
    drag: Option<Drag>,
    headers: std::collections::HashMap<SharedString, FocusHandle>,
    editor: Option<Rc<TableEditor>>,
    pending_move: Option<PendingMove>,
    active_at: Option<(usize, Point<Pixels>)>,
    state: GlassTableState,
}

impl Interaction {
    // The scroll preview belongs to the drag. Only an explicit cancellation
    // can also ask the host to undo a column resize.
    fn interrupt_drag(&mut self) -> Option<Resize> {
        self.pending_resize = None;
        match self.drag.take() {
            Some(Drag::Column(grab)) => return Some(grab),
            Some(Drag::Row(grab)) => self.reader.set_vertical_offset(grab.origin),
            _ => {}
        }
        None
    }

    fn expect_move(
        &mut self,
        data: &GlassTableData,
        request: &GlassTableGroupMove,
        drag_origin: Option<Pixels>,
    ) {
        // A direct grip need not select its row on contact. A host that
        // selects that row on drop should still get the same reveal.
        let cursor = match request.rows.as_slice() {
            [row] => *row,
            [] => return,
            _ => {
                let Some(cursor) = self.state.current() else {
                    return;
                };
                cursor
            }
        };
        self.pending_move = Some(PendingMove {
            cursor,
            source: data.clone(),
            drag_origin,
        });
    }

    fn reveal(&self, index: usize, body: Pixels) {
        self.reader.reveal_row(index, px(self.layout.row), body);
    }
}

struct View {
    layout: Layout,
    taps: Taps,
    live: Entity<Interaction>,
    reorderable: bool,
    header_focus: Option<SharedString>,
    #[cfg(any(target_os = "macos", gpui_accesskit))]
    visible_current: Option<usize>,
    data: GlassTableData,
    change: Change,
    multiple: bool,
    position_editor: bool,
    width_editor: bool,
    menu: Option<RowMenu>,
    on_move: Option<MoveRow>,
    body: Pixels,
    grips: bool,
    primary: Option<usize>,
    slots: Rc<Vec<Slot>>,
    dark: bool,
    active: bool,
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    outline: crate::outline_access::Outline,
    #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
    node: crate::windows_access::NodeId,
}

impl View {
    fn focus(&self, w: &mut Window, cx: &mut App) {
        let handle = self.live.read(cx).focus.clone();
        focus::focus(&handle, w, cx);
    }

    // Consecutive inputs can arrive before a host redraw. Apply them to the
    // latest request and accept host corrections on the next render.
    fn edit(&self, w: &mut Window, cx: &mut App, f: impl FnOnce(&mut Interaction)) {
        let changed = self.live.update(cx, |live, _| {
            let before = live.state.clone();
            f(live);
            (live.state != before).then(|| live.state.clone())
        });
        if let Some(next) = changed {
            (self.change)(next, w, cx);
        }
    }

    fn moves_selection(&self, state: &GlassTableState, id: usize) -> bool {
        self.multiple
            && self.on_move.as_ref().is_some_and(|handler| handler.groups)
            && state.selection().len() > 1
            && state.selection().contains(&id)
    }

    fn select(&self, id: usize, mods: Modifiers, w: &mut Window, cx: &mut App) {
        self.focus(w, cx);
        let toggle = if cfg!(target_os = "macos") {
            mods.platform
        } else {
            mods.control
        };
        self.edit(w, cx, |live| {
            if matches!(live.drag, Some(Drag::Row(_))) {
                live.interrupt_drag();
            }
            use GlassTableSelection::*;
            let action = match (self.multiple && mods.shift, self.multiple && toggle) {
                (false, false) => Replace,
                (false, true) => Toggle,
                (true, false) => Range,
                (true, true) => AddRange,
            };
            self.data.select_row(&mut live.state, id, action);
        });
    }

    fn disclose(&self, id: usize, w: &mut Window, cx: &mut App) {
        self.focus(w, cx);
        self.edit(w, cx, |live| {
            live.state.set_expanded(id, !live.state.is_expanded(id));
        });
    }

    fn sort(&self, key: &SharedString, w: &mut Window, cx: &mut App) {
        self.focus(w, cx);
        self.toggle_sort(key, w, cx);
    }

    fn toggle_sort(&self, key: &SharedString, w: &mut Window, cx: &mut App) {
        self.edit(w, cx, |live| {
            let descending = live.state.sort() == Some((key.as_ref(), false));
            live.state.sort_by(key.clone(), descending);
        });
    }

    fn key(&self, e: &KeyDownEvent, w: &mut Window, cx: &mut App) {
        self.taps.cancel();
        if self.live.read(cx).pending_resize.is_some() {
            self.live.update(cx, |live, _| live.pending_resize = None);
        }
        let key = e.keystroke.key.as_str();
        let mods = e.keystroke.modifiers;
        if matches!(self.live.read(cx).drag, Some(Drag::Header(_))) {
            self.cancel_drag(w, cx);
            if key == "escape" {
                w.prevent_default();
                cx.stop_propagation();
                return;
            }
        }
        if (self.reorderable || self.width_editor) && self.header_key(e, w, cx) {
            w.prevent_default();
            cx.stop_propagation();
            return;
        }
        if self.live.read(cx).headers.values().any(|h| h.is_focused(w)) {
            return;
        }
        if matches!(
            key,
            "up" | "down" | "left" | "right" | "home" | "end" | "pageup" | "pagedown" | "f10"
        ) && matches!(self.live.read(cx).drag, Some(Drag::Row(_)))
        {
            // Retire the marker and edge scroll before a keyboard command
            // changes the cursor. A late pointer release cannot commit it.
            self.cancel_drag(w, cx);
        }
        if key == "enter" && mods == Modifiers::default() && self.position_editor {
            if e.is_held || !self.open_position(w, cx) {
                return;
            }
        } else if key == "f10" && mods == Modifiers::shift() {
            let Some(open) = &self.menu else { return };
            let Some((id, at)) = self.live.read(cx).active_at else {
                return;
            };
            if !e.is_held {
                open(id, at, w, cx);
            }
        } else if key == "escape" && self.live.read(cx).drag.is_some() {
            self.cancel_drag(w, cx);
        } else if matches!(key, "up" | "down") && mods == Modifiers::alt() {
            let Some(change) = &self.on_move else { return };
            let live = self.live.read(cx);
            let Some(id) = live.state.current() else {
                return;
            };
            if !live.state.selection().contains(&id)
                || live.active_at.is_none()
                || live.drag.is_some()
            {
                return;
            }
            let direction = if key == "down" {
                GlassTableMoveDirection::Down
            } else {
                GlassTableMoveDirection::Up
            };
            let request = if self.moves_selection(&live.state, id) {
                self.data.adjacent_selection_move(&live.state, direction)
            } else if live.state.selection().len() == 1 {
                self.data
                    .adjacent_move(&live.state, id, direction)
                    .map(Into::into)
            } else {
                return;
            };
            if let Some(request) = request {
                self.live
                    .update(cx, |live, _| live.expect_move(&self.data, &request, None));
                (change.submit)(request, w, cx);
            }
        } else {
            let extend = self.multiple && mods == Modifiers::shift();
            if !extend && mods != Modifiers::default() {
                return;
            }
            if !matches!(
                key,
                "up" | "down" | "left" | "right" | "home" | "end" | "pageup" | "pagedown"
            ) {
                return;
            }
            self.edit(w, cx, |live| {
                let ids = self.data.visible_rows(&live.state);
                let page = (f32::from(self.body) / self.layout.row).floor().max(1.) as usize;
                let Some(index) = live.state.navigate(&self.data, &ids, key, extend, page) else {
                    return;
                };
                live.reveal(index, self.body);
            });
        }
        w.prevent_default();
        cx.stop_propagation();
    }
}

impl RenderOnce for GlassTable {
    fn render(self, w: &mut Window, cx: &mut App) -> impl IntoElement {
        let width = self.width - px(LEFT + RIGHT);
        let row_size = crate::GlassControlPresentation::current(cx).resolve_rows(self.row_size);
        let layout = Layout::new(row_size, self.height);
        let body = self.height - px(layout.header + TOP);
        let mut slots = self.data.fitted_columns(&self.state, width);
        let ids = self.data.visible_rows(&self.state);
        let count = ids.len();
        let live = w.use_keyed_state(self.id.clone(), cx, |w, cx| {
            let focus = self
                .focus
                .unwrap_or_else(|| cx.focus_handle())
                .tab_stop(true);
            cx.on_blur(&focus, w, |live: &mut Interaction, w, _| {
                live.pending_resize = None;
                if live.drag.is_some() {
                    live.interrupt_drag();
                    w.refresh();
                }
            })
            .detach();
            Interaction {
                bounds: Default::default(),
                layout,
                taps: Taps::default(),
                reader: GlassScrollReader::new(),
                pending_resize: None,
                drag: None,
                focus,
                headers: Default::default(),
                editor: None,
                pending_move: None,
                active_at: None,
                state: GlassTableState::default(),
            }
        });
        let on_move = self.on_move.filter(|_| self.state.sort().is_none());
        let enabled = self.position_editor
            && on_move.as_ref().is_some_and(|m| m.groups)
            && (self.multiple || self.state.selection().len() == 1);
        let (focus, reader, taps, editor) = live.update(cx, |live, app| {
            let headers = self.reorderable || self.width_editor;
            // Retain key-based handles across moves. Rebuild the map only
            // when the set of focusable columns actually changes.
            let keys_changed = if headers {
                live.headers.len() != slots.len()
                    || slots
                        .iter()
                        .any(|s| !live.headers.contains_key(&self.data.columns()[s.index].key))
            } else {
                !live.headers.is_empty()
            };
            if keys_changed {
                let mut previous = std::mem::take(&mut live.headers);
                if headers {
                    for slot in slots.iter() {
                        let key = &self.data.columns()[slot.index].key;
                        let handle = previous.remove(key).unwrap_or_else(|| app.focus_handle());
                        live.headers.insert(key.clone(), handle);
                    }
                }
                if previous.values().any(|h| h.is_focused(w)) {
                    let table = live.focus.clone();
                    w.defer(app, move |w, cx| focus::focus(&table, w, cx));
                }
            }
            // Mouse resizing publishes each change via edit(). A different
            // width on the next render belongs to the host and wins.
            let replaced = match &live.drag {
                Some(Drag::Header(_)) => !self.reorderable || live.state != self.state,
                Some(Drag::Column(_)) => live.state.widths() != self.state.widths(),
                _ => false,
            };
            if replaced {
                live.interrupt_drag();
            }
            if let Some(edit) = &live.editor
                && (!edit.available(enabled, self.width_editor, &slots)
                    || !edit.valid(&self.data, &self.state)
                    || !w.is_window_active())
            {
                let edit = live.editor.take().unwrap();
                w.defer(app, move |w, cx| edit.dismiss(w, cx));
            }
            if live.state != self.state || live.layout != layout || !w.is_window_active() {
                live.taps.cancel();
            }
            if live
                .pending_resize
                .as_ref()
                .is_some_and(|grip| !w.is_window_active() || !grip.valid(&self.data, &slots))
            {
                live.pending_resize = None;
            }
            if live.layout != layout {
                live.interrupt_drag();
                live.reader.rescale_rows(live.layout.row, layout.row);
                live.layout = layout;
            }
            if let Some(Drag::Row(grab)) = &live.drag
                && (!live.state.same_selection(&self.state)
                    || live.state.current() != self.state.current()
                    || (grab.grouped()
                        && !(self.multiple && on_move.as_ref().is_some_and(|m| m.groups))))
            {
                live.interrupt_drag();
            }
            live.state = self.state;
            if let Some(pending) = live.pending_move.take() {
                if self.data.same_snapshot(&pending.source) {
                    if let Some(offset) = pending.drag_origin {
                        live.reader.set_vertical_offset(offset);
                    }
                } else if live.state.current() == Some(pending.cursor)
                    && let Some(index) = ids.iter().position(|&r| r == pending.cursor)
                {
                    let target = layout.move_target(
                        &ids,
                        &live.state,
                        index,
                        body,
                        live.reader.vertical_offset(),
                    );
                    live.reveal(target, body);
                }
            }
            live.active_at = None;
            if live.drag.as_ref().is_some_and(|drag| {
                !w.is_window_active() || !drag.valid(&self.data, &ids, &slots, on_move.is_some())
            }) {
                live.interrupt_drag();
            } else if let Some(Drag::Row(grab)) = &mut live.drag
                && grab.advance(&live.reader, body, std::time::Instant::now())
            {
                w.request_animation_frame();
            }
            if let Some(Drag::TouchColumn(grab)) = &live.drag {
                slots = grab.preview();
            }
            (
                live.focus.clone(),
                live.reader.clone(),
                live.taps.clone(),
                live.editor.clone(),
            )
        });
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        // Keep at least one target's width for the last cell. The grip
        // never changes column fitting or divider positions.
        let grips = row_size == GlassRowSize::Touch
            && on_move.is_some()
            && slots.last().is_some_and(|s| s.width >= px(2. * layout.row));
        let header_focus = live
            .read(cx)
            .headers
            .iter()
            .find(|(_, h)| h.is_focused(w))
            .map(|(k, _)| k.clone());
        let view = Rc::new(View {
            reorderable: self.reorderable,
            header_focus,
            #[cfg(any(target_os = "macos", gpui_accesskit))]
            visible_current: self.data.visible_current(&live.read(cx).state),
            grips,
            // The outline and row name belong to the first declared visible
            // column, even after it moves away from the leading edge.
            primary: slots
                .iter()
                .enumerate()
                .min_by_key(|(_, s)| s.index)
                .map(|(i, _)| i),
            taps,
            layout,
            live,
            data: self.data,
            change: self.change,
            multiple: self.multiple,
            position_editor: enabled,
            width_editor: self.width_editor,
            menu: self.menu,
            on_move,
            body,
            slots,
            dark,
            active: focus.is_focused(w) && w.is_window_active(),
            #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
            outline: Default::default(),
            #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
            node: crate::windows_access::node_id(self.id.clone(), w, cx),
        });
        let rows = view.clone();
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let order = ids.clone();
        let keys = ids.clone();
        let scroll = GlassScrollView::vertical("body", &reader, body + px(TOP)).keyed_items(
            count,
            size(width, px(layout.row)),
            (px(TOP), px(END)),
            move |i| keys[i],
            move |i, w, cx| rows.row(ids[i], i, w, cx),
        );
        let input = view.tracking();
        let header = view.header(cx);
        let header = if let Some(edit) = &editor {
            edit.anchor(header)
        } else {
            header.into_any_element()
        };
        let table = crate::GlassTextStyle::BODY
            .metrics(div())
            .id(self.id)
            .relative()
            .w(self.width)
            .h(self.height)
            .flex_none()
            .flex()
            .flex_col()
            .overflow_hidden()
            .bg(rgb(if dark { 0x1e1e1e } else { 0xffffff }))
            .text_color(rgb(if dark { 0xe5e5e5 } else { 0x222222 }))
            .track_focus(&focus)
            .tab_stop(true)
            .child(view.taps.reset_on_input())
            .child(header)
            .child(div().flex_none().ml(px(LEFT)).child(scroll))
            .children(view.scrollbar(count, &reader, w.scale_factor()))
            .child(input);
        #[cfg(gpui_accesskit)]
        let table = table
            .role(gpui::Role::TreeGrid)
            .aria_label(self.label)
            .aria_row_count(count)
            .aria_column_count(view.slots.len());
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let table = {
            use crate::windows_access::*;
            let mut node = Node::new(Role::TreeGrid);
            node.set_label(self.label.to_string());
            node.set_row_count(count);
            if self.multiple {
                node.set_multiselectable();
            }
            node.set_column_count(view.slots.len());
            node.add_action(Action::Focus);
            table.child(control(
                Some(view.node),
                None,
                node,
                Some(focus.clone()),
                move |_, w, cx| focus::focus(&focus, w, cx),
            ))
        };
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let table = {
            use crate::outline_access::{Request, Row, Rows};
            let state = view.live.read(cx).state.clone();
            let model = view.clone();
            let ids = order.clone();
            let selected = crate::outline_access::Selection::Multiple(state.selection_snapshot());
            let rows = Rows::new(order, selected, move |index| {
                let id = ids[index];
                let item = model.data.item(id);
                Row {
                    title: model.row_title(id),
                    badge: 0,
                    level: item.depth,
                    focused: model.header_focus.is_none() && model.visible_current == Some(id),
                    expanded: item.branch.then_some(state.is_expanded(id)),
                }
            });
            let target = view.clone();
            table.child(view.outline.publish(
                self.label,
                rows,
                view.active || (view.header_focus.is_some() && w.is_window_active()),
                move |request, w, cx| match request {
                    Request::Focus => target.focus(w, cx),
                    Request::Navigate { id, index, select } => {
                        let live = target.live.read(cx);
                        let ids = target.data.visible_rows(&live.state);
                        if ids.get(index) != Some(&id) {
                            return;
                        }
                        live.reveal(index, target.body);
                        w.refresh();
                        if select {
                            target.select(id, Modifiers::default(), w, cx);
                        }
                    }
                    Request::Disclose(id, open) => {
                        if target.live.read(cx).state.is_expanded(id) != open {
                            target.disclose(id, w, cx);
                        }
                    }
                    Request::Sort(source) => {
                        let column = &target.data.columns()[source];
                        if column.sortable {
                            target.sort(&column.key, w, cx);
                        }
                    }
                    Request::Menu(id, at) => {
                        if let Some(menu) = &target.menu {
                            target.focus(w, cx);
                            menu(id, at, w, cx);
                        }
                    }
                },
            ))
        };
        #[cfg(not(any(target_os = "windows", target_os = "macos", gpui_accesskit)))]
        let _ = self.label;
        let command = view.clone();
        let table = table
            .when(enabled, |el| {
                el.on_action(move |_: &EditTablePosition, w, cx| {
                    if !command.open_position(w, cx) {
                        cx.propagate();
                    }
                })
            })
            .on_key_down({
                let view = view.clone();
                move |e, w, cx| view.key(e, w, cx)
            });
        if let Some(edit) = editor {
            div()
                .relative()
                .flex_none()
                .w(self.width)
                .h(self.height)
                .child(table)
                .child(edit.overlay(view, cx))
                .into_any_element()
        } else {
            table.into_any_element()
        }
    }
}

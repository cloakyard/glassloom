//! Immutable table content and host-owned interaction state.
mod reorder;
use gpui::{AnyElement, App, IntoElement, Pixels, SharedString, Window, px};
pub(super) use reorder::GroupDrag;
pub use reorder::{GlassTableGroupMove, GlassTablePosition};
use std::{
    cell::RefCell,
    collections::{BTreeMap, BTreeSet, HashMap},
    rc::Rc,
    sync::Arc,
};

/// A column with a stable key independent of the displayed or translated title.
pub struct GlassTableColumn {
    pub(super) key: SharedString,
    pub(super) title: SharedString,
    pub(super) width: Pixels,
    pub(super) min: Pixels,
    max: Pixels,
    pub(super) sortable: bool,
    pub(super) trailing: bool,
}

impl GlassTableColumn {
    pub fn new(
        key: impl Into<SharedString>,
        title: impl Into<SharedString>,
        width: Pixels,
    ) -> Self {
        assert!(
            f32::from(width).is_finite() && width > px(0.),
            "invalid column width"
        );
        Self {
            key: key.into(),
            title: title.into(),
            width,
            min: px(48.).min(width),
            max: px(f32::MAX),
            sortable: true,
            trailing: false,
        }
    }

    pub fn min_width(mut self, min: Pixels) -> Self {
        assert!(
            min > px(0.) && min <= self.width,
            "minimum must fit the column"
        );
        self.min = min;
        self
    }
    /// Limit how much space the column may occupy during fitting and user edits.
    pub fn max_width(mut self, max: Pixels) -> Self {
        assert!(
            max >= self.width && f32::from(max).is_finite(),
            "maximum must fit the column"
        );
        self.max = max;
        self
    }

    pub fn sortable(mut self, enabled: bool) -> Self {
        self.sortable = enabled;
        self
    }
    pub fn trailing(mut self, trailing: bool) -> Self {
        self.trailing = trailing;
        self
    }
}

#[derive(PartialEq, Eq, PartialOrd, Ord)]
enum Value {
    Number(i64),
    Text(SharedString),
}

type Build = Rc<dyn Fn(bool, &mut Window, &mut App) -> AnyElement>;
pub(super) struct Cell {
    sort: Value,
    pub label: SharedString,
    pub build: Option<Build>,
}

/// One item. IDs must be unique even in branches that start closed.
pub struct GlassTableRow {
    pub(super) id: usize,
    pub(super) cells: BTreeMap<SharedString, Cell>,
    children: Vec<Self>,
}

impl GlassTableRow {
    pub fn new(id: usize) -> Self {
        Self {
            id,
            cells: BTreeMap::new(),
            children: Vec::new(),
        }
    }
    /// The stable identifier shared with selection, moves and disclosure.
    pub fn id(&self) -> usize {
        self.id
    }
    pub fn text(mut self, key: impl Into<SharedString>, text: impl Into<SharedString>) -> Self {
        let label = text.into();
        self.cells.insert(
            key.into(),
            Cell {
                sort: Value::Text(label.clone()),
                label,
                build: None,
            },
        );
        self
    }
    /// Sort as an integer even when the rendered values have different digit counts.
    pub fn number(mut self, key: impl Into<SharedString>, number: i64) -> Self {
        self.cells.insert(
            key.into(),
            Cell {
                sort: Value::Number(number),
                label: number.to_string().into(),
                build: None,
            },
        );
        self
    }
    /// The label supplies the sort key and accessible name. The builder only runs
    /// for visible cells and receives the active selection highlight.
    pub fn custom<E: IntoElement>(
        mut self,
        key: impl Into<SharedString>,
        label: impl Into<SharedString>,
        build: impl Fn(bool, &mut Window, &mut App) -> E + 'static,
    ) -> Self {
        let label = label.into();
        self.cells.insert(
            key.into(),
            Cell {
                sort: Value::Text(label.clone()),
                label,
                build: Some(Rc::new(move |active, w, cx| {
                    build(active, w, cx).into_any_element()
                })),
            },
        );
        self
    }
}

/// A parent is itself a selectable table row. Children can be nested branches.
pub struct GlassDisclosureTableRow(GlassTableRow);

impl GlassDisclosureTableRow {
    pub fn new(
        mut parent: GlassTableRow,
        children: impl IntoIterator<Item = GlassTableRow>,
    ) -> Self {
        parent.children.extend(children);
        Self(parent)
    }
}

impl From<GlassDisclosureTableRow> for GlassTableRow {
    fn from(row: GlassDisclosureTableRow) -> Self {
        row.0
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Default)]
struct Order {
    sort: Option<(SharedString, bool)>,
    expanded: Arc<BTreeSet<usize>>,
}

/// Retain this state in the host across redraws. All choices are keyed by
/// identity, so sorting or replacing the data does not select a different row.
#[derive(Clone, Debug, PartialEq)]
pub struct GlassTableState {
    order: Order,
    // The host, current interaction and before-edit snapshots can all be
    // alive during a drag. Share row sets until a writer changes membership.
    // Arc keeps GlassTableState transferable independently of the UI.
    selection: Arc<BTreeSet<usize>>,
    cursor: Option<usize>,
    anchor: Option<usize>,
    columns: Arc<ColumnPreferences>,
}

// The table, host and pending edits can share the same preferences. Row
// changes never affect fitted widths, even when selection or sort changes.
#[derive(Clone, Debug, Default, PartialEq)]
struct ColumnPreferences {
    widths: BTreeMap<SharedString, Pixels>,
    hidden: BTreeSet<SharedString>,
    // Empty follows the declaration. Include hidden keys to retain their slots.
    column_order: Vec<SharedString>,
}

// Widths are always finite. A shared Arc can compare by identity even
// when a table has hundreds of saved preferences.
impl Eq for ColumnPreferences {}

impl Default for GlassTableState {
    fn default() -> Self {
        // A new host and its first view both start with empty row sets and
        // column preferences. Share these until either records an edit.
        static EMPTY: std::sync::LazyLock<GlassTableState> =
            std::sync::LazyLock::new(|| GlassTableState {
                order: Order::default(),
                selection: Arc::default(),
                cursor: None,
                anchor: None,
                columns: Arc::default(),
            });
        EMPTY.clone()
    }
}

impl GlassTableState {
    pub(super) fn widths(&self) -> &BTreeMap<SharedString, Pixels> {
        &self.columns.widths
    }

    pub(super) fn widths_mut(&mut self) -> &mut BTreeMap<SharedString, Pixels> {
        &mut Arc::make_mut(&mut self.columns).widths
    }

    pub fn selection(&self) -> &BTreeSet<usize> {
        &self.selection
    }
    #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
    pub(super) fn selection_snapshot(&self) -> Arc<BTreeSet<usize>> {
        self.selection.clone()
    }
    pub(super) fn same_selection(&self, other: &Self) -> bool {
        // Keep the shared allocation fast path even during row-drag checks.
        // Independently restored snapshots still compare by value.
        self.selection == other.selection
    }
    pub fn current(&self) -> Option<usize> {
        self.cursor
    }
    pub fn select(&mut self, id: Option<usize>) {
        if self.selection.len() != usize::from(id.is_some())
            || self.selection.first().copied() != id
        {
            self.selection = Arc::new(id.into_iter().collect());
        }
        self.anchor = id;
        self.cursor = id;
    }
    pub fn is_expanded(&self, id: usize) -> bool {
        self.order.expanded.contains(&id)
    }
    /// The column key and whether the order is descending.
    pub fn sort(&self) -> Option<(&str, bool)> {
        self.order
            .sort
            .as_ref()
            .map(|(key, descending)| (key.as_ref(), *descending))
    }
    pub fn sort_by(&mut self, key: impl Into<SharedString>, descending: bool) {
        self.order.sort = Some((key.into(), descending));
    }
    pub fn clear_sort(&mut self) {
        self.order.sort = None;
    }
    pub fn set_column_visible(&mut self, key: impl Into<SharedString>, visible: bool) {
        let key = key.into();
        if visible {
            Arc::make_mut(&mut self.columns).hidden.remove(&key);
        } else {
            Arc::make_mut(&mut self.columns).hidden.insert(key);
        }
    }
    pub fn column_visible(&self, key: &str) -> bool {
        !self.columns.hidden.contains(key)
    }
    pub fn set_width(&mut self, key: impl Into<SharedString>, width: Pixels) {
        assert!(
            width > px(0.) && f32::from(width).is_finite(),
            "invalid column width"
        );
        self.widths_mut().insert(key.into(), width);
    }
    /// Preferred width after a user resize, before fitting to the current window.
    pub fn width(&self, key: &str) -> Option<Pixels> {
        self.widths().get(key).copied()
    }
    /// Return to schema order without changing visibility or preferred widths.
    pub fn reset_column_order(&mut self) {
        Arc::make_mut(&mut self.columns).column_order.clear();
    }

    pub fn reset_widths(&mut self) {
        self.widths_mut().clear();
    }
}

pub(super) struct Item {
    pub row: GlassTableRow,
    pub depth: usize,
    pub parent: Option<usize>,
    pub branch: bool,
}

#[derive(Clone)]
struct Projection {
    order: Order,
    ids: Rc<Vec<usize>>,
}

/// A cheap-to-clone snapshot. Retain it until the content changes. Sorting and
/// flattening happen once per sort or disclosure change, never on wheel events.
#[derive(Clone)]
pub struct GlassTableData(Rc<Source>);

/// How a host command or input gesture changes a table's selection.
/// See [`GlassTableData::select_row`].
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassTableSelection {
    /// Select only this row.
    Replace,
    /// Include this row without clearing other selections.
    Add,
    /// Exclude this row without clearing other selections.
    Remove,
    /// Switch this row's membership, as with Command-click or Control-click.
    Toggle,
    /// Select the range from the anchor to this row, inclusive.
    Range,
    /// Include the range without clearing other selections.
    AddRange,
}

/// Which adjacent sibling to pass when reordering one table row.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassTableMoveDirection {
    Up,
    Down,
}

/// Insert one row (including its subtree) before a sibling. A missing
/// `before` appends to the group, and a missing `parent` means the root.
/// The request contains stable IDs, never viewport indices.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct GlassTableMove {
    pub row: usize,
    pub parent: Option<usize>,
    pub before: Option<usize>,
}

// Moving rows never changes their parent, so only the order needs to
// change when a sibling group is rearranged.
#[derive(Clone)]
struct Siblings {
    ids: Rc<Vec<usize>>,
    has_branches: bool,
}

type Groups = BTreeMap<Option<usize>, Siblings>;

// Keep one index per endpoint, independent of table length.
// IDs are unique within a source. Always check the current slice before
// trusting a hint: another view can use the same source in a different order.
#[derive(Clone, Default)]
struct PositionHint(std::cell::Cell<usize>);

impl PositionHint {
    fn remember(&self, index: usize) {
        self.0.set(index);
    }

    fn find(&self, ids: &[usize], id: usize) -> Option<usize> {
        let index = self.0.get();
        if ids.get(index) == Some(&id) {
            return Some(index);
        }
        let index = ids.iter().position(|&row| row == id)?;
        self.remember(index);
        Some(index)
    }
}

#[derive(Clone)]
struct FittedColumns {
    preferences: Arc<ColumnPreferences>,
    width: Pixels,
    slots: Rc<Vec<Slot>>,
}

#[derive(Clone)]
struct Source {
    columns: Rc<Vec<GlassTableColumn>>,
    items: Rc<HashMap<usize, Item>>,
    groups: Groups,
    projection: RefCell<Option<Projection>>,
    fitted: RefCell<Option<FittedColumns>>,
    cursor_hint: PositionHint,
    anchor_hint: PositionHint,
}

impl GlassTableData {
    pub fn new(
        columns: impl IntoIterator<Item = GlassTableColumn>,
        rows: impl IntoIterator<Item = GlassTableRow>,
    ) -> Self {
        let columns: Vec<_> = columns.into_iter().collect();
        let mut keys = BTreeSet::new();
        assert!(!columns.is_empty(), "a table needs a column");
        for column in &columns {
            assert!(
                keys.insert(column.key.clone()),
                "duplicate table column {}",
                column.key
            );
        }
        fn collect(
            items: &mut HashMap<usize, Item>,
            groups: &mut Groups,
            rows: impl IntoIterator<Item = GlassTableRow>,
            parent: Option<usize>,
            depth: usize,
        ) {
            let mut has_branches = false;
            let ids = rows
                .into_iter()
                .map(|mut row| {
                    let id = row.id;
                    let branch = !row.children.is_empty();
                    if branch {
                        has_branches = true;
                        collect(
                            items,
                            groups,
                            std::mem::take(&mut row.children),
                            Some(id),
                            depth + 1,
                        );
                    }
                    assert!(
                        items
                            .insert(
                                id,
                                Item {
                                    row,
                                    depth,
                                    parent,
                                    branch
                                }
                            )
                            .is_none(),
                        "duplicate table row {id}"
                    );
                    id
                })
                .collect();
            groups.insert(
                parent,
                Siblings {
                    ids: Rc::new(ids),
                    has_branches,
                },
            );
        }
        let mut items = HashMap::new();
        let mut groups = Groups::new();
        collect(&mut items, &mut groups, rows, None, 0);
        Self(Rc::new(Source {
            columns: Rc::new(columns),
            items: Rc::new(items),
            groups,
            projection: RefCell::new(None),
            fitted: RefCell::new(None),
            cursor_hint: PositionHint::default(),
            anchor_hint: PositionHint::default(),
        }))
    }

    /// Move this row and its descendants to the beginning of its sibling group.
    /// Clear the active sort on the host to display the manual order.
    pub fn move_to_start(&mut self, row: usize) -> bool {
        let Some(item) = self.0.items.get(&row) else {
            return false;
        };
        let parent = item.parent;
        self.move_row(GlassTableMove {
            row,
            parent,
            before: self.0.groups[&parent].ids.first().copied(),
        })
    }

    /// Apply a request from `GlassTable::on_move` to this snapshot. Returns
    /// false for a stale ID, a different parent or a move with no effect.
    /// Other snapshots retain their original order and share all cell builders.
    pub fn move_row(&mut self, request: GlassTableMove) -> bool {
        let Some(group) = self.0.groups.get(&request.parent) else {
            return false;
        };
        let Some(start) = group.ids.iter().position(|&id| id == request.row) else {
            return false;
        };
        self.move_block(request.parent, start, 1, request.before)
    }

    /// Build the same request as Alt-Up or Alt-Down for a host menu or button.
    /// Sorted tables, unknown rows and moves beyond the sibling group return
    /// None. Resolve the request again at activation if the data can change.
    pub fn adjacent_move(
        &self,
        state: &GlassTableState,
        row: usize,
        direction: GlassTableMoveDirection,
    ) -> Option<GlassTableMove> {
        if state.sort().is_some() {
            return None;
        }
        let parent = self.0.items.get(&row)?.parent;
        let group = &self.0.groups[&parent].ids;
        let index = group.iter().position(|&id| id == row)?;
        let before = match direction {
            GlassTableMoveDirection::Up => Some(group[index.checked_sub(1)?]),
            GlassTableMoveDirection::Down if index + 1 < group.len() => {
                group.get(index + 2).copied()
            }
            GlassTableMoveDirection::Down => return None,
        };
        Some(GlassTableMove {
            row,
            parent,
            before,
        })
    }

    pub(super) fn same_snapshot(&self, other: &Self) -> bool {
        Rc::ptr_eq(&self.0, &other.0)
    }

    pub(super) fn has_siblings(&self, id: usize) -> bool {
        self.0.groups[&self.item(id).parent].ids.len() > 1
    }

    pub(super) fn item(&self, id: usize) -> &Item {
        &self.0.items[&id]
    }
    pub(super) fn columns(&self) -> &[GlassTableColumn] {
        &self.0.columns
    }

    /// IDs in display order, including rows below the viewport. Sorting is
    /// stable within each sibling group. Missing cells always come last.
    pub fn visible_rows(&self, state: &GlassTableState) -> Rc<Vec<usize>> {
        let mut cache = self.0.projection.borrow_mut();
        if let Some(old) = &*cache
            && old.order == state.order
        {
            return old.ids.clone();
        }
        let sort = state
            .order
            .sort
            .as_ref()
            .filter(|(key, _)| self.columns().iter().any(|c| c.key == *key && c.sortable));
        fn visit(
            data: &GlassTableData,
            state: &GlassTableState,
            sort: Option<&(SharedString, bool)>,
            group: &Siblings,
            ids: &mut Vec<usize>,
        ) {
            let siblings = group.ids.as_slice();
            let descend = group.has_branches && !state.order.expanded.is_empty();
            if !descend && sort.is_none() {
                ids.extend_from_slice(siblings);
                return;
            }
            let mut append = |id| {
                ids.push(id);
                if descend
                    && state.is_expanded(id)
                    && let Some(children) = data.0.groups.get(&Some(id))
                {
                    visit(data, state, sort, children, ids);
                }
            };
            if let Some((key, desc)) = sort
                && siblings.len() > 1
            {
                // Resolve each cell once. A comparator that looks up both
                // IDs repeatedly probes the row hash and column tree.
                let mut keyed: Vec<_> = siblings
                    .iter()
                    .map(|&id| (id, data.item(id).row.cells.get(key).map(|c| &c.sort)))
                    .collect();
                keyed.sort_by(|(_, a), (_, b)| match (a, b) {
                    (Some(a), Some(b)) if *desc => b.cmp(a),
                    (Some(a), Some(b)) => a.cmp(b),
                    (a, b) => b.is_some().cmp(&a.is_some()),
                });
                for (id, _) in keyed {
                    append(id);
                }
            } else {
                for &id in siblings {
                    append(id);
                }
            }
        }
        let roots = &self.0.groups[&None];
        let ids = if sort.is_none() && (state.order.expanded.is_empty() || !roots.has_branches) {
            // The manual, collapsed projection already exists in the source.
            roots.ids.clone()
        } else {
            let mut ids = Vec::with_capacity(roots.ids.len());
            visit(self, state, sort, roots, &mut ids);
            Rc::new(ids)
        };
        *cache = Some(Projection {
            order: state.order.clone(),
            ids: ids.clone(),
        });
        ids
    }

    /// Apply a selection command by stable ID in the current display order.
    /// Returns false without changing state for missing or collapsed-away
    /// targets. Rows scrolled out of the viewport are still valid targets.
    ///
    /// A single-row action sets both the cursor and the range anchor. Ranges
    /// move only the cursor. If the anchor is hidden or missing, the target
    /// starts a new range. Use [`GlassTableState::select`] to clear selection.
    pub fn select_row(
        &self,
        state: &mut GlassTableState,
        id: usize,
        action: GlassTableSelection,
    ) -> bool {
        use GlassTableSelection::*;

        // Validate a delayed command against the current hierarchy without
        // walking a virtualized table for every ordinary click.
        let Some(item) = self.0.items.get(&id) else {
            return false;
        };
        let mut parent = item.parent;
        while let Some(branch) = parent {
            if !state.is_expanded(branch) {
                return false;
            }
            parent = self.item(branch).parent;
        }

        match action {
            Replace => state.select(Some(id)),
            Add | Remove | Toggle => {
                let selected = state.selection.contains(&id);
                if selected && action != Add {
                    Arc::make_mut(&mut state.selection).remove(&id);
                } else if !selected && action != Remove {
                    Arc::make_mut(&mut state.selection).insert(id);
                }
                state.anchor = Some(id);
                state.cursor = Some(id);
            }
            Range | AddRange => {
                let ids = self.visible_rows(state);
                let Some(end) = self.0.cursor_hint.find(&ids, id) else {
                    return false;
                };
                let start = state
                    .anchor
                    .and_then(|anchor| self.0.anchor_hint.find(&ids, anchor));
                if start.is_none() {
                    state.anchor = Some(id);
                }
                let start = start.unwrap_or(end);
                let range = &ids[start.min(end)..=start.max(end)];
                if action == Range {
                    // Replacing a range must not copy the old one just to clear it.
                    state.selection = Arc::new(range.iter().copied().collect());
                } else {
                    Arc::make_mut(&mut state.selection).extend(range);
                }
                state.cursor = Some(id);
            }
        }
        true
    }

    /// Remove stale row identities after replacing a data set. Rows in closed
    /// branches still exist and keep both selection and expansion.
    pub fn reconcile(&self, state: &mut GlassTableState) {
        if !state.columns.column_order.is_empty() {
            Arc::make_mut(&mut state.columns).column_order = self.column_order(state);
        }
        fn retain(ids: &mut Arc<BTreeSet<usize>>, valid: impl Fn(&usize) -> bool) {
            if let Some(ids) = Arc::get_mut(ids) {
                ids.retain(valid);
            } else if !ids.iter().all(&valid) {
                *ids = Arc::new(ids.iter().filter(|id| valid(id)).copied().collect());
            }
        }
        retain(&mut state.selection, |id| self.0.items.contains_key(id));
        retain(&mut state.order.expanded, |id| {
            self.0.items.get(id).is_some_and(|i| i.branch)
        });
        if state
            .cursor
            .is_some_and(|id| !self.0.items.contains_key(&id))
        {
            state.cursor = state.selection.first().copied();
        }
        if state
            .anchor
            .is_some_and(|id| !self.0.items.contains_key(&id))
        {
            state.anchor = state.cursor;
        }
    }

    /// Resolve the keyboard cursor for presentation without disturbing an
    /// offscreen selection. When a branch is closed, the outermost closed
    /// ancestor is the visible cursor until the branch is opened again.
    pub fn visible_current(&self, state: &GlassTableState) -> Option<usize> {
        let mut current = state.current()?;
        let mut item = self.0.items.get(&current)?;
        while let Some(parent) = item.parent {
            if !state.is_expanded(parent) {
                current = parent;
            }
            item = self.item(parent);
        }
        Some(current)
    }

    /// Reconcile a host deletion and continue at a surviving row. Use this
    /// on the replacement data before dropping the previous snapshot.
    ///
    /// A surviving selection takes priority. When the last selected row
    /// disappears, prefer its next sibling in the previous display order,
    /// then its previous sibling, then its parent. Removing a whole subtree
    /// applies the same rule at the top of that subtree. A hidden selection
    /// never transfers to an unrelated branch. For other data changes use
    /// [`Self::reconcile`] to avoid selecting a new row.
    pub fn reconcile_after_removal(&self, previous: &Self, state: &mut GlassTableState) {
        let removed = state
            .current()
            .filter(|id| state.selection.contains(id) && !self.0.items.contains_key(id));
        // Keep the old projection alive through reconciliation. Its sort,
        // expansion and ids are needed only when a selected row disappeared.
        let order = removed.map(|_| previous.visible_rows(state));
        self.reconcile(state);
        let (Some(mut id), Some(order)) = (removed, order) else {
            return;
        };
        if !state.selection.is_empty() {
            return;
        }
        while let Some(parent) = previous.0.items.get(&id).and_then(|item| item.parent)
            && !self.0.items.contains_key(&parent)
        {
            id = parent;
        }
        let Some(index) = previous.0.cursor_hint.find(&order, id) else {
            return;
        };
        let parent = previous.item(id).parent;
        let depth = previous.item(id).depth;
        let within_branch = |row: &&usize| previous.item(**row).depth >= depth;
        let sibling = |row: &&usize| {
            previous.item(**row).parent == parent
                && self
                    .0
                    .items
                    .get(*row)
                    .is_some_and(|item| item.parent == parent)
        };
        let target = order[index + 1..]
            .iter()
            .take_while(within_branch)
            .find(sibling)
            .or_else(|| {
                order[..index]
                    .iter()
                    .rev()
                    .take_while(within_branch)
                    .find(sibling)
            })
            .copied()
            .or(parent);
        state.select(target);
    }

    /// Resolve the full display order for persistence, including hidden keys.
    pub fn column_order(&self, state: &GlassTableState) -> Vec<SharedString> {
        self.ordered_keys(&state.columns.column_order)
    }

    /// Load saved keys from a previous session. Ignore stale and repeated keys
    /// and append new columns in their declaration order.
    pub fn restore_column_order(
        &self,
        state: &mut GlassTableState,
        keys: impl IntoIterator<Item = impl AsRef<str>>,
    ) {
        Arc::make_mut(&mut state.columns).column_order = self.ordered_keys(keys);
    }

    fn ordered_keys(&self, keys: impl IntoIterator<Item = impl AsRef<str>>) -> Vec<SharedString> {
        let mut remaining: HashMap<_, _> = self
            .columns()
            .iter()
            .map(|c| (c.key.as_ref(), &c.key))
            .collect();
        let mut order = Vec::with_capacity(remaining.len());
        for key in keys {
            if let Some(key) = remaining.remove(key.as_ref()) {
                order.push(key.clone());
            }
        }
        order.extend(
            self.columns()
                .iter()
                .filter(|c| remaining.contains_key(c.key.as_ref()))
                .map(|c| c.key.clone()),
        );
        order
    }

    /// Move a column to its final one-based visible position. Hidden columns
    /// keep their slots. Reject unknown, hidden, unchanged or out-of-range moves.
    pub fn move_column(&self, state: &mut GlassTableState, key: &str, position: usize) -> bool {
        let mut order = self.column_order(state);
        let visible: Vec<_> = order
            .iter()
            .enumerate()
            .filter_map(|(i, k)| state.column_visible(k).then_some(i))
            .collect();
        let Some(to) = position.checked_sub(1).filter(|&i| i < visible.len()) else {
            return false;
        };
        let Some(from) = visible.iter().position(|&i| order[i].as_ref() == key) else {
            return false;
        };
        if from == to {
            return false;
        }
        let mut at = from;
        while at != to {
            let next = if at < to { at + 1 } else { at - 1 };
            order.swap(visible[at], visible[next]);
            at = next;
        }
        Arc::make_mut(&mut state.columns).column_order = order;
        true
    }

    fn divider(
        &self,
        state: &GlassTableState,
        key: &str,
        table_width: Pixels,
    ) -> Option<(Rc<Vec<Slot>>, usize)> {
        let inner = table_width - px(super::LEFT + super::RIGHT);
        if inner <= px(0.) || !f32::from(inner).is_finite() {
            return None;
        }
        let slots = self.fitted_columns(state, inner);
        let at = slots
            .iter()
            .position(|s| self.columns()[s.index].key.as_ref() == key)?;
        (at + 1 < slots.len()).then_some((slots, at))
    }

    /// Fitted width and achievable limits for the divider after `key`.
    /// Pass the full width supplied to [super::GlassTable::size]. The last
    /// visible column, hidden columns and unknown keys have no divider.
    pub fn column_width_range(
        &self,
        state: &GlassTableState,
        key: &str,
        table_width: Pixels,
    ) -> Option<GlassTableWidthRange> {
        let (slots, at) = self.divider(state, key, table_width)?;
        Slot::width_range(&slots, at)
    }

    /// Set an exact width through the same divider as a drag. The remaining
    /// visible columns absorb the difference from the trailing edge. Return
    /// false without changing preferences for an unavailable or unchanged width.
    pub fn resize_column(
        &self,
        state: &mut GlassTableState,
        key: &str,
        width: Pixels,
        table_width: Pixels,
    ) -> bool {
        let Some((slots, at)) = self.divider(state, key, table_width) else {
            return false;
        };
        state.resize_exact(self, &slots, at, width)
    }

    /// Show or hide a column in a live table. Give the other visible columns
    /// equal shares of the change, redistributing any overflow at their limits.
    /// Pass the full width supplied to `GlassTable::size`. Returns false for
    /// an unknown key or if hiding the last visible column would empty the table.
    pub fn toggle_column(
        &self,
        state: &mut GlassTableState,
        key: &str,
        table_width: Pixels,
    ) -> bool {
        self.toggle_column_at_scale(state, key, table_width, 1.)
    }

    /// Like [`Self::toggle_column`], but divide spare width in device pixels.
    /// Pass `window.scale_factor()` to keep half-point dividers on a 2× screen.
    /// The table width and saved preferences stay in logical pixels.
    pub fn toggle_column_at_scale(
        &self,
        state: &mut GlassTableState,
        key: &str,
        table_width: Pixels,
        scale: f32,
    ) -> bool {
        if !scale.is_finite() || scale <= 0. {
            return false;
        }
        let Some(column) = self.columns().iter().find(|c| c.key.as_ref() == key) else {
            return false;
        };
        let mut slots = self.fit(state, table_width - px(super::LEFT + super::RIGHT));
        let visible = state.column_visible(key);
        if visible && slots.len() <= 1 {
            return false;
        }
        let delta = if visible {
            let i = slots
                .iter()
                .position(|s| self.columns()[s.index].key == column.key)
                .unwrap();
            let removed = slots.remove(i);
            state.set_width(column.key.clone(), removed.width);
            removed.width
        } else {
            -state
                .width(key)
                .unwrap_or(column.width)
                .clamp(column.min, column.max)
        };
        state.set_column_visible(column.key.clone(), !visible);
        distribute(&mut slots, delta, scale);
        for slot in slots {
            state.set_width(self.columns()[slot.index].key.clone(), slot.width);
        }
        true
    }

    // Keep one display layout per immutable schema. A drag preview owns its
    // changed slots separately. Never cache the preview as a committed layout.
    pub(super) fn fitted_columns(&self, state: &GlassTableState, width: Pixels) -> Rc<Vec<Slot>> {
        let mut cache = self.0.fitted.borrow_mut();
        if let Some(old) = &*cache
            && old.width == width
            && old.preferences == state.columns
        {
            return old.slots.clone();
        }
        let slots = Rc::new(self.fit(state, width));
        *cache = Some(FittedColumns {
            preferences: state.columns.clone(),
            width,
            slots: slots.clone(),
        });
        slots
    }

    pub(super) fn fit(&self, state: &GlassTableState, width: Pixels) -> Vec<Slot> {
        // Hidden preferences may refer to keys from a previous schema.
        let mut slots = Vec::with_capacity(
            self.columns()
                .len()
                .saturating_sub(state.columns.hidden.len()),
        );
        for (index, c) in self.columns().iter().enumerate() {
            if !state.column_visible(c.key.as_ref()) {
                continue;
            }
            slots.push(Slot {
                index,
                min: c.min,
                max: c.max,
                width: state
                    .width(c.key.as_ref())
                    .unwrap_or(c.width)
                    .clamp(c.min, c.max),
            });
        }
        let extra = slots.iter().fold(width, |left, slot| left - slot.width);
        // Fit before permuting. A move alone must not transfer spare width
        // from one key to another, even with no saved width preferences.
        absorb(&mut slots, extra);
        let order = &state.columns.column_order;
        // Compact tables need no rank map. With more columns, look up
        // each visible key once rather than twice per sort comparison.
        if order.is_empty() {
            return slots;
        }
        if order.len() <= 6 {
            slots.sort_by_key(|slot| {
                order
                    .iter()
                    .position(|k| k == &self.columns()[slot.index].key)
                    .unwrap_or(usize::MAX)
            });
        } else {
            let ranks: HashMap<_, _> = order.iter().enumerate().map(|(i, key)| (key, i)).collect();
            slots.sort_by_cached_key(|slot| {
                ranks
                    .get(&self.columns()[slot.index].key)
                    .copied()
                    .unwrap_or(usize::MAX)
            });
        }
        slots
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct Slot {
    pub index: usize,
    min: Pixels,
    max: Pixels,
    pub width: Pixels,
}

/// Inclusive limits in logical pixels for an on-screen column divider.
/// A fixed divider has equal `min`, `current` and `max`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct GlassTableWidthRange {
    pub min: Pixels,
    pub current: Pixels,
    pub max: Pixels,
}

impl GlassTableWidthRange {
    pub(super) fn accepts(self, width: Pixels) -> bool {
        width != self.current && (self.min..=self.max).contains(&width)
    }
}

impl Slot {
    pub(super) fn width_range(slots: &[Self], index: usize) -> Option<GlassTableWidthRange> {
        let slot = slots.get(index)?;
        let after = &slots[index + 1..];
        if after.is_empty() {
            return None;
        }
        // Cap each contribution at the source's own remaining travel.
        // The default maximum is f32::MAX, so summing maxima can overflow.
        let current = slot.width;
        let mut min = current;
        let mut max = current;
        for next in after {
            min = (min - (next.max - next.width)).max(slot.min);
            max = (max + (next.width - next.min)).min(slot.max);
        }
        Some(GlassTableWidthRange { min, current, max })
    }

    // Pointer edits, touch previews and touch commits share the same limits.
    pub(super) fn resized(start: &[Self], index: usize, delta: Pixels) -> Vec<Self> {
        let mut slots = start.to_vec();
        let delta = delta.clamp(
            slots[index].min - slots[index].width,
            slots[index].max - slots[index].width,
        );
        let remaining = absorb(&mut slots[index + 1..], -delta);
        slots[index].width += delta + remaining;
        slots
    }

    fn adjust(&mut self, requested: Pixels) -> Pixels {
        let applied = requested.clamp(self.min - self.width, self.max - self.width);
        self.width += applied;
        applied
    }
}

// Visibility changes share space among surviving columns. Give the first
// columns the odd device pixels and redistribute overflow at width limits.
fn distribute(slots: &mut [Slot], mut delta: Pixels, scale: f32) {
    let grow = delta > px(0.);
    let eligible = |s: &Slot| {
        if grow {
            s.width < s.max
        } else {
            s.width > s.min
        }
    };
    while delta != px(0.) {
        let mut count = slots.iter().filter(|s| eligible(s)).count();
        if count == 0 {
            break;
        }
        for slot in slots.iter_mut().filter(|s| eligible(s)) {
            let remaining = f32::from(delta);
            // The final slot takes the remainder, including any fraction
            // left by a logical width that falls between device pixels.
            let share = if count == 1 {
                remaining.abs()
            } else {
                ((remaining.abs() * scale / count as f32).ceil() / scale).min(remaining.abs())
            };
            delta -= slot.adjust(px(share.copysign(remaining)));
            count -= 1;
        }
    }
}

// AppKit gives spare width to the trailing column, then works backwards
// when a growing column would otherwise force a neighbor below its minimum.
fn absorb(slots: &mut [Slot], mut extra: Pixels) -> Pixels {
    for slot in slots.iter_mut().rev() {
        extra -= slot.adjust(extra);
        if extra == px(0.) {
            break;
        }
    }
    extra
}

impl GlassTableState {
    /// A hidden child stays selected. Keyboard navigation resumes at its
    /// closest visible ancestor without changing the user's sort order.
    pub fn set_expanded(&mut self, id: usize, open: bool) {
        if open == self.is_expanded(id) {
            return;
        }
        let expanded = Arc::make_mut(&mut self.order.expanded);
        if open {
            expanded.insert(id);
        } else {
            expanded.remove(&id);
        }
    }

    pub(super) fn resize_exact(
        &mut self,
        data: &GlassTableData,
        slots: &[Slot],
        index: usize,
        width: Pixels,
    ) -> bool {
        let Some(range) = Slot::width_range(slots, index) else {
            return false;
        };
        if !range.accepts(width) {
            return false;
        }
        self.resize(data, slots, index, width - range.current);
        true
    }

    pub(super) fn resize(
        &mut self,
        data: &GlassTableData,
        start: &[Slot],
        index: usize,
        delta: Pixels,
    ) {
        if index + 1 >= start.len() {
            return;
        }
        let slots = Slot::resized(start, index, delta);
        for slot in slots {
            self.set_width(data.columns()[slot.index].key.clone(), slot.width);
        }
    }

    pub(super) fn navigate(
        &mut self,
        data: &GlassTableData,
        ids: &[usize],
        key: &str,
        shift: bool,
        page: usize,
    ) -> Option<usize> {
        if ids.is_empty() {
            return None;
        }
        // Absolute navigation already knows the destination. A shifted
        // jump still resolves its anchor in select_row.
        let current = if matches!(key, "home" | "end") {
            None
        } else {
            data.visible_current(self).and_then(|id| {
                let index = data.0.cursor_hint.find(ids, id)?;
                if shift && self.anchor == Some(id) {
                    data.0.anchor_hint.remember(index);
                }
                Some(index)
            })
        };
        let last = ids.len() - 1;
        let next = match key {
            "up" | "pageup" => current.map_or(last, |i| {
                i.saturating_sub(if key == "up" { 1 } else { page })
            }),
            "down" | "pagedown" => current.map_or(0, |i| {
                i.saturating_add(if key == "down" { 1 } else { page })
                    .min(last)
            }),
            "home" => 0,
            "end" => last,
            "left" | "right" => {
                let i = current?;
                let id = ids[i];
                let item = data.item(id);
                if self.cursor != Some(id) {
                    i
                } else if item.branch && self.is_expanded(id) != (key == "right") {
                    self.set_expanded(id, key == "right");
                    return Some(i);
                } else if key == "left" {
                    let parent = item.parent?;
                    // A parent precedes its child. Search the local branch
                    // instead of scanning every row above the viewport.
                    ids[..i].iter().rposition(|&row| row == parent)?
                } else {
                    return None;
                }
            }
            _ => return None,
        };
        let action = if shift {
            GlassTableSelection::Range
        } else {
            GlassTableSelection::Replace
        };
        // The next key event, or the range below, asks for this same ID.
        data.0.cursor_hint.remember(next);
        data.select_row(self, ids[next], action);
        Some(next)
    }
}

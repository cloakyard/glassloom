//! Manual reordering uses stable sibling IDs, independently of the number
//! of open descendants or mounted rows between them.
use super::{GlassTableData, GlassTableMove, GlassTableMoveDirection, GlassTableState};
use std::{
    collections::{HashMap, HashSet},
    rc::Rc,
};

/// One atomic move. The table supplies IDs in manual order. A missing
/// parent denotes the root and a missing anchor appends to the group.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct GlassTableGroupMove {
    pub rows: Vec<usize>,
    pub parent: Option<usize>,
    pub before: Option<usize>,
}

impl From<GlassTableMove> for GlassTableGroupMove {
    fn from(request: GlassTableMove) -> Self {
        Self {
            rows: vec![request.row],
            parent: request.parent,
            before: request.before,
        }
    }
}

/// Valid one-based starting positions within one folder.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct GlassTablePosition {
    pub parent: Option<usize>,
    /// A scattered selection has no single starting position.
    pub current: Option<usize>,
    /// Last possible starting position, including room for every moved row.
    pub max_start: usize,
}

// Keep original indices only while preparing a request. Pointer tracking
// gets a compact map of selected IDs to the next unselected sibling.
struct Selection<'a> {
    siblings: &'a [usize],
    indices: Vec<usize>,
    range: GlassTablePosition,
}

impl Selection<'_> {
    fn rows(&self) -> Vec<usize> {
        self.indices.iter().map(|&i| self.siblings[i]).collect()
    }

    fn at(&self, position: usize) -> Option<GlassTableGroupMove> {
        if position == 0 || position > self.range.max_start || Some(position) == self.range.current
        {
            return None;
        }
        let mut index = position - 1;
        for &i in &self.indices {
            if i > index {
                break;
            }
            index += 1;
        }
        Some(GlassTableGroupMove {
            rows: self.rows(),
            parent: self.range.parent,
            before: self.siblings.get(index).copied(),
        })
    }
}

pub(in crate::table) struct GroupDrag {
    pub(in crate::table) rows: Vec<usize>,
    skip: HashMap<usize, Option<usize>>,
    contiguous: bool,
}

impl GroupDrag {
    /// The outer option rejects a no-op. The inner None is an append.
    pub(in crate::table) fn anchor(&self, before: Option<usize>) -> Option<Option<usize>> {
        let anchor = before.and_then(|id| self.skip.get(&id).copied().unwrap_or(Some(id)));
        if self.contiguous && self.skip[self.rows.last().unwrap()] == anchor {
            return None;
        }
        Some(anchor)
    }
}

impl GlassTableData {
    fn moving<'a>(&'a self, state: &GlassTableState) -> Option<Selection<'a>> {
        if state.sort().is_some() {
            return None;
        }
        let selected = state.selection();
        let parent = self.0.items.get(selected.first()?)?.parent;
        let mut ancestor = parent;
        while let Some(id) = ancestor {
            if !state.is_expanded(id) {
                return None;
            }
            ancestor = self.item(id).parent;
        }
        let siblings = &self.0.groups[&parent].ids;
        if selected.len() >= siblings.len() {
            return None;
        }
        let indices: Vec<_> = siblings
            .iter()
            .enumerate()
            .filter_map(|(i, id)| selected.contains(id).then_some(i))
            .collect();
        // Do not silently move the visible subset of a stale or mixed selection.
        if indices.len() != selected.len() {
            return None;
        }
        let first = indices[0];
        let contiguous = first + indices.len() == indices.last()? + 1;
        let range = GlassTablePosition {
            parent,
            current: contiguous.then_some(first + 1),
            max_start: siblings.len() - selected.len() + 1,
        };
        Some(Selection {
            siblings,
            indices,
            range,
        })
    }

    /// Range for an exact-position control. Unavailable while sorted, for
    /// hidden or mixed-parent rows, or when no other sibling remains.
    pub fn selection_position(&self, state: &GlassTableState) -> Option<GlassTablePosition> {
        Some(self.moving(state)?.range)
    }

    /// Gather the selection at a one-based position. The position refers
    /// to the first moved row in the final order, counting siblings only.
    pub fn selection_move_to(
        &self,
        state: &GlassTableState,
        position: usize,
    ) -> Option<GlassTableGroupMove> {
        self.moving(state)?.at(position)
    }

    /// Shift a contiguous selection one place, like Alt-Up or Alt-Down.
    /// Use [Self::selection_move_to] to gather a scattered selection.
    pub fn adjacent_selection_move(
        &self,
        state: &GlassTableState,
        direction: GlassTableMoveDirection,
    ) -> Option<GlassTableGroupMove> {
        let selection = self.moving(state)?;
        let current = selection.range.current?;
        selection.at(match direction {
            GlassTableMoveDirection::Up => current - 1,
            GlassTableMoveDirection::Down => current + 1,
        })
    }

    pub(in crate::table) fn group_drag(&self, state: &GlassTableState) -> Option<GroupDrag> {
        let selection = self.moving(state)?;
        let mut skip = HashMap::with_capacity(selection.indices.len());
        for &i in selection.indices.iter().rev() {
            let next = selection.siblings.get(i + 1).copied();
            let anchor = next.and_then(|id| skip.get(&id).copied()).unwrap_or(next);
            skip.insert(selection.siblings[i], anchor);
        }
        Some(GroupDrag {
            rows: selection.rows(),
            skip,
            contiguous: selection.range.current.is_some(),
        })
    }

    /// Apply one request from [crate::GlassTable::on_move_rows]. Keep
    /// source order, descendants, cell builders and other snapshots intact.
    /// Reject duplicate or missing IDs, cross-parent moves, an anchor in the
    /// selection and no-ops without modifying the projection cache.
    pub fn move_rows(&mut self, request: GlassTableGroupMove) -> bool {
        let GlassTableGroupMove {
            rows,
            parent,
            before,
        } = request;
        if let [row] = rows.as_slice() {
            return self.move_row(GlassTableMove {
                row: *row,
                parent,
                before,
            });
        }
        let Some(group) = self.0.groups.get(&parent) else {
            return false;
        };
        let siblings = &group.ids;
        if rows.is_empty() || rows.len() >= siblings.len() {
            return false;
        }
        let selected: HashSet<_> = rows.iter().copied().collect();
        if selected.len() != rows.len() || before.is_some_and(|id| selected.contains(&id)) {
            return false;
        }
        let mut moving = Vec::with_capacity(rows.len());
        let mut remaining = Vec::with_capacity(siblings.len());
        for &id in siblings.iter() {
            if selected.contains(&id) {
                moving.push(id);
            } else {
                remaining.push(id);
            }
        }
        if moving.len() != rows.len() {
            return false;
        }
        let index = match before {
            Some(id) => {
                let Some(i) = remaining.iter().position(|&r| r == id) else {
                    return false;
                };
                i
            }
            None => remaining.len(),
        };
        if siblings[index..index + moving.len()] == moving {
            return false;
        }
        remaining.splice(index..index, moving);
        let source = Rc::make_mut(&mut self.0);
        source.groups.get_mut(&parent).unwrap().ids = Rc::new(remaining);
        source.projection.get_mut().take();
        true
    }
}

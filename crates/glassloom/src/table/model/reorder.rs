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
        let first_id = selected.first()?;
        let parent = self.0.items.get(first_id)?.parent;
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
        // The lowest selected ID can be anywhere in a Shift selection.
        // Find it by equality, then test only its neighbors. Sibling IDs
        // are unique, so a run of the requested length proves membership.
        let pivot = siblings.iter().position(|id| id == first_id)?;
        let mut start = pivot;
        while start > 0
            && pivot + 1 - start < selected.len()
            && selected.contains(&siblings[start - 1])
        {
            start -= 1;
        }
        let end = start + selected.len();
        let indices: Vec<_> = if end <= siblings.len()
            && siblings[pivot + 1..end]
                .iter()
                .all(|id| selected.contains(id))
        {
            (start..end).collect()
        } else {
            siblings
                .iter()
                .enumerate()
                .filter_map(|(i, id)| selected.contains(id).then_some(i))
                .take(selected.len())
                .collect()
        };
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

    // Move a validated contiguous run, preserving both internal row order
    // and snapshots held by another view. Resolve the anchor before writing.
    pub(super) fn move_block(
        &mut self,
        parent: Option<usize>,
        start: usize,
        len: usize,
        before: Option<usize>,
    ) -> bool {
        let siblings = &self.0.groups[&parent].ids;
        let end = start + len;
        // Alt-Up inserts before the previous sibling. Alt-Down skips
        // the next sibling. Check both against the current snapshot.
        let boundary = match before {
            None => siblings.len(),
            Some(id) if start > 0 && siblings[start - 1] == id => start - 1,
            Some(id) if siblings.get(end + 1) == Some(&id) => end + 1,
            Some(target) => {
                let Some(i) = siblings.iter().position(|&id| id == target) else {
                    return false;
                };
                i
            }
        };
        // Anchoring inside the block is invalid. The next gap is a no-op.
        if (start..=end).contains(&boundary) {
            return false;
        }
        let source = Rc::make_mut(&mut self.0);
        // Release our cached root order before checking for other owners.
        source.projection.get_mut().take();
        let ids = Rc::make_mut(&mut source.groups.get_mut(&parent).unwrap().ids);
        if boundary < start {
            ids[boundary..end].rotate_right(len);
        } else {
            ids[start..boundary].rotate_left(len);
        }
        true
    }

    /// Apply one request from [crate::GlassTable::on_move_rows]. Keep
    /// source order, descendants, cell builders and other snapshots intact.
    /// Reject duplicate or missing IDs, cross-parent moves, an anchor in the
    /// selection and no-ops without modifying the projection cache.
    pub fn move_rows(&mut self, request: GlassTableGroupMove) -> bool {
        let GlassTableGroupMove {
            mut rows,
            parent,
            before,
        } = request;
        let Some(group) = self.0.groups.get(&parent) else {
            return false;
        };
        let siblings = &group.ids;
        if rows.is_empty() || rows.len() >= siblings.len() {
            return false;
        }
        let Some(start) = siblings.iter().position(|&id| id == rows[0]) else {
            return false;
        };
        if siblings[start..].starts_with(&rows) {
            return self.move_block(parent, start, rows.len(), before);
        }
        // A request from the table lists IDs in sibling order, even
        // when gathering a scattered selection. Scan the two lists once.
        let mut remaining = Vec::with_capacity(siblings.len());
        remaining.extend_from_slice(&siblings[..start]);
        let mut rest = &siblings[start + 1..];
        let ordered = rows[1..].iter().all(|row| {
            let Some(i) = rest.iter().position(|id| id == row) else {
                return false;
            };
            remaining.extend_from_slice(&rest[..i]);
            rest = &rest[i + 1..];
            true
        });
        if ordered {
            remaining.extend_from_slice(rest);
        } else {
            // A caller can supply IDs in any order. Reject duplicates,
            // then reconstruct the original manual order from the source.
            let selected: HashSet<_> = rows.iter().copied().collect();
            if selected.len() != rows.len() {
                return false;
            }
            rows.clear();
            remaining.clear();
            for &id in siblings.iter() {
                if selected.contains(&id) {
                    rows.push(id);
                } else {
                    remaining.push(id);
                }
            }
            if rows.len() != selected.len() {
                return false;
            }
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
        if siblings[index..index + rows.len()] == rows {
            return false;
        }
        remaining.splice(index..index, rows);
        let source = Rc::make_mut(&mut self.0);
        source.groups.get_mut(&parent).unwrap().ids = Rc::new(remaining);
        source.projection.get_mut().take();
        true
    }
}

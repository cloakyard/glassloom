//! Plain fields only. AT-SPI addresses Unicode scalars, the GPUI input
//! handler uses UTF-16, and the editor stores UTF-8 byte offsets.
use super::Editor;
use gpui::{
    AccessibleAction, App, StatefulInteractiveElement,
    accesskit::{ActionData, Node, NodeId, Role, TextDirection, TextPosition, TextSelection},
};
use std::{cell::RefCell, rc::Rc};
use unicode_segmentation::UnicodeSegmentation;

// Each word start within an AccessKit run must fit in a u8.
const RUN: usize = 255;
impl Editor {
    pub(super) fn run_position(offset: usize) -> (usize, usize) {
        let run = offset.saturating_sub(1) / RUN;
        (run, offset - run * RUN)
    }

    pub(crate) fn accessible<E: StatefulInteractiveElement>(
        &self,
        element: E,
        mut select: impl FnMut(&str, usize, usize, &mut App) + 'static,
    ) -> E {
        let text: gpui::SharedString = self.text.clone().into();
        let bounds: Rc<[usize]> = text
            .char_indices()
            .map(|(byte, _)| byte)
            .chain(std::iter::once(text.len()))
            .collect();
        let anchor = bounds.partition_point(|&b| b < self.anchor);
        let head = bounds.partition_point(|&b| b < self.head);
        let ids = Rc::new(RefCell::new(Vec::<NodeId>::new()));
        let run_ids = ids.clone();
        let value = text.clone();
        let offsets = bounds.clone();
        element
            .aria_value(text.clone())
            .a11y_synthetic_children(move |tree| {
                let len = offsets.len() - 1;
                let count = len.div_ceil(RUN).max(1);
                let mut ids = run_ids.borrow_mut();
                ids.extend((0..count).map(|i| tree.synthetic_node_id(i)));
                let mut words = value.unicode_word_indices().map(|(i, _)| i).peekable();
                for i in 0..count {
                    let start = i * RUN;
                    let end = (start + RUN).min(len);
                    let mut run = Node::new(Role::TextRun);
                    run.set_text_direction(TextDirection::LeftToRight);
                    run.set_value(&value[offsets[start]..offsets[end]]);
                    let mut lengths = Vec::with_capacity(end - start);
                    let mut starts = Vec::new();
                    for j in start..end {
                        lengths.push((offsets[j + 1] - offsets[j]) as u8);
                        if words.next_if_eq(&offsets[j]).is_some() {
                            starts.push((j - start) as u8);
                        }
                    }
                    run.set_character_lengths(lengths);
                    run.set_word_starts(starts);
                    if i > 0 {
                        run.set_previous_on_line(ids[i - 1]);
                    }
                    if i + 1 < count {
                        run.set_next_on_line(ids[i + 1]);
                    }
                    tree.push_child(ids[i], run);
                }
                let pos = |offset| {
                    let (index, character_index) = Self::run_position(offset);
                    TextPosition {
                        node: ids[index],
                        character_index,
                    }
                };
                tree.parent_node().set_text_selection(TextSelection {
                    anchor: pos(anchor),
                    focus: pos(head),
                });
            })
            .on_a11y_action(AccessibleAction::SetTextSelection, move |data, _, cx| {
                let Some(ActionData::SetTextSelection(range)) = data else {
                    return;
                };
                let byte = |p: &TextPosition| {
                    let run = ids.borrow().iter().position(|&id| id == p.node)?;
                    if p.character_index > RUN {
                        return None;
                    }
                    bounds.get(run * RUN + p.character_index).copied()
                };
                if let (Some(a), Some(h)) = (byte(&range.anchor), byte(&range.focus)) {
                    select(&text, a, h, cx);
                }
            })
    }

    pub(crate) fn apply_selection(&mut self, text: &str, anchor: usize, head: usize) -> bool {
        if self.marked.is_some() || text != self.text {
            return false;
        }
        self.break_group();
        self.anchor = anchor;
        self.head = head;
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn empty_and_full_runs_have_valid_endpoints() {
        for (n, expected) in [
            (0, (0, 0)),
            (RUN, (0, RUN)),
            (RUN + 1, (1, 1)),
            (RUN * 2, (1, RUN)),
            (RUN * 2 + 1, (2, 1)),
        ] {
            assert_eq!(Editor::run_position(n), expected);
        }
    }

    #[test]
    fn stale_selection_and_composing_text_are_left_alone() {
        let mut e = Editor::default();
        e.replace(None, "猫🌊", false, None);
        assert!(!e.apply_selection("old", 1, 2));
        assert!(e.apply_selection("猫🌊", 7, 3));
        assert_eq!(e.units(e.selection()), 1..3);
        e.replace(None, "え", true, None);
        assert!(!e.apply_selection("猫え", 0, 3));
        assert_eq!(e.marked, Some(3..6));
    }
}

//! Plain fields only. AT-SPI addresses Unicode scalars, the GPUI input
//! handler uses UTF-16, and the editor stores UTF-8 byte offsets.
use super::{Editor, text_units::TextUnits};
use gpui::{
    AccessibleAction, App, StatefulInteractiveElement,
    accesskit::{ActionData, Node, NodeId, Role, TextDirection, TextPosition, TextSelection},
};
use std::{cell::RefCell, rc::Rc};
use unicode_segmentation::UnicodeSegmentation;

impl Editor {
    pub(crate) fn accessible<E: StatefulInteractiveElement>(
        &self,
        element: E,
        mut select: impl FnMut(&str, usize, usize, &mut App) + 'static,
    ) -> E {
        let text: gpui::SharedString = self.text.clone().into();
        let units = Rc::new(TextUnits::scalars(&text));
        let trailing = self.trailing_edge().is_some();
        let anchor = units.position(
            self.anchor,
            self.anchor > self.head || (self.anchor == self.head && trailing),
        );
        let head = units.position(self.head, trailing);
        let ids = Rc::new(RefCell::new(Vec::<NodeId>::new()));
        let run_ids = ids.clone();
        let value = text.clone();
        let layout = units.clone();
        element
            .aria_value(text.clone())
            .a11y_synthetic_children(move |tree| {
                let offsets = &layout.offsets;
                let count = layout.runs.len();
                let mut ids = run_ids.borrow_mut();
                ids.clear();
                ids.extend((0..count).map(|i| tree.synthetic_node_id(i)));
                let mut words = value.unicode_word_indices().map(|(i, _)| i).peekable();
                for (i, part) in layout.runs.iter().enumerate() {
                    let (start, end) = (part.start, part.end);
                    let mut run = Node::new(Role::TextRun);
                    run.set_text_direction(if part.rtl {
                        TextDirection::RightToLeft
                    } else {
                        TextDirection::LeftToRight
                    });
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
                    if i > 0 && !layout.runs[i - 1].line_end {
                        run.set_previous_on_line(ids[i - 1]);
                    }
                    if !part.line_end {
                        run.set_next_on_line(ids[i + 1]);
                    }
                    tree.push_child(ids[i], run);
                }
                let pos = |(index, character_index): (usize, usize)| TextPosition {
                    node: ids[index],
                    character_index,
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
                    units.byte(run, p.character_index)
                };
                if let (Some(a), Some(h)) = (byte(&range.anchor), byte(&range.focus)) {
                    select(&text, a, h, cx);
                }
            })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn empty_and_full_runs_have_valid_endpoints() {
        const RUN: usize = 255;
        for (n, expected) in [
            (0, (0, 0)),
            (RUN, (0, RUN)),
            (RUN + 1, (1, 1)),
            (RUN * 2, (1, RUN)),
            (RUN * 2 + 1, (2, 1)),
        ] {
            assert_eq!(
                TextUnits::scalars(&"x".repeat(n)).position(n, true),
                expected
            );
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

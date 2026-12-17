//! Publish text in logical order, with one direction per UI Automation run.
use super::{Editor, Layout, text_units::TextUnits};
use crate::windows_access::{Node, NodeId, fresh_id};
use gpui::{
    Window, WindowsAccessNode,
    windows_accesskit::{Action, TextPosition, TextSelection},
};
use std::rc::Rc;

pub(crate) struct FieldText {
    ids: Vec<NodeId>,
    text: String,
    units: TextUnits,
}

impl FieldText {
    fn describe(&self, parent: &mut Node, anchor: usize, head: usize, trailing: bool) {
        let position = |byte, trailing| {
            let (i, character_index) = self.units.position(byte, trailing);
            TextPosition {
                node: self.ids[i],
                character_index,
            }
        };
        parent.add_action(Action::SetTextSelection);
        parent.set_text_selection(TextSelection {
            anchor: position(anchor, anchor > head || (anchor == head && trailing)),
            focus: position(head, trailing),
        });
    }

    pub(crate) fn apply(&self, editor: &mut Editor, range: TextSelection) -> bool {
        let byte = |p: TextPosition| {
            let i = self.ids.iter().position(|&id| id == p.node)?;
            self.units.byte(i, p.character_index)
        };
        match (byte(range.anchor), byte(range.focus)) {
            (Some(a), Some(h)) => editor.apply_selection(&self.text, a, h),
            _ => false,
        }
    }

    fn paint(&mut self, parent: NodeId, w: &mut Window) {
        self.units.publish(&self.text, &self.ids, |id, node| {
            w.paint_windows_accessibility(WindowsAccessNode {
                id,
                parent: Some(parent),
                node: Rc::new(node),
                focus: None,
                action: Rc::new(|_| {}),
            });
        });
    }
}

impl Editor {
    pub(crate) fn describe_windows_text(
        &self,
        mut parent: Node,
        id: NodeId,
        layout: Layout,
        masked: bool,
    ) -> impl FnOnce(&mut Window) -> Node + use<> {
        let text = (!masked).then(|| self.text.clone());
        let document = self.document.clone();
        let current = self.windows_text.clone();
        let (anchor, head) = (self.anchor, self.head);
        let trailing = self.trailing_edge().is_some();
        move |w| {
            let Some(text) = text else { return parent };
            let units = TextUnits::for_layout(&text, &layout, document.as_ref(), w.scale_factor());
            // Keep node IDs for scroll/selection changes. Retire them when
            // reflow changes what an index in that run would refer to.
            let previous = current.take();
            let ids = match previous {
                Some(old)
                    if old.text == text
                        && old
                            .units
                            .runs
                            .iter()
                            .map(|r| (r.start, r.end))
                            .eq(units.runs.iter().map(|r| (r.start, r.end))) =>
                {
                    old.ids
                }
                _ => units.runs.iter().map(|_| fresh_id()).collect(),
            };
            let mut field = FieldText { ids, text, units };
            parent.set_value(field.text.clone());
            parent.add_action(Action::SetValue);
            field.describe(&mut parent, anchor, head, trailing);
            field.paint(id, w);
            current.replace(Some(field));
            parent
        }
    }

    pub(crate) fn select_windows_text(&mut self, range: TextSelection) -> bool {
        let current = self.windows_text.clone();
        current
            .borrow()
            .as_ref()
            .is_some_and(|run| run.apply(self, range))
    }

    pub(crate) fn replace_windows_value(&mut self, text: &str) {
        let end = self.text.encode_utf16().count();
        self.break_group();
        self.replace(Some(0..end), text, false, None);
        self.break_group();
    }
}

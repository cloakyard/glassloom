//! One selectable text run for a Windows single-line editor, using its painted geometry.
use super::{Editor, Layout, Line, text_units::TextUnits};
use crate::windows_access::{Node, NodeId, Role, fresh_id};
use gpui::{
    IntoElement, Styled, WindowsAccessNode, canvas,
    windows_accesskit::{Action, Rect, TextDirection, TextPosition, TextSelection},
};
use std::rc::Rc;

pub(crate) struct FieldText {
    id: NodeId,
    text: String,
    units: TextUnits,
}

impl FieldText {
    pub(crate) fn new(text: &str) -> Self {
        Self {
            id: fresh_id(),
            text: text.to_owned(),
            units: TextUnits::new(text),
        }
    }

    pub(crate) fn matches(&self, text: &str) -> bool {
        self.text == text
    }

    pub(crate) fn describe(&self, parent: &mut Node, editor: &Editor) {
        let position = |byte| TextPosition {
            node: self.id,
            character_index: self.units.character(byte),
        };
        parent.add_action(Action::SetTextSelection);
        parent.set_text_selection(TextSelection {
            anchor: position(editor.anchor),
            focus: position(editor.head),
        });
    }

    pub(crate) fn apply(&self, editor: &mut Editor, range: TextSelection) -> bool {
        let byte = |p: TextPosition| {
            if p.node != self.id {
                return None;
            }
            self.units.offsets.get(p.character_index).copied()
        };
        match (byte(range.anchor), byte(range.focus)) {
            (Some(a), Some(h)) => editor.apply_selection(&self.text, a, h),
            _ => false,
        }
    }

    pub(crate) fn paint(self: Rc<Self>, parent: NodeId, layout: Layout) -> impl IntoElement {
        canvas(
            |_, _, _| (),
            move |bounds, _, w, _| {
                let bounds = bounds.intersect(&w.content_mask().bounds);
                if bounds.is_empty() {
                    return;
                }
                let mut node = Node::new(Role::TextRun);
                node.set_value(self.text.as_str());
                let offsets = &self.units.offsets;
                node.set_character_lengths(
                    offsets
                        .windows(2)
                        .map(|p| (p[1] - p[0]) as u8)
                        .collect::<Vec<_>>(),
                );
                node.set_word_lengths(self.units.words.clone());
                if let Some((line_bounds, Line::Text(line))) = layout.borrow().as_ref() {
                    let scale = f64::from(w.scale_factor());
                    let px = |v: gpui::Pixels| f64::from(f32::from(v)) * scale;
                    let glyphs = line.runs.iter().flat_map(|run| &run.glyphs);
                    // Walk the shaped glyphs once. Logical byte order cannot represent
                    // mixed-direction geometry in a single AccessKit text run.
                    if glyphs.clone().map(|g| g.index).is_sorted()
                        && glyphs.clone().map(|g| g.position.x).is_sorted()
                    {
                        let mut glyphs = glyphs.peekable();
                        let edges: Vec<_> = offsets
                            .iter()
                            .map(|&i| {
                                while glyphs.next_if(|g| g.index < i).is_some() {}
                                let x = glyphs.peek().map_or(line.width, |g| g.position.x);
                                px((line_bounds.left() + x).clamp(bounds.left(), bounds.right()))
                            })
                            .collect();
                        let left = edges[0];
                        node.set_text_direction(TextDirection::LeftToRight);
                        node.set_bounds(Rect {
                            x0: left,
                            y0: px(line_bounds.top().max(bounds.top())),
                            x1: *edges.last().unwrap(),
                            y1: px(line_bounds.bottom().min(bounds.bottom())),
                        });
                        node.set_character_positions(
                            edges[..edges.len() - 1]
                                .iter()
                                .map(|x| (x - left) as f32)
                                .collect::<Vec<_>>(),
                        );
                        node.set_character_widths(
                            edges
                                .windows(2)
                                .map(|p| (p[1] - p[0]) as f32)
                                .collect::<Vec<_>>(),
                        );
                    }
                }
                w.paint_windows_accessibility(WindowsAccessNode {
                    id: self.id,
                    parent: Some(parent),
                    node: Rc::new(node),
                    focus: None,
                    action: Rc::new(|_| {}),
                });
            },
        )
        .absolute()
        .inset_0()
        .size_full()
    }
}

impl Editor {
    /// Publish only the unmasked run. The caller owns the control's role, name and focus.
    pub(crate) fn describe_windows_text(
        &mut self,
        parent: &mut Node,
        id: NodeId,
        layout: Layout,
    ) -> impl IntoElement + use<> {
        if self
            .windows_text
            .as_ref()
            .is_none_or(|t| !t.matches(&self.text))
        {
            self.windows_text = Some(Rc::new(FieldText::new(&self.text)));
        }
        let run = self.windows_text.as_ref().unwrap();
        run.describe(parent, self);
        parent.set_value(self.text.clone());
        parent.add_action(Action::SetValue);
        run.clone().paint(id, layout)
    }

    pub(crate) fn select_windows_text(&mut self, range: TextSelection) -> bool {
        self.windows_text
            .clone()
            .is_some_and(|run| run.apply(self, range))
    }

    pub(crate) fn replace_windows_value(&mut self, text: &str) {
        let end = self.text.encode_utf16().count();
        self.break_group();
        self.replace(Some(0..end), text, false, None);
        self.break_group();
    }
}

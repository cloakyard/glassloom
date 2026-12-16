//! Publish text in logical order, with one direction per UI Automation run.
use super::{Editor, Layout, Line, text_units::TextUnits};
use crate::windows_access::{Node, NodeId, Role, fresh_id};
use gpui::{
    IntoElement, Styled, WindowsAccessNode, canvas,
    windows_accesskit::{Action, Rect, TextDirection, TextPosition, TextSelection},
};
use std::rc::Rc;

pub(crate) struct FieldText {
    ids: Vec<NodeId>,
    text: String,
    units: TextUnits,
}

impl FieldText {
    pub(crate) fn new(text: &str) -> Self {
        let units = TextUnits::new(text);
        Self {
            ids: units.runs.iter().map(|_| fresh_id()).collect(),
            text: text.to_owned(),
            units,
        }
    }

    pub(crate) fn matches(&self, text: &str) -> bool {
        self.text == text
    }

    pub(crate) fn describe(&self, parent: &mut Node, editor: &Editor) {
        let position = |byte, trailing| {
            let (i, character_index) = self.units.position(byte, trailing);
            TextPosition {
                node: self.ids[i],
                character_index,
            }
        };
        let trailing = editor.trailing_edge().is_some();
        parent.add_action(Action::SetTextSelection);
        parent.set_text_selection(TextSelection {
            anchor: position(
                editor.anchor,
                editor.anchor > editor.head || (editor.anchor == editor.head && trailing),
            ),
            focus: position(editor.head, trailing),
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

    pub(crate) fn paint(self: Rc<Self>, parent: NodeId, layout: Layout) -> impl IntoElement {
        canvas(
            |_, _, _| (),
            move |bounds, _, w, _| {
                let bounds = bounds.intersect(&w.content_mask().bounds);
                if bounds.is_empty() {
                    return;
                }
                let painted = layout.borrow();
                let geometry = painted.as_ref().and_then(|p| match &p.line {
                    Line::Text(line) if line.text.as_ref() == self.text.as_str() => {
                        Some((p.bounds, line.character_bounds(&self.units.offsets)))
                    }
                    _ => None,
                });
                let scale = f64::from(w.scale_factor());
                // UI Automation clients can truncate origin and width
                // independently. Round the physical edges once, before
                // taking differences, so adjacent letters share a pixel edge.
                let px = |v: gpui::Pixels| (f64::from(f32::from(v)) * scale).round();
                for (i, run) in self.units.runs.iter().enumerate() {
                    let mut node = Node::new(Role::TextRun);
                    let offsets = &self.units.offsets[run.start..=run.end];
                    node.set_value(&self.text[offsets[0]..offsets[offsets.len() - 1]]);
                    node.set_character_lengths(
                        offsets
                            .windows(2)
                            .map(|p| (p[1] - p[0]) as u8)
                            .collect::<Vec<_>>(),
                    );
                    node.set_word_lengths(self.units.word_lengths(&self.text, i));
                    node.set_text_direction(if run.rtl {
                        TextDirection::RightToLeft
                    } else {
                        TextDirection::LeftToRight
                    });
                    if i > 0 && !self.units.runs[i - 1].line_end {
                        node.set_previous_on_line(self.ids[i - 1]);
                    }
                    if !run.line_end {
                        node.set_next_on_line(self.ids[i + 1]);
                    }
                    if let Some((line, spans)) = &geometry {
                        let x = |v: gpui::Pixels| {
                            px((line.left() + v).clamp(bounds.left(), bounds.right()))
                        };
                        let span = &spans[run.start..run.end];
                        let (left, right) = match (span.first(), span.last()) {
                            (Some(a), Some(b)) if run.rtl => (x(b.start), x(a.end)),
                            (Some(a), Some(b)) => (x(a.start), x(b.end)),
                            _ => (x(gpui::px(0.)), x(gpui::px(0.))),
                        };
                        node.set_bounds(Rect {
                            x0: left,
                            y0: px(line.top().max(bounds.top())),
                            x1: right,
                            y1: px(line.bottom().min(bounds.bottom())),
                        });
                        node.set_character_positions(
                            span.iter()
                                .map(|s| {
                                    (if run.rtl {
                                        right - x(s.end)
                                    } else {
                                        x(s.start) - left
                                    }) as f32
                                })
                                .collect::<Vec<_>>(),
                        );
                        node.set_character_widths(
                            span.iter()
                                .map(|s| (x(s.end) - x(s.start)) as f32)
                                .collect::<Vec<_>>(),
                        );
                    }
                    w.paint_windows_accessibility(WindowsAccessNode {
                        id: self.ids[i],
                        parent: Some(parent),
                        node: Rc::new(node),
                        focus: None,
                        action: Rc::new(|_| {}),
                    });
                }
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

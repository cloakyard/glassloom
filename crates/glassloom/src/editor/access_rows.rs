//! The current frame's text layout, before platform coordinate conversion.
use super::{Document, Layout, Line, TextLine, document::NEWLINE_WIDTH};
use gpui::{Bounds, Pixels, Point};
use std::ops::Range;

pub(super) struct Row<'a> {
    pub bytes: Range<usize>,
    pub line: &'a TextLine,
    pub origin: Point<Pixels>,
    pub height: Pixels,
    pub clip: Bounds<Pixels>,
}

pub(super) fn visit(
    text: &str,
    layout: &Layout,
    document: Option<&Document>,
    mut visit: impl FnMut(Row<'_>),
) {
    if let Some(doc) = document {
        doc.access_rows(text, visit);
    } else if let Some(p) = layout.borrow().as_ref()
        && let Line::Text(line) = &p.line
        && line.text.as_ref() == text
        && !p.viewport.is_empty()
    {
        visit(Row {
            bytes: 0..text.len(),
            line,
            origin: p.bounds.origin,
            height: p.bounds.size.height,
            clip: p.viewport,
        });
    }
}

impl Row<'_> {
    pub fn end(&self, text: &str) -> usize {
        self.bytes.end + usize::from(text.as_bytes().get(self.bytes.end) == Some(&b'\n'))
    }

    /// Each cell owns a source grapheme. Only a hard break adds a cell.
    pub fn cells(&self, text: &str, mut emit: impl FnMut(Range<usize>, Range<Pixels>, Pixels)) {
        self.line
            .visit_cells(&text[self.bytes.clone()], |bytes, span, leading| {
                emit(
                    self.bytes.start + bytes.start..self.bytes.start + bytes.end,
                    span,
                    leading,
                );
            });
        let end = self.end(text);
        if end > self.bytes.end {
            let x = self.line.x_for_index(self.bytes.len());
            emit(self.bytes.end..end, x..x + NEWLINE_WIDTH, x);
        }
    }
}

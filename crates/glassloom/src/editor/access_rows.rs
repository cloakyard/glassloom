//! The current frame's text layout, before platform coordinate conversion.
use super::{Document, Layout, Line, TextLine, document::NEWLINE_WIDTH};
use gpui::{Bounds, Pixels, Point};
use std::ops::Range;
use unicode_segmentation::UnicodeSegmentation;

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
    pub fn cells(&self, text: &str, mut emit: impl FnMut(Range<usize>, Range<Pixels>)) {
        let body = &text[self.bytes.clone()];
        let stops: Vec<_> = body
            .grapheme_indices(true)
            .map(|(i, _)| i)
            .chain([body.len()])
            .collect();
        for (pair, cell) in stops.windows(2).zip(self.line.character_bounds(&stops)) {
            emit(self.bytes.start + pair[0]..self.bytes.start + pair[1], cell);
        }
        let end = self.end(text);
        if end > self.bytes.end {
            let x = self.line.x_for_index(body.len());
            emit(self.bytes.end..end, x..x + NEWLINE_WIDTH);
        }
    }
}

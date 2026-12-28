//! Stream accessible cells in source order. The leading edge is part of the
//! same geometry as the span, even when an RTL glyph leads from the right.
use super::{Cell, Pixels};
use std::ops::Range;
use unicode_segmentation::UnicodeSegmentation;

pub(super) fn visit(
    text: &str,
    width: Pixels,
    glyphs: impl Iterator<Item = (usize, Pixels)>,
    cells: &[Cell],
    mut emit: impl FnMut(Range<usize>, Range<Pixels>, Pixels),
) {
    if cells.is_empty() {
        // Ordinary text. Consume each glyph once, including repeated indices
        // for accents. A missing glyph shares the next glyph's position.
        let mut glyphs = glyphs.peekable();
        let mut left = glyphs.peek().map_or(width, |g| g.1);
        graphemes(text, |bytes| {
            while glyphs.next_if(|g| g.0 < bytes.end).is_some() {}
            let right = glyphs.peek().map_or(width, |g| g.1);
            emit(bytes, left..right, left);
            left = right;
        });
        return;
    }

    // Shaping already split ligatures and located the source graphemes.
    // Only mixed runs require a temporary permutation into logical order.
    if cells.is_sorted_by_key(|cell| cell.bytes.start) {
        logical(text, cells.iter(), emit);
    } else if cells.iter().rev().is_sorted_by_key(|cell| cell.bytes.start) {
        logical(text, cells.iter().rev(), emit);
    } else {
        let mut order: Vec<_> = cells.iter().collect();
        order.sort_unstable_by_key(|cell| cell.bytes.start);
        logical(text, order.into_iter(), emit);
    }
}

fn logical<'a>(
    text: &str,
    cells: impl Iterator<Item = &'a Cell>,
    mut emit: impl FnMut(Range<usize>, Range<Pixels>, Pixels),
) {
    let mut send = |bytes, cell: &Cell| {
        let leading = if cell.rtl {
            cell.span.end
        } else {
            cell.span.start
        };
        emit(bytes, cell.span.clone(), leading);
    };
    if !text.contains('\t') {
        for cell in cells {
            send(cell.bytes.clone(), cell);
        }
        return;
    }

    // A document shapes a tab as a space. A following accent can attach
    // to that space, but the source still has two accessible graphemes.
    let mut cells = cells.peekable();
    graphemes(text, |bytes| {
        while cells.next_if(|c| c.bytes.end <= bytes.start).is_some() {}
        if let Some(cell) = cells.peek() {
            send(bytes, cell);
        }
    });
}

fn graphemes(text: &str, mut emit: impl FnMut(Range<usize>)) {
    if text.is_ascii() && !text.contains("\r\n") {
        for i in 0..text.len() {
            emit(i..i + 1);
        }
    } else {
        for (start, value) in text.grapheme_indices(true) {
            emit(start..start + value.len());
        }
    }
}

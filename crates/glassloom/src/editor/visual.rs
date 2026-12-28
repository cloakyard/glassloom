//! A logical byte range can occupy several disconnected parts of a line.
//! Keep the platform's shaped glyph positions. Resolve direction per cluster
//! so a caret, a touch handle and an IME query all use the same edges.
use super::*;
use unicode_bidi::{Level, ParagraphBidiInfo};

#[cfg(any(gpui_accesskit, target_os = "windows", target_os = "macos", test))]
mod access;

pub(crate) struct TextLine {
    shaped: ShapedLine,
    prefix: usize,
    cells: Vec<Cell>,
    pub(super) base_rtl: bool,
}

struct Cell {
    bytes: Range<usize>,
    span: Range<Pixels>,
    rtl: bool,
}

// At a bidi boundary the right edge of one cell and the left edge of
// its neighbour share an x coordinate but can name different bytes.
#[derive(Clone, Copy)]
pub(super) struct Column {
    pub(super) x: Pixels,
    right_edge: bool,
}

impl Cell {
    fn caret(&self, right: bool) -> (usize, bool) {
        let trailing = right != self.rtl;
        (
            if trailing {
                self.bytes.end
            } else {
                self.bytes.start
            },
            trailing,
        )
    }
}

impl std::ops::Deref for TextLine {
    type Target = ShapedLine;
    fn deref(&self) -> &ShapedLine {
        &self.shaped
    }
}

impl TextLine {
    pub(super) fn new(shaped: ShapedLine, system: &gpui::TextSystem) -> Self {
        Self::row(shaped, 0, None, system)
    }

    // A continuation can begin with a different strong direction. Its
    // shaping-only directional mark must never become an editable stop.
    pub(super) fn row(
        shaped: ShapedLine,
        prefix: usize,
        base: Option<Level>,
        system: &gpui::TextSystem,
    ) -> Self {
        let (cells, base_rtl) = layout_cells(
            &shaped.text[prefix..],
            shaped.width,
            shaped.runs.iter().flat_map(|run| {
                run.glyphs.iter().filter_map(move |g| {
                    Some((
                        g.index.checked_sub(prefix)?,
                        g.position.x,
                        (run.font_id, g.id),
                    ))
                })
            }),
            base,
            |(font, glyph), width, count| {
                ligature::carets(system, font, glyph, shaped.font_size, width, count)
            },
        );
        Self {
            shaped,
            prefix,
            cells,
            base_rtl,
        }
    }

    #[cfg(any(gpui_accesskit, target_os = "windows", target_os = "macos", test))]
    pub(super) fn visit_cells(
        &self,
        text: &str,
        emit: impl FnMut(Range<usize>, Range<Pixels>, Pixels),
    ) {
        let glyphs = self.runs.iter().flat_map(|run| {
            run.glyphs
                .iter()
                .filter_map(|g| Some((g.index.checked_sub(self.prefix)?, g.position.x)))
        });
        access::visit(text, self.width, glyphs, &self.cells, emit);
    }

    pub(super) fn into_advances(mut self) -> Vec<(usize, Pixels)> {
        self.cells.sort_unstable_by_key(|c| c.bytes.start);
        self.cells
            .into_iter()
            .map(|c| (c.bytes.end, c.span.end - c.span.start))
            .collect()
    }

    pub(super) fn x_for_index(&self, byte: usize) -> Pixels {
        self.edge(byte, false)
    }

    pub(super) fn edge(&self, byte: usize, end: bool) -> Pixels {
        self.column(byte, end, px(0.)).x
    }

    pub(super) fn column(&self, byte: usize, end: bool, origin: Pixels) -> Column {
        let mut column = column(
            &self.cells,
            byte,
            (end && byte > 0) || byte + self.prefix == self.shaped.len(),
        )
        .unwrap_or_else(|| Column {
            x: self.shaped.x_for_index(byte + self.prefix),
            right_edge: false,
        });
        column.x += origin;
        column
    }

    pub(super) fn hit_column(&self, column: Column, origin: Pixels) -> Option<usize> {
        hit_column(&self.cells, column, origin)
    }

    pub(super) fn nearer_trailing(&self, byte: usize, x: Pixels) -> bool {
        !self.cells.is_empty()
            && (x - self.edge(byte, true)).abs() < (x - self.edge(byte, false)).abs()
    }

    pub(super) fn has_visual_order(&self) -> bool {
        !self.cells.is_empty()
    }

    // The first visible edge in reading order can be inside the logical
    // line. For example Latin letters can start a continuation of RTL text.
    pub(super) fn boundary(&self, first: bool) -> (usize, bool) {
        let right = first == self.base_rtl;
        let mut visible = self.cells.iter().filter(|c| c.span.start < c.span.end);
        let cell = if right {
            visible.next_back()
        } else {
            visible.next()
        };
        cell.map_or_else(
            || {
                if first {
                    (0, false)
                } else {
                    (self.shaped.len() - self.prefix, true)
                }
            },
            |c| c.caret(right),
        )
    }

    // Plain arrows walk the painted graphemes. A selection collapses to
    // one of its two logical endpoints, ordered by their painted positions.
    pub(super) fn arrow(
        &self,
        range: Range<usize>,
        trailing: bool,
        right: bool,
    ) -> Option<(usize, bool)> {
        let start = self.edge(range.start, range.is_empty() && trailing);
        if !range.is_empty() {
            let end = self.edge(range.end, true);
            return Some(if (start <= end) == right {
                (range.end, true)
            } else {
                (range.start, false)
            });
        }
        adjacent(&self.cells, start, right)
    }

    pub(super) fn closest_index_for_x(&self, x: Pixels) -> usize {
        hit(&self.cells, x).unwrap_or_else(|| {
            self.shaped
                .closest_index_for_x(x)
                .saturating_sub(self.prefix)
        })
    }

    pub(super) fn segments(&self, range: Range<usize>, trailing: bool) -> Segments {
        if range.is_empty() {
            let x = self.edge(range.start, trailing);
            return Segments::Single(x..x);
        }
        if !self.cells.is_empty() {
            let spans = segments(&self.cells, range.clone());
            if !spans.is_empty() {
                return Segments::Visual(spans);
            }
        }
        Segments::Single(self.x_for_index(range.start)..self.x_for_index(range.end))
    }
}

// No extra allocation for a caret, a masked field or an ordinary LTR line.
pub(super) enum Segments {
    Single(Range<Pixels>),
    Visual(Vec<Range<Pixels>>),
}
impl Segments {
    pub(super) fn spans(&self) -> &[Range<Pixels>] {
        match self {
            Self::Single(span) => std::slice::from_ref(span),
            Self::Visual(spans) => spans,
        }
    }
    pub(super) fn bounds(&self) -> Range<Pixels> {
        let spans = self.spans();
        spans[0].start..spans[spans.len() - 1].end
    }
}

// In a plain LTR line GPUI can answer directly unless a glyph owns
// several letters. Look for missing source offsets, not a specific font
// or spelling. A separate positioned accent is not an editable letter.
fn joined_letters<G>(text: &str, glyphs: impl Iterator<Item = (usize, Pixels, G)>) -> bool {
    let mut indices = glyphs.map(|(i, _, _)| i).peekable();
    let mut missing = |byte| {
        while indices.next_if(|&i| i < byte).is_some() {}
        indices.peek() != Some(&byte)
    };
    if text.is_ascii() {
        text.bytes()
            .enumerate()
            .any(|(i, c)| c.is_ascii_alphabetic() && missing(i))
    } else {
        text.grapheme_indices(true)
            .any(|(i, g)| g.starts_with(char::is_alphabetic) && missing(i))
    }
}

fn layout_cells<G: Copy>(
    text: &str,
    width: Pixels,
    glyphs: impl Iterator<Item = (usize, Pixels, G)> + Clone,
    base: Option<Level>,
    carets: impl Fn(G, Pixels, usize) -> Option<Vec<Pixels>>,
) -> (Vec<Cell>, bool) {
    if width <= px(0.) || text.is_empty() {
        return (Vec::new(), false);
    }
    let ascii = text.is_ascii() && !base.is_some_and(|b| b.is_rtl());
    if ascii && !joined_letters(text, glyphs.clone()) {
        return (Vec::new(), false);
    }
    let bidi = ParagraphBidiInfo::new(text, base);
    if !ascii && !bidi.has_rtl() && !joined_letters(text, glyphs.clone()) {
        return (Vec::new(), false);
    }
    let levels = bidi.reordered_levels(0..text.len());
    let mut stops: Vec<_> = text
        .grapheme_indices(true)
        .map(|(i, _)| (i, None::<(Pixels, G)>))
        .collect();
    // Some backends deliver runs in logical order, some in paint order.
    // Multiple glyphs (including combining marks) may own the same stop.
    for (i, x, glyph) in glyphs {
        if i >= text.len() {
            continue;
        }
        let j = stops.partition_point(|(byte, _)| *byte <= i) - 1;
        let x = x.clamp(px(0.), width);
        if stops[j].1.is_none_or(|(old, _)| x < old) {
            stops[j].1 = Some((x, glyph));
        }
    }
    let mut groups: Vec<_> = stops
        .iter()
        .enumerate()
        .filter_map(|(i, &(_, entry))| entry.map(|(x, glyph)| (i, x, stops.len(), glyph)))
        .collect();
    if groups.is_empty() {
        return (Vec::new(), false);
    }
    groups[0].0 = 0;
    for i in 1..groups.len() {
        groups[i - 1].2 = groups[i].0;
    }
    groups.sort_by_key(|(_, x, _, _)| *x);
    let mut result = Vec::with_capacity(stops.len());
    for (i, &(first, left, end, glyph)) in groups.iter().enumerate() {
        let right = groups.get(i + 1).map_or(width, |g| g.1);
        let rtl = levels[stops[first].0].is_rtl();
        // Font coordinates already run from left to right. Reverse only
        // the source graphemes when assigning spans to an RTL run.
        let count = end - first;
        let cuts = if count > 1 {
            carets(glyph, right - left, count - 1)
        } else {
            None
        };
        let step = (right - left) / count as f32;
        let mut start = left;
        for n in 0..count {
            let j = if rtl { end - 1 - n } else { first + n };
            let finish = if n + 1 == count {
                right
            } else {
                left + cuts
                    .as_ref()
                    .map_or_else(|| step * (n + 1) as f32, |v| v[n])
            };
            result.push(Cell {
                bytes: stops[j].0..stops.get(j + 1).map_or(text.len(), |s| s.0),
                span: start..finish,
                rtl,
            });
            start = finish;
        }
    }
    (result, bidi.paragraph_level.is_rtl())
}

// At a direction change choose the glyph we are moving into. Two logical
// offsets may share an x coordinate, so searching by byte can skip a glyph.
fn adjacent(cells: &[Cell], x: Pixels, right: bool) -> Option<(usize, bool)> {
    let i = if right {
        cells.partition_point(|c| c.span.end <= x)
    } else {
        cells.partition_point(|c| c.span.start < x).checked_sub(1)?
    };
    Some(cells.get(i)?.caret(right))
}

fn hit(cells: &[Cell], x: Pixels) -> Option<usize> {
    hit_column(
        cells,
        Column {
            x,
            right_edge: false,
        },
        px(0.),
    )
}

fn hit_column(cells: &[Cell], column: Column, origin: Pixels) -> Option<usize> {
    // Compare in window coordinates. Subtracting the row origin first can
    // round a fractional advance onto the wrong side of the boundary.
    let i = cells.partition_point(|c| {
        let edge = origin + c.span.end;
        edge < column.x || (edge == column.x && !column.right_edge)
    });
    let c = cells.get(i).or_else(|| cells.last())?;
    let x = column.x - origin;
    let right = x - c.span.start > c.span.end - x;
    Some(c.caret(right).0)
}

#[cfg(test)]
fn edge(cells: &[Cell], byte: usize, trailing: bool) -> Option<Pixels> {
    column(cells, byte, trailing).map(|c| c.x)
}

fn column(cells: &[Cell], byte: usize, trailing: bool) -> Option<Column> {
    // At a direction boundary the two sides can be far apart. A handle
    // belongs to the selected grapheme, even at the end of a reversed run.
    let probe = if trailing {
        byte.saturating_sub(1)
    } else {
        byte
    };
    let c = cells.iter().find(|c| c.bytes.contains(&probe))?;
    let right_edge = trailing != c.rtl;
    Some(Column {
        x: if right_edge { c.span.end } else { c.span.start },
        right_edge,
    })
}

fn segments(cells: &[Cell], bytes: Range<usize>) -> Vec<Range<Pixels>> {
    let mut spans: Vec<Range<Pixels>> = Vec::new();
    for cell in cells {
        if cell.bytes.start >= bytes.end || cell.bytes.end <= bytes.start {
            continue;
        }
        if let Some(last) = spans.last_mut()
            && last.end == cell.span.start
        {
            last.end = cell.span.end;
        } else {
            spans.push(cell.span.clone());
        }
    }
    spans
}

#[cfg(test)]
mod tests {
    use super::*;

    fn character_bounds(cells: &[Cell], text: &str) -> Vec<Range<Pixels>> {
        let mut result = Vec::new();
        let mut graphemes = text.grapheme_indices(true);
        access::visit(
            text,
            px(0.),
            std::iter::empty(),
            cells,
            |bytes, span, leading| {
                let (i, cluster) = graphemes.next().unwrap();
                assert_eq!(bytes, i..i + cluster.len());
                assert_eq!(Some(leading), edge(cells, i, false));
                result.push(span);
            },
        );
        assert!(graphemes.next().is_none());
        result
    }

    fn cells(
        text: &str,
        width: Pixels,
        glyphs: impl Iterator<Item = (usize, Pixels)> + Clone,
        base: Option<Level>,
    ) -> (Vec<Cell>, bool) {
        layout_cells(
            text,
            width,
            glyphs.map(|(i, x)| (i, x, ())),
            base,
            |_, _, _| None,
        )
    }

    #[test]
    fn logical_cells_consume_each_glyph_once_and_keep_graphemes_intact() {
        let text = "Ae\u{301}👩‍💻?";
        // Two glyphs share an index. The question mark has no glyph.
        let glyphs = [(0, 1.), (1, 5.), (1, 6.), (2, 8.), (4, 10.)];
        let mut reads = 0;
        let mut seen = Vec::new();
        access::visit(
            text,
            px(23.),
            glyphs.into_iter().map(|(i, x)| {
                reads += 1;
                (i, px(x))
            }),
            &[],
            |bytes, span, leading| {
                assert_eq!(span.start, leading);
                seen.push((&text[bytes], span));
            },
        );
        assert_eq!(reads, glyphs.len());
        assert_eq!(
            seen,
            [
                ("A", px(1.)..px(5.)),
                ("e\u{301}", px(5.)..px(10.)),
                ("👩‍💻", px(10.)..px(23.)),
                ("?", px(23.)..px(23.)),
            ]
        );
    }

    #[test]
    fn visual_cell_order_preserves_every_source_span_and_leading_edge() {
        // Exercise monotone, reversed and mixed runs, including zero advance.
        let text = "Aא水👩‍💻";
        let offsets = [0, 1, 3, 6, text.len()];
        for mut rank in 0..24 {
            let mut order = [0, 1, 2, 3];
            for n in (1..=4).rev() {
                order.swap(n - 1, rank % n);
                rank /= n;
            }
            for mask in 0..16 {
                let cells = order
                    .iter()
                    .enumerate()
                    .map(|(i, &j)| Cell {
                        bytes: offsets[j]..offsets[j + 1],
                        span: px(i as f32)..px((i + usize::from(i != 2)) as f32),
                        rtl: mask & (1 << i) != 0,
                    })
                    .collect::<Vec<_>>();
                let spans = character_bounds(&cells, text);
                for (i, j) in order.into_iter().enumerate() {
                    assert_eq!(spans[j], cells[i].span);
                }
            }
        }
    }

    #[test]
    fn document_tab_followed_by_a_mark_retains_both_source_stops() {
        let (line, _) = cells(
            " \u{301}א",
            px(15.),
            [(0, px(9.)), (3, px(0.))].into_iter(),
            None,
        );
        assert_eq!(
            character_bounds(&line, "\t\u{301}א"),
            [px(9.)..px(15.), px(9.)..px(15.), px(0.)..px(9.)]
        );
    }

    #[test]
    fn opposite_runs_share_logical_offsets_but_not_painted_edges() {
        // A, aleph, bet, C in logical order. The two Hebrew glyphs swap
        // positions. Some renderers also reverse the callback order.
        let text = "AאבC";
        for glyphs in [
            [(0, 0.), (1, 20.), (3, 10.), (5, 30.)],
            [(0, 0.), (3, 10.), (1, 20.), (5, 30.)],
        ] {
            let (line, _) = cells(
                text,
                px(40.),
                glyphs.into_iter().map(|(i, x)| (i, px(x))),
                None,
            );
            assert_eq!(segments(&line, 0..3), [px(0.)..px(10.), px(20.)..px(30.)]);
            assert_eq!(segments(&line, 1..5), [px(10.)..px(30.)]);
            assert_eq!(
                character_bounds(&line, text),
                [
                    px(0.)..px(10.),
                    px(20.)..px(30.),
                    px(10.)..px(20.),
                    px(30.)..px(40.)
                ]
            );
            assert_eq!(edge(&line, 1, true), Some(px(10.)));
            assert_eq!(edge(&line, 1, false), Some(px(30.)));
            assert_eq!(edge(&line, 5, true), Some(px(10.)));
            assert_eq!(edge(&line, 5, false), Some(px(30.)));
            for (x, byte) in [(11., 5), (19., 3), (21., 3), (29., 1)] {
                assert_eq!(hit(&line, px(x)), Some(byte));
            }
        }
    }

    #[test]
    fn vertical_travel_preserves_both_sides_of_a_fractional_bidi_boundary() {
        let (line, _) = cells(
            "AאבC",
            px(40.),
            [(0, 0.), (1, 20.), (3, 10.), (5, 30.03)]
                .into_iter()
                .map(|(i, x)| (i, px(x))),
            None,
        );
        let origin = px(31.);
        let (short, _) = cells("א", px(8.), [(0, px(0.))].into_iter(), None);
        for (byte, trailing) in [(1, false), (5, false), (1, true), (5, true)] {
            let mut goal = column(&line, byte, trailing).unwrap();
            goal.x += origin;
            assert_eq!(hit_column(&short, goal, origin), Some(0));
            assert_eq!(hit_column(&line, goal, origin), Some(byte));
            if !trailing {
                assert!(goal.x - origin < px(30.03));
                assert_eq!(hit(&line, goal.x - origin), Some(1));
            }
        }
    }

    #[test]
    fn latin_ligature_keeps_keyboard_and_accessibility_edges_after_a_mark() {
        // A separately positioned accent must stay with the e. Only the
        // following ffi glyph should be divided into three advances.
        let (line, _) = cells(
            "e\u{301}ffi!",
            px(23.),
            [(0, px(0.)), (1, px(2.)), (3, px(8.)), (6, px(20.))].into_iter(),
            None,
        );
        let boxes = character_bounds(&line, "e\u{301}ffi!");
        assert_eq!(boxes[0], px(0.)..px(8.));
        for (i, x) in [(3, 8.), (4, 12.), (5, 16.)] {
            assert_eq!(boxes[i - 2], px(x)..px(x + 4.));
            assert_eq!(adjacent(&line, px(x), true), Some((i + 1, true)));
            assert_eq!(adjacent(&line, px(x + 4.), false), Some((i, false)));
        }
        assert_eq!(segments(&line, 4..6), [px(12.)..px(20.)]);
    }

    #[test]
    fn rtl_ligature_uses_physical_font_coordinates_and_logical_ranges() {
        let (line, rtl) = layout_cells(
            "ل\u{64e}ا",
            px(24.),
            [(0, px(0.), 7), (2, px(2.), 9)].into_iter(),
            None,
            |glyph, width, n| {
                assert_eq!((glyph, width, n), (7, px(24.), 1));
                Some(vec![px(8.)])
            },
        );
        assert!(rtl);
        assert_eq!(
            character_bounds(&line, "ل\u{64e}ا"),
            [px(8.)..px(24.), px(0.)..px(8.)]
        );
        assert_eq!(adjacent(&line, px(24.), false), Some((4, true)));
        assert_eq!(edge(&line, 4, false), Some(px(8.)));
        assert_eq!(hit(&line, px(5.)), Some(4));
        assert_eq!(segments(&line, 0..4), [px(8.)..px(24.)]);
    }

    #[test]
    fn rtl_marks_and_ligatures_keep_grapheme_stops() {
        // One ligature for lam-alef with a combining mark on lam.
        let (line, _) = cells(
            "ل\u{64e}ا",
            px(24.),
            [(0, px(0.)), (2, px(2.))].into_iter(),
            None,
        );
        assert_eq!(line.len(), 2);
        assert_eq!(hit(&line, px(-4.)), Some(6));
        assert_eq!(hit(&line, px(11.)), Some(4));
        assert_eq!(hit(&line, px(13.)), Some(4));
        assert_eq!(hit(&line, px(26.)), Some(0));
        assert_eq!(segments(&line, 0..4), [px(12.)..px(24.)]);
    }
}

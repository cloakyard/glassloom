//! Convert the editor's byte offsets into selectable AccessKit characters.
use super::{Document, Layout, Line, TextLine};
#[cfg(gpui_accesskit)]
use gpui::accesskit as ax;
#[cfg(target_os = "windows")]
use gpui::windows_accesskit as ax;
use gpui::{Bounds, Pixels, Point, px};
use std::ops::Range;
use unicode_bidi::{Level, ParagraphBidiInfo};
use unicode_segmentation::UnicodeSegmentation;

pub(super) struct Row<'a> {
    pub bytes: Range<usize>,
    pub line: &'a TextLine,
    pub origin: Point<Pixels>,
    pub height: Pixels,
    pub clip: Bounds<Pixels>,
}

/// Physical edges relative to the window. Distances in a run are
/// measured from its leading edge, including for right-to-left text.
struct Geometry {
    pub left: f64,
    pub top: f64,
    pub right: f64,
    pub bottom: f64,
    pub positions: Vec<f32>,
    pub widths: Vec<f32>,
}

pub(super) struct Run {
    pub start: usize,
    pub end: usize,
    pub rtl: bool,
    pub line_end: bool,
    geometry: Option<Geometry>,
}

pub(super) struct TextUnits {
    pub(super) offsets: Vec<usize>,
    pub(super) runs: Vec<Run>,
}

impl TextUnits {
    #[cfg(any(gpui_accesskit, test))]
    fn scalar_offsets(text: &str) -> Vec<usize> {
        text.char_indices()
            .map(|(i, _)| i)
            .chain([text.len()])
            .collect()
    }

    #[cfg(any(target_os = "windows", test))]
    fn cluster_offsets(text: &str) -> Vec<usize> {
        let mut offsets = Vec::new();
        for (start, cluster) in text.grapheme_indices(true) {
            // AccessKit stores the UTF-8 length of each selectable unit in one byte.
            if cluster.len() <= usize::from(u8::MAX) {
                offsets.push(start);
            } else {
                offsets.extend(cluster.char_indices().map(|(i, _)| start + i));
            }
        }
        offsets.push(text.len());
        offsets
    }

    #[cfg(test)]
    pub(super) fn scalars(text: &str) -> Self {
        Self::build(text, Self::scalar_offsets(text), 255, None, None, 1.)
    }

    #[cfg(test)]
    pub(super) fn new(text: &str) -> Self {
        Self::build(
            text,
            Self::cluster_offsets(text),
            usize::MAX,
            None,
            None,
            1.,
        )
    }

    #[cfg(any(gpui_accesskit, target_os = "windows"))]
    pub(super) fn for_layout(
        text: &str,
        layout: &Layout,
        document: Option<&Document>,
        scale: f32,
    ) -> Self {
        // AT-SPI addresses Unicode scalars and stores word starts in a byte.
        #[cfg(gpui_accesskit)]
        let (offsets, limit) = (Self::scalar_offsets(text), 255);
        #[cfg(target_os = "windows")]
        let (offsets, limit) = (Self::cluster_offsets(text), usize::MAX);
        Self::build(text, offsets, limit, Some(layout), document, scale)
    }

    fn build(
        text: &str,
        offsets: Vec<usize>,
        limit: usize,
        layout: Option<&Layout>,
        document: Option<&Document>,
        scale: f32,
    ) -> Self {
        let mut units = Self {
            offsets,
            runs: Vec::new(),
        };
        if let Some(doc) = document {
            doc.access_rows(text, |row| units.add_row(text, row, limit, scale));
        } else if let Some(layout) = layout
            && let Some(p) = layout.borrow().as_ref()
            && let Line::Text(line) = &p.line
            && line.text.as_ref() == text
            && !p.viewport.is_empty()
        {
            units.add_row(
                text,
                Row {
                    bytes: 0..text.len(),
                    line,
                    origin: p.bounds.origin,
                    height: p.bounds.size.height,
                    clip: p.viewport,
                },
                limit,
                scale,
            );
        }
        // An empty field may paint a placeholder. Never publish its glyphs.
        if units.runs.is_empty() {
            let mut base = 0;
            for part in text.split_inclusive('\n') {
                units.split_row(text, base..base + part.len(), limit, None);
                base += part.len();
            }
            if text.is_empty() || text.ends_with('\n') {
                units.split_row(text, base..base, limit, None);
            }
        }
        units
    }

    // Keep logical offsets even when the row starts with a shaping-only mark.
    fn add_row(&mut self, text: &str, row: Row<'_>, limit: usize, scale: f32) {
        let first = self.runs.len();
        let start = self.runs.last().map_or(0, |r| r.end);
        let newline = text.as_bytes().get(row.bytes.end) == Some(&b'\n');
        let end = row.bytes.end + usize::from(newline);
        let base = if row.line.base_rtl {
            Level::rtl()
        } else {
            Level::ltr()
        };
        self.split_row(text, row.bytes.start..end, limit, Some(base));
        let last = self.runs.last().unwrap().end;
        let offsets = &self.offsets[start..=last];
        let mut spans = Vec::with_capacity(last - start);
        // A combining sequence is one painted cell even if a platform
        // addresses each scalar separately.
        let body = &text[row.bytes.clone()];
        let stops: Vec<_> = body
            .grapheme_indices(true)
            .map(|(i, _)| i)
            .chain([body.len()])
            .collect();
        let cells = row.line.character_bounds(&stops);
        for (pair, cell) in stops.windows(2).zip(cells) {
            while spans.len() < last - start && offsets[spans.len()] < row.bytes.start + pair[1] {
                spans.push(cell.clone());
            }
        }
        if newline {
            let x = row.line.x_for_index(body.len());
            spans.push(x..x + super::document::NEWLINE_WIDTH);
        }
        for run in &mut self.runs[first..] {
            run.geometry = Some(Geometry::new(
                row.origin,
                row.height,
                row.clip,
                &spans[run.start - start..run.end - start],
                run.rtl,
                scale,
            ));
        }
    }

    fn split_row(&mut self, text: &str, bytes: Range<usize>, limit: usize, base: Option<Level>) {
        let part = &text[bytes.clone()];
        let levels = (!part.is_ascii() || base.is_some_and(|l| l.is_rtl()))
            .then(|| ParagraphBidiInfo::new(part, base).reordered_levels(0..part.len()));
        let level = |i: usize| {
            levels
                .as_ref()
                .map_or(0, |l| l[self.offsets[i] - bytes.start].number())
        };
        let mut start = self.runs.last().map_or(0, |r| r.end);
        let mut end = start;
        loop {
            if self.offsets[end] < bytes.end {
                end += 1;
            }
            let line_end = self.offsets[end] == bytes.end;
            if line_end || end - start == limit || level(end) != level(start) {
                self.runs.push(Run {
                    start,
                    end,
                    line_end,
                    rtl: start != end && level(start) % 2 == 1,
                    geometry: None,
                });
                start = end;
            }
            if line_end {
                break;
            }
        }
    }

    /// Publish the same geometry, logical order and row links on both
    /// platforms. Transfer the per-character vectors into the tree once.
    #[cfg(any(gpui_accesskit, target_os = "windows"))]
    pub(super) fn publish(
        &mut self,
        text: &str,
        ids: &[ax::NodeId],
        mut push: impl FnMut(ax::NodeId, ax::Node),
    ) {
        use ax::{Node, Rect, Role, TextDirection};
        #[cfg(gpui_accesskit)]
        let mut words = text.unicode_word_indices().map(|(i, _)| i).peekable();
        for i in 0..self.runs.len() {
            let run = &self.runs[i];
            let offsets = &self.offsets[run.start..=run.end];
            let mut node = Node::new(Role::TextRun);
            node.set_value(&text[offsets[0]..offsets[offsets.len() - 1]]);
            node.set_character_lengths(
                offsets
                    .windows(2)
                    .map(|p| (p[1] - p[0]) as u8)
                    .collect::<Vec<_>>(),
            );
            #[cfg(target_os = "windows")]
            node.set_word_lengths(self.word_lengths(text, i));
            #[cfg(gpui_accesskit)]
            node.set_word_starts(
                offsets[..offsets.len() - 1]
                    .iter()
                    .enumerate()
                    .filter_map(|(j, byte)| words.next_if_eq(byte).map(|_| j as u8))
                    .collect::<Vec<_>>(),
            );
            node.set_text_direction(if run.rtl {
                TextDirection::RightToLeft
            } else {
                TextDirection::LeftToRight
            });
            if i > 0 && !self.runs[i - 1].line_end {
                node.set_previous_on_line(ids[i - 1]);
            }
            if !run.line_end {
                node.set_next_on_line(ids[i + 1]);
            }
            if let Some(g) = self.runs[i].geometry.take() {
                node.set_bounds(Rect {
                    x0: g.left,
                    y0: g.top,
                    x1: g.right,
                    y1: g.bottom,
                });
                node.set_character_positions(g.positions);
                node.set_character_widths(g.widths);
            }
            push(ids[i], node);
        }
    }

    pub(super) fn position(&self, byte: usize, trailing: bool) -> (usize, usize) {
        let unit = self.offsets.partition_point(|&i| i < byte);
        let index = self
            .runs
            .partition_point(|r| r.end < unit || (!trailing && r.end == unit))
            .min(self.runs.len() - 1);
        (index, unit - self.runs[index].start)
    }

    pub(super) fn byte(&self, index: usize, character: usize) -> Option<usize> {
        let run = self.runs.get(index)?;
        self.offsets[run.start..=run.end].get(character).copied()
    }

    #[cfg(any(target_os = "windows", test))]
    pub(super) fn word_lengths(&self, text: &str, index: usize) -> Vec<u8> {
        let run = &self.runs[index];
        let offsets = &self.offsets[run.start..=run.end];
        let first = offsets[0];
        let text = &text[first..self.offsets[run.end]];
        let mut words = Vec::new();
        let mut length = 0u8;
        let mut starts = text
            .unicode_word_indices()
            .map(|(i, _)| i + first)
            .peekable();
        for &byte in &offsets[..offsets.len() - 1] {
            let word_start = starts.next_if_eq(&byte).is_some();
            if length == u8::MAX || (word_start && length > 0) {
                words.push(length);
                length = 0;
            }
            length += 1;
        }
        if length > 0 {
            words.push(length);
        }
        words
    }
}

impl Geometry {
    fn new(
        origin: Point<Pixels>,
        height: Pixels,
        clip: Bounds<Pixels>,
        spans: &[Range<Pixels>],
        rtl: bool,
        scale: f32,
    ) -> Self {
        // Round physical edges once. Rounding width independently leaves gaps
        // between adjacent glyphs in UI Automation at fractional scales.
        let physical = |v: Pixels| (f64::from(f32::from(v)) * f64::from(scale)).round();
        let x = |v: Pixels| physical((origin.x + v).clamp(clip.left(), clip.right()));
        let y = |v: Pixels| physical(v.clamp(clip.top(), clip.bottom()));
        let left = x(spans.iter().map(|s| s.start).min().unwrap_or(px(0.)));
        let right = x(spans.iter().map(|s| s.end).max().unwrap_or(px(0.)));
        Self {
            left,
            right,
            top: y(origin.y),
            bottom: y(origin.y + height),
            positions: spans
                .iter()
                .map(|s| {
                    if rtl {
                        (right - x(s.end)) as f32
                    } else {
                        (x(s.start) - left) as f32
                    }
                })
                .collect(),
            widths: spans
                .iter()
                .map(|s| (x(s.end) - x(s.start)) as f32)
                .collect(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn clipped_rtl_cells_share_rounded_edges_at_fractional_scale() {
        use gpui::{point, size};
        let clip = Bounds::new(point(px(12.), px(6.)), size(px(10.), px(12.)));
        let spans = [px(7.)..px(15.), px(0.)..px(7.)];
        let row = |top| Geometry::new(point(px(10.), px(top)), px(10.), clip, &spans, true, 1.25);
        // 12, 17, 22 pt become 15, 21, 28 px. Independent rounding of
        // both five-point widths would lose the last pixel of the row.
        let visible = row(4.);
        assert_eq!((visible.left, visible.right), (15., 28.));
        assert_eq!((visible.top, visible.bottom), (8., 18.));
        assert_eq!(visible.positions, [0., 7.]);
        assert_eq!(visible.widths, [7., 6.]);
        let hidden = row(20.);
        assert_eq!((hidden.top, hidden.bottom), (23., 23.));
    }

    #[test]
    fn graphemes_are_selectable_and_word_lengths_cover_the_text() {
        let s = "a🌊e\u{301} lake";
        let units = TextUnits::new(s);
        assert_eq!(&s[units.offsets[1]..units.offsets[3]], "🌊e\u{301}");
        assert_eq!(units.position(6, false), (0, 3));
        assert_eq!(
            units
                .word_lengths(&s, 0)
                .iter()
                .map(|&n| usize::from(n))
                .sum::<usize>(),
            8
        );
        assert_eq!(
            TextUnits::new("lake lake").word_lengths("lake lake", 0),
            [5, 4]
        );
        assert_eq!(TextUnits::new("").offsets, [0]);
    }

    #[test]
    fn selection_survives_direction_changes_and_hard_breaks() {
        let text = "A אבג B\nلَا";
        for units in [TextUnits::new(text), TextUnits::scalars(text)] {
            let shape: Vec<_> = units
                .runs
                .iter()
                .map(|r| {
                    (
                        &text[units.offsets[r.start]..units.offsets[r.end]],
                        r.rtl,
                        r.line_end,
                    )
                })
                .collect();
            assert_eq!(
                shape,
                [
                    ("A ", false, false),
                    ("אבג", true, false),
                    (" B\n", false, true),
                    ("لَا", true, true)
                ]
            );
            assert_eq!(units.position(2, true), (0, 2));
            assert_eq!(units.position(2, false), (1, 0));
            assert_eq!(units.byte(1, 4), None);
            for &byte in &units.offsets {
                for trailing in [false, true] {
                    let (i, pos) = units.position(byte, trailing);
                    assert_eq!(units.byte(i, pos), Some(byte));
                }
            }
        }
    }

    #[test]
    fn soft_wraps_and_a_final_empty_row_preserve_both_selection_edges() {
        let s = "e\u{301}界\n";
        let wrap = "e\u{301}".len();
        for mut units in [TextUnits::new(s), TextUnits::scalars(s)] {
            units.runs.clear();
            for bytes in [0..wrap, wrap..s.len(), s.len()..s.len()] {
                units.split_row(s, bytes, 255, None);
            }
            assert!(units.runs.iter().all(|run| run.line_end));
            for (row, byte) in [wrap, s.len()].into_iter().enumerate() {
                let (i, end) = units.position(byte, true);
                assert_eq!(i, row);
                assert_eq!(units.position(byte, false), (row + 1, 0));
                assert_eq!(units.byte(i, end), Some(byte));
                assert_eq!(units.byte(row + 1, 0), Some(byte));
            }
            assert_eq!(units.byte(2, 1), None);
        }
    }

    #[test]
    fn long_words_and_clusters_keep_all_bytes() {
        let s = format!(
            "{} {}",
            "x".repeat(512),
            "a".to_owned() + &"\u{301}".repeat(150)
        );
        let units = TextUnits::new(&s);
        assert!(units.offsets.windows(2).all(|p| p[1] - p[0] <= 255));
        assert_eq!(units.offsets.last(), Some(&s.len()));
        assert_eq!(
            units
                .word_lengths(&s, 0)
                .iter()
                .map(|&n| usize::from(n))
                .sum::<usize>(),
            units.offsets.len() - 1
        );
    }
}

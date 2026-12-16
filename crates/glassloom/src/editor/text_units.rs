//! Convert the editor's byte offsets into selectable AccessKit characters.
use unicode_bidi::ParagraphBidiInfo;
#[cfg(any(target_os = "windows", test))]
use unicode_segmentation::UnicodeSegmentation;

pub(super) struct Run {
    pub start: usize,
    pub end: usize,
    pub rtl: bool,
    pub line_end: bool,
}

pub(super) struct TextUnits {
    pub(super) offsets: Vec<usize>,
    pub(super) runs: Vec<Run>,
}

impl TextUnits {
    #[cfg(any(gpui_accesskit, test))]
    pub(super) fn scalars(text: &str) -> Self {
        let offsets = text
            .char_indices()
            .map(|(i, _)| i)
            .chain([text.len()])
            .collect();
        // AccessKit stores word starts in one byte on Linux.
        Self::split(text, offsets, u8::MAX as usize)
    }

    #[cfg(any(target_os = "windows", test))]
    pub(super) fn new(text: &str) -> Self {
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
        Self::split(text, offsets, usize::MAX)
    }

    // Publish logical order to accessibility clients. Each run has one
    // embedding level, so character distances increase in reading order.
    fn split(text: &str, offsets: Vec<usize>, limit: usize) -> Self {
        let mut runs = Vec::new();
        let mut start = 0;
        let mut base = 0;
        for paragraph in text.split_inclusive('\n') {
            let levels = (!paragraph.is_ascii()).then(|| {
                ParagraphBidiInfo::new(paragraph, None).reordered_levels(0..paragraph.len())
            });
            let level = |unit: usize| {
                levels
                    .as_ref()
                    .map_or(0, |l| l[offsets[unit] - base].number())
            };
            let mut end = start;
            while offsets[end] < base + paragraph.len() {
                end += 1;
                let line_end = offsets[end] == base + paragraph.len();
                if line_end || end - start == limit || level(end) != level(start) {
                    runs.push(Run {
                        start,
                        end,
                        rtl: level(start) % 2 == 1,
                        line_end,
                    });
                    start = end;
                }
            }
            base += paragraph.len();
        }
        if runs.is_empty() {
            runs.push(Run {
                start: 0,
                end: 0,
                rtl: false,
                line_end: true,
            });
        }
        Self { offsets, runs }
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

#[cfg(test)]
mod tests {
    use super::*;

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

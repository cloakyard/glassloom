//! Convert the editor's byte offsets into selectable AccessKit characters.
use unicode_segmentation::UnicodeSegmentation;

pub(super) struct TextUnits {
    pub(super) offsets: Vec<usize>,
    pub(super) words: Vec<u8>,
}

impl TextUnits {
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
        let mut words = Vec::new();
        let mut length = 0u8;
        let mut starts = text.unicode_word_indices().map(|(i, _)| i).peekable();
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
        Self { offsets, words }
    }

    pub(super) fn character(&self, byte: usize) -> usize {
        self.offsets.partition_point(|&i| i < byte)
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
        assert_eq!(units.character(6), 3);
        assert_eq!(
            units.words.iter().map(|&n| usize::from(n)).sum::<usize>(),
            8
        );
        assert_eq!(TextUnits::new("lake lake").words, [5, 4]);
        assert_eq!(TextUnits::new("").offsets, [0]);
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
            units.words.iter().map(|&n| usize::from(n)).sum::<usize>(),
            units.offsets.len() - 1
        );
    }
}

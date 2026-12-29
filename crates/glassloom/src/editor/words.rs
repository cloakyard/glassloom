//! Word navigation, deletion and double-click selection share the same
//! Unicode boundaries. Start the iterator near the caret instead of
//! segmenting unrelated paragraphs on every key press.
use std::ops::Range;
use unicode_segmentation::UnicodeSegmentation;

// Restart only at a known break, never in a run of word-segment spaces
// (WB3d) or a CRLF pair (WB3). A space followed by combining marks or a
// joiner can be part of a longer segment. Keep the space on that side.
// Other Unicode whitespace may *join* words, e.g. narrow no-break space.
// Ideographic commas and full stops are ordinary non-joining punctuation
// (WB999). They give unspaced Japanese and Chinese text restart points too.
fn restart(text: &str, byte: usize, c: char) -> bool {
    match c {
        ' ' => !text[..byte].ends_with(char::is_whitespace),
        '\n' => !text[..byte].ends_with('\r'),
        '\r' | '\t' | '。' | '、' => true,
        _ => false,
    }
}

// Limit the extra work for long tokens without separators. Near the
// document edge the original scan is cheaper than finding a restart.
const PROBE: usize = 64;
const SHORT: usize = 8;

fn start(text: &str, at: usize) -> usize {
    if at < SHORT {
        return 0;
    }
    text[..text.floor_char_boundary(at)]
        .char_indices()
        .rev()
        .take(PROBE)
        .find(|&(i, c)| restart(text, i, c))
        .map_or(0, |(i, _)| i)
}

pub(super) fn next(text: &str, head: usize) -> usize {
    if head == text.len() {
        return head;
    }
    let base = start(text, head);
    text[base..]
        .unicode_word_indices()
        .find(|&(i, word)| i + word.len() > head - base)
        .map_or(text.len(), |(i, word)| base + i + word.len())
}

pub(super) fn previous(text: &str, head: usize) -> usize {
    if head == 0 {
        return 0;
    }
    let end = if text.len() - head < SHORT {
        text.len()
    } else {
        text[head..]
            .char_indices()
            .take(PROBE)
            .find(|&(i, c)| restart(text, head + i, c))
            .map_or(text.len(), |(i, _)| head + i)
    };
    text[..end]
        .unicode_word_indices()
        .rev()
        .find(|&(i, _)| i < head)
        .map_or(0, |(i, _)| i)
}

pub(super) fn segment(text: &str, at: usize) -> Option<Range<usize>> {
    let base = start(text, at);
    let tail = &text[base..];
    tail.split_word_bound_indices()
        .find(|&(i, word)| i + word.len() > at - base || i + word.len() == tail.len())
        .map(|(i, word)| base + i..base + i + word.len())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn check(text: &str) {
        let spans: Vec<_> = text
            .split_word_bound_indices()
            .map(|(i, w)| i..i + w.len())
            .collect();
        let words: Vec<_> = text
            .unicode_word_indices()
            .map(|(i, w)| i..i + w.len())
            .collect();
        for at in 0..=text.len() {
            let expected = spans.iter().find(|r| r.end > at || r.end == text.len());
            assert_eq!(segment(text, at).as_ref(), expected, "{text:?} at {at}");
            if text.is_char_boundary(at) {
                let following = words.iter().find(|r| r.end > at);
                assert_eq!(
                    next(text, at),
                    following.map_or(text.len(), |r| r.end),
                    "{text:?} at {at}"
                );
                let preceding = words.iter().rev().find(|r| r.start < at);
                assert_eq!(
                    previous(text, at),
                    preceding.map_or(0, |r| r.start),
                    "{text:?} at {at}"
                );
            }
        }
    }

    #[test]
    fn full_scan_agrees_at_separators_and_joiners() {
        for text in [
            "",
            "Word breaks\r\n\n\tsecond\rthird  \u{2003} \u{3000}   ",
            "أول طريق\tהסעה א'ב א\"ב 1\u{202f}234.56 l’été n\u{301}",
            "Lake tour  \u{345} \u{200d}Ⓜetro  ⛷️\u{200d}♀️  🇦🇺🇮🇳🇨",
            "終電で帰る。季節、しぐれ。漢字\u{3000}  かな",
        ] {
            check(text);
        }
    }

    #[test]
    fn probe_limit_never_truncates_the_word_or_a_run_of_spaces() {
        let token = "α".repeat(PROBE * 2 + 1);
        let spaces = " ".repeat(PROBE + 1);
        check(&format!("left {token}{spaces}right"));
    }
}

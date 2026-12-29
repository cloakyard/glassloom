//! Sparse UTF-8 styles. Plain bytes need no storage. Each edit shares its
//! old and new formatting with adjacent history entries.
use super::Editor;
use crate::CheckState;
use gpui::{FontStyle, FontWeight, TextAlign, TextRun, UnderlineStyle, px};
use std::{ops::Range, rc::Rc};

/// An attribute command targets the current selection. Alignment applies
/// to the whole document. A mixed selection becomes fully enabled.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GlassTextFormattingCommand {
    Bold,
    Italic,
    Underline,
    Clear,
    Align(TextAlign),
}
use GlassTextFormattingCommand as Command;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct GlassTextAttributes {
    pub bold: bool,
    pub italic: bool,
    pub underline: bool,
}

/// A non-plain run. The half-open UTF-8 range indexes GlassTextEditor::text().
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct GlassTextSpan {
    pub bytes: Range<usize>,
    pub attributes: GlassTextAttributes,
}

#[derive(Clone, Default, PartialEq, Eq)]
pub(crate) struct Formats {
    pub(crate) spans: Rc<Vec<GlassTextSpan>>,
    pub(crate) align: TextAlign,
}

pub(super) fn push(
    out: &mut Vec<GlassTextSpan>,
    bytes: Range<usize>,
    attributes: GlassTextAttributes,
) {
    if bytes.is_empty() || attributes == Default::default() {
        return;
    }
    if let Some(last) = out.last_mut()
        && last.bytes.end == bytes.start
        && last.attributes == attributes
    {
        last.bytes.end = bytes.end;
    } else {
        out.push(GlassTextSpan { bytes, attributes });
    }
}

impl Formats {
    pub(super) fn memory(&self) -> usize {
        self.spans.len() * std::mem::size_of::<GlassTextSpan>()
    }
    pub(super) fn visit(
        &self,
        range: Range<usize>,
        mut f: impl FnMut(Range<usize>, GlassTextAttributes),
    ) {
        self.visit_until(range, |bytes, attributes| {
            f(bytes, attributes);
            false
        });
    }

    // A command can stop at the first conflicting style. The full traversal
    // used for painting and document snapshots still visits every plain gap.
    fn visit_until(
        &self,
        range: Range<usize>,
        mut stop: impl FnMut(Range<usize>, GlassTextAttributes) -> bool,
    ) {
        let mut at = range.start;
        let i = self.spans.partition_point(|s| s.bytes.end <= at);
        for span in &self.spans[i..] {
            if span.bytes.start >= range.end {
                break;
            }
            if at < span.bytes.start {
                if stop(at..span.bytes.start, Default::default()) {
                    return;
                }
                at = span.bytes.start;
            }
            let end = range.end.min(span.bytes.end);
            if at < end && stop(at..end, span.attributes) {
                return;
            }
            at = end;
        }
        if at < range.end {
            stop(at..range.end, Default::default());
        }
    }
    fn at(&self, byte: usize) -> GlassTextAttributes {
        let i = self.spans.partition_point(|s| s.bytes.end <= byte);
        self.spans
            .get(i)
            .filter(|s| s.bytes.start <= byte)
            .map(|s| s.attributes)
            .unwrap_or_default()
    }
    pub(crate) fn state(&self, range: Range<usize>, command: Command) -> CheckState {
        if let Command::Align(align) = command {
            return (self.align == align).into();
        }
        let (mut yes, mut no) = (false, false);
        self.visit_until(range, |_, attr| {
            let on = match command {
                Command::Bold => attr.bold,
                Command::Italic => attr.italic,
                Command::Underline => attr.underline,
                Command::Clear => attr == Default::default(),
                Command::Align(_) => unreachable!(),
            };
            yes |= on;
            no |= !on;
            yes && no
        });
        if yes && no {
            CheckState::Mixed
        } else {
            yes.into()
        }
    }
    fn changed(&self, len: usize, range: Range<usize>, command: Command) -> Self {
        if let Command::Align(align) = command {
            return Self {
                align,
                ..self.clone()
            };
        }
        let enabled =
            command != Command::Clear && self.state(range.clone(), command) != CheckState::On;
        let mut out = Vec::new();
        self.visit(0..range.start, |r, a| push(&mut out, r, a));
        self.visit(range.clone(), |r, mut a| {
            match command {
                Command::Bold => a.bold = enabled,
                Command::Italic => a.italic = enabled,
                Command::Underline => a.underline = enabled,
                Command::Clear => a = Default::default(),
                Command::Align(_) => unreachable!(),
            }
            push(&mut out, r, a)
        });
        self.visit(range.end..len, |r, a| push(&mut out, r, a));
        Self {
            align: self.align,
            spans: Rc::new(out),
        }
    }
    // Replacements are ordered and disjoint. Preserve every untouched run
    // between matches. Insertions inherit the preceding character on this line.
    pub(super) fn replacing(
        &self,
        text: &str,
        edits: impl IntoIterator<Item = Range<usize>>,
        len: usize,
    ) -> Self {
        if self.spans.is_empty() {
            return self.clone();
        }
        let mut out = Vec::new();
        let (mut src, mut dst) = (0, 0);
        for range in edits {
            self.visit(src..range.start, |r, a| {
                push(&mut out, dst + (r.start - src)..dst + (r.end - src), a)
            });
            dst += range.start - src;
            let at =
                if range.is_empty() && range.start > 0 && text.as_bytes()[range.start - 1] != b'\n'
                {
                    range.start - 1
                } else {
                    range.start
                };
            push(&mut out, dst..dst + len, self.at(at));
            src = range.end;
            dst += len;
        }
        self.visit(src..text.len(), |r, a| {
            push(&mut out, dst + (r.start - src)..dst + (r.end - src), a)
        });
        Self {
            align: self.align,
            spans: Rc::new(out),
        }
    }
    pub(super) fn runs(&self, range: Range<usize>, style: &TextRun) -> Vec<TextRun> {
        let mut out = Vec::new();
        self.visit(range, |r, a| {
            let mut run = style.clone();
            run.len = r.len();
            if a.bold {
                run.font.weight = FontWeight::BOLD;
            }
            if a.italic {
                run.font.style = FontStyle::Italic;
            }
            if a.underline {
                run.underline = Some(UnderlineStyle {
                    thickness: px(1.),
                    color: None,
                    wavy: false,
                });
            }
            out.push(run);
        });
        if out.is_empty() {
            let mut empty = style.clone();
            empty.len = 0;
            out.push(empty);
        }
        out
    }
}

impl Editor {
    pub(crate) fn format(&mut self, command: Command) -> bool {
        if self.marked.is_some() || self.document.is_none() {
            return false;
        }
        let range = self.selection();
        let next = self
            .formats
            .changed(self.text.len(), range.clone(), command);
        if next == self.formats {
            return false;
        }
        if let Some(history) = &mut self.history {
            history.format(range, self.formats.clone(), next.clone());
        }
        self.formats = next;
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn note(text: &str) -> Editor {
        let mut e = Editor {
            document: Some(Default::default()),
            ..Editor::new(false)
        };
        e.reset(text);
        e
    }

    #[test]
    fn commands_stop_on_mixed_runs_and_treat_plain_gaps_as_content() {
        let mut e = note("abcde");
        e.select(1..3);
        e.format(Command::Bold);
        e.select(2..4);
        e.format(Command::Underline);
        let f = &e.formats;
        // A uniform command can span several different style runs.
        assert_eq!(f.state(1..3, Command::Bold), CheckState::On);
        assert_eq!(f.state(2..4, Command::Underline), CheckState::On);
        assert_eq!(f.state(1..4, Command::Clear), CheckState::Off);
        assert_eq!(f.state(0..1, Command::Clear), CheckState::On);
        assert_eq!(f.state(0..5, Command::Italic), CheckState::Off);
        assert_eq!(f.state(0..5, Command::Clear), CheckState::Mixed);
        assert_eq!(f.state(0..5, Command::Bold), CheckState::Mixed);
        assert_eq!(f.state(2..5, Command::Underline), CheckState::Mixed);
        assert_eq!(f.state(2..2, Command::Bold), CheckState::Off);
        let mut seen = Vec::new();
        f.visit_until(0..5, |r, a| {
            seen.push(r);
            a.bold
        });
        assert_eq!(seen, vec![0..1, 1..2]);
    }

    #[test]
    fn overlapping_styles_coalesce_and_history_branches_on_alignment() {
        let mut e = note("aé🌊");
        e.select(0..3);
        e.format(Command::Bold);
        e.select(1..7);
        assert_eq!(
            e.formats.state(e.selection(), Command::Bold),
            CheckState::Mixed
        );
        e.format(Command::Italic);
        assert_eq!(e.formats.spans.len(), 3);
        e.format(Command::Bold);
        assert_eq!(e.formats.spans.len(), 2);
        assert_eq!(e.formats.spans[1].bytes, 1..7);
        e.format(Command::Clear);
        assert_eq!(e.formats.spans[0].bytes, 0..1);
        e.replay(false);
        e.select(7..7);
        assert!(!e.format(Command::Underline));
        assert!(e.can_replay(true));
        assert!(e.format(Command::Align(TextAlign::Right)));
        assert!(!e.can_replay(true));
        e.replay(false);
        assert_eq!(e.formats.align, TextAlign::Left);
        e.replay(false);
        assert_eq!(e.units(e.selection()), 1..4);
        assert_eq!(
            e.formats.state(e.selection(), Command::Bold),
            CheckState::Mixed
        );
    }

    #[test]
    fn clearing_preedit_restores_reversed_selection_styles_and_redo() {
        let mut e = note("A אבג 🌊");
        e.select(4..6);
        e.format(Command::Underline);
        let original = e.formats.clone();
        e.select(2..8);
        e.replace_separately("中国");
        e.replay(false);
        e.anchor = 8;
        e.head = 2;
        e.caret_end = Some(2);
        e.replace(None, "zhong", true, None);
        e.replace(None, "zhong guo", true, None);
        e.replace(None, "", true, None);
        e.replace(None, "", true, None);
        assert_eq!(e.text, "A אבג 🌊");
        assert_eq!((e.anchor, e.head, e.caret_end), (8, 2, Some(2)));
        assert!(e.formats == original);
        e.replay(true);
        assert_eq!(e.text, "A 中国 🌊");
        e.replay(false);
        e.replay(false);
        assert!(e.formats.spans.is_empty());
        assert!(!e.can_replay(false));
    }

    #[test]
    fn cancelled_composition_restores_mixed_runs_and_original_undo_boundary() {
        let mut e = note("a🌊b");
        e.select(1..5);
        e.format(Command::Underline);
        let original = e.formats.spans.clone();
        e.select(0..6);
        e.replace(None, "え🌱き", true, Some(1..3));
        assert_eq!(&e.text[e.selection()], "🌱");
        assert!(!e.format(Command::Bold));
        assert!(e.find("え", false).is_none());
        assert_eq!(e.replace_matches("え", "x"), 0);
        e.replace(None, "a🌊b", false, None);
        assert_eq!(e.formats.spans, original);
        e.replay(false);
        assert!(e.formats.spans.is_empty());
        assert_eq!(e.text, "a🌊b");
        assert!(!e.can_replay(false));
        e.replay(true);
        assert_eq!(e.formats.spans, original);
    }

    #[test]
    fn equivalent_replace_all_keeps_mixed_styles_selection_and_history() {
        let mut e = note("ab\nab\n");
        e.select(1..2);
        e.format(Command::Bold);
        e.select(4..5);
        e.format(Command::Italic);
        e.replay(false);
        e.select(2..5);
        let original = e.formats.clone();
        for replacement in ["ab\n", "ab\r", "ab\r\n"] {
            assert_eq!(e.replace_matches("ab\n", replacement), 0);
            assert_eq!(e.text, "ab\nab\n");
            assert_eq!(e.selection(), 2..5);
            assert!(e.formats == original);
            assert!(e.can_replay(true));
        }
        e.replay(true);
        assert_eq!(e.formats.spans.len(), 2);
        assert_eq!(e.replace_matches("ab\nab", "🌊\r\n"), 1);
        assert_eq!(e.text, "🌊\n\n");
        e.replay(false);
        assert_eq!(e.formats.spans.len(), 2);
        assert_eq!(e.text, "ab\nab\n");
    }

    #[test]
    fn multiline_search_wraps_and_replace_all_preserves_the_styled_gap() {
        let mut e = note("é\r\n🌊\té\r!");
        assert_eq!(e.text, "é\n🌊\té\n!");
        for (backward, expect) in [(false, 0..2), (false, 5..7), (false, 0..2), (true, 5..7)] {
            e.find("é\n", backward).unwrap();
            assert_eq!(e.units(e.selection()), expect);
        }
        e.select(e.bytes(2..4));
        e.format(Command::Italic);
        assert_eq!(e.replace_matches("é\n", "ab\r\nc"), 2);
        assert_eq!(e.text, "ab\nc🌊\tab\nc!");
        assert_eq!(e.formats.spans[0].bytes, 4..8);
        e.replay(false);
        assert_eq!(e.text, "é\n🌊\té\n!");
        assert_eq!(e.formats.spans[0].bytes, 3..7);
        e.replay(true);
        assert_eq!(&e.text[e.formats.spans[0].bytes.clone()], "🌊");
        e.select(8..8);
        e.replace(None, "x", false, None);
        e.replace(None, "y", false, None);
        assert_eq!(e.formats.spans[0].bytes, 4..10);
        e.replay(false);
        assert_eq!(e.formats.spans[0].bytes, 4..8);
    }

    #[test]
    fn large_styled_input_evicts_history_without_corrupting_later_undo() {
        let mut e = note("a");
        e.select(0..1);
        e.format(Command::Bold);
        e.select(1..1);
        e.replace(None, &"x".repeat(1024 * 1024), false, None);
        assert!(!e.can_replay(false));
        e.replace(None, "y", false, None);
        e.replay(false);
        assert_eq!(e.text.len(), 1024 * 1024 + 1);
        assert_eq!(e.formats.spans[0].bytes, 0..e.text.len());
    }
}

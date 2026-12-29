//! A document can cross threads without carrying live GPUI state or undo history.
use super::{Editor, Formats, GlassTextSpan, format::push};
use gpui::TextAlign;
use std::{ops::Range, rc::Rc};

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum GlassTextDocumentError {
    /// Store LF line breaks before computing UTF-8 offsets.
    CarriageReturn,
    /// Index of the first empty, overlapping, unsorted or invalid UTF-8 range.
    InvalidSpan(usize),
}

impl std::fmt::Display for GlassTextDocumentError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::CarriageReturn => f.write_str("use LF line endings for styled text"),
            Self::InvalidSpan(i) => write!(f, "invalid text span at index {i}"),
        }
    }
}

impl std::error::Error for GlassTextDocumentError {}

/// Owned text, sparse style runs and whole-document alignment. An application can
/// store these parts in its own format, and validate them before opening a note.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct GlassTextDocument {
    text: String,
    spans: Vec<GlassTextSpan>,
    alignment: TextAlign,
}

impl GlassTextDocument {
    /// Accept nonempty, ordered, disjoint UTF-8 byte ranges. Adjacent equal
    /// attributes merge. Plain text needs no spans. Use LF for paragraph breaks.
    pub fn new(
        text: impl Into<String>,
        spans: impl IntoIterator<Item = GlassTextSpan>,
        alignment: TextAlign,
    ) -> Result<Self, GlassTextDocumentError> {
        let text = text.into();
        if text.contains('\r') {
            return Err(GlassTextDocumentError::CarriageReturn);
        }
        let mut end = 0;
        let mut runs = Vec::new();
        for (i, span) in spans.into_iter().enumerate() {
            let r = span.bytes;
            if r.start < end || r.is_empty() || text.get(r.clone()).is_none() {
                return Err(GlassTextDocumentError::InvalidSpan(i));
            }
            end = r.end;
            push(&mut runs, r, span.attributes);
        }
        Ok(Self {
            text,
            spans: runs,
            alignment,
        })
    }

    pub fn text(&self) -> &str {
        &self.text
    }
    pub fn spans(&self) -> &[GlassTextSpan] {
        &self.spans
    }
    pub fn alignment(&self) -> TextAlign {
        self.alignment
    }
}

impl Editor {
    pub(crate) fn snapshot(&self, range: Range<usize>) -> GlassTextDocument {
        let mut spans = Vec::new();
        self.formats.visit(range.clone(), |r, a| {
            push(&mut spans, r.start - range.start..r.end - range.start, a);
        });
        GlassTextDocument {
            text: self.text[range].to_owned(),
            spans,
            alignment: self.formats.align,
        }
    }

    pub(crate) fn open_document(&mut self, doc: GlassTextDocument) {
        debug_assert!(self.document.is_some());
        let end = doc.text.len();
        *self = Self {
            document: Some(Default::default()),
            formats: Formats {
                spans: Rc::new(doc.spans),
                align: doc.alignment,
            },
            text: doc.text,
            anchor: end,
            head: end,
            ..Self::new(false)
        };
    }

    // Pasting a styled fragment keeps destination alignment, including when
    // every byte is replaced. Plain gaps explicitly clear inherited attributes.
    pub(crate) fn paste_document(&mut self, doc: &GlassTextDocument) {
        if self.document.is_none() {
            self.replace_separately(doc.text());
            return;
        }
        let range = self.selection();
        let mut spans = Vec::new();
        self.formats
            .visit(0..range.start, |r, a| push(&mut spans, r, a));
        for span in &doc.spans {
            push(
                &mut spans,
                range.start + span.bytes.start..range.start + span.bytes.end,
                span.attributes,
            );
        }
        let after = range.start + doc.text.len();
        self.formats.visit(range.end..self.text.len(), |r, a| {
            push(
                &mut spans,
                after + (r.start - range.end)..after + (r.end - range.end),
                a,
            )
        });
        let formats = Formats {
            spans: Rc::new(spans),
            align: self.formats.align,
        };
        self.break_group();
        self.replace_styled(None, doc.text(), false, None, Some(formats));
        self.break_group();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{GlassFieldClipboard, GlassTextAttributes, GlassTextFormattingCommand as Command};

    fn bold(bytes: Range<usize>) -> GlassTextSpan {
        GlassTextSpan {
            bytes,
            attributes: GlassTextAttributes {
                bold: true,
                ..Default::default()
            },
        }
    }

    fn note(text: &str) -> Editor {
        let mut editor = Editor {
            document: Some(Default::default()),
            ..Editor::new(false)
        };
        editor.reset(text);
        editor
    }

    #[test]
    fn validate_before_open_and_round_trip_unicode_styles() {
        let sample = "🌊a\né";
        let load = |spans| GlassTextDocument::new(sample, spans, TextAlign::Center);
        for bytes in [1..4, 4..4, 6..7, 5..10] {
            assert_eq!(
                load(vec![bold(bytes)]),
                Err(GlassTextDocumentError::InvalidSpan(0))
            );
        }
        assert_eq!(
            load(vec![bold(0..5), bold(4..6)]),
            Err(GlassTextDocumentError::InvalidSpan(1))
        );
        assert_eq!(
            GlassTextDocument::new("x\r\n", [], TextAlign::Left),
            Err(GlassTextDocumentError::CarriageReturn)
        );
        let original = load(vec![bold(0..4), bold(4..5), bold(6..8)]).unwrap();
        assert_eq!(original.spans(), &[bold(0..5), bold(6..8)]);
        let mut e = note("old");
        e.replace(None, "x", true, None);
        e.open_document(original.clone());
        assert_eq!(e.selection(), 8..8);
        assert!(e.marked.is_none() && !e.can_replay(false));
        assert_eq!(e.snapshot(0..e.text.len()), original);
        e.select(0..5);
        e.format(Command::Italic);
        assert_eq!(original.spans()[0], bold(0..5));
        e.replay(false);
        assert_eq!(e.snapshot(0..e.text.len()), original);
    }

    #[test]
    fn clipboard_availability_follows_plain_and_styled_changes_across_handles() {
        let board = GlassFieldClipboard::default();
        let other = board.clone();
        assert!(!board.has_text());
        other.set_text(Some(String::new()));
        assert!(!board.has_text());
        other.set_text(Some(" ".repeat(8192)));
        assert!(board.has_text());
        let mut source = note("📝");
        source.select(0..0);
        other.copy_from(&source);
        assert!(!board.has_text());
        source.select(0..4);
        other.copy_from(&source);
        assert!(board.has_text());
        assert_eq!(board.text().as_deref(), Some("📝"));
        other.set_text(None);
        assert!(!board.has_text());
    }

    #[test]
    fn clearing_a_pending_paste_preserves_selection_styles_and_history() {
        let board = GlassFieldClipboard::default();
        let other = board.clone();
        let mut styled = note("a🌱b");
        styled.select(1..5);
        styled.format(Command::Bold);
        styled.replace_separately("x");
        styled.replay(false);
        assert!(styled.can_replay(true));
        let mut plain = Editor::new(false);
        plain.reset("a🌱b");
        let mut masked = Editor::new(true);
        masked.reset("a🌱b");
        for editor in [&mut plain, &mut masked, &mut styled] {
            editor.select(1..5);
            let before = editor.snapshot(0..editor.text.len());
            let history = (editor.can_replay(false), editor.can_replay(true));
            for empty in [None, Some(String::new())] {
                board.set_text(Some("ready".into()));
                assert!(board.has_text());
                other.set_text(empty);
                assert!(!board.paste_into(editor));
            }
            other.copy_from(&note(""));
            assert!(!board.paste_into(editor));
            assert_eq!(editor.selection(), 1..5);
            assert_eq!(editor.snapshot(0..editor.text.len()), before);
            assert_eq!((editor.can_replay(false), editor.can_replay(true)), history);
            other.set_text(Some(" ".into()));
            assert!(board.paste_into(editor));
            assert_eq!(editor.text, "a b");
        }
    }

    #[test]
    fn private_clipboard_clips_and_rebases_styles_without_changing_alignment() {
        let board = GlassFieldClipboard::default();
        let mut source = note("a🌱\nb");
        source.select(0..5);
        source.format(Command::Bold);
        source.select(1..6);
        board.copy_from(&source);
        assert_eq!(board.text().as_deref(), Some("🌱\n"));
        let mut e = note("éxyz");
        e.select(0..5);
        e.format(Command::Bold);
        e.format(Command::Align(TextAlign::Right));
        e.select(2..4);
        assert!(board.paste_into(&mut e));
        assert_eq!(e.text, "é🌱\nz");
        assert_eq!(e.formats.align, TextAlign::Right);
        assert_eq!(*e.formats.spans, [bold(0..6), bold(7..8)]);
        e.replay(false);
        assert_eq!(e.text, "éxyz");
        assert_eq!(*e.formats.spans, [bold(0..5)]);
        e.replay(true);
        assert_eq!(e.text, "é🌱\nz");
        let mut field = Editor::new(false);
        board.paste_into(&mut field);
        assert_eq!(field.text, "🌱 ");
        assert!(field.formats.spans.is_empty());
    }

    #[test]
    fn changing_only_pasted_attributes_is_undoable_and_replacing_clipboard_clears_styles() {
        let board = GlassFieldClipboard::default();
        let mut source = note("ink");
        source.select(0..3);
        source.format(Command::Bold);
        board.copy_from(&source);
        let mut e = note("ink");
        e.select(0..3);
        board.paste_into(&mut e);
        assert_eq!(*e.formats.spans, [bold(0..3)]);
        e.replay(false);
        assert!(e.formats.spans.is_empty());
        e.replay(true);
        assert_eq!(*e.formats.spans, [bold(0..3)]);
        board.set_text(Some("x".into()));
        let mut plain = note("");
        board.paste_into(&mut plain);
        assert_eq!(plain.text, "x");
        assert!(plain.formats.spans.is_empty());
    }
}

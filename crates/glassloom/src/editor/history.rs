//! Store replacements rather than whole field snapshots. Secure editors never
//! create a history. A new edit discards the redo branch.
use super::{Editor, Formats};
use std::collections::VecDeque;
use std::ops::Range;

const MAX_EDITS: usize = 100;
const MAX_BYTES: usize = 1024 * 1024;

struct Edit {
    at: usize,
    removed: String,
    inserted: String,
    before: Formats,
    after: Formats,
    style_range: Option<Range<usize>>,
}

impl Edit {
    fn bytes(&self) -> usize {
        self.removed.len() + self.inserted.len() + self.before.memory() + self.after.memory()
    }
}

#[derive(Default)]
pub(super) struct History {
    undo: VecDeque<Edit>,
    redo: Vec<Edit>,
    grouping: bool,
    bytes: usize,
}

impl History {
    pub(super) fn stop(&mut self) {
        self.grouping = false;
    }

    fn discard_redo(&mut self) {
        for edit in self.redo.drain(..) {
            self.bytes -= edit.bytes();
        }
    }
    fn trim(&mut self) {
        while self.undo.len() > MAX_EDITS || self.bytes > MAX_BYTES {
            self.bytes -= self.undo.pop_front().unwrap().bytes();
        }
    }
    pub(super) fn format(&mut self, range: Range<usize>, before: Formats, after: Formats) {
        self.stop();
        self.discard_redo();
        let edit = Edit {
            at: range.start,
            removed: String::new(),
            inserted: String::new(),
            before,
            after,
            style_range: Some(range),
        };
        self.bytes += edit.bytes();
        self.undo.push_back(edit);
        self.trim();
    }
    pub(super) fn record(
        &mut self,
        at: usize,
        old: &str,
        value: &str,
        before: Formats,
        after: Formats,
    ) {
        self.discard_redo();
        if old.len().saturating_add(value.len()) > MAX_BYTES {
            *self = Self::default();
            return;
        }
        let mut merged = false;
        if self.grouping
            && let Some(prev) = self.undo.back_mut()
        {
            let bytes = prev.bytes();
            if old.is_empty() && !prev.inserted.is_empty() && prev.at + prev.inserted.len() == at {
                prev.inserted.push_str(value);
                merged = true;
            } else if value.is_empty() && prev.inserted.is_empty() {
                if at + old.len() == prev.at {
                    prev.at = at;
                    prev.removed.insert_str(0, old);
                    merged = true;
                } else if at == prev.at {
                    prev.removed.push_str(old);
                    merged = true;
                }
            }
            if merged {
                prev.after = after.clone();
            }
            self.bytes = self.bytes - bytes + prev.bytes();
        }
        if !merged {
            self.undo.push_back(Edit {
                at,
                removed: old.to_owned(),
                inserted: value.to_owned(),
                before,
                after,
                style_range: None,
            });
            self.bytes += self.undo.back().unwrap().bytes();
        }
        self.grouping = true;
        self.trim();
    }
}

impl Editor {
    pub(crate) fn new(masked: bool) -> Self {
        Self {
            history: (!masked).then(History::default),
            ..Self::default()
        }
    }

    pub(crate) fn reset(&mut self, text: &str) {
        let masked = self.history.is_none();
        *self = Self {
            document: self.document.take().map(|_| Default::default()),
            ..Self::default()
        };
        self.replace(None, text, false, None);
        self.history = (!masked).then(History::default);
    }

    pub(crate) fn break_group(&mut self) {
        if let Some(history) = &mut self.history {
            history.stop();
        }
    }

    pub(crate) fn replace_separately(&mut self, value: &str) {
        self.break_group();
        self.replace(None, value, false, None);
        self.break_group();
    }

    pub(crate) fn history_key(&mut self, key: &str, mods: &gpui::Modifiers) -> bool {
        let primary = if cfg!(target_os = "macos") {
            mods.platform && !mods.control
        } else {
            mods.control && !mods.platform
        };
        if !primary || mods.alt {
            return false;
        }
        let redo = match key {
            "z" => mods.shift,
            "y" if !cfg!(target_os = "macos") && !mods.shift => true,
            _ => return false,
        };
        self.replay(redo);
        true
    }

    pub(crate) fn can_replay(&self, redo: bool) -> bool {
        self.history.as_ref().is_some_and(|history| {
            if redo {
                !history.redo.is_empty()
            } else {
                !history.undo.is_empty()
            }
        })
    }

    pub(crate) fn replay(&mut self, redo: bool) {
        if self.marked.is_some() {
            return;
        }
        let Some(history) = &mut self.history else {
            return;
        };
        history.stop();
        if redo {
            let Some(edit) = history.redo.pop() else {
                return;
            };
            self.text
                .replace_range(edit.at..edit.at + edit.removed.len(), &edit.inserted);
            self.head = edit.at + edit.inserted.len();
            self.anchor = self.head;
            self.formats = edit.after.clone();
            if let Some(r) = &edit.style_range {
                self.anchor = r.start;
                self.head = r.end;
            }
            history.undo.push_back(edit);
        } else {
            let Some(edit) = history.undo.pop_back() else {
                return;
            };
            self.text
                .replace_range(edit.at..edit.at + edit.inserted.len(), &edit.removed);
            self.anchor = edit.at;
            self.head = edit.at + edit.removed.len();
            self.formats = edit.before.clone();
            if let Some(r) = &edit.style_range {
                self.anchor = r.start;
                self.head = r.end;
            }
            history.redo.push(edit);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn undo_restores_selected_word_and_typing_branches() {
        let mut e = Editor::new(false);
        e.reset("lake lake");
        e.pointer(7, 2, false, false);
        e.replace(None, "l", false, None);
        e.replace(None, "a", false, None);
        e.replay(false);
        assert_eq!(e.text, "lake lake");
        assert_eq!(e.selection(), 5..9);
        e.replay(true);
        assert_eq!(e.text, "lake la");
        assert_eq!(e.selection(), 7..7);
        e.replay(false);
        e.replace(None, "k", false, None);
        e.replay(true);
        assert_eq!(e.text, "lake k");
        e.replay(false);
        e.replay(false);
        assert_eq!(e.text, "lake lake");
    }

    #[test]
    fn grouped_deletion_restores_full_graphemes_in_both_directions() {
        for right in [false, true] {
            let mut e = Editor::new(false);
            e.reset("👩‍💻e\u{301}");
            if right {
                e.select(0..0);
            }
            e.delete(right);
            e.delete(right);
            assert!(e.text.is_empty());
            e.replay(false);
            assert_eq!(e.text, "👩‍💻e\u{301}");
            assert_eq!(e.units(e.selection()), 0..7);
            e.replay(true);
            assert!(e.text.is_empty());
        }
    }

    #[test]
    fn cancelling_marked_text_does_not_consume_undo() {
        let mut e = Editor::new(false);
        e.replace(None, "a", false, None);
        e.replace(None, "え", true, None);
        e.replace(None, "", false, None);
        e.replay(false);
        assert!(e.text.is_empty());
        e.replay(true);
        assert_eq!(e.text, "a");
        assert_eq!(e.history.as_ref().unwrap().bytes, 1);
    }

    #[test]
    fn unmark_commits_once_and_reset_discards_an_unfinished_mark() {
        for masked in [false, true] {
            let mut e = Editor::new(masked);
            e.reset("a🌊b");
            e.select(1..5);
            e.replace(None, "x", true, None);
            e.replace(None, "", true, None);
            assert_eq!(&e.text[e.selection()], "🌊");
            e.replace(None, "zh", true, None);
            e.replace(None, "中", true, None);
            e.unmark();
            assert_eq!(e.text, "a中b");
            assert_eq!(e.can_replay(false), !masked);
            e.replay(false);
            assert_eq!(e.text, if masked { "a中b" } else { "a🌊b" });
            assert!(!e.can_replay(false));
            e.replace(None, "draft", true, None);
            e.reset("new");
            e.replace(None, "", true, None);
            assert_eq!(e.text, "new");
        }
    }

    #[cfg(gpui_accesskit)]
    #[test]
    fn delete_marked_range_restores_selection_without_blocking_plain_deletes() {
        let mut e = Editor::new(false);
        e.reset("a🌊b");
        e.select(1..5);
        e.replace(None, "え", true, None);
        e.replace(Some(1..2), "", false, None);
        assert_eq!(&e.text[e.selection()], "🌊");
        e.replace(Some(1..3), "", false, None);
        assert_eq!(e.text, "ab");
    }

    #[test]
    fn composition_is_atomic_and_paste_has_its_own_group() {
        let mut e = Editor::new(false);
        e.replace(None, "a", false, None);
        e.replace(None, "e", true, None);
        e.replace(None, "えき", true, None);
        e.replay(false);
        assert_eq!(e.text, "aえき");
        e.replace(None, "駅", false, None);
        e.replace_separately("a\nb");
        e.replay(false);
        assert_eq!(e.text, "a駅");
        e.replay(false);
        assert_eq!(e.text, "a");
        e.replay(true);
        e.replay(true);
        assert_eq!(e.text, "a駅a b");
    }

    #[test]
    fn masked_edits_and_programmatic_resets_keep_no_history() {
        let mut e = Editor::new(true);
        e.reset("two words");
        e.pointer(5, 2, false, true);
        assert_eq!(e.selection(), 0..9);
        e.replace_separately("value");
        e.delete(false);
        e.replay(false);
        assert!(e.history.is_none());
        assert_eq!(e.text, "valu");
        let mut plain = Editor::new(false);
        plain.replace(None, "before", false, None);
        plain.reset("after");
        plain.replay(false);
        assert_eq!(plain.text, "after");
    }

    #[test]
    fn bounded_history_never_replays_across_an_oversized_replacement() {
        let mut e = Editor::new(false);
        for _ in 0..=MAX_EDITS {
            e.replace_separately("x");
        }
        for _ in 0..=MAX_EDITS {
            e.replay(false);
        }
        assert_eq!(e.text, "x");
        e.replace_separately("y");
        e.replace_separately(&"a".repeat(MAX_BYTES + 1));
        e.replay(false);
        assert_eq!(e.text.len(), MAX_BYTES + 3);
    }
}

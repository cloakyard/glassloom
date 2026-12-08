//! Store replacements rather than whole field snapshots. Secure editors never
//! create a history. A new edit discards the redo branch.
use super::Editor;
use std::collections::VecDeque;
use std::ops::Range;

const MAX_EDITS: usize = 100;
const MAX_BYTES: usize = 1024 * 1024;

struct Edit {
    at: usize,
    removed: String,
    inserted: String,
}

impl Edit {
    fn bytes(&self) -> usize {
        self.removed.len() + self.inserted.len()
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

    pub(super) fn record(&mut self, text: &str, range: Range<usize>, value: &str, composing: bool) {
        let old = &text[range.clone()];
        if old == value {
            return;
        }
        for edit in self.redo.drain(..) {
            self.bytes -= edit.bytes();
        }
        if old.len().saturating_add(value.len()) > MAX_BYTES {
            *self = Self::default();
            return;
        }
        let mut merged = false;
        if self.grouping
            && let Some(prev) = self.undo.back_mut()
        {
            let bytes = prev.bytes();
            if composing && prev.at == range.start && prev.inserted == old {
                prev.inserted = value.to_owned();
                merged = true;
            } else if !composing
                && old.is_empty()
                && !prev.inserted.is_empty()
                && prev.at + prev.inserted.len() == range.start
            {
                prev.inserted.push_str(value);
                merged = true;
            } else if !composing && value.is_empty() && prev.inserted.is_empty() {
                if range.end == prev.at {
                    prev.at = range.start;
                    prev.removed.insert_str(0, old);
                    merged = true;
                } else if range.start == prev.at {
                    prev.removed.push_str(old);
                    merged = true;
                }
            }
            self.bytes = self.bytes - bytes + prev.bytes();
            // An input method can replace its marked range with the original
            // text when cancelled. Do not leave an invisible step in Undo.
            if merged && prev.inserted == prev.removed {
                self.bytes -= self.undo.pop_back().unwrap().bytes();
                self.stop();
                return;
            }
        }
        if !merged {
            self.undo.push_back(Edit {
                at: range.start,
                removed: old.to_owned(),
                inserted: value.to_owned(),
            });
            self.bytes += old.len() + value.len();
        }
        self.grouping = true;
        while self.undo.len() > MAX_EDITS || self.bytes > MAX_BYTES {
            self.bytes -= self.undo.pop_front().unwrap().bytes();
        }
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
        *self = Self::default();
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

    fn replay(&mut self, redo: bool) {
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
            history.undo.push_back(edit);
        } else {
            let Some(edit) = history.undo.pop_back() else {
                return;
            };
            self.text
                .replace_range(edit.at..edit.at + edit.inserted.len(), &edit.removed);
            self.anchor = edit.at;
            self.head = edit.at + edit.removed.len();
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

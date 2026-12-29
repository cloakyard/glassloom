//! Expose only operations that are legal on the current editor. GPUI
//! validates native menu items by looking for handlers on the focus path.
use super::Editor;
use crate::{GlassFieldClipboard, commands};
use gpui::{App, ClipboardItem, Context, prelude::*};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum EditCommand {
    Undo,
    Redo,
    Cut,
    Copy,
    Paste,
    SelectAll,
}

impl EditCommand {
    /// GPUI dispatches matching bindings first. Handle standard editing keys
    /// that reach a standalone field or search view without an Edit menu.
    pub(crate) fn shortcut(key: &str, mods: gpui::Modifiers) -> Option<Self> {
        let primary = if cfg!(target_os = "macos") {
            mods.platform && !mods.control
        } else {
            mods.control && !mods.platform
        };
        if !primary || mods.alt || mods.function {
            return None;
        }
        match (key, mods.shift) {
            ("z", false) => Some(Self::Undo),
            ("z", true) => Some(Self::Redo),
            ("y", false) if !cfg!(target_os = "macos") => Some(Self::Redo),
            ("x", false) => Some(Self::Cut),
            ("c", false) => Some(Self::Copy),
            ("v", false) => Some(Self::Paste),
            ("a", false) => Some(Self::SelectAll),
            _ => None,
        }
    }
}

impl Editor {
    fn allows(&self, command: EditCommand) -> bool {
        if self.marked.is_some() {
            return false;
        }
        match command {
            EditCommand::Undo => self.can_replay(false),
            EditCommand::Redo => self.can_replay(true),
            // Masked editors never own history or permit exports.
            EditCommand::Cut | EditCommand::Copy => {
                self.history.is_some() && !self.selection().is_empty()
            }
            // Avoid probing the system clipboard at every render. Check its
            // current contents on activation, including for a native menu.
            EditCommand::Paste => true,
            EditCommand::SelectAll => !self.text.is_empty(),
        }
    }

    pub(crate) fn with_commands<T: 'static, E: InteractiveElement>(
        &self,
        element: E,
        cx: &Context<T>,
        apply: fn(&mut T, EditCommand, &mut Context<T>),
    ) -> E {
        // Include masked, empty and composing editors, even when they
        // currently have no available clipboard or undo action.
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let element = element.key_context(crate::focus::EDITOR_CONTEXT);
        let mut element = element;
        macro_rules! bind {
            ($op:ident) => {
                if self.allows(EditCommand::$op) {
                    element =
                        element.on_action(cx.listener(move |view, _: &commands::$op, _, cx| {
                            apply(view, EditCommand::$op, cx)
                        }));
                }
            };
        }
        bind!(Undo);
        bind!(Redo);
        bind!(Cut);
        bind!(Copy);
        bind!(Paste);
        bind!(SelectAll);
        element
    }

    /// Recheck availability at dispatch, in case the selection or marked
    /// range changed after the last paint. Return whether to refresh suggestions.
    pub(crate) fn execute(
        &mut self,
        command: EditCommand,
        clipboard: Option<&GlassFieldClipboard>,
        cx: &mut App,
    ) -> bool {
        if !self.allows(command) {
            return false;
        }
        match command {
            EditCommand::Undo | EditCommand::Redo => {
                self.replay(matches!(command, EditCommand::Redo))
            }
            EditCommand::SelectAll => {
                self.select(0..self.text.len());
                return false;
            }
            EditCommand::Cut | EditCommand::Copy => {
                match clipboard {
                    Some(board) => board.copy_from(self),
                    None => cx.write_to_clipboard(ClipboardItem::new_string(
                        self.text[self.selection()].to_owned(),
                    )),
                }
                if matches!(command, EditCommand::Copy) {
                    return false;
                }
                self.replace_separately("");
            }
            EditCommand::Paste => {
                if let Some(board) = clipboard {
                    return board.paste_into(self);
                }
                let Some(value) = cx
                    .read_from_clipboard()
                    .and_then(|item| item.text())
                    .filter(|text| !text.is_empty())
                else {
                    return false;
                };
                self.replace_separately(&value);
            }
        }
        true
    }
}

#[cfg(test)]
mod tests {
    use super::{
        EditCommand::{self, *},
        Editor,
    };

    #[test]
    fn standalone_edit_keys_match_the_platform_and_leave_other_chords_to_the_host() {
        let mac = cfg!(target_os = "macos");
        let primary = gpui::Modifiers {
            platform: mac,
            control: !mac,
            ..Default::default()
        };
        let shift = gpui::Modifiers {
            shift: true,
            ..primary
        };
        for (key, command) in [
            ("a", SelectAll),
            ("x", Cut),
            ("c", Copy),
            ("v", Paste),
            ("z", Undo),
        ] {
            assert_eq!(EditCommand::shortcut(key, primary), Some(command));
            assert_eq!(
                EditCommand::shortcut(key, shift),
                (key == "z").then_some(Redo)
            );
            for other in [
                gpui::Modifiers::default(),
                gpui::Modifiers {
                    platform: !mac,
                    control: mac,
                    ..primary
                },
                gpui::Modifiers {
                    platform: true,
                    control: true,
                    ..primary
                },
                gpui::Modifiers {
                    alt: true,
                    ..primary
                },
                gpui::Modifiers {
                    function: true,
                    ..primary
                },
            ] {
                assert_eq!(EditCommand::shortcut(key, other), None);
            }
        }
        assert_eq!(EditCommand::shortcut("y", primary), (!mac).then_some(Redo));
        assert_eq!(EditCommand::shortcut("y", shift), None);
        assert_eq!(EditCommand::shortcut("s", primary), None);
    }

    #[test]
    fn commands_track_selection_history_composition_and_secure_input() {
        for masked in [false, true] {
            let mut editor = Editor::new(masked);
            editor.reset("North");
            editor.select(0..5);
            assert_eq!(editor.allows(Copy), !masked);
            assert_eq!(editor.allows(Cut), !masked);
            assert!(!editor.allows(Undo));
            editor.replace_separately("Sweden");
            assert!(!editor.allows(Copy));
            assert_eq!(editor.allows(Undo), !masked);
            editor.replay(false);
            assert_eq!(editor.allows(Redo), !masked);
            editor.replace(None, "z", true, None);
            for op in [SelectAll, Copy, Cut, Paste, Undo, Redo] {
                assert!(!editor.allows(op));
            }
            editor.replace(None, "", true, None);
            assert!(editor.allows(Paste));
        }
    }
}

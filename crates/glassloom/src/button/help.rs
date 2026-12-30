//! Named Help Book destinations use the same input ownership as a guide URL.
use super::{Destination, GlassButton, GlassHelpLink};
use gpui::{ElementId, SharedString};
use std::rc::Rc;

#[derive(PartialEq)]
pub(super) struct Topic {
    anchor: SharedString,
    book: Option<SharedString>,
}

impl Topic {
    fn open(&self) {
        unsafe extern "C" {
            fn gpg_open_help_anchor(
                anchor: *const u8,
                length: usize,
                book: *const u8,
                book_length: usize,
            );
        }
        let (book, length) = self
            .book
            .as_ref()
            .map_or((std::ptr::null(), 0), |s| (s.as_ptr(), s.len()));
        // SAFETY: GPUI calls actions on the main thread. AppKit receives copies
        // of both UTF-8 slices synchronously. Only an absent book uses null.
        unsafe { gpg_open_help_anchor(self.anchor.as_ptr(), self.anchor.len(), book, length) }
    }
}

impl GlassHelpLink {
    /// Open a named topic in a macOS Help Book. Pass `None` to use the app's
    /// default book, or the identifier of a registered book. Use the anchor's
    /// literal name, without a URL or a leading fragment separator.
    ///
    /// Returns `None` for blank names and embedded NUL characters. AppKit
    /// resolves the topic at activation and does not report navigation success.
    /// The host must package and index the Help Book.
    pub fn anchor(
        id: impl Into<ElementId>,
        label: impl Into<SharedString>,
        anchor: impl Into<SharedString>,
        book: Option<SharedString>,
    ) -> Option<Self> {
        let anchor = anchor.into();
        let invalid = |s: &SharedString| s.trim().is_empty() || s.contains('\0');
        if invalid(&anchor) || book.as_ref().is_some_and(invalid) {
            return None;
        }
        let topic = Rc::new(Topic { anchor, book });
        let action = topic.clone();
        let mut button = GlassButton::new(id, label, move |_, _| action.open());
        button.link = Some(Destination::Topic(topic));
        Some(Self::from_button(button))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn help_book_rejects_malformed_names_before_creating_a_button() {
        for invalid in ["", " \t", "arrival\0session"] {
            assert!(GlassHelpLink::anchor("help", "Help", invalid, None).is_none());
            assert!(
                GlassHelpLink::anchor("help", "Help", "arrival", Some(invalid.into())).is_none()
            );
        }
    }

    #[test]
    fn help_book_changes_interrupt_pending_input_under_the_same_id() {
        let mut previous = None;
        let mut changed = |anchor: &'static str, book: Option<&'static str>, disabled| {
            let help = GlassHelpLink::anchor("help", "Help", anchor, book.map(Into::into)).unwrap();
            Destination::interrupted(&mut previous, help.button.link.as_ref(), disabled)
        };
        assert!(changed("café", None, false));
        assert!(!changed("café", None, false));
        assert!(changed("café", Some("Guide"), false));
        assert!(!changed("café", Some("Guide"), false));
        assert!(changed("café", Some("Guide"), true));
        assert!(changed("café", Some("Guide 2"), false));
        assert!(changed("arrivals", Some("Guide 2"), false));
        assert!(changed("arrivals", None, false));
    }
}

//! Coordinate pointer focus, keyboard traversal and focus restoration.
use gpui::{App, FocusHandle, WeakFocusHandle, Window};
use std::rc::Rc;

/// GPUI notifies blur observers after painting. A held input can release
/// before that paint or remain visible for the transfer frame. Remember
/// focus across renders so both paths can detect a change without requiring
/// keyboard focus for ordinary clicks on an unfocused control.
#[derive(Default)]
pub(crate) struct PressFocus(bool);

impl PressFocus {
    pub(crate) fn update(&mut self, focused: bool) -> bool {
        std::mem::replace(&mut self.0, focused) && !focused
    }

    pub(crate) fn transferred(&self, handle: &FocusHandle, window: &Window) -> bool {
        self.0 && !handle.is_focused(window)
    }
}

// A click on an ordinary Mac control can edit its value while typing
// continues in the field. Full Keyboard Access changes that convention.
#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
pub(crate) const EDITOR_CONTEXT: &str = "GlassloomEditor";

#[cfg(all(target_os = "macos", not(gpui_accesskit)))]
pub(crate) fn pointer_takes_focus() -> bool {
    unsafe extern "C" {
        fn gpg_picker_pointer_takes_focus() -> bool;
    }
    unsafe { gpg_picker_pointer_takes_focus() }
}

// Snapshot one circuit before a host removes controls from
// traversal. A programmatically focused opener may itself be outside the ring.
fn successors<T: Clone + Eq>(
    opener: &T,
    mut next: impl FnMut(&T) -> Option<T>,
) -> impl Iterator<Item = T> {
    let first = next(opener).filter(|stop| stop != opener);
    std::iter::successors(first.clone(), move |stop| {
        next(stop).filter(|candidate| candidate != opener && Some(candidate) != first.as_ref())
    })
}

pub(crate) fn snapshot(opener: &FocusHandle, window: &mut Window) -> Rc<[WeakFocusHandle]> {
    successors(opener, |stop| stop.next_tab_stop(window))
        .map(|stop| stop.downgrade())
        .collect()
}

/// Remember the traversal order before an overlay changes the focus tree.
#[derive(Clone)]
pub(crate) struct ReturnFocus {
    opener: FocusHandle,
    successors: Rc<[WeakFocusHandle]>,
}

impl ReturnFocus {
    pub(crate) fn capture(opener: &FocusHandle, w: &mut Window) -> Self {
        Self {
            opener: opener.clone(),
            successors: snapshot(opener, w),
        }
    }

    pub(crate) fn focused_opener(&self, handle: &FocusHandle, w: &Window) -> bool {
        self.opener == *handle && handle.is_focused(w)
    }

    pub(crate) fn restore(self, w: &mut Window, cx: &mut App) {
        focus(&self.opener, w, cx);
        w.defer(cx, move |w, cx| self.check_opener(w, cx));
    }

    /// The compact pane temporarily replaces its opener. Focus it before
    /// the first paint, but only test its presence in the rebuilt tree.
    pub(crate) fn restore_on_remount(self, w: &mut Window, cx: &mut App) {
        if self.opener.is_rendered(w) {
            return self.restore(w, cx);
        }
        focus(&self.opener, w, cx);
        w.on_next_frame(move |w, _| {
            w.on_next_frame(move |w, cx| self.check_opener(w, cx));
        });
    }

    fn check_opener(&self, w: &mut Window, cx: &mut App) {
        if self.opener.is_focused(w) && !self.opener.is_rendered(w) {
            fallback(&self.successors, w, cx);
        }
    }
}

// Move directly while the next control can still paint its focus state.
// Blurring first would publish a spurious window focus event to screen readers.
// The tab order belongs to the last frame, so recheck the target after layout.
pub(crate) fn leave_disabled(handle: &FocusHandle, w: &mut Window, cx: &mut App) {
    if !handle.is_focused(w) {
        return;
    }
    let stops = snapshot(handle, w);
    let target = next_rendered(&stops, w).unwrap_or_else(|| handle.clone());
    if target != *handle {
        focus(&target, w, cx);
    }
    w.defer(cx, move |w, cx| {
        // Don't override an explicit focus change made by the host.
        if target.is_focused(w) && !target.is_rendered(w) {
            fallback(&stops, w, cx);
        }
    });
}

fn next_rendered(successors: &[WeakFocusHandle], w: &Window) -> Option<FocusHandle> {
    successors
        .iter()
        .filter_map(WeakFocusHandle::upgrade)
        .find(|handle| handle.tab_stop && handle.is_rendered(w))
}

pub(crate) fn fallback(successors: &[WeakFocusHandle], w: &mut Window, cx: &mut App) {
    if let Some(next) = next_rendered(successors, w) {
        focus(&next, w, cx);
        return;
    }
    #[cfg(gpui_accesskit)]
    {
        w.blur(cx);
        w.focus_next(cx);
    }
    #[cfg(not(gpui_accesskit))]
    {
        w.blur();
        w.focus_next();
    }
}

pub(crate) fn focus(handle: &FocusHandle, window: &mut Window, _cx: &mut App) {
    #[cfg(gpui_accesskit)]
    window.focus(handle, _cx);
    #[cfg(not(gpui_accesskit))]
    window.focus(handle);
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn pointer_focus_loss_is_an_edge_and_unfocused_clicks_stay_available() {
        let mut focus = PressFocus::default();
        assert!(!focus.update(false));
        assert!(!focus.update(true));
        assert!(!focus.update(true));
        assert!(focus.update(false));
        assert!(!focus.update(false));
        assert!(!focus.update(true));
        assert!(focus.update(false));
    }

    #[test]
    fn fallback_uses_surviving_stops_in_original_order_across_wrap() {
        let order = || successors(&1, |n| Some((n + 1) % 5));
        assert_eq!(order().collect::<Vec<_>>(), [2, 3, 4, 0]);
        assert_eq!(order().find(|n| [0, 3].contains(n)), Some(3));
        assert_eq!(order().find(|n| *n == 0), Some(0));
        assert_eq!(successors(&1, |_| Some(1)).next(), None);
        assert_eq!(successors(&1, |_| None).next(), None);
    }

    #[test]
    fn non_tab_opener_stops_when_the_first_candidate_repeats() {
        let order = successors(&9, |n| Some((n + 1) % 2));
        assert_eq!(order.take(4).collect::<Vec<_>>(), [0, 1]);
    }
}

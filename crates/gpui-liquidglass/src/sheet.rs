//! A window-local, two-action confirmation sheet.
use crate::{GlassButton, GlassSurface, pair_motion::reduced_motion, sheet_motion::Motion};
use gpui::{
    App, FocusHandle, FontWeight, KeyDownEvent, MouseButton, SharedString, WeakFocusHandle, Window,
    WindowAppearance, div, prelude::*, px, rgba, size,
};
use std::{cell::Cell, rc::Rc, time::Instant};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SheetAction {
    Cancel,
    Confirm,
}

// Target the original opener only. Never replay a raw Space into a new focus target.
gpui::actions!(gpui_liquidglass, [ReopenSheet]);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Pending {
    Cancel,
    Reopen,
}

fn queued_key(motion: Motion, key: &str, held: bool) -> Option<Pending> {
    match (motion, key, held) {
        (Motion::Opening(_), "escape", false) => Some(Pending::Cancel),
        (Motion::Closing(..), "space", false) => Some(Pending::Reopen),
        _ => None,
    }
}

// Snapshot one circuit before the modal removes the host controls from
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

fn restore(
    opener: FocusHandle,
    successors: Rc<[WeakFocusHandle]>,
    scope: FocusHandle,
    reopen: bool,
    w: &mut Window,
    cx: &mut App,
) {
    // Respect a callback that moved focus or presented a replacement sheet.
    if !opener.is_focused(w) || scope.is_rendered(w) {
        return;
    }
    if !opener.is_rendered(w) {
        if let Some(next) = successors
            .iter()
            .filter_map(WeakFocusHandle::upgrade)
            .find(|handle| handle.is_rendered(w))
        {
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
    } else if reopen && w.is_window_active() {
        opener.dispatch_action(&ReopenSheet, w, cx);
    }
}

fn focus(handle: &FocusHandle, window: &mut Window, _cx: &mut App) {
    #[cfg(gpui_accesskit)]
    window.focus(handle, _cx);
    #[cfg(not(gpui_accesskit))]
    window.focus(handle);
}

/// One presentation. Store it in your view until the result callback removes it.
/// Paint the confirmation last in a relative, window-sized container.
#[derive(Clone)]
pub struct GlassSheet {
    opener: FocusHandle,
    successors: Rc<[WeakFocusHandle]>,
    parent: Option<Rc<PanelCopy>>,
    cancel: FocusHandle,
    confirm: FocusHandle,
    pub(crate) scope: FocusHandle,
    motion: Rc<Cell<Motion>>,
    pending: Rc<Cell<Option<Pending>>>,
    reduced: bool,
    strength: Option<f32>,
    cancel_label: SharedString,
}

impl GlassSheet {
    /// Give Cancel initial focus. The original trigger regains focus before the callback.
    pub fn present(opener: &FocusHandle, window: &mut Window, cx: &mut App) -> Self {
        let cancel = cx.focus_handle();
        let scope = cx.focus_handle();
        focus(&scope, window, cx);
        Self {
            opener: opener.clone(),
            // Cloned sheet views share the order without retaining removed controls.
            successors: successors(opener, |stop| stop.next_tab_stop(window))
                .map(|stop| stop.downgrade())
                .collect(),
            parent: None,
            cancel,
            confirm: cx.focus_handle(),
            scope,
            motion: Rc::new(Cell::new(Motion::Opening(Instant::now()))),
            pending: Rc::new(Cell::new(None)),
            reduced: false,
            strength: None,
            cancel_label: "Cancel".into(),
        }
    }

    /// Opt into the glass treatment. Without this call the sheet uses a solid system-style face.
    pub fn strength(mut self, strength: f32) -> Self {
        self.strength = Some(strength);
        self
    }

    /// Skip travel and fading locally. Passing false still respects the system preference.
    pub fn reduce_motion(mut self, reduced: bool) -> Self {
        self.reduced = reduced;
        self
    }

    pub fn cancel_label(mut self, label: impl Into<SharedString>) -> Self {
        self.cancel_label = label.into();
        self
    }

    pub fn focused_action(&self, window: &Window) -> Option<SheetAction> {
        if self.cancel.is_focused(window) {
            Some(SheetAction::Cancel)
        } else if self.confirm.is_focused(window) {
            Some(SheetAction::Confirm)
        } else {
            None
        }
    }

    /// Keep this sheet alive while the primary action opens a child.
    /// Store the child supplied to `on_review` and render only the top sheet.
    /// Removing the child restores the primary action. Cancel closes this level.
    pub fn review(
        &self,
        title: impl Into<SharedString>,
        message: impl Into<SharedString>,
        primary: impl Into<SharedString>,
        on_review: impl Fn(GlassSheet, &mut Window, &mut App) + 'static,
        on_cancel: impl Fn(&mut Window, &mut App) + 'static,
    ) -> gpui::AnyElement {
        Confirmation {
            sheet: self.clone(),
            title: title.into(),
            message: message.into(),
            confirm: primary.into(),
            on_review: Some(Rc::new(on_review)),
            on_close: Rc::new(move |_, w, cx| on_cancel(w, cx)),
        }
        .into_any_element()
    }

    /// The host must remove the sheet in the callback and disable background actions while open.
    pub fn confirmation(
        &self,
        title: impl Into<SharedString>,
        message: impl Into<SharedString>,
        confirm: impl Into<SharedString>,
        on_close: impl Fn(SheetAction, &mut Window, &mut App) + 'static,
    ) -> gpui::AnyElement {
        Confirmation {
            sheet: self.clone(),
            title: title.into(),
            message: message.into(),
            confirm: confirm.into(),
            on_review: None,
            on_close: Rc::new(on_close),
        }
        .into_any_element()
    }
}

// Only display data survives in the underlay. No parent handlers or AX peers.
struct PanelCopy {
    title: SharedString,
    message: SharedString,
    cancel: SharedString,
    confirm: SharedString,
    strength: Option<f32>,
    primary_focused: bool,
}

type Review = Rc<dyn Fn(GlassSheet, &mut Window, &mut App)>;
type Close = Rc<dyn Fn(SheetAction, &mut Window, &mut App)>;

#[derive(IntoElement)]
struct Confirmation {
    sheet: GlassSheet,
    title: SharedString,
    message: SharedString,
    confirm: SharedString,
    on_close: Close,
    on_review: Option<Review>,
}

impl RenderOnce for Confirmation {
    fn render(self, window: &mut Window, cx: &mut App) -> impl IntoElement {
        let sheet = self.sheet;
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let mut motion = sheet.motion.get();
        let entering = matches!(motion, Motion::Opening(_));
        let reduced = sheet.reduced || reduced_motion(cx);
        let (frame, result) = if sheet.parent.is_some() {
            motion.sample_nested(Instant::now(), reduced, sheet.pending.get().is_some())
        } else {
            motion.sample(Instant::now(), reduced)
        };
        sheet.motion.set(motion);
        let pending = sheet.pending.clone();
        if let Some(result) = result {
            let reopen = pending.take() == Some(Pending::Reopen);
            let scope = sheet.scope.clone();
            // The callback can remove this view. Run it outside the render borrow.
            window.defer(cx, move |w, cx| {
                focus(&sheet.opener, w, cx);
                (self.on_close)(result, w, cx);
                // Next-frame callbacks run before paint. Wait for the host to render
                // its restored tab stops before checking whether the opener survived.
                w.on_next_frame(move |w, cx| {
                    if scope.is_rendered(w) {
                        w.on_next_frame(move |w, cx| {
                            restore(sheet.opener, sheet.successors, scope, reopen, w, cx)
                        });
                    } else {
                        restore(sheet.opener, sheet.successors, scope, reopen, w, cx);
                    }
                });
            });
        } else if entering && motion == Motion::Ready {
            if sheet.scope.is_focused(window) {
                focus(&sheet.cancel, window, cx);
            }
            if pending.take() == Some(Pending::Cancel) {
                if sheet.parent.is_some() {
                    // The nested transition already held the child before handing off focus.
                    motion.dismiss(SheetAction::Cancel, Instant::now());
                } else {
                    motion.dismiss_after_entry(Instant::now());
                }
                sheet.motion.set(motion);
            }
            // Refresh the opener too, even when its parent has already rendered.
            window.request_animation_frame();
        }
        if matches!(motion, Motion::Opening(_) | Motion::Closing(..)) {
            window.request_animation_frame();
        }
        let transition = sheet.motion.clone();
        let reserved = pending.clone();
        let primary = sheet.confirm.clone();
        let copy = Rc::new(PanelCopy {
            title: self.title,
            message: self.message,
            cancel: sheet.cancel_label,
            confirm: self.confirm,
            strength: sheet.strength,
            primary_focused: primary.is_focused(window),
        });
        let parent_copy = copy.clone();
        let scope = sheet.scope.clone();
        let reviewing = self.on_review.is_some();
        let close: Close = Rc::new(move |action, w, cx| {
            if reserved.get() == Some(Pending::Cancel) {
                return;
            }
            let mut motion = transition.get();
            if action == SheetAction::Confirm
                && let Some(review) = &self.on_review
            {
                if motion == Motion::Ready && scope.contains_focused(w, cx) {
                    let mut child = GlassSheet::present(&primary, w, cx);
                    child.parent = Some(parent_copy.clone());
                    child.strength = sheet.strength;
                    child.reduced = sheet.reduced;
                    review(child, w, cx);
                }
                return;
            }
            if motion.dismiss(action, Instant::now()) {
                transition.set(motion);
                w.refresh();
            }
        });
        let leaving = matches!(motion, Motion::Closing(..) | Motion::Done);
        let text = window.text_style();
        let viewport = window.viewport_size();
        let width = px(288.).min((viewport.width - px(16.)).max(px(1.)));
        let height = px(156.).min((viewport.height - px(16.)).max(px(1.)));
        let make_panel = |data: &PanelCopy, active: bool| {
            let action = |label: SharedString, handle: &FocusHandle, choice: SheetAction| {
                let line = window.text_system().shape_line(
                    label.clone(),
                    px(13.),
                    &[text.to_run(label.len())],
                    None,
                );
                let width = (line.width + px(24.))
                    .min((window.viewport_size().width - px(70.)) * 0.5)
                    .max(px(1.));
                let primary = choice == SheetAction::Confirm;
                let blue = primary
                    && (if active {
                        !leaving
                    } else {
                        leaving || frame.face == 0.
                    });
                let color = if blue {
                    0x007affff
                } else if dark {
                    if data.strength.is_some() {
                        0xffffff22
                    } else {
                        0xffffff14
                    }
                } else {
                    0x00000013
                };
                let label_view = div()
                    .truncate()
                    .text_color(rgba(if dark || blue { 0xffffffff } else { 0x252525ff }))
                    .child(label.clone());
                let background = div().rounded(px(6.)).bg(rgba(color));
                if !active {
                    let ring =
                        !leaving && primary == data.primary_focused && window.is_window_active();
                    return background
                        .relative()
                        .w(width)
                        .h(px(24.))
                        .flex()
                        .justify_center()
                        .items_center()
                        .text_size(px(13.))
                        .child(label_view)
                        .when(ring, |el| {
                            el.child(
                                div()
                                    .absolute()
                                    .inset(px(-3.))
                                    .border(px(3.))
                                    .border_color(rgba(0x2484ff82))
                                    .rounded(px(9.)),
                            )
                        });
                }
                let close = close.clone();
                background.child(
                    GlassButton::new(
                        if primary {
                            "sheet-confirm"
                        } else {
                            "sheet-cancel"
                        },
                        label.clone(),
                        move |w, cx| close(choice, w, cx),
                    )
                    .track_focus(handle)
                    .when(primary && reviewing, |button| button.presenting_sheet(None))
                    .on_shared_surface(size(width, px(24.)))
                    .compact()
                    .content(label_view),
                )
            };
            let actions = div()
                .flex()
                .flex_none()
                .justify_end()
                .gap(px(10.))
                .child(action(
                    data.cancel.clone(),
                    &sheet.cancel,
                    SheetAction::Cancel,
                ))
                .child(action(
                    data.confirm.clone(),
                    &sheet.confirm,
                    SheetAction::Confirm,
                ));
            let base = match (dark, data.strength.is_some()) {
                (true, true) => 0x272322eb,
                (false, true) => 0xfcfcfceb,
                (true, false) => 0x2b2928ff,
                (false, false) => 0xffffffff,
            };
            let content = div()
                .flex_1()
                .id(if active {
                    "sheet-copy"
                } else {
                    "sheet-underlay"
                })
                .when(active, |el| el.overflow_y_scroll())
                .when(!active, |el| el.overflow_hidden())
                .child(
                    div()
                        .text_size(px(17.))
                        .line_height(px(21.))
                        .font_weight(FontWeight::SEMIBOLD)
                        .child(data.title.clone()),
                )
                .child(
                    div()
                        .mt(px(8.))
                        .text_size(px(13.))
                        .line_height(px(16.))
                        .child(data.message.clone()),
                );
            // Glass and its neutral backing normally fade together. Over another
            // panel that obscures the old glyphs twice, so ease in the backing.
            let backing = if active && sheet.parent.is_some() && data.strength.is_some() {
                frame.face * frame.face
            } else {
                1.
            };
            div()
                .relative()
                .flex()
                .flex_col()
                .w(width)
                .h(height)
                .when(active, |el| {
                    el.top(-height.min(px(160.)) * (0.2 * frame.rise))
                        .opacity(frame.face)
                })
                .p(px(22.))
                .pt(px(21.5))
                .rounded(px(18.))
                .bg(gpui::Hsla::from(rgba(base)).opacity(backing))
                .text_color(rgba(if dark { 0xffffffff } else { 0x262626ff }))
                .when_some(data.strength, |el, strength| {
                    el.child(GlassSurface::at_strength(strength, px(18.)))
                })
                .child(content)
                .child(actions)
                .when(!active && !leaving, |el| {
                    // SwiftUI dims the exposed parent edge as the child settles.
                    let shade = (frame.face + 1. - frame.rise) * if dark { 0.17 } else { 0.09 };
                    el.child(
                        div()
                            .absolute()
                            .inset_0()
                            .rounded(px(18.))
                            .bg(gpui::Hsla::from(rgba(0x000000ff)).opacity(shade)),
                    )
                })
        };
        let underlay = sheet
            .parent
            .as_ref()
            .filter(|_| frame.face < 1. || frame.rise > 0.)
            .map(|parent| {
                div()
                    .absolute()
                    .inset_0()
                    .flex()
                    .items_center()
                    .justify_center()
                    .child(make_panel(parent, false))
            });
        let panel = make_panel(&copy, true);
        #[cfg(gpui_accesskit)]
        let panel = panel
            .id("sheet-dialog")
            .role(gpui::Role::Dialog)
            .aria_label(copy.title.clone())
            .aria_description(copy.message.clone());
        let overlay = div()
            .id(&sheet.scope)
            .absolute()
            .inset_0()
            .size_full()
            .flex()
            .items_center()
            .justify_center()
            .occlude()
            .track_focus(&sheet.scope)
            .bg(
                gpui::Hsla::from(rgba(if dark { 0x1b19199e } else { 0xaca9a99c }))
                    .opacity(frame.backdrop),
            )
            .on_mouse_down(MouseButton::Left, |_, w, cx| {
                w.prevent_default();
                cx.stop_propagation();
            })
            .on_mouse_up(MouseButton::Left, |_, _, cx| cx.stop_propagation());
        #[cfg(gpui_accesskit)]
        let overlay = overlay.on_scroll(|_, _, cx| cx.stop_propagation());
        #[cfg(not(gpui_accesskit))]
        let overlay = overlay.on_scroll_wheel(|_, _, cx| cx.stop_propagation());
        overlay
            .capture_key_down(move |event: &KeyDownEvent, w, cx| {
                let key = event.keystroke.key.as_str();
                if event.keystroke.modifiers == Default::default()
                    && let Some(intent) = queued_key(sheet.motion.get(), key, event.is_held)
                {
                    pending.set(Some(intent));
                    w.prevent_default();
                    cx.stop_propagation();
                    return;
                }
                if leaving || pending.get() == Some(Pending::Cancel) {
                    w.prevent_default();
                    cx.stop_propagation();
                    return;
                }
                let mut modifiers = event.keystroke.modifiers;
                if key == "tab" {
                    modifiers.shift = false;
                }
                if modifiers != Default::default() {
                    return;
                }
                match key {
                    "tab" => {
                        let next = if sheet.cancel.is_focused(w) {
                            &sheet.confirm
                        } else {
                            &sheet.cancel
                        };
                        focus(next, w, cx);
                    }
                    "escape" | "enter" | "space" => {
                        if !event.is_held {
                            let cancel =
                                key == "escape" || (key == "space" && !sheet.confirm.is_focused(w));
                            close(
                                if cancel {
                                    SheetAction::Cancel
                                } else {
                                    SheetAction::Confirm
                                },
                                w,
                                cx,
                            );
                        }
                    }
                    _ => return,
                }
                w.prevent_default();
                cx.stop_propagation();
            })
            .children(underlay)
            .child(panel)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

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

    #[test]
    fn only_queue_fresh_keys_during_the_corresponding_transition() {
        let now = Instant::now();
        let opening = Motion::Opening(now);
        let mut closing = Motion::Ready;
        closing.dismiss(SheetAction::Cancel, now);
        assert_eq!(queued_key(opening, "escape", false), Some(Pending::Cancel));
        assert_eq!(queued_key(closing, "space", false), Some(Pending::Reopen));
        for m in [opening, Motion::Ready, closing, Motion::Done] {
            for key in ["space", "escape", "enter"] {
                assert_eq!(queued_key(m, key, true), None);
            }
            assert_eq!(queued_key(m, "enter", false), None);
        }
        assert_eq!(queued_key(opening, "space", false), None);
        assert_eq!(queued_key(closing, "escape", false), None);
    }
}

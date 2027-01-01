//! A window-local, two-action confirmation sheet.
use crate::focus::{fallback, focus, snapshot};
use crate::{
    GlassButton, GlassSurface, GlassTextStyle, pair_motion::reduced_motion, sheet_motion::Motion,
};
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
gpui::actions!(glassloom, [ReopenSheet]);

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
        fallback(&successors, w, cx);
    } else if reopen && w.is_window_active() {
        opener.dispatch_action(&ReopenSheet, w, cx);
    }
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
    kind: PanelKind,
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
            successors: snapshot(opener, window),
            parent: None,
            cancel,
            confirm: cx.focus_handle(),
            scope,
            motion: Rc::new(Cell::new(Motion::Opening(Instant::now()))),
            pending: Rc::new(Cell::new(None)),
            reduced: false,
            strength: None,
            cancel_label: "Cancel".into(),
            kind: PanelKind::Sheet,
        }
    }

    /// A two-button alert. Return chooses the primary action and Escape cancels.
    pub fn alert(opener: &FocusHandle, w: &mut Window, cx: &mut App) -> Self {
        Self {
            kind: PanelKind::Alert,
            ..Self::present(opener, w, cx)
        }
    }

    /// A destructive confirmation. Return alone leaves the panel open.
    /// The destructive button requires explicit activation.
    pub fn destructive_confirmation(opener: &FocusHandle, w: &mut Window, cx: &mut App) -> Self {
        Self {
            kind: PanelKind::Destructive,
            ..Self::present(opener, w, cx)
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
#[derive(Clone, Copy, PartialEq, Eq)]
enum PanelKind {
    Sheet,
    Alert,
    Destructive,
}

struct PanelCopy {
    kind: PanelKind,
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
            if sheet.kind == PanelKind::Sheet && sheet.scope.is_focused(window) {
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
            kind: sheet.kind,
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
        let width = px(if sheet.kind == PanelKind::Sheet {
            288.
        } else {
            260.
        })
        .min((viewport.width - px(16.)).max(px(1.)));
        let height = px(if sheet.kind == PanelKind::Destructive {
            138.
        } else {
            156.
        })
        .min((viewport.height - px(16.)).max(px(1.)));
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let dialog_id = crate::windows_access::node_id(&sheet.scope, window, cx);
        let make_panel = |data: &PanelCopy, active: bool| {
            let dialog = data.kind != PanelKind::Sheet;
            let action = |label: SharedString, handle: &FocusHandle, choice: SheetAction| {
                let line = window.text_system().shape_line(
                    label.clone(),
                    GlassTextStyle::BODY.font_size,
                    &[text.to_run(label.len())],
                    None,
                );
                let action_width = (line.width + px(24.))
                    .min((window.viewport_size().width - px(70.)) * 0.5)
                    .max(px(1.));
                let action_width = match data.kind {
                    PanelKind::Alert => width - px(32.),
                    PanelKind::Destructive => (width - px(40.)) * 0.5,
                    PanelKind::Sheet => action_width,
                };
                let action_width = action_width.max(px(1.));
                let action_height = px(if dialog { 28. } else { 24. });
                let primary = choice == SheetAction::Confirm;
                let destructive = primary && data.kind == PanelKind::Destructive;
                let blue = primary
                    && !destructive
                    && (if active {
                        !leaving
                    } else {
                        leaving || frame.face == 0.
                    });
                let color = if destructive {
                    if dark { 0x6c3c3aff } else { 0xefbebcff }
                } else if blue {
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
                let label_view = GlassTextStyle::BODY
                    .metrics(div())
                    .truncate()
                    .text_color(rgba(if destructive {
                        if dark { 0xff706aff } else { 0xc4221cff }
                    } else if dark || blue {
                        0xffffffff
                    } else {
                        0x252525ff
                    }))
                    .child(label.clone());
                let background = div()
                    .rounded(px(if dialog { 14. } else { 6. }))
                    .bg(rgba(color));
                if !active {
                    let ring =
                        !leaving && primary == data.primary_focused && window.is_window_active();
                    return background
                        .relative()
                        .w(action_width)
                        .h(action_height)
                        .flex()
                        .justify_center()
                        .items_center()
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
                let button = GlassButton::new(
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
                .on_shared_surface(size(action_width, action_height))
                .compact()
                .content(label_view);
                #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
                let button = button.windows_parent(dialog_id);
                background.child(button)
            };
            if dialog {
                let stacked = data.kind == PanelKind::Alert;
                let cancel = action(data.cancel.clone(), &sheet.cancel, SheetAction::Cancel);
                let primary = action(data.confirm.clone(), &sheet.confirm, SheetAction::Confirm);
                let buttons = div()
                    .flex()
                    .flex_none()
                    .gap(px(if stacked { 6. } else { 8. }));
                let buttons = if stacked {
                    buttons.flex_col().child(primary).child(cancel)
                } else {
                    buttons.child(cancel).child(primary)
                };
                return div()
                    .relative()
                    .flex()
                    .flex_col()
                    .w(width)
                    .h(height)
                    .p(px(16.))
                    .pt(px(19.))
                    .rounded(px(24.))
                    .shadow(vec![gpui::BoxShadow {
                        color: rgba(0x00000038).into(),
                        offset: gpui::point(px(0.), px(9.)),
                        blur_radius: px(24.),
                        spread_radius: px(0.),
                        #[cfg(gpui_accesskit)]
                        inset: false,
                    }])
                    .bg(rgba(match (dark, data.strength.is_some()) {
                        (true, false) => 0x383838ff,
                        (false, false) => 0xe6e6e6ff,
                        (true, true) => 0x383838eb,
                        (false, true) => 0xe6e6e6eb,
                    }))
                    .when_some(data.strength, |el, strength| {
                        el.child(GlassSurface::at_strength(strength, px(24.)))
                    })
                    .text_color(rgba(if dark { 0xffffffff } else { 0x202020ff }))
                    .when(active, |el| el.opacity(frame.face))
                    .child(
                        GlassTextStyle::BODY
                            .metrics(div())
                            .id("dialog-copy")
                            .min_h_0()
                            .flex_1()
                            .overflow_y_scroll()
                            .px(px(6.))
                            .when(stacked, |el| el.text_center())
                            .child(
                                crate::GlassText::new("title", data.title.clone())
                                    .text_style(GlassTextStyle::HEADLINE),
                            )
                            .child(
                                div()
                                    .mt(px(8.))
                                    .when(!stacked, |el| el.max_w(px(192.)))
                                    .child(crate::GlassText::new("message", data.message.clone())),
                            ),
                    )
                    .child(buttons);
            }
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
                    // SheetReference uses a custom semibold 17 pt title,
                    // whose single-line SwiftUI fitting height is 21 pt.
                    div()
                        .text_size(px(17.))
                        .line_height(px(21.))
                        .font_weight(FontWeight::SEMIBOLD)
                        .child(data.title.clone()),
                )
                .child(
                    GlassTextStyle::BODY
                        .metrics(div())
                        .mt(px(8.))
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
        // The opening alert owns focus before the first Tab. Never put a
        // peer on the fading parent or claim focus from one of the actions.
        #[cfg(all(target_os = "macos", not(gpui_accesskit)))]
        let panel = panel.when(sheet.kind != PanelKind::Sheet && frame.face > 0., |panel| {
            let scope = sheet.scope.clone();
            panel.child(
                gpui::canvas(
                    |_, _, _| (),
                    move |bounds, _, w, cx| {
                        let peer = w.use_keyed_state("dialog-ax", cx, |w, _| {
                            crate::button_access::SheetPeer::new(w)
                        });
                        if let Some(peer) = peer.read(cx) {
                            peer.update(
                                &copy.title,
                                &copy.message,
                                bounds.intersect(&w.content_mask().bounds),
                                w.is_window_active() && scope.is_focused(w),
                            );
                        }
                    },
                )
                .absolute()
                .inset_0()
                .size_full(),
            )
        });
        #[cfg(all(target_os = "windows", not(gpui_accesskit)))]
        let panel = {
            use crate::windows_access::*;
            let mut node = Node::new(if sheet.kind == PanelKind::Alert {
                Role::AlertDialog
            } else {
                Role::Dialog
            });
            node.set_modal();
            node.set_label(copy.title.to_string());
            node.set_description(copy.message.to_string());
            panel.child(control(
                Some(dialog_id),
                None,
                node,
                Some(sheet.scope.clone()),
                |_, _, _| {},
            ))
        };
        #[cfg(gpui_accesskit)]
        let panel = panel
            .id("sheet-dialog")
            .role(if sheet.kind == PanelKind::Alert {
                gpui::Role::AlertDialog
            } else {
                gpui::Role::Dialog
            })
            .when(sheet.kind != PanelKind::Sheet, |el| {
                el.track_focus(&sheet.scope)
            })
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
            .when(
                !cfg!(gpui_accesskit) || sheet.kind == PanelKind::Sheet,
                |el| el.track_focus(&sheet.scope),
            )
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
                    "enter" if sheet.kind == PanelKind::Destructive => {}
                    "space" if sheet.kind != PanelKind::Sheet && sheet.scope.is_focused(w) => {}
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

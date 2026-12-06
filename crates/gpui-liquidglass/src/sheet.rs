//! A window-local, two-action confirmation sheet.
use crate::{GlassButton, GlassSurface};
use gpui::{
    App, FocusHandle, FontWeight, KeyDownEvent, MouseButton, SharedString, Window,
    WindowAppearance, div, prelude::*, px, rgba, size,
};
use std::{cell::Cell, rc::Rc};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SheetAction {
    Cancel,
    Confirm,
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
    cancel: FocusHandle,
    confirm: FocusHandle,
    finished: Rc<Cell<bool>>,
    strength: Option<f32>,
    cancel_label: SharedString,
}

impl GlassSheet {
    /// Give Cancel initial focus. The original trigger regains focus before the callback.
    pub fn present(opener: &FocusHandle, window: &mut Window, cx: &mut App) -> Self {
        let cancel = cx.focus_handle();
        focus(&cancel, window, cx);
        Self {
            opener: opener.clone(),
            cancel,
            confirm: cx.focus_handle(),
            finished: Rc::default(),
            strength: None,
            cancel_label: "Cancel".into(),
        }
    }

    /// Opt into the glass treatment. Without this call the sheet uses a solid system-style face.
    pub fn strength(mut self, strength: f32) -> Self {
        self.strength = Some(strength);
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
            on_close: Rc::new(on_close),
        }
        .into_any_element()
    }
}

type Close = Rc<dyn Fn(SheetAction, &mut Window, &mut App)>;

#[derive(IntoElement)]
struct Confirmation {
    sheet: GlassSheet,
    title: SharedString,
    message: SharedString,
    confirm: SharedString,
    on_close: Close,
}

impl RenderOnce for Confirmation {
    fn render(self, window: &mut Window, _: &mut App) -> impl IntoElement {
        let sheet = self.sheet;
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let close: Close = Rc::new(move |action, w, cx| {
            // A key repeat or an accessibility action may arrive before the view redraws.
            if !sheet.finished.replace(true) {
                focus(&sheet.opener, w, cx);
                (self.on_close)(action, w, cx);
            }
        });
        let text = window.text_style();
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
            let color = if primary {
                0x007affff
            } else if dark {
                if sheet.strength.is_some() {
                    0xffffff22
                } else {
                    0xffffff14
                }
            } else {
                0x00000013
            };
            let close = close.clone();
            div().rounded(px(6.)).bg(rgba(color)).child(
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
                .on_shared_surface(size(width, px(24.)))
                .compact()
                .content(
                    div()
                        .truncate()
                        .text_color(rgba(if dark || primary {
                            0xffffffff
                        } else {
                            0x252525ff
                        }))
                        .child(label),
                ),
            )
        };
        let actions = div()
            .flex()
            .flex_none()
            .justify_end()
            .gap(px(10.))
            .child(action(
                sheet.cancel_label,
                &sheet.cancel,
                SheetAction::Cancel,
            ))
            .child(action(self.confirm, &sheet.confirm, SheetAction::Confirm));
        let viewport = window.viewport_size();
        let width = px(288.).min((viewport.width - px(16.)).max(px(1.)));
        let height = px(156.).min((viewport.height - px(16.)).max(px(1.)));
        let base = match (dark, sheet.strength.is_some()) {
            (true, true) => 0x272322eb,
            (false, true) => 0xfcfcfceb,
            (true, false) => 0x2b2928ff,
            (false, false) => 0xffffffff,
        };
        let content = div()
            .id("sheet-copy")
            .flex_1()
            .overflow_y_scroll()
            .child(
                div()
                    .text_size(px(17.))
                    .line_height(px(21.))
                    .font_weight(FontWeight::SEMIBOLD)
                    .child(self.title.clone()),
            )
            .child(
                div()
                    .mt(px(8.))
                    .text_size(px(13.))
                    .line_height(px(16.))
                    .child(self.message.clone()),
            );
        let panel = div()
            .relative()
            .flex()
            .flex_col()
            .w(width)
            .h(height)
            .p(px(22.))
            .pt(px(21.5))
            .rounded(px(18.))
            .bg(rgba(base))
            .text_color(rgba(if dark { 0xffffffff } else { 0x262626ff }))
            .when_some(sheet.strength, |el, strength| {
                el.child(GlassSurface::at_strength(strength, px(18.)))
            })
            .child(content)
            .child(actions);
        #[cfg(gpui_accesskit)]
        let panel = panel
            .id("sheet-dialog")
            .role(gpui::Role::Dialog)
            .aria_label(self.title)
            .aria_description(self.message);
        let overlay = div()
            .absolute()
            .inset_0()
            .size_full()
            .flex()
            .items_center()
            .justify_center()
            .occlude()
            .bg(rgba(if dark { 0x1b19199e } else { 0xaca9a99c }))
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
                                key == "escape" || (key == "space" && sheet.cancel.is_focused(w));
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
            .child(panel)
    }
}

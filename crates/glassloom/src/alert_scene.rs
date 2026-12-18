//! Standalone two-action alert window using the same glass and keyboard
//! behavior as a sheet. Other application windows remain interactive.
use crate::{GlassSettingsWindow, GlassSheet, SheetAction};
use gpui::{
    App, Bounds, Context, Render, SharedString, Window, WindowBounds, WindowKind, WindowOptions,
    div, prelude::*, px, rgb, size,
};
use std::rc::Rc;

type Response = dyn Fn(SheetAction, &mut App);

struct Alert {
    sheet: GlassSheet,
    title: SharedString,
    message: SharedString,
    confirm: SharedString,
    result: SheetAction,
}

impl Render for Alert {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let target = cx.weak_entity();
        div()
            .size_full()
            .relative()
            .bg(rgb(0x536678))
            .child(self.sheet.confirmation(
                self.title.clone(),
                self.message.clone(),
                self.confirm.clone(),
                move |choice, w, cx| {
                    let _ = target.update(cx, |alert, _| alert.result = choice);
                    w.remove_window();
                },
            ))
    }
}

/// One modeless, application-level alert. Repeated show requests activate
/// the same window. The callback runs once on release of each opened view,
/// including Cancel on a native close. It may be shown without a parent.
#[derive(Clone)]
pub struct GlassAlertScene {
    scene: GlassSettingsWindow<Alert>,
    title: SharedString,
    message: SharedString,
    confirm: SharedString,
    respond: Rc<Response>,
    destructive: bool,
    strength: Option<f32>,
    app_id: Option<String>,
}

impl GlassAlertScene {
    pub fn new(
        title: impl Into<SharedString>,
        message: impl Into<SharedString>,
        confirm: impl Into<SharedString>,
        respond: impl Fn(SheetAction, &mut App) + 'static,
    ) -> Self {
        Self {
            scene: Default::default(),
            title: title.into(),
            message: message.into(),
            confirm: confirm.into(),
            respond: Rc::new(respond),
            destructive: false,
            strength: None,
            app_id: None,
        }
    }

    /// Require explicit confirmation. Return by itself cannot accept this action.
    pub fn destructive(mut self, destructive: bool) -> Self {
        self.destructive = destructive;
        self
    }

    /// Match the application's other windows when requesting activation on Wayland.
    pub fn app_id(mut self, id: impl Into<String>) -> Self {
        self.app_id = Some(id.into());
        self
    }

    pub fn strength(mut self, strength: f32) -> Self {
        self.strength = Some(strength);
        self
    }

    pub fn is_open(&self) -> bool {
        self.scene.is_open()
    }

    pub fn dismiss(&self, cx: &mut App) {
        self.scene.dismiss(cx);
    }

    pub fn show(&self, cx: &mut App) {
        let Self {
            title,
            message,
            confirm,
            respond,
            destructive,
            strength,
            app_id,
            ..
        } = self.clone();
        self.scene.show(
            cx,
            move |cx| {
                let extent = size(px(420.), px(260.));
                WindowOptions {
                    kind: WindowKind::Floating,
                    app_id,
                    window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, extent, cx))),
                    window_min_size: Some(extent),
                    ..Default::default()
                }
            },
            move |w, cx| {
                w.set_window_title(title.as_ref());
                cx.new(|cx| {
                    let opener = cx.focus_handle();
                    let mut sheet = if destructive {
                        GlassSheet::destructive_confirmation(&opener, w, cx)
                    } else {
                        GlassSheet::alert(&opener, w, cx)
                    };
                    if let Some(strength) = strength {
                        sheet = sheet.strength(strength);
                    }
                    cx.on_release(move |alert: &mut Alert, cx| respond(alert.result, cx))
                        .detach();
                    Alert {
                        sheet,
                        title,
                        message,
                        confirm,
                        result: SheetAction::Cancel,
                    }
                })
            },
        );
    }
}

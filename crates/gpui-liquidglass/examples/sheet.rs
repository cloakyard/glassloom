//! A confirmation sheet shared by the Metal and Linux wgpu previews.
use gpui_liquidglass::{
    GlassButton, GlassButtonSize, GlassSheet, SheetAction,
    gpui::{
        App, Application, Bounds, Context, FocusHandle, Render, Window, WindowBounds,
        WindowOptions, div, prelude::*, px, rgb, size,
    },
};

struct Example {
    opener: FocusHandle,
    sheet: Option<GlassSheet>,
    applied: usize,
    cancelled: usize,
}

impl Render for Example {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let view = cx.weak_entity();
        let trigger = GlassButton::new("options", "Map options", move |w, cx| {
            let _ = view.update(cx, |v, cx| {
                v.sheet = Some(GlassSheet::present(&v.opener, w, cx).strength(0.5));
                cx.notify();
            });
        })
        .track_focus(&self.opener)
        .control_size(GlassButtonSize::Regular)
        .presenting_sheet(self.sheet.as_ref());
        let text = format!("Reset {} / Cancel {}", self.applied, self.cancelled);
        let status = div().id("result").child(text.clone());
        #[cfg(gpui_accesskit)]
        let status = status
            .role(gpui_liquidglass::gpui::Role::Label)
            .aria_value(text);
        let view = cx.weak_entity();
        div()
            .size_full()
            .relative()
            .bg(rgb(0x388fa3))
            .child(
                div()
                    .absolute()
                    .top(px(30.))
                    .w_full()
                    .flex()
                    .justify_center()
                    .child(status),
            )
            .child(
                div()
                    .absolute()
                    .top(px(272.))
                    .w_full()
                    .flex()
                    .justify_center()
                    .child(trigger),
            )
            .when_some(self.sheet.as_ref(), |el, sheet| {
                el.child(sheet.confirmation(
                    "Reset view?",
                    "Restore the original map position.",
                    "Reset",
                    move |choice, _, cx| {
                        let _ = view.update(cx, |v, cx| {
                            v.sheet = None;
                            match choice {
                                SheetAction::Cancel => v.cancelled += 1,
                                SheetAction::Confirm => v.applied += 1,
                            }
                            cx.notify();
                        });
                    },
                ))
            })
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(360.), px(340.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass sheet");
                cx.new(|cx| Example {
                    opener: cx.focus_handle(),
                    sheet: None,
                    applied: 0,
                    cancelled: 0,
                })
            },
        );
        #[cfg(gpui_accesskit)]
        opened.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        opened.unwrap();
        cx.activate(true);
    });
}

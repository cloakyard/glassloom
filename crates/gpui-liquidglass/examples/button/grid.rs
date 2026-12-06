//! Two labels at each control size, in row-major tab order.
use gpui_liquidglass::{
    GlassButton, GlassButtonSize,
    gpui::{Context, FocusHandle, KeyDownEvent, Render, Window, div, prelude::*, px, rgb},
};

pub struct ButtonGrid {
    pub stops: [FocusHandle; 10],
    pub actions: i32,
    pub alternate: bool,
    disabled: bool,
    removed: bool,
}

impl ButtonGrid {
    pub fn new(cx: &mut Context<Self>) -> Self {
        Self {
            stops: std::array::from_fn(|_| cx.focus_handle()),
            actions: 0,
            alternate: false,
            disabled: false,
            removed: false,
        }
    }
    pub fn set_route(
        &mut self,
        disabled: bool,
        removed: bool,
        window: &mut Window,
        cx: &mut Context<Self>,
    ) {
        if removed && !self.removed {
            GlassButton::prepare_removal(&self.stops[4], window);
        }
        self.disabled = disabled;
        self.removed = removed;
        cx.notify();
    }
}

impl Render for ButtonGrid {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let mut root = div()
            .relative()
            .size_full()
            .bg(rgb(if self.alternate { 0xa3617a } else { 0x388fa3 }))
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|view, event: &KeyDownEvent, window, cx| {
                if event.keystroke.modifiers == Default::default() {
                    match event.keystroke.key.as_str() {
                        "d" => view.set_route(true, false, window, cx),
                        "r" => view.set_route(false, true, window, cx),
                        "e" => view.set_route(false, false, window, cx),
                        _ => {}
                    }
                }
            }));
        #[cfg(gpui_accesskit)]
        {
            let status = format!("Actions {}", self.actions);
            root = root.child(
                div()
                    .id("status")
                    .role(gpui_liquidglass::gpui::Role::Label)
                    .aria_value(status.clone())
                    .text_size(px(10.))
                    .child(status),
            );
        }
        use GlassButtonSize::*;
        let sizes = [Mini, Small, Regular, Large, ExtraLarge];
        for (i, focus) in self.stops.iter().enumerate() {
            if i == 4 && self.removed {
                continue;
            }
            let view = cx.weak_entity();
            let label = if i % 2 == 0 { "Route" } else { "Soundings" };
            let button = GlassButton::new(("sample", i), label, move |_, cx| {
                let _ = view.update(cx, |v, cx| {
                    v.actions += 1 << i;
                    cx.notify();
                });
            })
            .control_size(sizes[i / 2])
            .disabled(i == 4 && self.disabled)
            .track_focus(focus);
            root = root.child(
                div()
                    .absolute()
                    .flex()
                    .items_center()
                    .justify_center()
                    .left(px((i % 2 * 180) as f32))
                    .top(px((15 + i / 2 * 62) as f32))
                    .w(px(180.))
                    .h(px(62.))
                    .child(button),
            );
        }
        root
    }
}

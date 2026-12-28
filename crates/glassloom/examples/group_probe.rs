//! Replay the conditional SwiftUI Group in a visible desktop window.
//! 0/1/2 set the child count, R and N change modifier order. Use Tab and Space.
use glassloom::{
    GlassButton, GlassCheckbox, GlassGroup,
    gpui::{
        App, Application, Bounds, Context, FocusHandle, KeyDownEvent, Render, Window, WindowBounds,
        WindowOptions, div, prelude::*, px, rgb, size,
    },
};

const NAMES: [&str; 3] = ["First", "Second", "Outside"];

struct Row {
    focus: [FocusHandle; 3],
    values: [bool; 3],
    count: usize,
    reversed: bool,
}

impl Render for Row {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let checkbox = |i: usize| {
            let target = cx.weak_entity();
            GlassCheckbox::new(NAMES[i], NAMES[i], self.values[i], move |checked, _, cx| {
                let _ = target.update(cx, |row, cx| {
                    row.values[i] = checked;
                    println!("group change {} {checked}", NAMES[i]);
                    cx.notify();
                });
            })
            .track_focus(&self.focus[i])
            .labels_hidden(true)
        };
        let members = GlassGroup::new().children((0..self.count).map(checkbox));
        let pad = |item| div().flex().px(px(4.)).child(item);
        let frame = |item| div().flex().w(px(30.)).child(item);
        let group = if self.reversed {
            members.each(frame).each(pad)
        } else {
            members.each(pad).each(frame)
        };

        div()
            .flex()
            .items_center()
            .gap(px(6.))
            .size_full()
            .pl(px(32.))
            .bg(rgb(0x388fa3))
            .children(group)
            .child(checkbox(2))
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|row, event: &KeyDownEvent, _, cx| {
                match event.keystroke.key.as_str() {
                    "0" => row.count = 0,
                    "1" => row.count = 1,
                    "2" => row.count = 2,
                    "r" => row.reversed = true,
                    "n" => row.reversed = false,
                    _ => return,
                }
                cx.notify();
            }))
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(360.), px(200.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |w, cx| {
                w.set_window_title("Group probe");
                cx.new(|cx| {
                    let focus = NAMES.map(|_| cx.focus_handle().tab_stop(true));
                    #[cfg(gpui_accesskit)]
                    w.focus(&focus[0], cx);
                    #[cfg(not(gpui_accesskit))]
                    w.focus(&focus[0]);
                    Row {
                        focus,
                        count: 2,
                        reversed: false,
                        values: [false; 3],
                    }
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

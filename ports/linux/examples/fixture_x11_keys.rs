//! Key repeat and text delivery on an isolated Xvfb display.
use glassloom::{
    GlassTextField,
    gpui::{
        App, Application, Bounds, Context, Entity, Focusable, KeyDownEvent, KeyUpEvent, Render,
        Window, WindowBounds, WindowOptions, div, prelude::*, px, size,
    },
};

struct Keys(Entity<GlassTextField>);

impl Render for Keys {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        div()
            .size_full()
            .capture_key_down(|event: &KeyDownEvent, _, _| {
                let key = &event.keystroke;
                if matches!(key.key.as_str(), "a" | "b" | "c" | "escape") {
                    println!(
                        "down {} {} {}",
                        key.key, key.modifiers.control, event.is_held
                    );
                }
            })
            .capture_key_up(cx.listener(|this, event: &KeyUpEvent, _, cx| {
                let key = event.keystroke.key.as_str();
                if matches!(key, "a" | "b" | "c" | "escape") {
                    let text = this.0.read(cx).text();
                    if text.chars().all(|ch| matches!(ch, 'a' | 'b' | 'c')) {
                        println!("up {key} {text}");
                    }
                }
            }))
            .child(self.0.clone())
    }
}

fn main() {
    assert_eq!(std::env::var("GLASS_TRACE_FIXTURE").as_deref(), Ok("1"));
    Application::with_platform(gpui_linux::current_platform(false)).run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(320.), px(128.)), cx);
        cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |w, cx| {
                w.set_window_title("Glassloom X11 fixture");
                cx.new(|cx| {
                    let input = cx.new(|cx| GlassTextField::new("Keys", w, cx));
                    input.read(cx).focus_handle(cx).focus(w, cx);
                    Keys(input)
                })
            },
        )
        .detach_and_log_err(cx);
        cx.activate(true);
    });
}

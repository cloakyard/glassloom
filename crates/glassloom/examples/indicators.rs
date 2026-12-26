//! Use Left and Right to adjust the value, Home to reset and End to finish.
//! T fills over two seconds, D counts down, and S steps without easing.
//! W starts waiting, R shows reduced motion, and a new value resumes progress.
//! Use --compact for the paired 4 pt tracks. In --study, B, G, P and N show blue, green, purple and neutral at 73%.
#[path = "indicators/scene.rs"]
mod scene;
use glassloom::gpui::{
    App, Application, Bounds, Context, Div, FocusHandle, KeyDownEvent, Render, Window,
    WindowBounds, WindowOptions, div, prelude::*, px, rgb, size,
};
use glassloom::{GlassButton, GlassButtonSize, GlassGauge, GlassStepper, GlassSurface};
use scene::Mode;

struct Example {
    study: bool,
    compact: bool,
    #[cfg(gpui_accesskit)]
    motion_study: bool,
    mode: Mode,
    material: usize,
    value: usize,
    tint: u32,
    root: FocusHandle,
}

impl Example {
    fn dashboard(&self, window: &Window, cx: &Context<Self>) -> Div {
        let view = cx.weak_entity();
        let stepper = GlassStepper::new(
            "percent",
            "Download percentage",
            0.0..=100.,
            self.value as f64,
            move |next, _, cx| {
                let _ = view.update(cx, |view, cx| {
                    view.mode = Mode::Known;
                    view.value = next as usize;
                    cx.notify();
                });
            },
        );
        let view = cx.weak_entity();
        let material = ["Clear", "Regular", "Frosted"][self.material];
        let strength = self.material as f32 / 2.;
        let cycle = GlassButton::new("appearance", material, move |_, cx| {
            let _ = view.update(cx, |view, cx| {
                view.material = (view.material + 1) % 3;
                cx.notify();
            });
        })
        .control_size(GlassButtonSize::Regular)
        .strength(strength);
        let (surface, ink) =
            GlassSurface::at_strength(strength, px(28.)).with_adaptive_foreground(window);
        let tint = rgb(self.tint);
        let fraction = self.value as f64 / 100.;
        div()
            .size_full()
            .relative()
            .flex()
            .items_center()
            .justify_center()
            .bg(rgb(0x215979))
            .child(
                div()
                    .absolute()
                    .top(px(10.))
                    .left(px(-72.))
                    .size(px(270.))
                    .rounded_full()
                    .bg(rgb(0x308a99)),
            )
            .child(
                div()
                    .absolute()
                    .top(px(155.))
                    .left(px(190.))
                    .size(px(265.))
                    .rounded_full()
                    .bg(rgb(0x58427f)),
            )
            .child(
                div()
                    .relative()
                    .w(px(304.))
                    .h(px(246.))
                    .child(surface)
                    .child(
                        div()
                            .relative()
                            .size_full()
                            .p(px(24.))
                            .flex()
                            .flex_col()
                            .justify_between()
                            .text_color(ink)
                            .child(
                                div()
                                    .flex()
                                    .items_center()
                                    .justify_between()
                                    .child("Download")
                                    .child(match self.mode {
                                        Mode::Known => format!("{}%", self.value),
                                        Mode::Waiting(_) => "Waiting".to_owned(),
                                        Mode::Timer { down: true, .. } => "Countdown".to_owned(),
                                        Mode::Timer { .. } => "Elapsed".to_owned(),
                                    })
                                    .child(stepper),
                            )
                            .child(
                                scene::progress("download", "Download", fraction, self.mode)
                                    .tint(tint),
                            )
                            .child(
                                div()
                                    .flex()
                                    .items_center()
                                    .justify_between()
                                    .child(
                                        GlassGauge::new(
                                            "capacity",
                                            "Storage used",
                                            0.0..=200.,
                                            self.value as f64 * 2.,
                                        )
                                        .circular()
                                        .tint(tint),
                                    )
                                    .child(format!("{} of 200 MB used", self.value * 2)),
                            )
                            .child(
                                div()
                                    .flex()
                                    .items_center()
                                    .justify_between()
                                    .child("Glass")
                                    .child(cycle),
                            ),
                    ),
            )
    }
}

impl Render for Example {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        #[cfg(gpui_accesskit)]
        if self.motion_study {
            println!("system motion reduced={}", cx.reduce_motion());
        }
        let content = if self.compact {
            scene::compact(self.value, window, false)
        } else if self.study {
            scene::scene(self.value, self.tint, self.mode)
        } else {
            self.dashboard(window, cx)
        };
        content
            .on_key_down(GlassButton::handle_tab)
            .track_focus(&self.root)
            .on_key_down(cx.listener(|this, event: &KeyDownEvent, _, cx| {
                let key = event.keystroke.key.as_str();
                #[cfg(gpui_accesskit)]
                if this.motion_study && matches!(key, "m" | "n") {
                    cx.set_reduce_motion(key == "m");
                    cx.notify();
                    return;
                }
                if matches!(key, "w" | "r") {
                    this.mode = Mode::Waiting(key == "r");
                    cx.notify();
                    return;
                }
                if matches!(key, "t" | "d" | "s") {
                    this.mode = Mode::timer(key == "d", key == "s");
                    cx.notify();
                    return;
                }
                this.value = match key {
                    "left" => this.value.saturating_sub(1),
                    "right" => (this.value + 1).min(100),
                    "home" => 0,
                    "end" => 100,
                    "1" => 1,
                    "2" => 25,
                    "3" => 50,
                    "4" => 73,
                    "5" => 99,
                    "6" => 37,
                    "7" => 73,
                    "8" => 25,
                    "b" | "g" | "p" | "n" if this.study => 73,
                    _ => return,
                };
                this.mode = Mode::Known;
                if !matches!(key, "left" | "right") {
                    this.tint = match key {
                        "7" | "8" => 0xf04f7a,
                        "b" => 0x007aff,
                        "g" => 0x34c759,
                        "p" => 0xaf52de,
                        "n" => 0x808080,
                        _ => 0xffb333,
                    };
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
        let bounds = Bounds::centered(None, size(px(360.), px(340.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass indicators");
                let root = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                window.focus(&root, cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&root);
                let motion_study =
                    std::env::var("GLASS_INDICATOR_TEST").as_deref() == Ok("system-motion");
                cx.new(|_| Example {
                    #[cfg(gpui_accesskit)]
                    motion_study,
                    mode: if motion_study {
                        Mode::Waiting(false)
                    } else {
                        Mode::Known
                    },
                    study: std::env::args().any(|arg| arg == "--study"),
                    compact: std::env::args().any(|arg| arg == "--compact"),
                    material: 1,
                    value: 50,
                    tint: 0xffb333,
                    root,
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

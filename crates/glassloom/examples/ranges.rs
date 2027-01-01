//! A single range controls the material of both inputs and the preview.
//! Tab cycles the inputs. D toggles the slider and S toggles the stepper.
use glassloom::{
    GlassButton, GlassGauge, GlassSlider, GlassStepper, GlassSurface, GlassValueRange,
    gpui::{
        App, Application, Bounds, Context, FocusHandle, KeyDownEvent, Render, Window, WindowBounds,
        WindowOptions, div, prelude::*, px, rgb, size,
    },
};

#[cfg(target_os = "macos")]
#[path = "ranges/scroll_controls.rs"]
mod scroll_controls;

#[cfg(target_os = "windows")]
#[path = "ranges/dpi.rs"]
mod dpi;

const WIDTH: i32 = 400;
const HEIGHT: i32 = 260;

struct Example {
    root: FocusHandle,
    range: GlassValueRange,
    value: f64,
    disable_slider: bool,
    disable_stepper: bool,
    study: bool,
    scroll_stepper: bool,
    scale: f32,
}

impl Render for Example {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        if self.study && self.scale != window.scale_factor() {
            self.scale = window.scale_factor();
            println!("scale {}", self.scale);
        }
        let study = self.study;
        let strength = self.range.fraction(self.value);
        let change = |control: &'static str| {
            let view = cx.weak_entity();
            move |value, _: &mut Window, cx: &mut App| {
                let _ = view.update(cx, |host, cx| {
                    host.value = value;
                    if study {
                        println!("{control} {value}");
                    }
                    cx.notify();
                });
            }
        };
        let slider = GlassSlider::new(
            "slider",
            "Glass strength",
            self.range,
            self.value,
            change("slider"),
        )
        .ticks(true)
        .strength(strength)
        .disabled(self.disable_slider)
        .on_editing_change(move |editing, _, _| {
            if study {
                println!("edit {editing}");
            }
        });
        let stepper = GlassStepper::new(
            "stepper",
            "Fine adjustment",
            self.range,
            self.value,
            change("stepper"),
        )
        .strength(strength)
        .touch_repeat(true)
        .disabled(self.disable_stepper);
        let gauge = GlassGauge::new("gauge", "Current strength", self.range, self.value)
            .tint(rgb(0xffb65e));
        let row = |top| div().absolute().top(px(top)).left(px(40.)).w(px(320.));
        let page = div()
            .track_focus(&self.root)
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|host, event: &KeyDownEvent, window, cx| {
                if event.keystroke.modifiers != Default::default() {
                    return;
                }
                match event.keystroke.key.as_str() {
                    "d" => host.disable_slider = !host.disable_slider,
                    "s" => host.disable_stepper = !host.disable_stepper,
                    #[cfg(target_os = "windows")]
                    key if host.study => return dpi::simulate(key),
                    _ => return,
                }
                if host.disable_slider && host.disable_stepper {
                    // With no tab stops, keep the host shortcuts reachable.
                    #[cfg(gpui_accesskit)]
                    window.focus(&host.root, cx);
                    #[cfg(not(gpui_accesskit))]
                    window.focus(&host.root);
                }
                cx.notify();
            }))
            .relative()
            .size_full()
            .bg(rgb(0x388fa3))
            .text_color(rgb(0xffffff))
            .child(
                row(24.)
                    .flex()
                    .justify_between()
                    .child("Glass strength")
                    .child(format!("{:.0}%", self.value)),
            )
            .child(row(64.).w(px(280.)).child(slider))
            .child(div().absolute().left(px(340.)).top(px(64.)).child(stepper))
            .child(row(108.).child(gauge))
            .child(
                row(144.)
                    .h(px(56.))
                    .flex()
                    .items_center()
                    .justify_center()
                    .child(
                        div()
                            .absolute()
                            .left(px(42.))
                            .w(px(12.))
                            .h_full()
                            .bg(rgb(0xff9732)),
                    )
                    .child(
                        div()
                            .absolute()
                            .right(px(52.))
                            .w(px(24.))
                            .h_full()
                            .bg(rgb(0x106897)),
                    )
                    .child(GlassSurface::at_strength(strength, px(22.)))
                    .child("Material preview"),
            )
            .child(
                row(216.)
                    .text_sm()
                    .child("D  Toggle slider      S  Toggle stepper"),
            );
        // Keep the same controls and AX peers for the scroll handoff replay.
        if self.scroll_stepper {
            div()
                .id("ranges-scroll")
                .size_full()
                .overflow_y_scroll()
                .child(page.h(px(520.)).flex_none())
                .into_any_element()
        } else {
            page.into_any_element()
        }
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    #[cfg(target_os = "macos")]
    if std::env::args().any(|arg| arg == "--scroll-controls") {
        return scroll_controls::run(app);
    }
    app.run(|cx: &mut App| {
        let bounds = Bounds::centered(None, size(px(WIDTH as f32), px(HEIGHT as f32)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass ranges");
                let root = cx.focus_handle().tab_stop(false);
                #[cfg(gpui_accesskit)]
                window.focus(&root, cx);
                #[cfg(not(gpui_accesskit))]
                window.focus(&root);
                cx.new(|_| Example {
                    value: 50.,
                    root,
                    range: GlassValueRange::new(0.0..=100.).step(5.),
                    disable_slider: false,
                    disable_stepper: false,
                    scale: 0.,
                    study: std::env::args().any(|arg| arg == "--study"),
                    scroll_stepper: std::env::args().any(|arg| arg == "--scroll-stepper"),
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

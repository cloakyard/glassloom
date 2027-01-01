//! Isolated AppKit replay for the three horizontal controls inside a scrolling page.
use glassloom::{
    GlassSegmentedPicker, GlassSlider, GlassSwitch,
    gpui::{
        App, Application, Bounds, Context, Render, Window, WindowAppearance, WindowBounds,
        WindowOptions, div, prelude::*, px, rgb, size,
    },
};

struct Host {
    alerts: bool,
    selected: usize,
    level: f64,
    origins: bool,
}

impl Render for Host {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let view = cx.weak_entity();
        let switch = GlassSwitch::new("alerts", "Alerts", self.alerts, move |value, _, cx| {
            let _ = view.update(cx, |s, cx| {
                s.alerts = value;
                println!("switch change {value}");
                cx.notify();
            });
        });
        let view = cx.weak_entity();
        let picker = GlassSegmentedPicker::new(
            "picker",
            "Range",
            ["Near", "Mid", "Far"],
            self.selected,
            move |value, _, cx| {
                let _ = view.update(cx, |s, cx| {
                    s.selected = value;
                    println!("selection {value}");
                    cx.notify();
                });
            },
        )
        .touch_targets(size(px(80.), px(44.)));
        let view = cx.weak_entity();
        let slider = GlassSlider::new(
            "level",
            "Level",
            0.0..=100.,
            self.level,
            move |value, _, cx| {
                let _ = view.update(cx, |s, cx| {
                    s.level = value;
                    println!("slider {value}");
                    cx.notify();
                });
            },
        )
        .on_editing_change(|value, _, _| println!("edit {value}"));
        // The origin sweep needs room for a 148 pt exit without clipping
        // any AX peer, and 96 pt on either side of the switch.
        let offset = if self.origins { 100. } else { 0. };
        let row = |top: f32| {
            div()
                .absolute()
                .top(px(top + offset))
                .left(px(40.))
                .w(px(272.))
        };
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        div().id("study").size_full().overflow_y_scroll().child(
            div()
                .relative()
                .flex_none()
                .h(px(620.))
                .w_full()
                .bg(rgb(if dark { 0x1c1c1e } else { 0xf2f2f7 }))
                .child(
                    row(100.)
                        .when(self.origins, |row| row.left(px(133.)).w(px(54.)))
                        .child(switch),
                )
                .child(row(160.).child(picker))
                .child(row(230.).child(slider)),
        )
    }
}

pub(super) fn run(app: Application) {
    app.run(|cx: &mut App| {
        let origins = std::env::args().any(|arg| arg == "--scroll-origins");
        let height = if origins { 420. } else { 320. };
        let bounds = Bounds::centered(None, size(px(380.), px(height)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                ..Default::default()
            },
            move |w, cx| {
                w.set_window_title("Glassloom touch verification");
                cx.new(|_| Host {
                    alerts: false,
                    selected: 1,
                    level: 50.,
                    origins,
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

//! Compare a roomy arrival picker with a compact set of session dates.
use glassloom::{
    GlassButton, GlassCalendarSize, GlassDate, GlassDatePicker, GlassDateRange,
    GlassLayoutDirection, GlassMultiDatePicker, gpui::*,
};
use std::collections::BTreeSet;

fn date(month: u8, day: u8) -> GlassDate {
    GlassDate::new(2024, month, day).unwrap()
}

struct Planner {
    arrival: GlassDate,
    sessions: BTreeSet<GlassDate>,
    multiple: bool,
    mirrored: bool,
    study: bool,
}

impl Render for Planner {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let direction = if self.mirrored {
            GlassLayoutDirection::RightToLeft
        } else {
            GlassLayoutDirection::LeftToRight
        };
        let range = GlassDateRange::new(date(1, 1)..=date(3, 31));
        let view = cx.weak_entity();
        let picker = if self.multiple {
            GlassMultiDatePicker::new(
                "sessions",
                date(1, 31),
                self.sessions.clone(),
                move |dates, _, cx| {
                    let _ = view.update(cx, |s, cx| {
                        s.sessions = dates;
                        if s.study {
                            println!(
                                "calendar sessions {}",
                                s.sessions
                                    .iter()
                                    .map(ToString::to_string)
                                    .collect::<Vec<_>>()
                                    .join(" ")
                            );
                        }
                        cx.notify();
                    });
                },
            )
            .size(GlassCalendarSize::Desktop)
            .range(range.excluding([date(2, 14), date(2, 29)]))
            .layout_direction(direction)
            .into_any_element()
        } else {
            GlassDatePicker::new("arrival", self.arrival, move |day, _, cx| {
                let _ = view.update(cx, |s, cx| {
                    s.arrival = day;
                    if s.study {
                        println!("calendar arrival {day}");
                    }
                    cx.notify();
                });
            })
            .size(GlassCalendarSize::Touch)
            .range(range.excluding([date(2, 14)]))
            .layout_direction(direction)
            .into_any_element()
        };
        let view = cx.weak_entity();
        let mirror = GlassButton::toggle("mirror", "Mirror", self.mirrored, move |on, _, cx| {
            let _ = view.update(cx, |s, cx| {
                s.mirrored = on;
                cx.notify();
            });
        });
        let view = cx.weak_entity();
        let sessions =
            GlassButton::toggle("multiple", "Sessions", self.multiple, move |on, _, cx| {
                let _ = view.update(cx, |s, cx| {
                    s.multiple = on;
                    cx.notify();
                });
            });
        let extent = GlassCalendarSize::Touch.extent();
        let slot = size(px(132.), px(44.));
        div()
            .size_full()
            .flex()
            .flex_col()
            .items_center()
            .justify_center()
            .bg(rgb(0xf2f4f5))
            .text_color(rgb(0x22364f))
            .on_key_down(GlassButton::handle_tab)
            .child(
                div()
                    .flex()
                    .items_center()
                    .justify_center()
                    .w(extent.width)
                    .h(extent.height)
                    .my(px(12.))
                    .child(picker),
            )
            .child(
                div()
                    .flex()
                    .gap(px(48.))
                    .child(mirror.in_touch_target(slot))
                    .child(sessions.in_touch_target(slot)),
            )
            .child(
                div()
                    .flex()
                    .h(px(34.))
                    .items_center()
                    .text_sm()
                    .child(format!(
                        "Arrival {}    ·    Sessions {}",
                        self.arrival,
                        self.sessions.len()
                    )),
            )
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx| {
        let extent = GlassCalendarSize::Touch.extent();
        let size = size(extent.width + px(24.), extent.height + px(102.));
        let bounds = Bounds::centered(None, size, cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                window_min_size: Some(size),
                ..Default::default()
            },
            |window, cx| {
                window.set_window_title("Glass calendar");
                cx.new(|_| Planner {
                    arrival: date(1, 31),
                    sessions: BTreeSet::from([date(1, 3)]),
                    multiple: false,
                    mirrored: false,
                    study: std::env::args().any(|arg| arg == "--study"),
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

//! AppKit directional drag replay. Build with the direct contact bridge as in README.md.
mod appkit;
use appkit::{contact, tap};
use glassloom::{
    GlassCalendarSize, GlassDate, GlassDatePicker, GlassDateRange, GlassLayoutDirection,
    GlassSplitView, gpui::*,
};
use std::time::Duration;

#[derive(Default)]
struct Host {
    id: usize,
    calendar: bool,
    revision: u64,
    change: &'static str,
    renders: usize,
    preferred: f32,
    widths: Vec<f32>,
    days: Vec<GlassDate>,
}

impl Render for Host {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        self.renders += 1;
        let root = div().size_full().bg(rgb(0xf2f2f7)).relative();
        if self.change == "remove" {
            return root;
        }
        let view = cx.weak_entity();
        let shift = if self.change == "shift" { 4. } else { 0. };
        let dir = if self.change == "mirror" {
            GlassLayoutDirection::RightToLeft
        } else {
            GlassLayoutDirection::LeftToRight
        };
        let area = div().absolute().left(px(20.)).top(px(20. + shift));
        let content = if self.calendar {
            let date = |m, d| GlassDate::new(2024, m, d).unwrap();
            let selection = if self.change == "month" {
                date(4, 30)
            } else if self.change == "correct" {
                date(2, 28)
            } else {
                self.days.last().copied().unwrap_or(date(1, 31))
            };
            let limit = if self.change == "range" { 3 } else { 4 };
            let grid = GlassDatePicker::new(("dates", self.id), selection, move |day, _, cx| {
                view.update(cx, |s, cx| {
                    s.days.push(day);
                    cx.notify()
                })
                .unwrap();
            })
            .size(GlassCalendarSize::Touch)
            .disabled(self.change == "disable")
            .swipe_to_page(self.change != "swipe")
            .first_weekday(u8::from(self.change == "week"))
            .range(GlassDateRange::new(date(1, 1)..=date(limit, 30)))
            .layout_direction(dir);
            area.child(grid)
        } else {
            let first = if self.change == "correct" {
                self.preferred + 6.
            } else {
                self.preferred
            };
            let limit = if self.change == "range" { 60. } else { 50. };
            let split = GlassSplitView::horizontal(
                ("panes", self.id),
                div().size_full().bg(rgb(0xd8dee8)),
                div().size_full(),
            )
            .layout_direction(dir)
            .minimums(px(limit), px(50.))
            .controlled_size(Some(px(first)))
            .resize_revision(self.revision)
            .on_resize(move |width, _, cx| {
                view.update(cx, |s, cx| {
                    s.preferred = f32::from(width);
                    s.widths.push(s.preferred);
                    cx.notify()
                })
                .unwrap();
            });
            area.w(px(337.)).h(px(96.)).child(split)
        };
        root.child(content)
    }
}
fn main() {
    let calendar = std::env::args().any(|a| a == "--calendar");
    Application::new().run(move |cx| {
        let bounds = Bounds::centered(None, size(px(380.), px(410.)), cx);
        let window = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    ..Default::default()
                },
                |w, cx| {
                    w.set_window_title("Glassloom direct drag origins");
                    cx.new(|_| Host {
                        calendar,
                        preferred: 168.,
                        ..Host::default()
                    })
                },
            )
            .unwrap();
        cx.activate(true);
        cx.spawn(async move |cx| replay(cx, window, calendar).await)
            .detach();
    });
}
async fn replay(cx: &mut AsyncApp, window: WindowHandle<Host>, calendar: bool) {
    let wait = |ms| Timer::after(Duration::from_millis(ms));
    wait(400).await;
    let (x, y, dx) = if calendar {
        (254., 218., -128.)
    } else {
        (202., 68., 50.)
    };
    let mut passed = true;
    println!("calendar={calendar}");
    for timing in ["before", "after"] {
        for case in [
            "control", "revision", "remove", "shift", "correct", "range", "mirror", "week",
            "swipe", "disable", "right", "escape",
        ] {
            if calendar && case == "revision"
                || !calendar && matches!(case, "week" | "swipe" | "disable")
            {
                continue;
            }
            window
                .update(cx, |s, _, cx| {
                    *s = Host {
                        id: s.id + 1,
                        calendar,
                        preferred: 168.,
                        ..Host::default()
                    };
                    cx.notify();
                })
                .unwrap();
            wait(110).await;
            let handoff = matches!(case, "escape" | "right");
            if handoff {
                tap(188., if calendar { 306. } else { 68. });
                wait(100).await;
            }
            let before = window.read_with(cx, |s, _| s.renders).unwrap();
            contact(c"down", x, y);
            if timing == "after" {
                contact(c"move", x + dx * 0.4, y);
            }
            if handoff {
                AnyWindowHandle::from(window)
                    .update(cx, |_, w, cx| {
                        assert!(w.focused(cx).is_some());
                        w.dispatch_event(
                            PlatformInput::KeyDown(KeyDownEvent {
                                keystroke: Keystroke::parse(case).unwrap(),
                                is_held: false,
                            }),
                            cx,
                        );
                    })
                    .unwrap();
            }
            let start = window
                .update(cx, |s, _, cx| {
                    s.change = case;
                    if case == "revision" {
                        s.revision += 1;
                    }
                    cx.notify();
                    s.renders
                })
                .unwrap();
            wait(115).await;
            let middle = window
                .update(cx, |s, _, cx| {
                    s.change = "";
                    cx.notify();
                    s.renders
                })
                .unwrap();
            wait(115).await;
            let painted = window
                .read_with(cx, |s, _| {
                    // Dispatching a key can synchronously flush the prior touch draw.
                    before > 0
                        && (start == before || handoff && start > before)
                        && middle > start
                        && s.renders > middle
                })
                .unwrap();
            contact(c"move", x + dx * 0.8, y);
            contact(c"up", x + dx, y);
            wait(115).await;
            let valid = case == "control";
            let (result, retry, ok) = if calendar {
                // Paging alone must not call the binding. Read the visible page with one day tap.
                let quiet = window.read_with(cx, |s, _| s.days.is_empty()).unwrap();
                tap(188., 218.);
                wait(100).await;
                contact(c"down", x, y);
                contact(c"move", x + dx, y);
                contact(c"up", x + dx, y);
                wait(115).await;
                tap(188., 218.);
                window
                    .read_with(cx, |s, _| {
                        let months: Vec<_> = s.days.iter().map(|d| d.month()).collect();
                        let first = if valid || case == "right" { 2 } else { 1 };
                        (
                            format!("{months:?}"),
                            months.len() == 2 && months[1] == months[0] + 1,
                            quiet && months == [first, first + 1],
                        )
                    })
                    .unwrap()
            } else {
                let origin = window
                    .read_with(cx, |s, _| 20. + s.preferred as f64)
                    .unwrap();
                contact(c"down", origin, y);
                contact(c"move", origin + 22., y);
                contact(c"up", origin + 24., y);
                window
                    .read_with(cx, |s, _| {
                        let expected = if case == "right" {
                            vec![176., 200.]
                        } else if valid {
                            vec![218., 242.]
                        } else {
                            vec![192.]
                        };
                        (
                            format!("{:?}", s.widths),
                            s.preferred == origin as f32 + 4.,
                            s.widths == expected,
                        )
                    })
                    .unwrap()
            };
            let ok = ok && painted && retry;
            println!("{timing} {case} rendered={painted} values={result} retry={retry} pass={ok}");
            passed &= ok;
        }
    }
    if calendar {
        // Both months start on a Monday in 2024. The same cell now represents another date.
        for case in ["replace", "restore"] {
            window
                .update(cx, |s, _, cx| {
                    *s = Host {
                        id: s.id + 1,
                        calendar,
                        ..Default::default()
                    };
                    cx.notify();
                })
                .unwrap();
            wait(110).await;
            contact(c"down", 188., 218.);
            let start = window
                .update(cx, |s, _, cx| {
                    s.change = "month";
                    cx.notify();
                    s.renders
                })
                .unwrap();
            wait(115).await;
            let middle = window
                .update(cx, |s, _, cx| {
                    if case == "restore" {
                        s.change = "";
                    }
                    cx.notify();
                    s.renders
                })
                .unwrap();
            wait(115).await;
            contact(c"up", 188., 218.);
            let old = window.read_with(cx, |s, _| s.days.clone()).unwrap();
            tap(188., 218.);
            let ok = window
                .read_with(cx, |s, _| {
                    let day =
                        GlassDate::new(2024, if case == "replace" { 4 } else { 1 }, 17).unwrap();
                    let retry = s.days == [day];
                    let pass = old.is_empty()
                        && retry
                        && start > 0
                        && middle > start
                        && s.renders > middle;
                    println!("day {case} old={old:?} days={:?} pass={pass}", s.days);
                    pass
                })
                .unwrap();
            passed &= ok;
        }
    }
    if !passed {
        std::process::exit(1);
    }
    cx.update(|cx| cx.quit()).unwrap();
}

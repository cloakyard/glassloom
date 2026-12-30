use glassloom::{
    GlassButton, GlassCalendarSize, GlassColor, GlassDate, GlassDatePicker, GlassDateRange,
    GlassGradient, GlassHelpLink, GlassLayoutDirection, GlassMenu, GlassMultiDatePicker,
    GlassPopover, GlassText, GlassToolbar, GlassWindow,
    gpui::{
        App, Bounds, Context, FocusHandle, Render, Window, WindowBounds, WindowOptions, div, point,
        prelude::*, px, rgb, size,
    },
};
use std::collections::BTreeSet;

fn day(month: u8, day: u8) -> GlassDate {
    GlassDate::new(2024, month, day).unwrap()
}

pub struct Almanac {
    study: bool,
    covered_help: bool,
    session_help: Option<SessionHelp>,
    spring: bool,
    desktop: bool,
    arrival: GlassDate,
    sessions: BTreeSet<GlassDate>,
    monday: bool,
    mirrored: bool,
    limited: bool,
    strength: f32,
    title: FocusHandle,
    help: GlassPopover,
    opener: FocusHandle,
    done: FocusHandle,
}

impl Almanac {
    pub fn new(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let title = cx.focus_handle().tab_stop(true);
        #[cfg(gpui_accesskit)]
        w.focus(&title, cx);
        #[cfg(not(gpui_accesskit))]
        w.focus(&title);
        let mut help = GlassPopover::new(size(px(306.), px(222.))).label("Calendar help");
        if std::env::var_os("GLASS_TRACE_FIXTURE").is_some()
            && std::env::args_os().any(|arg| arg == "--help-motion")
        {
            help = help
                .reduce_motion(std::env::args_os().any(|arg| arg == "--reduce-help-motion"))
                .on_dismiss(|reason, _, _| println!("Dismiss {reason:?}"));
        }
        Self {
            study: study(),
            covered_help: std::env::var_os("GLASS_TRACE_FIXTURE").is_some()
                && std::env::args_os().any(|arg| arg == "--covered-help"),
            session_help: (std::env::var_os("GLASS_TRACE_FIXTURE").is_some()
                && std::env::args_os().any(|arg| arg == "--nested-help"))
            .then(|| SessionHelp {
                panel: GlassPopover::new(size(px(244.), px(132.))).label("Session help"),
                opener: cx.focus_handle().tab_stop(true),
                back: cx.focus_handle().tab_stop(true),
            }),
            spring: false,
            desktop: false,
            arrival: day(1, 31),
            sessions: BTreeSet::from([day(2, 6), day(2, 21)]),
            monday: false,
            mirrored: false,
            limited: false,
            strength: 0.5,
            title,
            help,
            opener: cx.focus_handle().tab_stop(true),
            done: cx.focus_handle().tab_stop(true),
        }
    }
    pub fn snapshot(&self) -> serde_json::Value {
        let code = |d: GlassDate| u16::from(d.month()) * 100 + u16::from(d.day());
        serde_json::json!({
            "arrival": code(self.arrival),
            "sessions": self.sessions.iter().copied().map(code).collect::<Vec<_>>(),
            "spring": self.spring, "monday": self.monday, "mirrored": self.mirrored,
            "limited": self.limited, "desktop": self.desktop, "strength": self.strength,
            "help": self.help.is_presented(),
        })
    }
    fn term(&mut self, spring: bool) {
        self.spring = spring;
        let month = if spring { 5 } else { 2 };
        self.arrival = if spring { day(4, 30) } else { day(1, 31) };
        self.sessions = BTreeSet::from([day(month, 6), day(month, 21)]);
        self.limited = false;
    }
}

impl Render for Almanac {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        if self.study {
            println!("almanac state {}", self.snapshot());
        }
        let strength = self.strength;
        let month = if self.spring { 5 } else { 2 };
        let term = if self.spring {
            "Spring studio"
        } else {
            "Winter studio"
        };
        let mut menu = GlassMenu::toolbar_title("term", term)
            .track_focus(&self.title)
            .strength(strength);
        for (name, spring) in [("Winter studio", false), ("Spring studio", true)] {
            let weak = cx.weak_entity();
            menu = menu.item(name, move |_, cx| {
                let _ = weak.update(cx, |s, cx| {
                    s.term(spring);
                    cx.notify();
                });
            });
        }
        let toolbar_background = rgb(0xf2f4f5);
        let help = self.help.clone().strength(strength);
        let (show, close) = (help.clone(), help.clone());
        let opener = self.opener.clone();
        let nested = self.session_help.as_ref();
        let initial = nested.map_or(&self.done, |session| &session.opener).clone();
        let button = GlassHelpLink::new("help", "Calendar help", move |w, cx| {
            if std::env::var_os("GLASS_TRACE_FIXTURE").is_some() {
                println!("Calendar help");
            }
            show.present(&opener, &initial, w, cx)
        })
        .strength(strength)
        .opaque_backdrop(toolbar_background)
        .track_focus(&self.opener);
        let weak = cx.weak_entity();
        let resize = GlassButton::toggle("size", "Desktop", self.desktop, move |small, _, cx| {
            let _ = weak.update(cx, |s, cx| {
                s.desktop = small;
                cx.notify();
            });
        })
        .strength(strength);
        let size = if self.desktop {
            GlassCalendarSize::Desktop
        } else {
            GlassCalendarSize::Large
        };
        // Regression fixture: a sibling covers the leading half of Help
        // before the popover's own backdrop enters the hit stack.
        let trigger = help.anchor(button).when(self.covered_help, |anchor| {
            anchor.child(
                div()
                    .absolute()
                    .left_0()
                    .top_0()
                    .size_full()
                    .w(glassloom::gpui::relative(0.5))
                    .bg(rgb(0x22364f))
                    .occlude(),
            )
        });
        let bar = GlassToolbar::new("toolbar", menu)
            .item(resize)
            .item(trigger);
        let range = GlassDateRange::new(if self.limited {
            day(month, 5)..=day(month, 24)
        } else {
            day(month - 1, 24)..=day(month + 1, 15)
        })
        .excluding([day(month, 14), day(month, 28)]);
        let direction = if self.mirrored {
            GlassLayoutDirection::RightToLeft
        } else {
            GlassLayoutDirection::LeftToRight
        };
        let weak = cx.weak_entity();
        let arrival = GlassDatePicker::new("arrival", self.arrival, move |d, _, cx| {
            let _ = weak.update(cx, |s, cx| {
                s.arrival = d;
                cx.notify();
            });
        })
        .range(range.clone())
        .size(size)
        .today(day(month, 12))
        .first_weekday(self.monday as u8)
        .layout_direction(direction)
        .strength(strength);
        let weak = cx.weak_entity();
        let sessions = GlassMultiDatePicker::new(
            "sessions",
            day(month, 6),
            self.sessions.clone(),
            move |set, _, cx| {
                let _ = weak.update(cx, |s, cx| {
                    s.sessions = set;
                    cx.notify();
                });
            },
        )
        .range(range)
        .size(size)
        .today(day(month, 12))
        .first_weekday(self.monday as u8)
        .layout_direction(direction)
        .strength(strength);
        let names = ["Monday", "Mirror", "Limit", "Clear", "Frost", "Reset"];
        let actions = names.into_iter().map(|name| {
            let weak = cx.weak_entity();
            let active = match name {
                "Monday" => self.monday,
                "Mirror" => self.mirrored,
                "Limit" => self.limited,
                "Clear" => strength == 0.,
                "Frost" => strength == 1.,
                _ => false,
            };
            let action = GlassButton::new(name, name, move |_, cx| {
                let _ = weak.update(cx, |s, cx| {
                    match name {
                        "Monday" => s.monday = !s.monday,
                        "Mirror" => s.mirrored = !s.mirrored,
                        "Limit" => {
                            s.limited = !s.limited;
                            if s.limited {
                                let valid = day(month, 5)..=day(month, 24);
                                if !valid.contains(&s.arrival) {
                                    s.arrival = day(month, 5);
                                }
                                s.sessions.retain(|d| valid.contains(d));
                            }
                        }
                        "Clear" => s.strength = 0.,
                        "Frost" => s.strength = 1.,
                        "Reset" => {
                            s.term(false);
                            s.desktop = false;
                            s.monday = false;
                            s.mirrored = false;
                            s.strength = 0.5;
                        }
                        _ => unreachable!(),
                    }
                    cx.notify();
                });
            })
            .prominent(active)
            .strength(strength);
            div()
                .w(px(112.))
                .flex_none()
                .flex()
                .justify_center()
                .child(action)
        });
        let line = || {
            div()
                .w_full()
                .flex_none()
                .flex()
                .items_center()
                .justify_center()
                .gap(px(24.))
        };
        let summary = |name, text| {
            div()
                .w(px(308.))
                .pl(px(8.))
                .child(GlassText::new(name, text))
        };
        let panel = |picker| div().w(px(308.)).flex().justify_center().child(picker);
        let count = self.sessions.len();
        div().size_full().relative().flex().flex_col().items_center().justify_center()
            .bg(toolbar_background).text_size(px(14.)).text_color(rgb(0x22364f))
            .on_key_down(GlassButton::handle_tab)
            .child(div().absolute().top(px(52.)).left_0().w_full().h(px(376.)).child(
                GlassGradient::linear(point(0.,0.),point(1.,0.8),[
                    (0.,GlassColor::rgb(0xb1d8ec)),(0.42,GlassColor::rgb(0xe2e1ff)),
                    (0.73,GlassColor::rgb(0xffdfd3)),(1.,GlassColor::rgb(0xfec690))])))
            .child(bar)
            .child(line().h(px(36.))
                .child(summary("arrival-label",format!("Arrival    {}",self.arrival)))
                .child(summary("sessions-label",format!("Sessions    {count} selected"))))
            .child(line().h(px(328.)).child(panel(arrival.into_any_element())).child(panel(sessions.into_any_element())))
            .child(div().flex_none().h(px(68.)).pt(px(12.)).flex().items_center().children(actions))
            .child(help.overlay("instructions",||{
                let done = GlassButton::new("done", "Done", move |w,cx| close.dismiss(w,cx))
                    .track_focus(&self.done).strength(strength);
                let actions = if let Some(session) = nested {
                    div().flex().items_center().justify_between()
                        .child(session.trigger(strength)).child(done).into_any_element()
                } else {
                    done.into_any_element()
                };
                div().size_full().flex().flex_col().p(px(18.)).justify_between()
                    .child(GlassText::new("title","Plan your visit"))
                    .child(GlassText::new("copy","Choose one arrival and any number of sessions. Faded dates are unavailable."))
                    .child(GlassText::new("keys","Move with arrows. Press Space to select. Page Up and Page Down change months."))
                    .child(actions)
            }))
            .children(nested.map(|session| session.overlay(strength)))
    }
}

// Keep the second layer outside the first panel's clip. Its focus returns to
// the inner Help trigger before the outer panel restores the toolbar opener.
struct SessionHelp {
    panel: GlassPopover,
    opener: FocusHandle,
    back: FocusHandle,
}

impl SessionHelp {
    fn trigger(&self, strength: f32) -> impl IntoElement + use<> {
        let show = self.panel.clone();
        let (opener, back) = (self.opener.clone(), self.back.clone());
        self.panel.anchor(
            GlassHelpLink::new("session-help", "Session help", move |w, cx| {
                println!("Session help");
                show.present(&opener, &back, w, cx)
            })
            .strength(strength)
            .track_focus(&self.opener),
        )
    }

    fn overlay(&self, strength: f32) -> impl IntoElement + use<> {
        let panel = self.panel.clone().strength(strength);
        let close = panel.clone();
        panel.overlay("session-instructions", || {
            div()
                .size_full()
                .flex()
                .flex_col()
                .p(px(18.))
                .justify_between()
                .child(GlassText::new(
                    "detail",
                    "Select a session again to remove it.",
                ))
                .child(
                    GlassButton::new("back", "Back", move |w, cx| close.dismiss(w, cx))
                        .track_focus(&self.back)
                        .strength(strength),
                )
        })
    }
}

fn study() -> bool {
    std::env::var_os("GLASS_TRACE_FIXTURE").is_some()
        && std::env::args().any(|arg| arg == "--almanac-study")
}

pub fn install(cx: &mut App, configure: fn(&Window)) {
    let extent = size(px(688.), px(484.));
    GlassWindow::new(
        move |cx| WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, extent, cx))),
            titlebar: if study() {
                None
            } else {
                WindowOptions::default().titlebar
            },
            window_min_size: Some(extent),
            app_id: Some("com.cloakyard.glassloom.Almanac".into()),
            ..Default::default()
        },
        move |w, cx| {
            configure(w);
            w.set_window_title("Almanac");
            cx.new(|cx| Almanac::new(w, cx))
        },
    )
    .show(cx);
    cx.activate(true);
}

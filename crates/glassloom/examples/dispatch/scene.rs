use glassloom::{
    GlassButton, GlassButtonSize, GlassColor, GlassGradient, GlassLayoutDirection,
    GlassPresentation,
    GlassPresentationDetent::Height,
    GlassScrollReader, GlassScrollView, GlassSwipeAction, GlassSwipeActions, GlassWindow,
    gpui::{
        App, Bounds, Context, Div, FocusHandle, FontWeight, Render, Window, WindowBounds,
        WindowOptions, div, point, prelude::*, px, rgb, size,
    },
};

const MAIL: [(&str, &str, &str, &str, u32); 4] = [
    (
        "MT",
        "Mira Tan",
        "Ferries to the outer islands",
        "08:25",
        0x15557b,
    ),
    (
        "JK",
        "Jon Kim",
        "A field guide to tide pools",
        "09:10",
        0x016c60,
    ),
    (
        "ES",
        "Elena Silva",
        "Notes from the lighthouse",
        "11:30",
        0x994041,
    ),
    (
        "NW",
        "Noah West",
        "Trail maps for Sunday",
        "13:05",
        0x543f85,
    ),
];
const ROUTE: [(&str, &str); 8] = [
    ("North pier", "Meet at the blue shelter beside the clock."),
    (
        "Harbor crossing",
        "Keep the paper tickets for the ride back.",
    ),
    ("West beach", "Look for the rock arch at the waterline."),
    (
        "Tide pools",
        "Follow the boardwalk to the last set of steps.",
    ),
    (
        "Lookout",
        "The footpath climbs above the old signal station.",
    ),
    (
        "Lunch stop",
        "Picnic tables are just beyond the lighthouse.",
    ),
    (
        "Return ferry",
        "Leave time for the short walk back to the dock.",
    ),
    ("South steps", "The last bus leaves from the library."),
];

fn focus(handle: &FocusHandle, w: &mut Window, _cx: &mut App) {
    #[cfg(gpui_accesskit)]
    w.focus(handle, _cx);
    #[cfg(not(gpui_accesskit))]
    w.focus(handle);
}

fn center() -> Div {
    div().flex().items_center().justify_center()
}
fn bold() -> Div {
    div().font_weight(FontWeight::SEMIBOLD)
}
fn gradient(a: u32, b: u32) -> impl IntoElement {
    GlassGradient::linear(
        point(0., 0.15),
        point(1., 0.8),
        [(0., GlassColor::rgb(a)), (1., GlassColor::rgb(b))],
    )
}

#[derive(Default, Clone, Copy)]
struct Flags {
    pinned: bool,
    later: bool,
    archived: bool,
}

pub struct Dispatch {
    study: bool,
    mail: [Flags; 4],
    rows: [FocusHandle; 4],
    reset: FocusHandle,
    read: FocusHandle,
    selection: usize,
    sheet: GlassPresentation,
    cover: GlassPresentation,
    scroll: GlassScrollReader,
    rtl: bool,
    frost: bool,
}

impl Dispatch {
    pub fn new(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let rows = std::array::from_fn(|_| cx.focus_handle());
        focus(&rows[0], w, cx);
        Self {
            study: std::env::args().any(|arg| arg == "--dispatch-study"),
            mail: Default::default(),
            rows,
            reset: cx.focus_handle(),
            read: cx.focus_handle(),
            selection: 0,
            rtl: false,
            frost: false,
            sheet: GlassPresentation::sheet(
                "Trip details",
                [176., 350., 456.].map(|n| Height(px(n))),
            ),
            cover: GlassPresentation::full_screen_cover("Trip reader"),
            scroll: GlassScrollReader::new(),
        }
    }

    pub fn snapshot(&self) -> serde_json::Value {
        serde_json::json!({
            "selected": self.selection,
            "sheet": self.sheet.is_presented(),
            "detent": self.sheet.selected().resolve(px(512.)).map(f32::from),
            "cover": self.cover.is_presented(),
            "rtl": self.rtl,
            "frost": self.frost,
            "pinned": self.mail.map(|item| item.pinned),
            "later": self.mail.map(|item| item.later),
            "archived": self.mail.map(|item| item.archived)
        })
    }

    fn row(&self, i: usize, cx: &mut Context<Self>) -> GlassSwipeActions {
        let (initials, name, title, time, tint) = MAIL[i];
        let flags = self.mail[i];
        let status = if flags.pinned {
            "Pinned"
        } else if flags.later {
            "Later"
        } else {
            time
        };
        let content = div()
            .flex()
            .items_center()
            .size_full()
            .px(px(18.))
            .gap(px(15.))
            .child(
                center()
                    .size(px(40.))
                    .rounded_full()
                    .bg(rgb(tint))
                    .text_color(rgb(0xffffff))
                    .child(initials),
            )
            .child(
                div()
                    .flex_1()
                    .child(bold().text_size(px(16.)).child(name))
                    .child(title),
            )
            .child(
                center()
                    .w(px(76.))
                    .h(px(26.))
                    .rounded_full()
                    .text_size(px(13.))
                    .when(flags.pinned || flags.later, |d| {
                        d.text_color(rgb(0xffffff)).bg(rgb(if flags.pinned {
                            0x176458
                        } else {
                            0x734e91
                        }))
                    })
                    .child(status),
            );
        let weak = cx.weak_entity();
        let (pin, save, archive) = (weak.clone(), weak.clone(), weak.clone());
        GlassSwipeActions::new(("mail", i), title, content)
            .track_focus(&self.rows[i])
            .strength(if self.frost { 1. } else { 0. })
            .layout_direction(if self.rtl {
                GlassLayoutDirection::RightToLeft
            } else {
                GlassLayoutDirection::LeftToRight
            })
            .on_activate(move |w, cx| {
                let _ = weak.update(cx, |s, cx| {
                    s.selection = i;
                    s.scroll = GlassScrollReader::new();
                    s.sheet.select(Height(px(176.)), w, cx);
                    s.sheet.present(&s.rows[i], w, cx);
                    cx.notify();
                });
            })
            .leading(
                GlassSwipeAction::new(if flags.pinned { "Unpin" } else { "Pin" }, move |_, cx| {
                    let _ = pin.update(cx, |s, cx| {
                        s.mail[i].pinned = !s.mail[i].pinned;
                        s.mail[i].later = false;
                        cx.notify();
                    });
                })
                .tint(rgb(0x176458))
                .allows_full_swipe(true),
            )
            .trailing(
                GlassSwipeAction::new("Archive", move |w, cx| {
                    let _ = archive.update(cx, |s, cx| {
                        s.mail[i].archived = true;
                        let next = (i + 1..4)
                            .chain((0..i).rev())
                            .find(|&j| !s.mail[j].archived);
                        focus(next.map_or(&s.reset, |j| &s.rows[j]), w, cx);
                        cx.notify();
                    });
                })
                .tint(rgb(0xb13d40))
                .allows_full_swipe(true),
            )
            .trailing(
                GlassSwipeAction::new(if flags.later { "Today" } else { "Later" }, move |_, cx| {
                    let _ = save.update(cx, |s, cx| {
                        s.mail[i].later = !s.mail[i].later;
                        s.mail[i].pinned = false;
                        cx.notify();
                    });
                })
                .tint(rgb(0x734e91)),
            )
    }
}

impl Render for Dispatch {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        if self.study {
            println!("dispatch state {}", self.snapshot());
        }
        let strength = if self.frost { 1. } else { 0. };
        let mut list = div()
            .absolute()
            .left(px(28.))
            .right(px(28.))
            .top(px(120.))
            .flex()
            .flex_col()
            .gap(px(12.));
        let mut count = 0;
        for i in 0..4 {
            if !self.mail[i].archived {
                list = list.child(div().w_full().h(px(66.)).child(self.row(i, cx)));
                count += 1;
            }
        }
        if count == 0 {
            list = list.child(
                center()
                    .h(px(228.))
                    .text_size(px(22.))
                    .child("All caught up"),
            );
        }
        let reset = cx.weak_entity();
        let mut bar = div()
            .absolute()
            .left(px(392.))
            .top(px(60.))
            .h(px(48.))
            .flex()
            .items_center();
        for (i, (label, value)) in [("Mirror", self.rtl), ("Frost", self.frost)]
            .into_iter()
            .enumerate()
        {
            let opts = cx.weak_entity();
            bar = bar.child(
                center().w(px(96.)).child(
                    GlassButton::toggle(label, label, value, move |v, _, cx| {
                        let _ = opts.update(cx, |s, cx| {
                            if i == 0 {
                                s.rtl = v;
                            } else {
                                s.frost = v;
                            }
                            cx.notify();
                        });
                    })
                    .control_size(GlassButtonSize::Small)
                    .strength(strength),
                ),
            );
        }
        bar = bar.child(
            center().w(px(96.)).child(
                GlassButton::new("reset", "Reset", move |w, cx| {
                    let _ = reset.update(cx, |s, cx| {
                        s.mail = Default::default();
                        s.rtl = false;
                        s.frost = false;
                        focus(&s.rows[0], w, cx);
                        cx.notify();
                    });
                })
                .track_focus(&self.reset)
                .control_size(GlassButtonSize::Small)
                .strength(strength),
            ),
        );
        let (initials, name, title, _, color) = MAIL[self.selection];
        let sheet = self.sheet.clone().strength(strength);
        let cover = self.cover.clone().strength(strength);
        let (reader, read, close, show) = (
            self.scroll.clone(),
            self.read.clone(),
            sheet.clone(),
            cover.clone(),
        );
        let details = sheet.overlay("details", move |layout| {
            let mut itinerary = div().flex_none().w_full();
            for (i, (place, hint)) in ROUTE.into_iter().enumerate() {
                itinerary = itinerary.child(
                    div()
                        .flex()
                        .items_center()
                        .w_full()
                        .h(px(48.))
                        .gap(px(12.))
                        .child(
                            center()
                                .size(px(26.))
                                .rounded_full()
                                .text_color(rgb(0xffffff))
                                .bg(rgb(if i % 2 == 0 { 0x135674 } else { 0x875045 }))
                                .child(format!("{}", i + 1)),
                        )
                        .child(bold().w(px(146.)).child(place))
                        .child(hint),
                );
            }
            let open = read.clone();
            div()
                .size_full()
                .px(px(28.))
                .child(
                    div()
                        .flex()
                        .h(px(44.))
                        .items_center()
                        .justify_between()
                        .child(bold().text_size(px(18.)).child(title))
                        .child(
                            center()
                                .gap(px(12.))
                                .child(
                                    GlassButton::new("read", "Read full", move |w, cx| {
                                        show.present(&open, w, cx)
                                    })
                                    .content(div().text_color(layout.foreground).child("Read full"))
                                    .track_focus(&read)
                                    .on_shared_surface(size(px(104.), px(30.))),
                                )
                                .child(
                                    GlassButton::new("close", "Close", move |w, cx| {
                                        close.dismiss(w, cx)
                                    })
                                    .content(div().text_color(layout.foreground).child("Close"))
                                    .on_shared_surface(size(px(80.), px(30.))),
                                ),
                        ),
                )
                .child(
                    GlassScrollView::vertical(
                        "itinerary",
                        &reader,
                        layout.content.height - px(44.),
                    )
                    .content(layout.content.width - px(56.), itinerary),
                )
        });
        let back = cover.clone();
        let article = cover.overlay("reader", move |_| {
            div()
                .relative()
                .size_full()
                .bg(rgb(0xf7f4ef))
                .text_color(rgb(0x19334a))
                .child(
                    div()
                        .relative()
                        .w_full()
                        .h(px(224.))
                        .overflow_hidden()
                        .child(gradient(color, 0x56a6aa))
                        .child(
                            div()
                                .absolute()
                                .right(px(70.))
                                .top(px(76.))
                                .size(px(92.))
                                .rounded_full()
                                .bg(rgb(0xffdd94)),
                        )
                        .child(
                            div()
                                .absolute()
                                .left(px(36.))
                                .top(px(32.))
                                .text_color(rgb(0xffffff))
                                .child(format!("FIELD NOTES    /    {initials}"))
                                .child(bold().mt(px(58.)).text_size(px(27.)).child(title))
                                .child(div().mt(px(12.)).child(format!("By {name}   ·   8 stops"))),
                        )
                        .child(
                            div().absolute().right(px(28.)).top(px(22.)).child(
                                GlassButton::new("back", "Back", move |w, cx| back.dismiss(w, cx))
                                    .strength(0.8),
                            ),
                        ),
                )
                .child(
                    div()
                        .px(px(36.))
                        .pt(px(25.))
                        .child(bold().text_size(px(20.)).child("A day along the coast"))
                        .children(ROUTE.chunks(2).map(|leg| {
                            div()
                                .mt(px(18.))
                                .child(format!("{} {}", leg[0].1, leg[1].1))
                        })),
                )
        });
        div().relative().size_full().text_size(px(14.)).bg(rgb(0xf2f4f5)).text_color(rgb(0x132f45))
            .on_key_down(GlassButton::handle_tab)
            .child(div().absolute().top(px(54.)).bottom_0().w_full().child(gradient(0x9bddcf,0xf4c295)))
            .child(div().flex().h(px(54.)).items_center().justify_between().px(px(28.))
                .child(bold().text_size(px(19.)).child("Dispatch   /   Field notes"))
                .child(format!("{count} in inbox     ·     {} archived",4-count)))
            .child(bold().absolute().left(px(30.)).top(px(70.)).text_size(px(22.)).child("Inbox"))
            .child(bar).child(list)
            .child(center().absolute().bottom(px(28.)).w_full().text_size(px(13.))
                .child("Swipe or use Left and Right for actions    ·    Return to read    ·    Esc to close"))
            .child(details).child(article)
    }
}
pub fn install(cx: &mut App, configure: fn(&Window)) {
    let study = std::env::args().any(|arg| arg == "--dispatch-study");
    let extent = size(px(704.), px(512.));
    GlassWindow::new(
        move |cx| WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, extent, cx))),
            window_min_size: Some(extent),
            titlebar: if study {
                None
            } else {
                WindowOptions::default().titlebar
            },
            app_id: Some("com.cloakyard.glassloom.Dispatch".into()),
            ..Default::default()
        },
        move |w, cx| {
            configure(w);
            w.set_window_title("Dispatch");
            cx.new(|cx| Dispatch::new(w, cx))
        },
    )
    .show(cx);
    cx.activate(true);
}

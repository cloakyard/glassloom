//! Open independent library windows, filter the list and navigate the results.
use glassloom::{
    GlassButton, GlassList, GlassListRow, GlassListSection, GlassListState, GlassText,
    GlassTextField, GlassToolbar, GlassToolbarGroup, GlassWindowGroup,
    gpui::{
        App, Bounds, Context, Entity, Focusable, KeyDownEvent, Render, Window, WindowAppearance,
        WindowBounds, WindowOptions, div, prelude::*, px, rgb, size,
    },
};

const PLACES: [&str; 4] = ["Lake", "Lagoon", "Larch", "Pine"];

struct Library {
    configure: fn(&Window),
    search: Entity<GlassTextField>,
    list: GlassListState,
}

pub fn open_library(cx: &mut App, configure: fn(&Window)) {
    let group = GlassWindowGroup::new(
        |cx: &App| WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(
                None,
                size(px(680.), px(400.)),
                cx,
            ))),
            #[cfg(target_os = "macos")]
            titlebar: Some(glassloom::gpui::TitlebarOptions {
                appears_transparent: true,
                traffic_light_position: Some(glassloom::gpui::point(px(12.), px(18.))),
                ..Default::default()
            }),
            window_min_size: Some(size(px(450.), px(280.))),
            ..Default::default()
        },
        move |w: &mut Window, cx: &mut App| {
            configure(w);
            w.set_window_title("Place Library");
            cx.new(|cx| {
                let search = cx.new(|cx| GlassTextField::new("Find places", w, cx));
                let focus = search.read(cx).focus_handle(cx);
                #[cfg(gpui_accesskit)]
                w.focus(&focus, cx);
                #[cfg(not(gpui_accesskit))]
                w.focus(&focus);
                cx.observe(&search, |_, _, cx| cx.notify()).detach();
                Library {
                    configure,
                    search,
                    list: GlassListState::new(Some(0)),
                }
            })
        },
    );
    group.open(cx).detach_and_log_err(cx);
}

impl Library {
    fn matches(&self, cx: &App) -> Vec<usize> {
        let query = self.search.read(cx).text().to_lowercase();
        (0..PLACES.len())
            .filter(|&i| PLACES[i].to_lowercase().contains(&query))
            .collect()
    }
    fn neighbor(&self, forward: bool, cx: &App) -> Option<usize> {
        let hits = self.matches(cx);
        let index = hits.iter().position(|id| Some(*id) == self.list.selection);
        if forward {
            hits.get(index.map_or(0, |i| i + 1)).copied()
        } else {
            index
                .and_then(|i| i.checked_sub(1))
                .and_then(|i| hits.get(i).copied())
        }
    }
}

impl Render for Library {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let hits = self.matches(cx);
        let detail = self
            .list
            .selection
            .filter(|id| hits.contains(id))
            .map_or("No selection", |i| PLACES[i]);
        let mut group = GlassToolbarGroup::new("navigation", px(32.)).gap(px(4.));
        for (label, symbol, forward) in [("Previous", "‹", false), ("Next", "›", true)] {
            let owner = cx.weak_entity();
            group = group.button(
                GlassButton::new(label, label, move |_, cx| {
                    let _ = owner.update(cx, |view, cx| {
                        if let Some(id) = view.neighbor(forward, cx) {
                            view.list.selection = Some(id);
                            cx.notify();
                        }
                    });
                })
                .disabled(self.neighbor(forward, cx).is_none())
                .content(symbol),
            );
        }
        let configure = self.configure;
        let toolbar = GlassToolbar::new(
            "tools",
            div()
                .when(cfg!(target_os = "macos"), |el| el.pl(px(72.)))
                .child(GlassText::new("library-title", "Place Library")),
        )
        .item(group)
        .item(GlassButton::new(
            "new-window",
            "New Window",
            move |_, cx| open_library(cx, configure),
        ));
        let owner = cx.weak_entity();
        let rows = GlassList::new("places", &self.list, move |list, _, cx| {
            let _ = owner.update(cx, |view, cx| {
                view.list = list;
                cx.notify();
            });
        })
        .size(px(190.), (w.viewport_size().height - px(100.)).max(px(32.)))
        .section(
            GlassListSection::new("Places")
                .rows(hits.iter().map(|&i| GlassListRow::new(i, PLACES[i]))),
        );
        div()
            .size_full()
            .flex()
            .flex_col()
            .bg(rgb(if dark { 0x242426 } else { 0xf6f6f8 }))
            .text_color(rgb(if dark { 0xf7f7f8 } else { 0x202124 }))
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|view, ev: &KeyDownEvent, w, cx| {
                if (ev.keystroke.modifiers.platform || ev.keystroke.modifiers.control)
                    && ev.keystroke.key == "f"
                {
                    let focus = view.search.read(cx).focus_handle(cx);
                    #[cfg(gpui_accesskit)]
                    w.focus(&focus, cx);
                    #[cfg(not(gpui_accesskit))]
                    w.focus(&focus);
                    cx.stop_propagation();
                }
            }))
            .child(toolbar)
            .child(
                div()
                    .flex()
                    .flex_1()
                    .min_h_0()
                    .child(
                        div()
                            .w(px(190.))
                            .flex_none()
                            .child(div().p(px(8.)).child(self.search.clone()))
                            .child(rows),
                    )
                    .child(
                        div()
                            .p(px(24.))
                            .flex_1()
                            .min_w_0()
                            .text_size(px(20.))
                            .line_height(px(24.))
                            .child(GlassText::new("detail", format!("Selected: {detail}")))
                            .child(div().text_size(px(13.)).line_height(px(16.)).child(
                                GlassText::new(
                                    "count",
                                    format!(
                                        "{} {}",
                                        hits.len(),
                                        if hits.len() == 1 { "place" } else { "places" }
                                    ),
                                ),
                            )),
                    ),
            )
    }
}

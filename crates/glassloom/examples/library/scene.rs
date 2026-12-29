// Open independent library windows, filter the list and navigate the results.
#[path = "settings.rs"]
mod settings;
use glassloom::{
    GlassButton, GlassList, GlassListRow, GlassListSection, GlassListState, GlassMenu, GlassSheet,
    GlassText, GlassTextField, GlassToolbar, GlassToolbarGroup, GlassWindowGroup, SheetAction,
    gpui::{
        App, Bounds, Context, Entity, FocusHandle, Focusable, KeyDownEvent, PathBuilder, Render,
        Window, WindowAppearance, WindowBounds, WindowOptions, canvas, div, point, prelude::*, px,
        rgb, size,
    },
};
use settings::Settings;

const PREVIEWS: [&str; 4] = [
    "Still water",
    "Sheltered coast",
    "Deciduous conifer",
    "Evergreen conifer",
];
const PLACES: [&str; 4] = ["Lake", "Lagoon", "Larch", "Pine"];

#[derive(Clone, Copy)]
enum PlaceAction {
    Review,
    Remove,
}

struct Library {
    settings: Settings,
    configure: fn(&Window),
    search: Entity<GlassTextField>,
    list: GlassListState,
    list_focus: FocusHandle,
    window_focus: FocusHandle,
    menu: Option<GlassMenu>,
    dialog: Option<(GlassSheet, PlaceAction, usize)>,
    removed: std::collections::BTreeSet<usize>,
    reviewed: Vec<usize>,
}

pub fn open_library(cx: &mut App, configure: fn(&Window)) {
    let settings = Settings::install(cx, configure);
    open_window(cx, configure, settings);
}

fn open_window(cx: &mut App, configure: fn(&Window), settings: Settings) {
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
                cx.observe(&settings.prefs, |_, _, cx| cx.notify()).detach();
                Library {
                    settings: settings.clone(),
                    configure,
                    search,
                    list: GlassListState::new(Some(0)),
                    list_focus: cx.focus_handle().tab_stop(true),
                    window_focus: cx.focus_handle(),
                    menu: None,
                    dialog: None,
                    removed: Default::default(),
                    reviewed: Vec::new(),
                }
            })
        },
    );
    group.open(cx).detach_and_log_err(cx);
}

// A returning window keeps its filter, but typing should require a new Find command.
fn focus_host(focus: &FocusHandle, w: &mut Window, _cx: &mut App) {
    #[cfg(gpui_accesskit)]
    w.focus(focus, _cx);
    #[cfg(not(gpui_accesskit))]
    w.focus(focus);
}

impl Library {
    fn show_settings(&self, w: &mut Window, cx: &mut Context<Self>) {
        if self.dialog.is_some() {
            return;
        }
        focus_host(&self.window_focus, w, cx);
        self.settings.show(cx);
    }

    fn open_actions(
        &mut self,
        id: usize,
        at: glassloom::gpui::Point<glassloom::gpui::Pixels>,
        w: &mut Window,
        cx: &mut Context<Self>,
    ) {
        if self.dialog.is_some() || self.removed.contains(&id) {
            return;
        }
        let mut menu = GlassMenu::new("place-actions", PLACES[id]);
        for (label, action) in [
            ("Mark for review…", PlaceAction::Review),
            ("Remove place…", PlaceAction::Remove),
        ] {
            let owner = cx.weak_entity();
            menu = menu.item(label, move |w, cx| {
                let _ = owner.update(cx, |view, cx| {
                    let sheet = match action {
                        PlaceAction::Review => GlassSheet::alert(&view.list_focus, w, cx),
                        PlaceAction::Remove => {
                            GlassSheet::destructive_confirmation(&view.list_focus, w, cx)
                        }
                    };
                    view.menu = None;
                    view.dialog = Some((sheet, action, id));
                    cx.notify();
                });
            });
        }
        self.menu = Some(menu.open_at(at, w, cx));
        cx.notify();
    }

    fn matches(&self, cx: &App) -> Vec<usize> {
        let query = self.search.read(cx).text().to_lowercase();
        (0..PLACES.len())
            .filter(|i| !self.removed.contains(i))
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

fn navigation_chevron(forward: bool) -> impl IntoElement {
    canvas(
        |_, _, _| (),
        move |bounds, _, window, _| {
            let sign = if forward { 1. } else { -1. };
            let vertex = |x: f32, y: f32| bounds.center() + point(px(sign * x), px(y));
            let mut path = PathBuilder::stroke(px(2.));
            path.move_to(vertex(-4.5, -6.5));
            path.line_to(vertex(2., 0.));
            path.line_to(vertex(-4.5, 6.5));
            if let Ok(path) = path.build() {
                window.paint_path(path, window.text_style().color);
            }
        },
    )
    .size(px(17.))
}

impl Render for Library {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let hits = self.matches(cx);
        let selected = self.list.selection.filter(|id| hits.contains(id));
        let detail = selected.map_or("No selection", |i| PLACES[i]);
        let prefs = self.settings.prefs.read(cx);
        let mut group = GlassToolbarGroup::new("navigation", px(34.))
            .capsule(px(36.))
            .toolbar_highlight(true)
            .gap(px(5.5))
            .strength(prefs.strength as f32);
        for (label, forward) in [("Previous", false), ("Next", true)] {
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
                .disabled(self.dialog.is_some() || self.neighbor(forward, cx).is_none())
                .content(navigation_chevron(forward)),
            );
        }
        let configure = self.configure;
        let shared = self.settings.clone();
        let host = self.window_focus.clone();
        let list_focus = self.list_focus.clone();
        let link = cx.weak_entity();
        let toolbar = GlassToolbar::new(
            "tools",
            div()
                .when(cfg!(target_os = "macos"), |el| el.pl(px(72.)))
                .child(GlassText::new("library-title", "Place Library")),
        )
        .item(group)
        .item(
            GlassButton::new("new-window", "New Window", move |w, cx| {
                // SwiftUI restores a focused list when the sibling closes.
                if !list_focus.contains_focused(w, cx) {
                    focus_host(&host, w, cx);
                }
                open_window(cx, configure, shared.clone())
            })
            .disabled(self.dialog.is_some()),
        );
        let owner = cx.weak_entity();
        let menu_owner = cx.weak_entity();
        let rows = GlassList::new("places", &self.list, move |list, _, cx| {
            let _ = owner.update(cx, |view, cx| {
                if view.dialog.is_some() {
                    return;
                }
                view.list = list;
                cx.notify();
            });
        })
        .track_focus(&self.list_focus)
        .on_context_menu(move |id, at, w, cx| {
            let _ = menu_owner.update(cx, |view, cx| view.open_actions(id, at, w, cx));
        })
        .size(px(190.), (w.viewport_size().height - px(100.)).max(px(32.)))
        .section(
            GlassListSection::new("Places")
                .rows(hits.iter().map(|&i| GlassListRow::new(i, PLACES[i]))),
        );
        let dialog = self.dialog.as_ref().map(|(sheet, action, id)| {
            let id = *id;
            let action = *action;
            let (title, message, primary) = match action {
                PlaceAction::Review => (
                    format!("Review {}?", PLACES[id]),
                    "Mark this place for review.",
                    "Mark reviewed",
                ),
                PlaceAction::Remove => (
                    format!("Remove {}?", PLACES[id]),
                    "Remove this place from this window.",
                    "Remove",
                ),
            };
            let owner = cx.weak_entity();
            sheet.confirmation(title, message, primary, move |result, _, cx| {
                let _ = owner.update(cx, |view, cx| {
                    view.dialog = None;
                    if result == SheetAction::Confirm {
                        match action {
                            PlaceAction::Review => view.reviewed.push(id),
                            PlaceAction::Remove => {
                                view.removed.insert(id);
                                if view.list.selection == Some(id) {
                                    view.list.selection = None;
                                }
                            }
                        }
                    }
                    cx.notify();
                });
            })
        });
        div()
            .when_some(self.settings.family.clone(), |view, family| {
                view.font_family(family)
            })
            .relative()
            .size_full()
            .flex()
            .flex_col()
            .bg(rgb(if dark { 0x242426 } else { 0xf6f6f8 }))
            .text_color(rgb(if dark { 0xf7f7f8 } else { 0x202124 }))
            .track_focus(&self.window_focus)
            .key_context("PlaceLibrary")
            .on_action(cx.listener(|view, _: &settings::CloseWindow, w, _| {
                if view.dialog.is_none() {
                    w.remove_window();
                }
            }))
            .on_action(
                cx.listener(|view, _: &settings::OpenSettings, w, cx| view.show_settings(w, cx)),
            )
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|view, ev: &KeyDownEvent, w, cx| {
                if view.dialog.is_none()
                    && (ev.keystroke.modifiers.platform || ev.keystroke.modifiers.control)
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
                            .text_size(px([16., 20., 24.][prefs.label_size]))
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
                            ))
                            .child(div().text_size(px(13.)).line_height(px(16.)).child(
                                GlassText::new(
                                    "receipts",
                                    format!(
                                        "Reviews: {} · Removed: {}",
                                        self.reviewed.len(),
                                        self.removed.len()
                                    ),
                                ),
                            ))
                            .child(
                                div()
                                    .mt(px(12.))
                                    .text_size(px(13.))
                                    .child(GlassText::new("library-preferences", prefs.summary())),
                            )
                            .child(
                                div().mt(px(4.)).flex().child(
                                    GlassButton::new(
                                        "settings-link",
                                        "Open Settings",
                                        move |w, cx| {
                                            let _ = link
                                                .update(cx, |view, cx| view.show_settings(w, cx));
                                        },
                                    )
                                    .control_size(glassloom::GlassButtonSize::Regular)
                                    .disabled(self.dialog.is_some()),
                                ),
                            )
                            .children(selected.filter(|_| prefs.previews).map(|i| {
                                div()
                                    .text_size(px(13.))
                                    .child(GlassText::new("place-preview", PREVIEWS[i]))
                            })),
                    ),
            )
            .children(self.menu.clone())
            .children(dialog)
    }
}

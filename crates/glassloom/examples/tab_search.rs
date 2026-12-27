//! A photo library with Search in a compact dock or wide toolbar.
//! Resize across 700 pt, or launch with --wide. Click Search twice, type
//! "coast" and press Return. Escape restores the last tab. Cmd/Ctrl+F
//! goes directly to the editor. --reduce-motion disables travel locally.
use glassloom::{
    GlassButton, GlassImage, GlassMaterial, GlassPairMotion, GlassSearch, GlassSearchSubmit,
    GlassSurface, GlassTabSearch, GlassTabSearchFrame, GlassTabSearchStage as Stage, GlassToolbar,
    GlassToolbarMetrics,
    gpui::{
        App, Application, Bounds, Context, Div, Entity, EntityInputHandler, FocusHandle, Focusable,
        FontWeight, Hsla, KeyDownEvent, PathBuilder, Pixels, Render, Window, WindowAppearance,
        WindowBounds, WindowOptions, canvas, div, linear_color_stop, linear_gradient, point,
        prelude::*, px, rgb, rgba, size,
    },
};
use std::time::Instant;

type Rect = Bounds<Pixels>;
const TABS: [&str; 3] = ["Library", "River", "Coast"];
const PHOTOS: [(&str, &str); 2] = [
    ("River delta", "Water • Glacial streams"),
    ("Black sand", "Coast • Atlantic surf"),
];

fn results(tab: usize, stage: Stage, query: &str) -> impl Iterator<Item = usize> {
    let query = query.trim().as_bytes();
    let matches = move |s: &str| {
        s.as_bytes()
            .windows(query.len().max(1))
            .any(|part| part.eq_ignore_ascii_case(query))
    };
    PHOTOS
        .iter()
        .enumerate()
        .filter_map(move |(i, (name, detail))| {
            let show = match stage {
                Stage::Tabs => tab == 0 || tab == i + 1,
                _ => query.is_empty() || matches(name) || matches(detail),
            };
            show.then_some(i)
        })
}

fn slot(rect: Rect) -> Div {
    div()
        .absolute()
        .left(rect.left())
        .top(rect.top())
        .w(rect.size.width)
        .h(rect.size.height)
}

fn tabs_active(frame: &GlassTabSearchFrame) -> bool {
    frame.tabs_opacity > 0.
        && (frame.stage == Stage::Tabs || (frame.wide && frame.stage == Stage::Selected))
}

fn editor_active(frame: &GlassTabSearchFrame) -> bool {
    frame.stage == Stage::Editing
        || (frame.stage == Stage::Selected && !frame.wide && frame.field.size.width >= px(112.))
}

fn face(rect: Rect) -> Div {
    slot(rect).child(GlassSurface::new(
        GlassMaterial::Regular,
        rect.size.height / 2.,
    ))
}

fn focus(handle: &FocusHandle, window: &mut Window, _cx: &mut App) {
    #[cfg(gpui_accesskit)]
    window.focus(handle, _cx);
    #[cfg(not(gpui_accesskit))]
    window.focus(handle);
}

#[derive(Clone, Copy)]
enum Symbol {
    Tab(usize),
    Search,
    Close,
}

fn symbol(symbol: Symbol, diameter: f32, color: Hsla) -> impl IntoElement {
    canvas(
        |_, _, _| (),
        move |b, _, w, _| {
            let unit = b.size.width / 24.;
            let at = |x: f32, y: f32| b.origin + point(unit * x, unit * y);
            let mut p = PathBuilder::stroke(unit * 2.);
            match symbol {
                Symbol::Search => {
                    p.move_to(at(18., 10.));
                    for i in 1..=48 {
                        let a = std::f32::consts::TAU * i as f32 / 48.;
                        p.line_to(at(10. + 8. * a.cos(), 10. + 8. * a.sin()));
                    }
                    p.move_to(at(15.7, 15.7));
                    p.line_to(at(22., 22.));
                }
                Symbol::Close => {
                    p.move_to(at(4., 4.));
                    p.line_to(at(20., 20.));
                    p.move_to(at(4., 20.));
                    p.line_to(at(20., 4.));
                }
                Symbol::Tab(0) => {
                    for (x, y) in [(3., 3.), (14., 3.), (3., 14.), (14., 14.)] {
                        p.move_to(at(x, y));
                        for (dx, dy) in [(7., 0.), (7., 7.), (0., 7.), (0., 0.)] {
                            p.line_to(at(x + dx, y + dy));
                        }
                    }
                }
                Symbol::Tab(1) => {
                    for x in [7., 17.] {
                        p.move_to(at(x, 1.));
                        for i in 1..=32 {
                            let a = i as f32 / 32.;
                            p.line_to(at(x + 4. * (a * std::f32::consts::TAU).sin(), 1. + 22. * a));
                        }
                    }
                }
                Symbol::Tab(_) => {
                    for y in [6., 12., 18.] {
                        p.move_to(at(1., y));
                        for i in 1..=32 {
                            let a = i as f32 / 32.;
                            p.line_to(at(1. + 22. * a, y + 2. * (a * std::f32::consts::TAU).sin()));
                        }
                    }
                }
            }
            if let Ok(path) = p.build() {
                w.paint_path(path, color);
            }
        },
    )
    .size(px(diameter))
    .flex_none()
}

struct Journal {
    root: FocusHandle,
    photos: [GlassImage; 2],
    search: Entity<GlassSearch>,
    dock: GlassTabSearch,
    stage: Stage,
    tab: usize,
    selection: GlassPairMotion,
    reduced: bool,
}

impl Journal {
    fn new(window: &mut Window, cx: &mut Context<Self>) -> Self {
        let root = cx.focus_handle().tab_stop(false);
        focus(&root, window, cx);
        let search = cx.new(|cx| GlassSearch::new("Search photos", window, cx));
        cx.observe(&search, |_, _, cx| cx.notify()).detach();
        let editor = search.read(cx).focus_handle(cx);
        cx.on_focus(&editor, window, |s, w, cx| {
            if s.stage == Stage::Selected {
                s.show(Stage::Editing, w, cx);
            }
        })
        .detach();
        cx.subscribe_in(&search, window, |s, _, event: &GlassSearchSubmit, w, cx| {
            if let Some(i) = results(s.tab, s.stage, &event.query).next() {
                s.select(i + 1, w, cx);
            }
        })
        .detach();
        let photos = [
            include_bytes!("fieldwork/river.jpg").as_slice(),
            include_bytes!("fieldwork/coast.jpg").as_slice(),
        ]
        .map(|jpeg| {
            let photo = image::load_from_memory(jpeg)
                .expect("landscape")
                .into_rgba8();
            GlassImage::from_rgba8(photo.width(), photo.height(), 1., photo.into_raw(), cx)
                .expect("RGBA")
        });
        Self {
            root,
            photos,
            search,
            dock: GlassTabSearch::default(),
            stage: Stage::Tabs,
            tab: 0,
            selection: GlassPairMotion::new(px(0.)),
            reduced: std::env::args().any(|a| a == "--reduce-motion"),
        }
    }

    fn show(&mut self, stage: Stage, window: &mut Window, cx: &mut Context<Self>) {
        self.stage = stage;
        if stage == Stage::Editing {
            let editor = self.search.read(cx).focus_handle(cx);
            if !editor.is_focused(window) {
                focus(&editor, window, cx);
            }
        } else {
            focus(&self.root, window, cx);
        }
        cx.notify();
    }

    fn select(&mut self, tab: usize, w: &mut Window, cx: &mut Context<Self>) {
        self.tab = tab;
        self.selection.set_target(px(tab as f32 * 100.));
        if self.reduced {
            self.selection.finish();
        }
        self.show(Stage::Tabs, w, cx);
    }

    fn key(&mut self, e: &KeyDownEvent, tabs: bool, w: &mut Window, cx: &mut Context<Self>) {
        let key = e.keystroke.key.as_str();
        let mods = e.keystroke.modifiers;
        // Leave Escape with the input method while there is marked text.
        if self.stage == Stage::Editing
            && matches!(key, "escape" | "f")
            && self
                .search
                .update(cx, |s, cx| s.marked_text_range(w, cx).is_some())
        {
            return;
        }
        match key {
            "f" if mods.platform || mods.control => self.show(Stage::Editing, w, cx),
            "escape" if self.stage != Stage::Tabs => self.show(Stage::Tabs, w, cx),
            "left" | "right" if tabs => {
                self.select((self.tab + if key == "left" { 2 } else { 1 }) % 3, w, cx)
            }
            "enter" if self.stage == Stage::Selected && self.root.is_focused(w) => {
                self.show(Stage::Editing, w, cx)
            }
            _ => return,
        }
        w.prevent_default();
        cx.stop_propagation();
    }

    fn album(&self, frame: GlassTabSearchFrame, cx: &mut Context<Self>) -> Div {
        let query = self.search.read(cx).query();
        let mut photos = results(self.tab, self.stage, query).peekable();
        let mut album = div()
            .size_full()
            .flex()
            .flex_col()
            .bg(rgb(0x15252e))
            .text_color(rgb(0xffffff));
        if photos.peek().is_none() {
            let view = cx.weak_entity();
            return album.child(
                div()
                    .id("empty")
                    .flex()
                    .flex_col()
                    .size_full()
                    .items_center()
                    .justify_center()
                    .child(
                        div()
                            .text_size(px(20.))
                            .font_weight(FontWeight::SEMIBOLD)
                            .child("No photos found"),
                    )
                    .child(div().mt(px(8.)).child("Try river or coast"))
                    .on_click(move |e, w, cx| {
                        if frame.wide
                            && frame.stage == Stage::Editing
                            && frame.hit_test(e.position()).is_none()
                        {
                            let _ = view.update(cx, |s, cx| s.show(Stage::Selected, w, cx));
                        }
                    }),
            );
        }
        while let Some(i) = photos.next() {
            let bottom = if photos.peek().is_none() && !frame.wide {
                112.
            } else {
                24.
            };
            let (name, detail) = PHOTOS[i];
            let owner = cx.weak_entity();
            let photo = div()
                .relative()
                .flex_1()
                .min_h(px(0.))
                .overflow_hidden()
                .child(
                    div()
                        .absolute()
                        .inset_0()
                        .child(self.photos[i].clone().scaled_to_fill().clipped()),
                )
                .child(
                    div()
                        .absolute()
                        .bottom_0()
                        .w_full()
                        .h(px(bottom + 128.))
                        .bg(linear_gradient(
                            180.,
                            linear_color_stop(rgba(0x06192200), 0.),
                            linear_color_stop(rgba(0x061922b8), 0.8),
                        )),
                )
                .child(
                    div()
                        .absolute()
                        .left(px(26.))
                        .bottom(px(bottom))
                        .child(
                            div()
                                .font_weight(FontWeight::BOLD)
                                .text_size(px(32.))
                                .line_height(px(40.))
                                .child(name),
                        )
                        .child(
                            div()
                                .font_weight(FontWeight::MEDIUM)
                                .text_size(px(15.))
                                .child(detail),
                        ),
                );
            album = album.child(photo.id(("photo", i)).cursor_pointer().on_click(
                move |e, w, cx| {
                    if frame.hit_test(e.position()).is_some() {
                        return;
                    }
                    let _ = owner.update(cx, |s, cx| {
                        if frame.wide && s.stage == Stage::Editing {
                            s.show(Stage::Selected, w, cx);
                        } else {
                            s.select(i + 1, w, cx);
                        }
                    });
                },
            ));
        }
        album
    }

    fn controls(
        &mut self,
        frame: GlassTabSearchFrame,
        w: &mut Window,
        cx: &mut Context<Self>,
    ) -> Div {
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let ink: Hsla = rgb(if dark { 0xf9fbff } else { 0x101418 }).into();
        let tint: Hsla = rgb(if dark { 0x67ccff } else { 0x0047bd }).into();
        let inset = rgba(if dark { 0xffffff22 } else { 0x12223818 });
        let mut bar = div().absolute().inset_0();
        let x = self.selection.gap(w, cx) / 100.;
        if frame.rail_opacity > 0. {
            let mut rail = face(frame.rail).opacity(frame.rail_opacity);
            let active = tabs_active(&frame);
            let area = frame.tabs;
            let width = area.size.width / 3.;
            let shift = area.origin - frame.rail.origin;
            if frame.tabs_opacity > 0. {
                let mut row = slot(Bounds::new(shift, area.size))
                    .flex()
                    .items_center()
                    .opacity(frame.tabs_opacity)
                    .child(
                        div()
                            .absolute()
                            .left(x * f32::from(width) + px(4.))
                            .top(px(4.))
                            .w(width - px(8.))
                            .h(area.size.height - px(8.))
                            .rounded_full()
                            .bg(inset)
                            .opacity((1. - frame.fold).max(0.)),
                    );
                for (i, title) in TABS.iter().copied().enumerate() {
                    let view = cx.weak_entity();
                    let selected = self.tab == i && self.stage == Stage::Tabs;
                    let color = if selected { tint } else { ink };
                    let content = div()
                        .flex()
                        .flex_col()
                        .items_center()
                        .justify_center()
                        .gap(px(2.))
                        .text_color(color)
                        .when(!frame.wide, |d| d.child(symbol(Symbol::Tab(i), 22., color)))
                        .child(
                            div()
                                .font_weight(FontWeight::SEMIBOLD)
                                .text_size(px(if frame.wide { 15. } else { 11. }))
                                .child(title),
                        );
                    row = row.child(
                        GlassButton::new(title, title, move |w, cx| {
                            let _ = view.update(cx, |s, cx| s.select(i, w, cx));
                        })
                        .on_shared_surface(size(width, area.size.height))
                        .disabled(!active)
                        .content(content),
                    );
                }
                rail = rail.child(div().size_full().overflow_hidden().child(row));
            }
            bar = bar.child(rail);
        }
        if frame.back_opacity > 0. {
            let view = cx.weak_entity();
            let back = if frame.wide {
                Symbol::Search
            } else {
                Symbol::Tab(self.tab)
            };
            bar = bar.child(
                slot(frame.back)
                    .opacity(frame.back_opacity)
                    .when(frame.wide, |d| {
                        d.child(
                            div()
                                .absolute()
                                .top(px(4.))
                                .bottom(px(4.))
                                .w_full()
                                .rounded_full()
                                .bg(inset),
                        )
                    })
                    .child(
                        GlassButton::new("back", "Back", move |w, cx| {
                            let _ = view.update(cx, |s, cx| s.show(Stage::Tabs, w, cx));
                        })
                        .on_shared_surface(frame.back.size)
                        .disabled(self.stage != Stage::Selected)
                        .content(symbol(back, 21., tint)),
                    ),
            );
        }
        let field = frame.field;
        if editor_active(&frame) {
            // The adaptive toolbar reserves 12 pt before the field, 20 pt
            // after it and 8 pt vertically. Give the editor the exact slot.
            let toolbar = Bounds::new(
                field.origin - point(px(12.), px(8.)),
                field.size + size(px(32.), px(16.)),
            );
            bar = bar.child(slot(toolbar).child(
                GlassToolbar::search("editor", &self.search, field.size.width).metrics(
                    GlassToolbarMetrics {
                        diameter: field.size.height,
                        ..Default::default()
                    },
                ),
            ));
        } else {
            let owner = cx.weak_entity();
            let mut button = slot(field);
            if !frame.wide || frame.fold > 0. {
                let local = Bounds::new(
                    frame.field_plate.origin - field.origin,
                    frame.field_plate.size,
                );
                button = button.child(face(local));
            }
            // During dismissal the visible query belongs to the Search
            // button. A quick re-open must select before taking focus.
            let content = if frame.input_opacity > 0. && field.size.width >= px(112.) {
                let query = self.search.read(cx).query();
                let label = if query.is_empty() {
                    "Search photos"
                } else {
                    query
                };
                div()
                    .flex()
                    .items_center()
                    .w(field.size.width - px(24.))
                    .gap(px(9.))
                    .text_color(ink)
                    .opacity(frame.input_opacity * if query.is_empty() { 0.55 } else { 1. })
                    .child(symbol(Symbol::Search, 13., ink))
                    .child(
                        div()
                            .min_w(px(0.))
                            .truncate()
                            .text_size(px(13.))
                            .child(label.chars().take(64).collect::<String>()),
                    )
            } else {
                div().child(symbol(
                    Symbol::Search,
                    if frame.wide { 18. } else { 23. },
                    ink,
                ))
            };
            bar = bar.child(
                button.child(
                    GlassButton::new("search", "Search photos", move |w, cx| {
                        let _ = owner.update(cx, |s, cx| {
                            s.show(
                                if s.stage == Stage::Tabs {
                                    Stage::Selected
                                } else {
                                    Stage::Editing
                                },
                                w,
                                cx,
                            )
                        });
                    })
                    .on_shared_surface(field.size)
                    .content(content),
                ),
            );
        }
        if let Some(close) = frame.close
            && frame.close_opacity > 0.
        {
            let owner = cx.weak_entity();
            bar = bar.child(
                face(close).opacity(frame.close_opacity).child(
                    GlassButton::new("close", "Close Search", move |w, cx| {
                        let _ = owner.update(cx, |s, cx| s.show(Stage::Tabs, w, cx));
                    })
                    .on_shared_circle(close.size.width)
                    .disabled(self.stage != Stage::Editing)
                    .content(symbol(Symbol::Close, 19., ink)),
                ),
            );
        }
        bar
    }
}

impl Render for Journal {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let bounds = Bounds::new(Default::default(), w.viewport_size());
        let frame = if self.reduced {
            self.dock.sample(self.stage, bounds, Instant::now(), true)
        } else {
            self.dock.frame(self.stage, bounds, w, cx)
        };
        let tabs = frame.as_ref().is_some_and(tabs_active);
        let mut root = div()
            .relative()
            .size_full()
            .overflow_hidden()
            .track_focus(&self.root)
            .capture_key_down(cx.listener(move |s, e, w, cx| s.key(e, tabs, w, cx)))
            .on_key_down(GlassButton::handle_tab);
        if let Some(frame) = frame {
            root = root
                .child(self.album(frame, cx))
                .child(self.controls(frame, w, cx));
        }
        root
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx: &mut App| {
        let wide = std::env::args().any(|arg| arg == "--wide");
        let bounds = Bounds::centered(None, size(px(if wide { 820. } else { 402. }), px(700.)), cx);
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                window_min_size: Some(size(px(350.), px(510.))),
                ..Default::default()
            },
            |w, cx| {
                w.set_window_title("Estuary");
                cx.new(|cx| Journal::new(w, cx))
            },
        );
        #[cfg(gpui_accesskit)]
        opened.detach_and_log_err(cx);
        #[cfg(not(gpui_accesskit))]
        opened.unwrap();
        cx.activate(true);
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn returning_query_becomes_a_button_before_the_first_frame_of_travel() {
        let now = Instant::now();
        let mut dock = GlassTabSearch::default();
        for width in [402., 820.] {
            let pane = Bounds::new(Default::default(), size(px(width), px(700.)));
            let editing = dock.sample(Stage::Editing, pane, now, true).unwrap();
            assert!(editor_active(&editing));
            assert!(!tabs_active(&editing));
            let returning = dock.sample(Stage::Tabs, pane, now, false).unwrap();
            assert_eq!(returning.field, editing.field);
            assert!(!editor_active(&returning));
            assert_eq!(
                returning
                    .hit_test(returning.field.center())
                    .unwrap()
                    .stage(),
                Stage::Selected
            );
        }
    }

    #[test]
    fn only_visible_rows_accept_keyboard_and_button_selection() {
        let now = Instant::now();
        let mut dock = GlassTabSearch::default();
        for width in [402., 820.] {
            let pane = Bounds::new(Default::default(), size(px(width), px(700.)));
            let tabs = dock.sample(Stage::Tabs, pane, now, true).unwrap();
            let selected = dock.sample(Stage::Selected, pane, now, true).unwrap();
            assert!(tabs_active(&tabs));
            assert_eq!(tabs_active(&selected), selected.wide);
            assert_eq!(editor_active(&selected), !selected.wide);
        }
    }

    #[test]
    fn the_filter_survives_dismissal_without_hiding_the_selected_album() {
        let rows = |stage, tab| results(tab, stage, "  COAST ").collect::<Vec<_>>();
        assert_eq!(rows(Stage::Selected, 1), [1]);
        assert_eq!(rows(Stage::Editing, 1), [1]);
        assert_eq!(rows(Stage::Tabs, 1), [0]);
        assert_eq!(rows(Stage::Tabs, 0), [0, 1]);
        assert_eq!(rows(Stage::Selected, 0), [1]);
    }

    #[test]
    fn return_uses_the_first_visible_result_and_never_selects_an_empty_row() {
        assert_eq!(results(2, Stage::Editing, "river").next(), Some(0));
        assert_eq!(results(0, Stage::Editing, "sand").next(), Some(1));
        assert_eq!(results(0, Stage::Editing, "   ").count(), 2);
        assert_eq!(results(1, Stage::Editing, "saffron").next(), None);
    }
}

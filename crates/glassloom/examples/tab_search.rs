//! A photo library with Search in a compact dock or wide toolbar.
//! Drag across tabs and lift to choose one. Release outside or press
//! Escape to cancel. Resize across 700 pt, or launch with --wide. Click Search twice, type
//! "coast" and press Return. Escape restores the last tab. Cmd/Ctrl+F
//! goes directly to the editor. --reduce-motion disables travel locally.
use glassloom::{
    GlassButton, GlassImage, GlassMaterial, GlassSearch, GlassSearchSubmit, GlassSurface,
    GlassTabDrag, GlassTabMotion, GlassTabSearch, GlassTabSearchFrame,
    GlassTabSearchStage as Stage, GlassTabSearchTarget, GlassToolbar, GlassToolbarMetrics,
    gpui::{
        App, Application, Bounds, Context, Div, Entity, EntityInputHandler, FocusHandle, Focusable,
        FontWeight, HitboxBehavior, Hsla, KeyDownEvent, MouseButton, MouseDownEvent,
        MouseMoveEvent, MouseUpEvent, PathBuilder, Pixels, Point, Render, TouchDragEvent,
        TouchPhase, Window, WindowAppearance, WindowBounds, WindowOptions, canvas, div,
        linear_color_stop, linear_gradient, point, prelude::*, px, rgb, rgba, size,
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

fn tab_slots(area: Rect) -> [Rect; TABS.len()] {
    let width = area.size.width / TABS.len() as f32;
    std::array::from_fn(|index| {
        Bounds::new(
            area.origin + point(width * index as f32, px(0.)),
            size(width, area.size.height),
        )
    })
}

#[derive(PartialEq, Eq, Debug)]
enum Delivery {
    Pass,
    Consume,
    Select(usize),
}

// A Tab press has a single owner. Capture the complete pointer sequence
// before a button can arm. Promoted taps and keyboard activation remain
// with GlassButton. A second device cannot release a held tab.
fn route_drag(
    drag: &mut GlassTabDrag,
    phase: TouchPhase,
    at: Point<Pixels>,
    touch: Option<Point<Pixels>>,
    visible: bool,
    now: Instant,
) -> Delivery {
    if matches!(phase, TouchPhase::Started) {
        // A second down must not arm a button under the grip. After
        // Escape, its matching up would otherwise reach an armed button.
        if visible && drag.held() {
            return Delivery::Consume;
        }
        return if visible
            && touch.is_none_or(|origin| origin == at)
            && drag.press(at, touch.is_some(), now)
        {
            Delivery::Consume
        } else {
            Delivery::Pass
        };
    }
    if !drag.held() || drag.touch_origin() != touch {
        return Delivery::Pass;
    }
    match phase {
        TouchPhase::Moved => drag.track(at, now),
        TouchPhase::Ended if visible => {
            if let Some(index) = drag.release(at, now) {
                return Delivery::Select(index);
            }
        }
        _ => drag.cancel(now),
    }
    Delivery::Consume
}

struct Journal {
    root: FocusHandle,
    photos: [GlassImage; 2],
    search: Entity<GlassSearch>,
    dock: GlassTabSearch,
    stage: Stage,
    tab: usize,
    selection: GlassTabDrag,
    reduced: bool,
    trace: bool,
}

impl Journal {
    fn new(window: &mut Window, cx: &mut Context<Self>) -> Self {
        let root = cx.focus_handle().tab_stop(false);
        focus(&root, window, cx);
        let search = cx.new(|cx| GlassSearch::new("Search photos", window, cx));
        cx.observe(&search, |_, _, cx| cx.notify()).detach();
        cx.observe_window_activation(window, |s, w, cx| {
            if !w.is_window_active() && s.selection.held() {
                s.selection.cancel(Instant::now());
                cx.notify();
            }
        })
        .detach();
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
            // Give the desktop pointer the same elastic follower as touch.
            selection: GlassTabDrag::new(GlassTabMotion::Touch),
            trace: std::env::var_os("GLASS_TRACE_FIXTURE").is_some(),
            reduced: std::env::args().any(|a| a == "--reduce-motion"),
        }
    }

    fn show(&mut self, stage: Stage, window: &mut Window, cx: &mut Context<Self>) {
        self.selection.cancel(Instant::now());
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
        if self.trace {
            println!("destination {}", TABS[tab]);
        }
        self.tab = tab;
        self.show(Stage::Tabs, w, cx);
    }

    fn key(&mut self, e: &KeyDownEvent, tabs: bool, w: &mut Window, cx: &mut Context<Self>) {
        let key = e.keystroke.key.as_str();
        let mods = e.keystroke.modifiers;
        if self.trace && matches!(key, "escape" | "left" | "right") {
            println!(
                "key {key} {} held={}",
                TABS[self.tab],
                self.selection.held()
            );
        }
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
            "escape" if self.selection.held() => {
                if self.trace {
                    println!("cancel Escape");
                }
                self.selection.cancel(Instant::now());
                cx.notify();
            }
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

    fn gesture(frame: GlassTabSearchFrame, cx: &Context<Self>) -> impl IntoElement + use<> {
        let view = cx.weak_entity();
        canvas(
            |b, w, _| w.insert_hitbox(b, HitboxBehavior::Normal),
            move |_, hit, w, _| {
                let dispatch = move |phase, at, touch, w: &mut Window, cx: &mut App| {
                    let _ = view.update(cx, |s, cx| {
                        // An ordinary promoted tap belongs to GlassButton.
                        // While held, intercept its down like any other duplicate.
                        if w.is_touch_tap() && !s.selection.held() {
                            return;
                        }
                        let visible = matches!(phase, TouchPhase::Started | TouchPhase::Ended)
                            && s.stage == frame.stage
                            && w.is_window_active()
                            && frame.hit_test(at) == Some(GlassTabSearchTarget::Tabs)
                            && hit.is_hovered_at(at, w);
                        let delivery =
                            route_drag(&mut s.selection, phase, at, touch, visible, Instant::now());
                        if s.trace && (delivery != Delivery::Pass || visible) {
                            println!(
                                "tab {phase:?} {delivery:?} {:.0} {:.0}",
                                f32::from(at.x),
                                f32::from(at.y)
                            );
                        }
                        match delivery {
                            Delivery::Pass => return,
                            Delivery::Consume => cx.notify(),
                            Delivery::Select(index) => s.select(index, w, cx),
                        }
                        w.prevent_default();
                        cx.stop_propagation();
                    });
                };
                let down = dispatch.clone();
                w.on_mouse_event(move |e: &MouseDownEvent, p, w, cx| {
                    if p.capture() && e.button == MouseButton::Left {
                        down(TouchPhase::Started, e.position, None, w, cx);
                    }
                });
                let track = dispatch.clone();
                w.on_mouse_event(move |e: &MouseMoveEvent, p, w, cx| {
                    if p.capture() {
                        let phase = if e.pressed_button == Some(MouseButton::Left) {
                            TouchPhase::Moved
                        } else {
                            TouchPhase::Cancelled
                        };
                        track(phase, e.position, None, w, cx);
                    }
                });
                let up = dispatch.clone();
                w.on_mouse_event(move |e: &MouseUpEvent, p, w, cx| {
                    if p.capture() && e.button == MouseButton::Left && !w.is_touch_tap() {
                        up(TouchPhase::Ended, e.position, None, w, cx);
                    }
                });
                w.on_mouse_event(move |e: &TouchDragEvent, p, w, cx| {
                    if p.capture() {
                        dispatch(e.phase, e.position, Some(e.start_position), w, cx);
                    }
                });
            },
        )
        .absolute()
        .inset_0()
        .size_full()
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
        let active = tabs_active(&frame);
        if !active {
            self.selection.cancel(Instant::now());
        }
        let mut preview = false;
        if frame.rail_opacity > 0. {
            let mut rail = face(frame.rail).opacity(frame.rail_opacity);
            let area = frame.tabs;
            let shift = area.origin - frame.rail.origin;
            if frame.tabs_opacity > 0. {
                let slots = tab_slots(area);
                let width = slots[0].size.width;
                let sample = if self.reduced {
                    self.selection
                        .sample(self.tab, &slots, Instant::now(), true)
                } else {
                    self.selection.frame(self.tab, &slots, w, cx)
                }
                .expect("positive tab sizes");
                preview = sample.held;
                let mut lens = sample.lens.inset(px(4.));
                lens.origin -= area.origin;
                let visible = if sample.held {
                    1.
                } else {
                    (1. - frame.fold).max(0.)
                };
                let mut row = slot(Bounds::new(shift, area.size))
                    .flex()
                    .items_center()
                    .opacity(frame.tabs_opacity)
                    .child(slot(lens).rounded_full().bg(inset).opacity(visible).when(
                        sample.lift > 0.,
                        |el| {
                            el.child(div().absolute().inset_0().opacity(sample.lift).child(
                                GlassSurface::new(GlassMaterial::Clear, lens.size.height / 2.),
                            ))
                        },
                    ))
                    .when(active, |el| el.child(Self::gesture(frame, cx)));
                for (i, title) in TABS.iter().copied().enumerate() {
                    let view = cx.weak_entity();
                    let selected =
                        sample.highlight == Some(i) && (sample.held || self.stage == Stage::Tabs);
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
                // Clip the collapsing row only. A raised lens can extend
                // beyond the plate, while the targets remain stationary.
                rail = rail.child(
                    div()
                        .size_full()
                        .when(!frame.wide && frame.fold > 0., |d| d.overflow_hidden())
                        .child(row),
                );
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
                    .when(frame.wide && !preview, |d| {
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
                        .content(symbol(
                            back,
                            21.,
                            if preview { ink } else { tint },
                        )),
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

#[cfg(test)]
mod gesture_tests {
    use super::*;
    use TouchPhase::{Cancelled, Ended, Moved, Started};

    #[test]
    fn one_owner_delivers_one_click_or_drag_on_compact_and_wide_strips() {
        let t = Instant::now();
        for width in [402., 820.] {
            let pane = Bounds::new(Default::default(), size(px(width), px(700.)));
            let mut dock = GlassTabSearch::default();
            let f = dock.sample(Stage::Tabs, pane, t, false).unwrap();
            let slots = tab_slots(f.tabs);
            let [first, middle, last] = slots.map(|slot| slot.center());
            for direct in [false, true] {
                let mut drag = GlassTabDrag::new(GlassTabMotion::Touch);
                drag.sample(0, &slots, t, false).unwrap();
                let source = direct.then_some(first);
                let other = (!direct).then_some(first);
                assert_eq!(
                    route_drag(&mut drag, Started, first, source, true, t),
                    Delivery::Consume
                );
                assert_eq!(
                    route_drag(&mut drag, Moved, last, source, false, t),
                    Delivery::Consume
                );
                assert_eq!(
                    route_drag(&mut drag, Ended, last, other, true, t),
                    Delivery::Pass
                );
                assert_eq!(
                    route_drag(&mut drag, Moved, middle, source, false, t),
                    Delivery::Consume
                );
                assert_eq!(
                    route_drag(&mut drag, Ended, middle, source, true, t),
                    Delivery::Select(1)
                );
                assert_eq!(
                    route_drag(&mut drag, Ended, middle, source, true, t),
                    Delivery::Pass
                );
                drag.sample(1, &slots, t, false).unwrap();
                assert_eq!(
                    route_drag(&mut drag, Started, last, None, true, t),
                    Delivery::Consume
                );
                assert_eq!(
                    route_drag(&mut drag, Ended, last, None, true, t),
                    Delivery::Select(2)
                );
                assert_eq!(
                    route_drag(&mut drag, Ended, last, None, true, t),
                    Delivery::Pass
                );
            }
        }
    }

    #[test]
    fn duplicate_down_cannot_arm_a_button_before_escape() {
        let t = Instant::now();
        let slots = tab_slots(Bounds::new(Default::default(), size(px(290.), px(62.))));
        let [a, b, c] = slots.map(|slot| slot.center());
        for owner in [None, Some(a)] {
            for other in [None, Some(c)] {
                let mut drag = GlassTabDrag::default();
                drag.sample(0, &slots, t, false).unwrap();
                assert_eq!(
                    route_drag(&mut drag, Started, a, owner, true, t),
                    Delivery::Consume
                );
                route_drag(&mut drag, Moved, b, owner, false, t);
                assert_eq!(
                    route_drag(&mut drag, Started, c, other, true, t),
                    Delivery::Consume
                );
                assert!(drag.held());
                assert_eq!(drag.touch_origin(), owner);
                drag.cancel(t); // Escape
                for source in [other, owner] {
                    assert_eq!(
                        route_drag(&mut drag, Ended, c, source, true, t),
                        Delivery::Pass
                    );
                }
            }
        }
    }

    #[test]
    fn hidden_slots_outside_lifts_lost_buttons_and_escape_cannot_activate() {
        let t = Instant::now();
        let slots = tab_slots(Bounds::new(Default::default(), size(px(290.), px(62.))));
        let [a, _, c] = slots.map(|slot| slot.center());
        let mut drag = GlassTabDrag::default();
        drag.sample(0, &slots, t, false).unwrap();
        assert_eq!(
            route_drag(&mut drag, Started, a, None, false, t),
            Delivery::Pass
        );
        for end in [Ended, Cancelled] {
            route_drag(&mut drag, Started, a, None, true, t);
            route_drag(&mut drag, Moved, c, None, true, t);
            assert_eq!(
                route_drag(&mut drag, end, c, None, false, t),
                Delivery::Consume
            );
            assert_eq!(
                route_drag(&mut drag, Ended, c, None, true, t),
                Delivery::Pass
            );
        }
        route_drag(&mut drag, Started, a, None, true, t);
        route_drag(&mut drag, Moved, c, None, true, t);
        drag.cancel(t);
        assert_eq!(
            route_drag(&mut drag, Ended, c, None, true, t),
            Delivery::Pass
        );
    }
}

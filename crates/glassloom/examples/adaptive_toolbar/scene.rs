use glassloom::{
    GlassButton, GlassControlGroup, GlassLayoutDirection, GlassSearch, GlassSearchSubmit,
    GlassToolbar, GlassToolbarAction, GlassToolbarSpacer,
    gpui::{
        App, Context, Entity, FocusHandle, Focusable, KeyDownEvent, PathBuilder, Render, Window,
        WindowAppearance, canvas, div, point, prelude::*, px, rgb, rgba, size,
    },
};

#[path = "sweep.rs"]
mod sweep;

const WIDTHS: [usize; 11] = [640, 560, 540, 520, 440, 400, 360, 320, 280, 240, 200];

pub struct Places {
    root: FocusHandle,
    search: Option<Entity<GlassSearch>>,
    pane: Option<usize>,
    last: &'static str,
    study: Option<FocusStudy>,
    sweep: Option<sweep::Sweep>,
}

struct FocusStudy {
    next: FocusHandle,
    share: FocusHandle,
    outside: FocusHandle,
    captions: Option<(FocusHandle, Language)>,
    title: &'static str,
    direction: Option<GlassLayoutDirection>,
    remove: bool,
    reverse: bool,
}

#[derive(Clone, Copy)]
enum Language {
    English,
    German,
    Arabic,
    Hebrew,
}

impl Language {
    fn toggle(self) -> Self {
        match self {
            Self::English => Self::German,
            Self::German => Self::English,
            Self::Arabic => Self::Hebrew,
            Self::Hebrew => Self::Arabic,
        }
    }
}

fn focus(handle: &FocusHandle, w: &mut Window, _cx: &mut App) {
    #[cfg(gpui_accesskit)]
    w.focus(handle, _cx);
    #[cfg(not(gpui_accesskit))]
    w.focus(handle);
}

impl Places {
    pub fn focus_study(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let next = cx.focus_handle();
        focus(&next, w, cx);
        let mut view = Self::new(cx, true);
        view.study = Some(FocusStudy {
            next,
            share: cx.focus_handle(),
            outside: cx.focus_handle(),
            captions: None,
            title: "Places",
            direction: None,
            remove: false,
            reverse: false,
        });
        view
    }

    pub fn search_study(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let mut view = Self::focus_study(w, cx);
        const PLACES: [&str; 8] = [
            "Lake", "Lagoon", "Larch", "Leeds", "Lisbon", "Lima", "London", "Lyon",
        ];
        let search = cx.new(|cx| {
            GlassSearch::new("Find places", w, cx)
                .scopes(["All", "Water"])
                .suggestions(|query, scope| {
                    let prefix = query.to_lowercase();
                    PLACES
                        .into_iter()
                        .take(if scope == 0 { PLACES.len() } else { 2 })
                        .filter(|place| place.to_lowercase().starts_with(&prefix))
                        .map(Into::into)
                        .collect()
                })
        });
        cx.subscribe(&search, |view, _, event: &GlassSearchSubmit, cx| {
            println!("submit {} {}", event.scope, event.query);
            view.last = PLACES
                .into_iter()
                .find(|name| name.eq_ignore_ascii_case(&event.query))
                .unwrap_or("No match");
            cx.notify();
        })
        .detach();
        focus(&search.focus_handle(cx), w, cx);
        // Follow the window until the first explicit pane-width shortcut.
        view.pane = None;
        view.search = Some(search);
        view
    }

    pub fn direction_study(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let mut view = Self::focus_study(w, cx);
        view.study.as_mut().unwrap().direction = Some(GlassLayoutDirection::RightToLeft);
        view
    }

    pub fn caption_study(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let mut view = Self::focus_study(w, cx);
        let more = cx.focus_handle();
        focus(&more, w, cx);
        view.pane = Some(360);
        view.study.as_mut().unwrap().captions = Some((more, Language::German));
        view
    }

    pub fn bidi_study(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let mut view = Self::caption_study(w, cx);
        let study = view.study.as_mut().unwrap();
        study.direction = Some(GlassLayoutDirection::RightToLeft);
        study.captions.as_mut().unwrap().1 = Language::Arabic;
        view
    }

    fn caption(&self, command: &'static str) -> &'static str {
        let Some(study) = &self.study else {
            return command;
        };
        let Some((_, language)) = &study.captions else {
            return command;
        };
        match language {
            Language::English => return command,
            Language::Arabic | Language::Hebrew => {
                let key = if command == "Places" {
                    study.title
                } else {
                    command
                };
                let column = if matches!(language, Language::Arabic) {
                    1
                } else {
                    2
                };
                return include_str!("bidi.tsv")
                    .lines()
                    .find(|line| line.split_once('\t').unwrap().0 == key)
                    .and_then(|line| line.split('\t').nth(column))
                    .expect("missing translated caption");
            }
            Language::German => {}
        }
        match command {
            "Places" => "Reiseziele für die nächsten Sommerferien",
            "Previous" => "Zum vorherigen Ort zurückkehren",
            "Next" => "Zum nächsten Ort wechseln",
            "Pin" => "An die Seitenleiste anheften",
            "Copy" => "Adresse in die Zwischenablage kopieren",
            "Share" => "Diesen Ort mit anderen Personen teilen",
            "Add" => "Neuen Ort hinzufügen",
            "More" => "Weitere Aktionen",
            _ => command,
        }
    }

    fn resize(&mut self, event: &KeyDownEvent, w: &mut Window, cx: &mut Context<Self>) {
        if self.sweep.is_some() {
            return;
        }
        let Some(study) = &mut self.study else { return };
        if let Some((_, language)) = &mut study.captions {
            match event.keystroke.key.as_str() {
                "f1" => *language = language.toggle(),
                _ if study.direction.is_none() => return,
                "f2" => study.title = "City",
                "f3" => study.title = "Trip",
                "f4" => study.title = "Mixed",
                "f5" => study.title = "Places",
                "f6" => study.title = "Dots",
                _ => return,
            }
            cx.stop_propagation();
            cx.notify();
            return;
        }
        match event.keystroke.key.as_str() {
            "f2" => focus(&study.next, w, cx),
            "f3" => focus(&study.share, w, cx),
            "f4" => focus(&study.outside, w, cx),
            "f5" => self.pane = Some(360),
            "f6" => self.pane = Some(520),
            "f7" => self.pane = Some(640),
            "f8" if self.search.is_some() => self.pane = Some(240),
            "f8" if study.direction.is_some() => self.pane = Some(536),
            "f8" => self.pane = Some(400),
            "f9" => study.remove = !study.remove,
            "f1" if self.search.is_some() => self.pane = Some(132),
            "f1" if study.direction.is_some() => {
                study.direction = Some(if study.direction.unwrap().is_rtl() {
                    GlassLayoutDirection::LeftToRight
                } else {
                    GlassLayoutDirection::RightToLeft
                });
            }
            "f1" => study.reverse = !study.reverse,
            _ => return,
        }
        let width = self
            .pane
            .unwrap_or_else(|| f32::from(w.viewport_size().width) as usize);
        println!("resize {} {}", event.keystroke.key, width);
        cx.stop_propagation();
        cx.notify();
    }

    pub fn new(cx: &mut Context<Self>, study: bool) -> Self {
        Self {
            search: None,
            root: cx.focus_handle().tab_stop(false),
            pane: study.then_some(WIDTHS[0]),
            last: "Places",
            study: None,
            sweep: None,
        }
    }

    fn command(
        &self,
        label: &'static str,
        strokes: &'static [&'static [(i8, i8)]],
        cx: &Context<Self>,
    ) -> GlassToolbarAction {
        let pane = self.pane;
        let sweep = self.sweep.clone();
        let icon = canvas(
            |_, _, _| (),
            move |bounds, _, window, _| {
                let c = bounds.center();
                if let Some(width) = pane {
                    println!("icon {width} {label} {} {}", f32::from(c.x), f32::from(c.y));
                }
                if let Some(sweep) = sweep {
                    sweep.icon(label, f32::from(c.x));
                }
                let mut path = PathBuilder::stroke(px(1.5));
                for stroke in strokes {
                    for (i, &(x, y)) in stroke.iter().enumerate() {
                        let at = c + point(px(x as f32), px(y as f32));
                        if i == 0 {
                            path.move_to(at);
                        } else {
                            path.line_to(at);
                        }
                    }
                }
                if let Ok(path) = path.build() {
                    window.paint_path(path, window.text_style().color);
                }
            },
        )
        .size(px(20.));
        let owner = cx.weak_entity();
        let action = GlassToolbarAction::new(label, self.caption(label), icon, move |_, cx| {
            let _ = owner.update(cx, |view, cx| {
                if let Some(width) = view.pane {
                    println!("action {width} {label}");
                }
                view.last = label;
                cx.notify();
            });
        });
        match (&self.study, label) {
            (Some(study), "Next") => action.track_focus(&study.next),
            (Some(study), "Share") => action.track_focus(&study.share),
            _ => action,
        }
    }
}

impl Render for Places {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let dark = matches!(
            window.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let navigation = GlassControlGroup::new("navigation")
            .action(self.command("Previous", &[&[(3, -6), (-3, 0), (3, 6)]], cx))
            .action(self.command("Next", &[&[(-3, -6), (3, 0), (-3, 6)]], cx));
        let pin = self.command(
            "Pin",
            &[
                &[
                    (-5, -8),
                    (5, -8),
                    (3, -5),
                    (3, -2),
                    (6, 1),
                    (6, 3),
                    (-6, 3),
                    (-6, 1),
                    (-3, -2),
                    (-3, -5),
                    (-5, -8),
                ],
                &[(0, 3), (0, 8)],
            ],
            cx,
        );
        let copy = self
            .command(
                "Copy",
                &[
                    &[(-7, 8), (-7, -4), (0, -4), (4, 0), (4, 8), (-7, 8)],
                    &[(-3, -4), (-3, -8), (3, -8), (7, -4), (7, 4), (4, 4)],
                    &[(0, -4), (0, 0), (4, 0)],
                ],
                cx,
            )
            .disabled(true);
        let share = self.command(
            "Share",
            &[
                &[(-3, -2), (-6, -2), (-6, 8), (6, 8), (6, -2), (3, -2)],
                &[(0, 3), (0, -8)],
                &[(-4, -4), (0, -8), (4, -4)],
            ],
            cx,
        );
        let organize = GlassControlGroup::new("organize");
        let organize = match &self.study {
            Some(study) if study.remove => organize.action(pin).action(copy),
            Some(study) if study.reverse => organize.action(share).action(copy).action(pin),
            _ => organize.action(pin).action(copy).action(share),
        };
        let create = GlassControlGroup::new("create").action(self.command(
            "Add",
            &[&[(-6, 0), (6, 0)], &[(0, -6), (0, 6)]],
            cx,
        ));
        let toolbar = match &self.search {
            Some(search) => GlassToolbar::search("tools", search, px(232.)),
            None => GlassToolbar::titled("tools", self.caption("Places")),
        }
        .trailing()
        .group(navigation)
        .spacer(GlassToolbarSpacer::Flexible)
        .group(organize)
        .spacer(GlassToolbarSpacer::Fixed(px(16.)))
        .group(create);
        let toolbar = if let Some(study) = &self.study
            && let Some((more, _)) = &study.captions
        {
            toolbar
                .leading_inset(px(96.))
                .layout_direction(study.direction.unwrap_or_default())
                .track_overflow_focus(more)
                .overflow_label(self.caption("More"))
        } else if let Some(direction) = self.study.as_ref().and_then(|s| s.direction) {
            toolbar.layout_direction(direction).leading_inset(px(96.))
        } else if let Some(sweep) = &self.sweep {
            let toolbar = toolbar.track_overflow_focus(&sweep.more);
            if sweep.use_window_root() {
                toolbar.focus_on_collapse(&self.root)
            } else {
                toolbar
            }
        } else {
            toolbar
        };
        let pane = div()
            .w_full()
            .when_some(self.pane, |el, w| el.w(px(w as f32)))
            .border_b_1()
            .border_color(rgba(if dark { 0xffffff25 } else { 0x00000019 }))
            .child(toolbar);
        let mut view = div()
            .size_full()
            .text_size(px(15.))
            .bg(rgb(if dark { 0x242426 } else { 0xffffff }))
            .text_color(rgb(if dark { 0xe0e0e0 } else { 0x404040 }))
            .child(pane)
            .child(
                div()
                    .h(px(122.))
                    .flex()
                    .items_center()
                    .justify_center()
                    .child(self.last),
            );
        if let Some(study) = &self.study {
            view = view.child(div().flex().justify_center().child(
                GlassButton::new("outside", "Library", |_, _| {}).track_focus(&study.outside),
            ));
        } else if let Some(width) = self.pane {
            // Drive a real layout change in a fixed client area, even on tiling desktops.
            let mut row = div().flex().justify_center().text_size(px(13.));
            for w in WIDTHS {
                row = row.child(
                    div()
                        .id(w)
                        .flex()
                        .justify_center()
                        .items_center()
                        .w(px(56.))
                        .h(px(36.))
                        .rounded(px(12.))
                        .cursor_pointer()
                        .when(w == width, |el| el.bg(rgba(0x2484ff42)))
                        .child(w.to_string())
                        .on_click(cx.listener(move |view, _, _, cx| {
                            view.pane = Some(w);
                            println!("width {w}");
                            cx.notify();
                        })),
                );
            }
            view = view.child(row);
        }
        if let Some(sweep) = self.sweep.clone() {
            view = view.child(sweep.finish_frame());
        }
        view.track_focus(&self.root)
            .capture_key_down(cx.listener(Self::resize))
            .on_key_down(GlassButton::handle_tab)
    }
}

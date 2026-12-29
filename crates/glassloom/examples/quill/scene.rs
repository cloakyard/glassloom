use glassloom::{
    GlassButton, GlassColor, GlassFieldClipboard, GlassGradient, GlassText, GlassTextEditor,
    GlassTextField, GlassTextFormattingCommand as Command, GlassTextInputBorderShape as Shape,
    GlassWindow,
    gpui::{
        App, Bounds, Context, Div, Entity, Focusable, Render, TextAlign, Window, WindowAppearance,
        WindowBounds, WindowOptions, div, point, prelude::*, px, rgb, size,
    },
};

const SAMPLE: &str = include_str!("note.txt");
fn study() -> bool {
    std::env::var_os("GLASS_TRACE_FIXTURE").is_some()
        && std::env::args().any(|arg| arg == "--quill-study")
}

pub struct Quill {
    study: bool,
    body: Entity<GlassTextEditor>,
    find: Entity<GlassTextField>,
    replace: Entity<GlassTextField>,
    shape: usize,
    strength: f32,
}

fn row(height: f32) -> Div {
    div()
        .flex_none()
        .h(px(height))
        .w_full()
        .flex()
        .items_center()
        .justify_center()
}
fn slot(width: f32, child: impl IntoElement) -> Div {
    div()
        .w(px(width))
        .flex_none()
        .flex()
        .justify_center()
        .items_center()
        .child(child)
}
impl Quill {
    pub fn new(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let board = GlassFieldClipboard::default();
        let body = cx.new(|cx| {
            let mut e = GlassTextEditor::new("Notes", w, cx)
                .height(px(216.))
                .strength(0.5)
                .private_clipboard(board.clone());
            e.set_text(SAMPLE, cx);
            e.select_utf16(0..0, cx);
            e
        });
        let mut field = |name, value| {
            cx.new(|cx| {
                let mut f = GlassTextField::new(name, w, cx)
                    .strength(0.5)
                    .private_clipboard(board.clone());
                f.set_text(value, cx);
                f
            })
        };
        let find = field("Find", "Blue");
        let replace = field("Replace with", "Gold");
        cx.observe(&body, |_, _, cx| cx.notify()).detach();
        cx.observe(&find, |_, _, cx| cx.notify()).detach();
        cx.observe(&replace, |_, _, cx| cx.notify()).detach();
        let view = Self {
            study: study(),
            body,
            find,
            replace,
            shape: 1,
            strength: 0.5,
        };
        view.focus(w, cx);
        view
    }
    fn focus(&self, w: &mut Window, cx: &mut App) {
        let focus = self.body.focus_handle(cx);
        #[cfg(gpui_accesskit)]
        w.focus(&focus, cx);
        #[cfg(not(gpui_accesskit))]
        w.focus(&focus);
    }
    fn restyle(&mut self, i: usize, cx: &mut Context<Self>) {
        match i {
            0..=2 => self.shape = i,
            3 => self.strength = 0.,
            4 => self.strength = 1.,
            _ => {
                self.shape = 1;
                self.strength = 0.5;
                self.body.update(cx, |e, cx| {
                    e.set_text(SAMPLE, cx);
                    e.select_utf16(0..0, cx);
                });
                self.find.update(cx, |e, cx| e.set_text("Blue", cx));
                self.replace.update(cx, |e, cx| e.set_text("Gold", cx));
            }
        }
        let shape = [Shape::Rectangle, Shape::Automatic, Shape::Capsule][self.shape];
        for e in [&self.find, &self.replace] {
            e.update(cx, |e, cx| {
                e.set_strength(Some(self.strength), cx);
                e.set_border_shape(shape, cx);
            });
        }
        self.body.update(cx, |e, cx| {
            e.set_strength(Some(self.strength), cx);
            e.set_border_shape(
                if self.shape == 2 {
                    Shape::RoundedRectangle(px(24.))
                } else {
                    shape
                },
                cx,
            );
        });
        cx.notify();
    }
}

#[path = "report.rs"]
mod report;
use report::report;
impl Render for Quill {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let body = self.body.read(cx);
        report(body);
        let strength = self.strength;
        let selection = body.selection_utf16();
        if self.study {
            let find = self.find.read(cx);
            let replace = self.replace.read(cx);
            let focus = [
                ("Notes", body.focus_handle(cx)),
                ("Find", find.focus_handle(cx)),
                ("Replace with", replace.focus_handle(cx)),
            ]
            .into_iter()
            .find(|(_, f)| f.is_focused(w))
            .map(|(n, _)| n);
            let spans: Vec<_> = body
                .spans()
                .iter()
                .map(|s| {
                    let a = s.attributes;
                    (s.bytes.start, s.bytes.end, a.bold, a.italic, a.underline)
                })
                .collect();
            let commands = [
                Command::Bold,
                Command::Italic,
                Command::Underline,
                Command::Clear,
                Command::Align(TextAlign::Left),
                Command::Align(TextAlign::Center),
                Command::Align(TextAlign::Right),
            ];
            let states = commands.map(|c| format!("{:?}", body.command_state(c)));
            let fields = [find, replace].map(|f| {
                let r = f.selection_utf16();
                (f.text(), r.start, r.end)
            });
            println!(
                "quill state {}",
                serde_json::json!({
                    "text": body.text(), "selection": [selection.start, selection.end],
                    "history": [body.can_undo(), body.can_redo()], "focus": focus,
                    "fields": fields, "spans": spans, "states": states, "shape": self.shape,
                    "strength": strength,
                })
            );
        }
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let sky = if dark {
            [0x074844, 0x16283f, 0x382639, 0x672e28]
        } else {
            [0x95d5df, 0xd7dafa, 0xf6d1e4, 0xf8bf92]
        };
        let count = body.text().split_whitespace().count();
        let lines = body.text().split('\n').count();
        let note = if selection.is_empty() {
            format!("Caret  {}", selection.start)
        } else {
            format!("Selection  {}–{}", selection.start, selection.end)
        };
        let status = format!("{count} words     ·     {lines} paragraphs");
        let mut bar = row(56.);
        for (name, width, command) in [
            ("Bold", 66., Command::Bold),
            ("Italic", 66., Command::Italic),
            ("Underline", 96., Command::Underline),
            ("Plain", 66., Command::Clear),
            ("Left", 60., Command::Align(TextAlign::Left)),
            ("Center", 78., Command::Align(TextAlign::Center)),
            ("Right", 66., Command::Align(TextAlign::Right)),
        ] {
            let state = body.command_state(command);
            let weak = cx.weak_entity();
            let button = GlassButton::toggle(name, name, state, move |_, w, cx| {
                let _ = weak.update(cx, |s, cx| {
                    s.body.update(cx, |e, cx| e.format(command, cx));
                    s.focus(w, cx);
                });
            })
            .disabled(!matches!(command, Command::Align(_)) && selection.is_empty())
            .strength(strength);
            bar = bar.child(slot(width, button));
        }
        for (name, redo, enabled) in [
            ("Undo", false, body.can_undo()),
            ("Redo", true, body.can_redo()),
        ] {
            let weak = cx.weak_entity();
            bar = bar.child(slot(
                68.,
                GlassButton::new(name, name, move |w, cx| {
                    let _ = weak.update(cx, |s, cx| {
                        s.body
                            .update(cx, |e, cx| if redo { e.redo(cx) } else { e.undo(cx) });
                        s.focus(w, cx);
                    });
                })
                .disabled(!enabled)
                .strength(strength),
            ));
        }
        let query = self.find.read(cx).text();
        let matches = if query.is_empty() {
            0
        } else {
            body.text().matches(query).count()
        };
        let mut tools = row(56.)
            .child(slot(148., div().w(px(130.)).child(self.find.clone())))
            .child(slot(148., div().w(px(130.)).child(self.replace.clone())));
        for (i, name) in ["Previous", "Next", "Replace all"].into_iter().enumerate() {
            let weak = cx.weak_entity();
            tools = tools.child(slot(
                100.,
                GlassButton::new(name, name, move |w, cx| {
                    let _ = weak.update(cx, |s, cx| {
                        let query = s.find.read(cx).text().to_owned();
                        let value = s.replace.read(cx).text().to_owned();
                        s.body.update(cx, |e, cx| {
                            if i == 2 {
                                e.replace_all(&query, &value, cx);
                            } else {
                                e.find_next(&query, i == 0, cx);
                            }
                        });
                        s.focus(w, cx);
                    });
                })
                .disabled(matches == 0)
                .strength(strength),
            ));
        }
        let mut options = row(56.);
        for (i, name) in ["Square", "Round", "Capsule", "Clear", "Frost", "Reset"]
            .into_iter()
            .enumerate()
        {
            let weak = cx.weak_entity();
            options = options.child(slot(
                100.,
                GlassButton::new(name, name, move |w, cx| {
                    let _ = weak.update(cx, |s, cx| {
                        s.restyle(i, cx);
                        if i == 5 {
                            s.focus(w, cx);
                        }
                    });
                })
                .prominent(i == self.shape || i == 3 && strength == 0. || i == 4 && strength == 1.)
                .strength(strength),
            ));
        }
        div()
            .size_full()
            .relative()
            .flex()
            .flex_col()
            .items_center()
            .justify_center()
            .bg(rgb(if dark { 0x0e1a27 } else { 0xf2f4f5 }))
            .text_color(rgb(if dark { 0xe3f2ff } else { 0x233850 }))
            .text_size(px(14.))
            .on_key_down(GlassButton::handle_tab)
            .child(
                div()
                    .absolute()
                    .top(px(52.))
                    .bottom(px(52.))
                    .w_full()
                    .child(GlassGradient::linear(
                        point(0., 0.1),
                        point(1., 0.84),
                        [
                            (0., GlassColor::rgb(sky[0])),
                            (0.43, GlassColor::rgb(sky[1])),
                            (0.74, GlassColor::rgb(sky[2])),
                            (1., GlassColor::rgb(sky[3])),
                        ],
                    )),
            )
            .child(
                row(52.)
                    .px(px(26.))
                    .justify_between()
                    .child(
                        div()
                            .text_size(px(19.))
                            .font_weight(gpui::FontWeight::SEMIBOLD)
                            .child("Field notes"),
                    )
                    .child(GlassText::new("status", status)),
            )
            .child(bar)
            .child(
                div()
                    .w(px(592.))
                    .h(px(216.))
                    .flex_none()
                    .child(self.body.clone()),
            )
            .child(tools)
            .child(options)
            .child(
                row(52.)
                    .px(px(26.))
                    .justify_between()
                    .child(GlassText::new("selection", note))
                    .child(GlassText::new(
                        "matches",
                        format!("Find    {matches} matches"),
                    )),
            )
    }
}
pub fn install(cx: &mut App, configure: fn(&Window)) {
    let extent = size(px(640.), px(488.));
    GlassWindow::new(
        move |cx| WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, extent, cx))),
            window_min_size: Some(extent),
            titlebar: if study() {
                None
            } else {
                WindowOptions::default().titlebar
            },
            app_id: Some("com.cloakyard.glassloom.Quill".into()),
            ..Default::default()
        },
        move |w, cx| {
            configure(w);
            w.set_window_title("Quill");
            cx.new(|cx| Quill::new(w, cx))
        },
    )
    .show(cx);
    cx.activate(true);
}

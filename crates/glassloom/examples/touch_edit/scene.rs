//! Observe selection without copying the document or reading a password.
#[cfg(target_os = "windows")]
use glassloom::gpui::prelude::FluentBuilder;
use glassloom::{GlassFieldClipboard, GlassSecureField, GlassTextEditor, GlassTextField, gpui::*};

pub struct Notes {
    pub title: Entity<GlassTextField>,
    pub note: Entity<GlassTextEditor>,
    pub code: Entity<GlassSecureField>,
    #[allow(dead_code)]
    pub board: GlassFieldClipboard,
    pub report: bool,
    pub test_font: Option<&'static str>,
    last: String,
}

impl Notes {
    pub fn new(w: &mut Window, cx: &mut Context<Self>, study: bool) -> Self {
        let board = GlassFieldClipboard::default();
        let title = cx.new(|cx| {
            let mut field = GlassTextField::new("Trail name", w, cx);
            field.set_text("Cafe\u{301} trail", cx);
            field
        });
        let note = cx.new(|cx| {
            let mut field = GlassTextEditor::new("Route", w, cx).height(px(104.));
            field.set_text("North shore\nVisible at dawn\nReturn by noon", cx);
            field
        });
        let code = cx.new(|cx| {
            let mut field = GlassSecureField::new("Gate code", w, cx);
            if study {
                field.set_text("a🔑 b", cx);
                field = field.private_clipboard(board.clone());
            }
            field
        });
        cx.observe(&title, |_, _, cx| cx.notify()).detach();
        cx.observe(&note, |_, _, cx| cx.notify()).detach();
        cx.observe(&code, |_, _, cx| cx.notify()).detach();
        Self {
            title,
            note,
            code,
            board,
            report: study,
            test_font: None,
            last: String::new(),
        }
    }

    pub fn selection(&self, w: &Window, cx: &App) -> String {
        let (label, range) = if self.title.read(cx).focus_handle(cx).is_focused(w) {
            ("title", self.title.read(cx).selection_utf16())
        } else if self.note.read(cx).focus_handle(cx).is_focused(w) {
            ("route", self.note.read(cx).selection_utf16())
        } else if self.code.read(cx).focus_handle(cx).is_focused(w) {
            ("code", self.code.read(cx).selection_utf16())
        } else {
            return String::new();
        };
        format!("{label} {} {}", range.start, range.end)
    }
}

impl Render for Notes {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        if self.report {
            let state = self.selection(w, cx);
            if state != self.last {
                if !state.is_empty() {
                    println!("selection {state}");
                }
                self.last = state;
            }
        }
        let label = |name: &'static str, h| {
            div()
                .flex_none()
                .flex()
                .items_center()
                .h(px(h))
                .text_size(px(13.))
                .text_color(rgb(0x536250))
                .child(name)
        };
        let root = match self.test_font {
            Some(name) => div().font_family(name),
            None => div(),
        };
        #[cfg(target_os = "windows")]
        let root = root.when(self.report, |root| {
            let ime = std::env::args().any(|arg| arg == "--ime-study");
            // Windows routes key-down to the IME during a conversion.
            // Use key-up for the study so normal IME handling stays intact.
            root.capture_key_up(cx.listener(move |notes, event: &KeyUpEvent, w, cx| {
                if ime && super::ime::step(notes, &event.keystroke.key, w, cx) {
                    cx.stop_propagation();
                    return;
                }
                // Retain the same focused field and UI Automation provider
                // through each simulated display change.
                let digit = match event.keystroke.key.as_str() {
                    "f5" => "1",
                    "f6" => "2",
                    "f7" => "3",
                    "f8" => "4",
                    _ => return,
                };
                cx.stop_propagation();
                super::dpi::simulate(digit);
            }))
        });
        root.size_full()
            .bg(rgb(0xf2f4f5))
            .text_color(rgb(0x192739))
            .px(px(20.))
            .child(
                div()
                    .w(px(356.))
                    .flex()
                    .flex_col()
                    .child(
                        div()
                            .h(px(48.))
                            .flex_none()
                            .flex()
                            .items_center()
                            .text_size(px(21.))
                            .font_weight(FontWeight::SEMIBOLD)
                            .child("Trail notes"),
                    )
                    .child(label("Trail name", 24.))
                    .child(self.title.clone())
                    .child(label("Route", 32.))
                    .child(self.note.clone())
                    .child(label("Gate code", 32.))
                    .child(self.code.clone()),
            )
    }
}

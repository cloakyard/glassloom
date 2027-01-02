use glassloom::{
    GlassFieldClipboard, GlassFieldSubmit, GlassSecureField, GlassTextField,
    gpui::{
        App, Context, Entity, Focusable, Render, Window, WindowAppearance, div, prelude::*, px,
        rgb, rgba,
    },
};

pub struct Example {
    name: Entity<GlassTextField>,
    password: Entity<GlassSecureField>,
    board: Option<GlassFieldClipboard>,
    submits: usize,
    study: bool,
}

impl Example {
    pub fn new(w: &mut Window, cx: &mut Context<Self>, study: bool) -> Self {
        // The Mac probe has a private board. Linux replays run inside disposable desktops.
        #[cfg(target_os = "linux")]
        if study {
            let system = w.text_system();
            let font = system.resolve_font(&glassloom::gpui::font(".SystemUIFont"));
            if let Some(resolved) = system.get_font_for_id(font) {
                println!("fields family {}", resolved.family);
            }
        }
        let board = (study && cfg!(target_os = "macos")).then(GlassFieldClipboard::default);
        let name = cx.new(|cx| {
            let field = GlassTextField::new("Enter name", w, cx);
            if let Some(board) = &board {
                field.private_clipboard(board.clone())
            } else {
                field
            }
        });
        let password = cx.new(|cx| {
            let field = GlassSecureField::new("Enter password", w, cx);
            if let Some(board) = &board {
                field.private_clipboard(board.clone())
            } else {
                field
            }
        });
        cx.observe(&name, |_, _, cx| cx.notify()).detach();
        cx.observe(&password, |_, _, cx| cx.notify()).detach();
        cx.subscribe(&name, |s, _, _: &GlassFieldSubmit, cx| {
            s.submits += 1;
            cx.notify();
        })
        .detach();
        cx.subscribe(&password, |s, _, _: &GlassFieldSubmit, cx| {
            s.submits += 1;
            cx.notify();
        })
        .detach();
        Self {
            name,
            password,
            board,
            submits: 0,
            study,
        }
    }
    #[cfg(target_os = "macos")]
    #[allow(dead_code)]
    pub fn sample(&self, sample: &str, cx: &mut App) {
        assert!(self.study);
        self.name.update(cx, |field, cx| {
            field.set_text(sample, cx);
            field.select_all(cx);
        });
    }
    pub fn status(&self, w: &Window, cx: &App) -> String {
        assert!(self.study);
        let name = self.name.read(cx);
        let password = self.password.read(cx);
        let (focus, range) = if name.focus_handle(cx).is_focused(w) {
            ("name", name.selection_utf16())
        } else if password.focus_handle(cx).is_focused(w) {
            ("password", password.selection_utf16())
        } else {
            ("none", 0..0)
        };
        let clip = match &self.board {
            Some(board) => board.text(),
            None => cx.read_from_clipboard().and_then(|item| item.text()),
        };
        let tag = match clip.as_deref() {
            None | Some("") => "empty",
            Some("ke") => "pair",
            Some("lakeke") => "full",
            Some("lake lake") => "phrase",
            _ => "unexpected",
        };
        let plain = match name.text() {
            "" | "l" | "la" | "lak" | "lake" | "lakek" | "lakeke" | "lake " | "lake l"
            | "lake la" | "lake lak" | "lake lake" | "lake k" | "Portland" | "Williamson"
            | "Report2026" | "0123456789" | "WWWM" | "illimitable" | "Mountain View" | "AVATAR"
            | "user@example.org" | "src/main.rs" => name.text(),
            _ => "unexpected",
        };
        format!(
            "name={plain} masked={} focus={focus} selection={}+{} clip={tag} submits={}",
            password.len_utf16(),
            range.start,
            range.len(),
            self.submits
        )
    }
}

impl Render for Example {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        if self.study {
            println!("fields state {}", self.status(w, cx));
        }
        let night = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let row = |title: &'static str| {
            div()
                .w_full()
                .flex()
                .flex_col()
                .gap(px(6.))
                .child(div().h(px(16.)).child(title))
        };
        div()
            .size_full()
            .flex()
            .items_center()
            .justify_center()
            .bg(rgb(if night { 0x292929 } else { 0xf0f0f0 }))
            .text_color(rgba(if night { 0xffffffdd } else { 0x000000dd }))
            .text_size(px(13.))
            .line_height(px(16.))
            .child(
                div()
                    .w(px(304.))
                    .max_w_full()
                    .flex()
                    .flex_col()
                    .gap(px(16.))
                    .child(row("Name").child(self.name.clone()))
                    .child(row("Password").child(self.password.clone())),
            )
    }
}

//! Editable column form with a subtitle, mirrored labels and mixed text sizes.
use glassloom::{
    GlassForm, GlassLabeledContent, GlassText, GlassTextField, GlassTextStyle,
    gpui::{App, Div, Entity, Focusable, Window, WindowAppearance, div, prelude::*, px, rgb, rgba},
};

pub struct Trip {
    pub labels: [String; 4],
    pub fields: [Entity<GlassTextField>; 2],
    pub width: f32,
    pub rtl: bool,
    pub large: bool,
}

impl Trip {
    pub fn new(
        labels: [String; 4],
        rtl: bool,
        prefill: bool,
        w: &mut Window,
        cx: &mut App,
    ) -> Self {
        let fields = [("Lake", 0), ("Bay", 2)].map(|(text, i)| {
            cx.new(|cx| {
                let mut field = GlassTextField::new(labels[i].clone(), w, cx);
                if prefill {
                    field.set_text(text, cx);
                }
                field
            })
        });
        Self {
            fields,
            labels,
            width: 472.,
            rtl,
            large: false,
        }
    }

    pub fn panel(&self, w: &Window, cx: &App) -> Div {
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let scale = if self.large { 2. } else { 1. };
        let body = GlassTextStyle::BODY.scaled(scale);
        let caption = GlassTextStyle::CAPTION_1.scaled(scale);
        let title = GlassTextStyle::TITLE_1.scaled(scale);
        let stacked = self.large && self.width < 440.;
        let text = w.text_style();
        let font = w.text_system().resolve_font(&text.font());
        // Font backends report signed descent, but shaped lines use a positive depth.
        let guide = |style: GlassTextStyle| {
            let ascent = w.text_system().ascent(font, style.font_size);
            let depth = f32::from(w.text_system().descent(font, style.font_size)).abs();
            (style.line_height + ascent - px(depth)) / 2.
        };
        let field_guide = guide(GlassTextStyle::BODY) + px(4.);
        let stack = div()
            .flex()
            .flex_col()
            .gap(px(2. * scale))
            .map(|row| {
                if self.rtl != stacked {
                    row.items_start().text_left()
                } else {
                    row.items_end().text_right()
                }
            })
            .child(GlassText::new("name", self.labels[0].clone()))
            .child(
                div()
                    .max_w_full()
                    .text_color(rgba(if dark { 0xffffff8c } else { 0x0000008c }))
                    .child(GlassText::new("hint", self.labels[1].clone()).text_style(caption)),
            );
        let form = if stacked {
            GlassForm::stacked()
        } else {
            GlassForm::columns().when(self.width < 320., |form| {
                // Let a slightly wider system face use the spare space before
                // breaking the first line. Reserve 112 pt for the editor.
                let available = px(self.width - 32.);
                let name = &self.labels[0];
                let line = w.text_system().shape_line(
                    name.clone().into(),
                    body.font_size,
                    &[text.to_run(name.len())],
                    None,
                );
                let limit = (available * 0.45)
                    .max(line.width.ceil())
                    .min(available - px(120.));
                form.label_width(limit)
            })
        };
        let form = form
            .row(
                GlassLabeledContent::new(stack, self.fields[0].clone())
                    .focus_value(&self.fields[0].focus_handle(cx))
                    .first_baseline(guide(body), field_guide),
            )
            .row(
                GlassLabeledContent::new(
                    GlassText::new("destination", self.labels[2].clone()),
                    self.fields[1].clone(),
                )
                .focus_value(&self.fields[1].focus_handle(cx))
                .first_baseline(guide(body), field_guide),
            )
            .row(
                GlassLabeledContent::new(
                    GlassText::new("arrival", self.labels[3].clone()),
                    GlassText::new("time", "08:30").text_style(title),
                )
                .first_baseline(guide(body), guide(title)),
            );
        body.apply(div())
            .w(px(self.width))
            .p(px(16.))
            .bg(rgb(if dark { 0 } else { 0xffffff }))
            .text_color(rgba(if dark { 0xffffffd9 } else { 0x000000d9 }))
            .child(if self.rtl { form.mirrored() } else { form })
    }
}

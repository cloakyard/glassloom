//! Hidden layout probe. Run `cargo run -p glassloom --example typography`
//! on macOS to check desktop text and label bounds at three app text scales.
use glassloom::{
    GlassLabel, GlassLabelStyle, GlassText, GlassTextStyle as Style,
    gpui::{
        Application, Bounds, Context, Render, Window, WindowBounds, WindowOptions, div, prelude::*,
        px, size,
    },
};
use std::{cell::Cell, rc::Rc};

const ROLES: [(&str, Style); 11] = [
    ("largeTitle", Style::LARGE_TITLE),
    ("title1", Style::TITLE_1),
    ("title2", Style::TITLE_2),
    ("title3", Style::TITLE_3),
    ("headline", Style::HEADLINE),
    ("body", Style::BODY),
    ("callout", Style::CALLOUT),
    ("subheadline", Style::SUBHEADLINE),
    ("footnote", Style::FOOTNOTE),
    ("caption1", Style::CAPTION_1),
    ("caption2", Style::CAPTION_2),
];
const SAMPLE: &str = "Aperture 01 • Água";

struct Panel {
    style: Style,
    heights: Rc<Cell<Option<[f32; 6]>>>,
}

impl Render for Panel {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        let heights = self.heights.clone();
        let style = self.style;
        style
            .apply(div())
            .flex()
            .flex_col()
            .items_start()
            .child(GlassText::new("inherited", SAMPLE))
            .child(
                Style::BODY
                    .apply(div())
                    .child(GlassText::new("emphasis", SAMPLE).text_style(style.emphasized())),
            )
            .child(
                GlassLabel::new("label", SAMPLE, div())
                    .style(GlassLabelStyle::TitleOnly)
                    .text_style(style),
            )
            .child(GlassText::new("fallback", "शहर • 東京 • سماء • 👩‍💻"))
            .child(GlassText::new("pair", format!("{SAMPLE}\n{SAMPLE}")))
            .child(
                div()
                    .w(px(120.))
                    .child(GlassText::new("wrap", format!("{SAMPLE} {SAMPLE}"))),
            )
            .on_children_prepainted(move |rows, _, _| {
                heights.set(Some(std::array::from_fn(|i| rows[i].size.height.into())));
            })
    }
}

fn main() {
    #[cfg(gpui_accesskit)]
    let app = Application::with_platform(gpui_linux::current_platform(false));
    #[cfg(not(gpui_accesskit))]
    let app = Application::new();
    app.run(|cx| {
        let bounds = Bounds::centered(None, size(px(800.), px(1000.)), cx);
        let heights = Rc::new(Cell::new(None));
        let panel = cx
            .open_window(
                WindowOptions {
                    window_bounds: Some(WindowBounds::Windowed(bounds)),
                    show: false,
                    focus: false,
                    titlebar: None,
                    ..Default::default()
                },
                |_, cx| {
                    cx.new(|_| Panel {
                        style: Style::BODY,
                        heights: heights.clone(),
                    })
                },
            )
            .unwrap();
        cx.spawn(async move |cx| {
            println!("role,scale,display,font_size,inherited,emphasis,label,fallback,pair,wrap");
            for (role, base) in ROLES {
                for scale in [1., 1.25, 2.] {
                    let style = base.scaled(scale);
                    let display = panel
                        .update(cx, |view, w, cx| {
                            view.style = style;
                            cx.notify();
                            w.scale_factor()
                        })
                        .unwrap();
                    heights.set(None);
                    cx.update(|cx| {
                        cx.update_window(panel.into(), |_, w, cx| w.draw(cx).clear())
                            .unwrap()
                    })
                    .unwrap();
                    let got = heights.get().expect("missing prepaint");
                    let [text, bold, label, fallback, pair, wrap] = got;
                    let size = f32::from(style.font_size);
                    println!("{role},{scale},{display},{size},{text},{bold},{label},{fallback},{pair},{wrap}");
                    let line = f32::from(style.line_height);
                    // Adjacent edges snap to device pixels. At 2×, two
                    // 18.75 pt lines take 19 and 18.5 pt respectively.
                    let fits =
                        |height: f32, lines: f32| ((height - line * lines) * display).abs() < 1.;
                    assert!(got[..4].iter().all(|&height| fits(height, 1.)));
                    assert!(fits(pair, 2.));
                    let rows = (wrap / line).round();
                    assert!(rows >= 2. && fits(wrap, rows));
                }
            }
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}

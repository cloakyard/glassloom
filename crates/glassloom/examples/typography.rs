//! Hidden layout probe. Run `cargo run -p glassloom --example typography`
//! to check desktop text and label bounds at three app text scales.
//! Add `-- --glyphs` to inspect how the platform shapes synthetic samples.
//! Use `-- --widths` to identify the family behind the Library text advances.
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

// Use a synthetic corpus only. Report the fonts chosen by the shaper,
// including fallback runs, without recording any application text.
fn glyphs(window: &mut Window) {
    let mut style = window.text_style();
    let system = window.text_system();
    println!("script,scale,weight,width,runs,glyphs,zero_ids,other_face,emoji");
    for (script, sample) in [
        ("latin", "Água"),
        ("combining", "A\u{301}gua"),
        ("greek", "κύμα"),
        ("cyrillic", "волна"),
        ("hebrew", "גלים"),
        ("arabic", "سماء"),
        ("devanagari", "शहर"),
        ("japanese", "東京"),
        ("korean", "바다"),
        ("thai", "คลื่น"),
        ("emoji", "👩‍💻"),
        ("unassigned", "\u{378}"),
    ] {
        for scale in [1., 1.25, 2.] {
            let body = Style::BODY.scaled(scale);
            for (weight, role) in [("regular", body), ("emphasized", body.emphasized())] {
                style.font_weight = role.weight;
                let run = style.to_run(sample.len());
                let primary = system.resolve_font(&run.font);
                let line = system.shape_line(sample.into(), role.font_size, &[run], None);
                let mut count = 0;
                let mut zeros = 0;
                let mut emoji = 0;
                for glyph in line.runs.iter().flat_map(|run| run.glyphs.iter()) {
                    count += 1;
                    // GlyphId is opaque in desktop GPUI 0.2.2. Only use the
                    // pinned Debug representation in this diagnostic example.
                    zeros += usize::from(format!("{:?}", glyph.id) == "GlyphId(0)");
                    emoji += usize::from(glyph.is_emoji);
                }
                let fallback = line.runs.iter().any(|run| run.font_id != primary);
                let width = f32::from(line.width);
                println!(
                    "{script},{scale},{weight},{width},{},{count},{zeros},{fallback},{emoji}",
                    line.runs.len()
                );
            }
        }
    }
}

fn widths(window: &mut Window) {
    let style = window.text_style();
    let system = window.text_system();
    let installed = system.all_font_names();
    let default = system.resolve_font(&style.to_run(0).font);
    println!("family,size,text,same_face,runs,width");
    for family in [
        ".SystemUIFont",
        "DejaVu Sans",
        "Nimbus Sans",
        "Noto Sans",
        "Ubuntu",
    ] {
        if family != ".SystemUIFont" && !installed.iter().any(|name| name == family) {
            continue;
        }
        for (size, sample) in [
            (13., "1 place"),
            (13., "4 places"),
            (20., "Selected: Lake"),
            (20., "Selected: Lagoon"),
            (20., "Selected: Larch"),
            (20., "Selected: Pine"),
            (20., "Selected: No selection"),
        ] {
            let mut run = style.to_run(sample.len());
            run.font.family = family.into();
            let line = system.shape_line(sample.into(), px(size), &[run], None);
            let same_face = line.runs.iter().all(|run| run.font_id == default);
            println!(
                "{family},{size},{sample},{same_face},{},{}",
                line.runs.len(),
                f32::from(line.width)
            );
        }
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
        let state = heights.clone();
        let opened = cx.open_window(
            WindowOptions {
                window_bounds: Some(WindowBounds::Windowed(bounds)),
                show: false,
                focus: false,
                titlebar: None,
                ..Default::default()
            },
            move |_, cx| {
                cx.new(|_| Panel {
                    style: Style::BODY,
                    heights: state,
                })
            },
        );
        cx.spawn(async move |cx| {
            #[cfg(gpui_accesskit)]
            let panel = opened.await.unwrap();
            #[cfg(not(gpui_accesskit))]
            let panel = opened.unwrap();
            let mode = std::env::args().nth(1);
            if mode.as_deref() == Some("--widths") {
                panel.update(cx, |_, w, _| widths(w)).unwrap();
            } else if mode.as_deref() == Some("--glyphs") {
                panel.update(cx, |_, w, _| glyphs(w)).unwrap();
            } else {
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
                        cx.update_window(panel.into(), |_, w, cx| {
                            #[cfg(gpui_accesskit)]
                            w.draw(cx).clear(cx);
                            #[cfg(not(gpui_accesskit))]
                            w.draw(cx).clear();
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
            }
            #[cfg(gpui_accesskit)]
            cx.update(|cx| cx.quit());
            #[cfg(not(gpui_accesskit))]
            cx.update(|cx| cx.quit()).unwrap();
        })
        .detach();
    });
}

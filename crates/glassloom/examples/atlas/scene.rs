#[path = "../quill/report.rs"]
mod report;
use glassloom::{
    GlassArrangementView, GlassButton, GlassButtonSize, GlassCanvas, GlassColor,
    GlassFieldClipboard, GlassGradient, GlassPath, GlassSurface, GlassTab,
    GlassTabAccessoryPlacement, GlassTabMotion, GlassTabSection, GlassTabView, GlassTextEditor,
    GlassTextEditorMetrics, GlassTextInputBorderShape, GlassWindow,
    gpui::{
        App, Axis, Bounds, Context, Div, Entity, FillRule, Focusable, FontWeight, Render, Window,
        WindowAppearance, WindowBounds, WindowOptions, div, point, prelude::*, px, rgb, size,
    },
};

const NOTE: &str = include_str!("../quill/note.txt");
const STOPS: [&str; 3] = ["North pier", "Blue cove", "South steps"];
const TABS: [&str; 4] = ["Notes", "Route", "Weather", "Tides"];

#[derive(Clone, Copy, Default)]
struct Options {
    padded: bool,
    mini: bool,
    swap: bool,
    hide: bool,
    slim: bool,
    overlay: bool,
    flip: bool,
    frost: bool,
    proposal: u8,
}

pub struct Atlas {
    study: bool,
    changes: usize,
    note: Entity<GlassTextEditor>,
    selected: usize,
    stop: usize,
    motion: GlassTabMotion,
    options: Options,
}

fn centered() -> Div {
    div().flex().items_center().justify_center()
}

// Draw the same coast at the actual pane size.
fn coast(page: usize, stop: usize) -> impl IntoElement {
    let palette = [
        (0x12605e, 0x8ddab5),
        (0x166691, 0x95dbea),
        (0x8d3b48, 0xffba84),
        (0x353875, 0xa1b5ff),
    ];
    let (deep, light) = palette[page];
    let sky = GlassGradient::linear(
        point(0., 0.),
        point(0.9, 1.),
        [(0., GlassColor::rgb(deep)), (1., GlassColor::rgb(light))],
    );
    let sea = GlassCanvas::new(move |draw, s| {
        let p = |x, y| point(s.width * x, s.height * y);
        for (j, ink) in [0x82dacf, 0x308f9e, 0x155e78, 0x143e5b]
            .into_iter()
            .enumerate()
        {
            let base = 0.55 + j as f32 * 0.113 - stop as f32 * 0.032;
            let rise = if j % 2 == 0 { 0.27 } else { -0.18 };
            let mut path = GlassPath::new();
            path.move_to(p(0., base));
            path.cubic_to(p(0.21, base + rise), p(0.3, base - rise), p(0.54, base));
            path.cubic_to(p(0.72, base + rise), p(0.84, base - rise), p(1., base));
            path.line_to(p(1., 1.));
            path.line_to(p(0., 1.));
            path.close();
            draw.fill(&path, rgb(ink), FillRule::NonZero);
        }
    });
    div()
        .relative()
        .size_full()
        .overflow_hidden()
        .child(sky)
        .child(
            div()
                .absolute()
                .right(px(34.))
                .top(px(22.))
                .size(px(60.))
                .rounded_full()
                .bg(rgb(0xffe7a9)),
        )
        .child(div().absolute().inset_0().child(sea))
        .child(
            div()
                .absolute()
                .left(px(22.))
                .top(px(18.))
                .text_color(rgb(0xffffff))
                .child(format!("{}   /   0{}", TABS[page], stop + 1))
                .child(
                    div()
                        .mt(px(4.))
                        .text_size(px(27.))
                        .font_weight(FontWeight::SEMIBOLD)
                        .child(STOPS[stop]),
                ),
        )
}

fn destination(
    page: usize,
    stop: usize,
    opts: Options,
    plate: (GlassSurface, glassloom::gpui::Rgba),
) -> impl IntoElement {
    if opts.proposal > 0 {
        // The native proposal is 310 × 240 in both size classes.
        let label = |text: &'static str| centered().size_full().child(text);
        let layout = GlassArrangementView::new(label("Primary"), label("Companion"))
            .minimum_sizes(size(px(0.), px(0.)), size(px(0.), px(0.)))
            .secondary_fraction(0.5)
            .axis(if opts.proposal == 3 {
                Axis::Vertical
            } else {
                Axis::Horizontal
            })
            .compact(opts.proposal == 1)
            .right_to_left(opts.flip);
        return centered().size_full().child(
            div()
                .w(px(310.))
                .h(px(240.))
                .bg(rgb(0xffffff))
                .child(layout),
        );
    }
    let data = match page {
        1 => [
            ("First leg", "2.4 km"),
            ("Second leg", "1.6 km"),
            ("Return", "4.0 km"),
        ],
        2 => [
            ("Light wind", "18 °C"),
            ("Clear sky", "21 °C"),
            ("Low cloud", "16 °C"),
        ],
        _ => [
            ("High water", "3.1 m"),
            ("Falling", "2.2 m"),
            ("Low water", "0.8 m"),
        ],
    };
    let info = centered()
        .relative()
        .size_full()
        .flex_col()
        .text_color(plate.1)
        .child(plate.0)
        .child(data[stop].0)
        .child(
            div()
                .text_size(px(24.))
                .font_weight(FontWeight::SEMIBOLD)
                .child(data[stop].1),
        );
    let layout = GlassArrangementView::new(coast(page, stop), info)
        .minimum_sizes(size(px(300.), px(158.)), size(px(160.), px(92.)))
        .gap(px(12.))
        .secondary_fraction(0.32)
        .right_to_left(opts.flip)
        .overlay(opts.overlay);
    centered().size_full().child(
        div()
            .w(px(if opts.slim { 316. } else { 656. }))
            .h_full()
            .child(layout),
    )
}

impl Atlas {
    pub fn new(w: &mut Window, cx: &mut Context<Self>) -> Self {
        let note = cx.new(|cx| {
            let mut note = GlassTextEditor::new("Journal", w, cx)
                .height(px(216.))
                .metrics(GlassTextEditorMetrics::desktop())
                .border_shape(GlassTextInputBorderShape::Rectangle)
                .private_clipboard(GlassFieldClipboard::default());
            note.set_text(NOTE, cx);
            note.select_utf16(0..0, cx);
            note
        });
        cx.observe(&note, |_, _, cx| cx.notify()).detach();
        let handle = note.focus_handle(cx);
        #[cfg(gpui_accesskit)]
        w.focus(&handle, cx);
        #[cfg(not(gpui_accesskit))]
        w.focus(&handle);
        Self {
            study: study(),
            changes: 0,
            note,
            selected: 0,
            stop: 0,
            motion: std::env::args_os()
                .skip(1)
                .find_map(|flag| match flag.to_str()? {
                    "--atlas-study" if study() => Some(GlassTabMotion::Touch),
                    "--touch-motion" => Some(GlassTabMotion::Touch),
                    "--pointer-motion" => Some(GlassTabMotion::Pointer),
                    _ => None,
                })
                .unwrap_or_default(),
            options: Options::default(),
        }
    }
    pub fn snapshot(&self) -> serde_json::Value {
        let o = self.options;
        serde_json::json!({
            "key": self.selected, "changes": self.changes, "stop": self.stop,
            "mini": o.mini, "swap": o.swap, "hide": o.hide,
            "slim": o.slim, "overlay": o.overlay, "flip": o.flip, "frost": o.frost,
            "proposal": o.proposal,
        })
    }
    fn change(&mut self, i: usize, value: bool, w: &mut Window, cx: &mut Context<Self>) {
        let o = &mut self.options;
        match i {
            0 => {
                o.padded = value;
                self.note.update(cx, |note, cx| {
                    note.set_metrics((!value).then(GlassTextEditorMetrics::desktop), cx);
                });
                if self.selected == 0 {
                    let handle = self.note.focus_handle(cx);
                    #[cfg(gpui_accesskit)]
                    w.focus(&handle, cx);
                    #[cfg(not(gpui_accesskit))]
                    w.focus(&handle);
                }
            }
            1 => o.mini = value,
            2 => o.swap = value,
            3 => o.hide = value,
            4 => o.slim = value,
            5 => o.overlay = value,
            6 => o.flip = value,
            _ => o.frost = value,
        }
        cx.notify();
    }
}

impl Render for Atlas {
    fn render(&mut self, w: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let o = self.options;
        let dark = matches!(
            w.appearance(),
            WindowAppearance::Dark | WindowAppearance::VibrantDark
        );
        let sky = if dark {
            [0x074844, 0x16283f, 0x382639, 0x672e28]
        } else {
            [0x89d7c7, 0xdae4fa, 0xefd9c7, 0xffbb8e]
        };
        let stop = self.stop;
        let strength = if o.frost { 1. } else { 0. };
        let plate = GlassSurface::at_strength(strength, px(14.)).with_adaptive_foreground(w);
        let note = self.note.read(cx);
        if self.study {
            println!("atlas state {}", self.snapshot());
        } else {
            report::report(note);
        }
        let r = note.selection_utf16();
        let status = format!(
            "{} words     ·     Selection {}–{}",
            note.text().split_whitespace().count(),
            r.start,
            r.end
        );
        let editor = self.note.clone();
        let journal = GlassTabSection::new("Logbook")
            .tab(GlassTab::new(0usize, TABS[0], move || {
                centered()
                    .w_full()
                    .h(px(256.))
                    .child(div().w(px(592.)).h(px(216.)).child(editor))
            }))
            .tab(GlassTab::new(1, TABS[1], move || {
                destination(1, stop, o, plate)
            }))
            .order(if o.swap { &[1, 0] } else { &[0, 1] });
        let forecast = GlassTabSection::new("Forecast")
            .tab(GlassTab::new(2, TABS[2], move || {
                destination(2, stop, o, plate)
            }))
            .tab(GlassTab::new(3, TABS[3], move || {
                destination(3, stop, o, plate)
            }))
            .visible(!o.hide);
        let weak = cx.weak_entity();
        let owner = weak.clone();
        let tabs = GlassTabView::new("atlas-tabs", self.selected, move |key, _, cx| {
            let _ = owner.update(cx, |v, cx| {
                v.selected = key;
                v.changes += 1;
                cx.notify();
            });
        })
        .section(journal)
        .section(forecast)
        .tab_motion(self.motion)
        .strength(strength)
        .minimized(o.mini)
        .bottom_accessory(move |placement| {
            let inline = placement == GlassTabAccessoryPlacement::Inline;
            let button = GlassButton::new("next-stop", "Next stop", move |_, cx| {
                let _ = weak.update(cx, |v, cx| {
                    v.stop = (v.stop + 1) % STOPS.len();
                    cx.notify();
                });
            })
            .on_shared_surface(size(px(94.), px(28.)));
            let row = centered().size_full().text_size(px(13.));
            if inline {
                row.child(format!("{}/3", stop + 1)).child(button)
            } else {
                row.child(
                    centered()
                        .w(px(234.))
                        .child(format!("0{}    {}", stop + 1, STOPS[stop])),
                )
                .child(button)
                .child(centered().w(px(234.)).child("Coastal walk     ·     4 km"))
            }
        });
        let mut actions = centered().absolute().top(px(46.)).w_full().h(px(48.));
        for (i, (label, value)) in [
            ("Padded", o.padded),
            ("Mini", o.mini),
            ("Swap", o.swap),
            ("Hide", o.hide),
            ("Slim", o.slim),
            ("Overlay", o.overlay),
            ("Flip", o.flip),
            ("Frost", o.frost),
        ]
        .into_iter()
        .enumerate()
        {
            let weak = cx.weak_entity();
            actions = actions.child(
                centered().w(px(80.)).child(
                    GlassButton::toggle(label, label, value, move |value, w, cx| {
                        let _ = weak.update(cx, |v, cx| v.change(i, value, w, cx));
                    })
                    .control_size(GlassButtonSize::Small)
                    .strength(strength),
                ),
            );
        }
        div()
            .relative()
            .size_full()
            .text_size(px(14.))
            .text_color(rgb(0x153349))
            .bg(rgb(if dark { 0x0e1a27 } else { 0xf2f4f5 }))
            .when(self.study, |view| {
                view.on_key_down(cx.listener(
                    |this, event: &glassloom::gpui::KeyDownEvent, _, cx| {
                        this.options.proposal = match event.keystroke.key.as_str() {
                            "f2" => 1,
                            "f3" => 2,
                            "f4" => 3,
                            "f5" => 0,
                            _ => return,
                        };
                        cx.notify();
                    },
                ))
            })
            .on_key_down(GlassButton::handle_tab)
            .child(
                div()
                    .absolute()
                    .top(px(46.))
                    .bottom_0()
                    .w_full()
                    .child(GlassGradient::linear(
                        point(0., 0.28),
                        point(1., 0.69),
                        [
                            (0., GlassColor::rgb(sky[0])),
                            (0.43, GlassColor::rgb(sky[1])),
                            (0.70, GlassColor::rgb(sky[2])),
                            (1., GlassColor::rgb(sky[3])),
                        ],
                    )),
            )
            .child(
                centered()
                    .w_full()
                    .h(px(46.))
                    .when(dark, |title| title.text_color(rgb(0xe8f1fa)))
                    .justify_between()
                    .px(px(26.))
                    .child(
                        div()
                            .text_size(px(18.))
                            .font_weight(FontWeight::SEMIBOLD)
                            .child("Atlas   /   Coastal walk"),
                    )
                    .child(status),
            )
            .child(actions)
            .child(
                div()
                    .absolute()
                    .top(px(100.))
                    .left(px(24.))
                    .right(px(24.))
                    .bottom(px(16.))
                    .child(tabs),
            )
    }
}

fn study() -> bool {
    std::env::var_os("GLASS_TRACE_FIXTURE").is_some()
        && std::env::args().any(|arg| arg == "--atlas-study")
}

pub fn install(cx: &mut App, configure: fn(&Window)) {
    let extent = size(px(704.), px(512.));
    GlassWindow::new(
        move |cx| WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, extent, cx))),
            titlebar: if study() {
                None
            } else {
                WindowOptions::default().titlebar
            },
            window_min_size: Some(extent),
            app_id: Some("com.cloakyard.glassloom.Atlas".into()),
            ..Default::default()
        },
        move |w, cx| {
            configure(w);
            w.set_window_title("Atlas");
            cx.new(|cx| Atlas::new(w, cx))
        },
    )
    .show(cx);
    cx.activate(true);
}

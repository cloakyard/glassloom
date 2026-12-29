use glassloom::{
    GlassImage, GlassSegmentedPicker, GlassShareItem, GlassShareLink, GlassSharePreview,
    GlassShareResult, GlassWindow,
    gpui::{
        App, Bounds, Context, FontWeight, KeyDownEvent, Render, Task, Window, WindowBounds,
        WindowOptions, div, prelude::*, px, rgb, size,
    },
};
use std::{cell::Cell, io::Write, path::PathBuf, rc::Rc};

const MESSAGE: &str = "Meet at the jetty at 7 • bring tea & a map.";
const ADDRESS: &str = "https://example.org/trails?bay=west&stop=jetty#sunset";

// Generate both sizes locally. No network or platform image loader is needed.
fn coast(icon: bool, cx: &mut App) -> GlassImage {
    let (width, height) = if icon { (96, 96) } else { (1168, 524) };
    let mut pixels = Vec::with_capacity((width * height * 4) as usize);
    for y in 0..height {
        for x in 0..width {
            let u = x as f32 / width as f32;
            let v = y as f32 / height as f32;
            let dx = (u - 0.53) * width as f32 / height as f32;
            let waves = (u * 47. + v * 12.).sin() * 0.012;
            let color: u32 = if v > 0.87 - (u - 0.42) * 0.48 + waves {
                0x123851
            } else if v > 0.78 + (u - 0.1) * 0.54 + waves {
                0x125463
            } else if v > 0.60 {
                if (y / 4) % 5 == 0 && dx.abs() < 0.15 + (y as f32 * 6.1).sin() * 0.085 {
                    0xffcf88
                } else if v > 0.76 + waves {
                    0x179398
                } else {
                    0x39b5b3
                }
            } else if v > 0.51 - (u - 0.52).abs() * 0.62 + (u * 17.).sin() * 0.07 + waves {
                0x396985
            } else if dx * dx + (v - 0.385).powi(2) < 0.023 {
                0xfff3c0
            } else if v > 0.33 + (u * 13.).sin() * 0.12 + waves {
                0xc47b70
            } else if v > 0.18 + u * 0.1 {
                0xffb27d
            } else {
                0xfa906c
            };
            pixels.extend_from_slice(&(color << 8 | 255).to_be_bytes());
        }
    }
    GlassImage::from_rgba8(width, height, 2., pixels, cx).unwrap()
}

struct Postcard {
    items: [GlassShareItem; 4],
    artwork: GlassImage,
    mode: usize,
    link: GlassShareLink,
    last: Rc<Cell<Option<GlassShareResult>>>,
    report: Option<PathBuf>,
}

impl Postcard {
    fn new(w: &mut Window, cx: &mut App, report: Option<PathBuf>) -> Self {
        let artwork = coast(false, cx);
        let icon = coast(true, cx);
        let link = GlassShareLink::new(cx);
        #[cfg(gpui_accesskit)]
        w.focus(link.focus_handle(), cx);
        #[cfg(not(gpui_accesskit))]
        w.focus(link.focus_handle());
        let items = [
            GlassShareItem::url(ADDRESS)
                .unwrap()
                .preview(GlassSharePreview::new("Evening on the bay").image(artwork.clone())),
            GlassShareItem::text(MESSAGE)
                .unwrap()
                // The compact preview must prefer the icon even if the
                // landscape was provided last.
                .preview(
                    GlassSharePreview::new("West jetty")
                        .icon(icon)
                        .image(artwork.clone()),
                ),
            GlassShareItem::text(MESSAGE).unwrap(),
            GlassShareItem::url(ADDRESS).unwrap(),
        ];
        Self {
            items,
            artwork,
            mode: 0,
            link,
            last: Rc::default(),
            report,
        }
    }

    fn select(&mut self, index: usize, cx: &mut Context<Self>) {
        if self.link.is_presented() || self.link.is_busy() {
            return;
        }
        self.mode = index;
        self.last.set(None);
        cx.notify();
    }

    fn key(&mut self, e: &KeyDownEvent, _: &mut Window, cx: &mut Context<Self>) {
        if e.keystroke.modifiers == Default::default()
            && let Some(i) = ["p", "i", "t", "l"]
                .iter()
                .position(|&k| k == e.keystroke.key)
        {
            self.select(i, cx);
        }
    }

    fn action(&self) -> GlassShareLink {
        let last = self.last.clone();
        let mode = self.mode;
        let item = self.items[mode].clone();
        let report = self.report.clone();
        let mut link = self.link.clone();
        // Only the replay harness installs a destination. The interactive
        // example always uses GlassShareLink's platform implementation.
        if report.is_some() {
            let expected = item.value().to_owned();
            link = link.destination("Choose…", move |selection, _, _| {
                assert_eq!(selection.value(), expected);
                Task::ready(match mode {
                    0 => GlassShareResult::Cancelled,
                    1 => GlassShareResult::Failed,
                    _ => GlassShareResult::HandedOff,
                })
            });
        }
        link.on_finish(move |outcome, w, cx| {
            last.set(Some(outcome));
            // Observe real system handoffs without installing the test
            // destination or logging the contents of a reviewed item.
            if report.is_none() && std::env::var_os("GLASS_POSTCARD_TRACE").is_some() {
                println!("postcard {mode} {outcome:?}");
            }
            if let Some(path) = report.clone() {
                let expected = item.value().to_owned();
                // Wayland announces the new clipboard offer asynchronously.
                w.spawn(cx, async move |cx| {
                    cx.background_executor()
                        .timer(std::time::Duration::from_millis(100))
                        .await;
                    cx.update(|_, cx| {
                        let copied = if outcome == GlassShareResult::Copied {
                            let text = cx.read_from_clipboard().and_then(|c| c.text()).unwrap();
                            assert_eq!(text, expected);
                            text
                        } else {
                            String::new()
                        };
                        let mut file = std::fs::OpenOptions::new()
                            .create(true)
                            .append(true)
                            .open(path)
                            .unwrap();
                        writeln!(file, "{mode}\t{outcome:?}\t{copied}").unwrap();
                    })
                    .unwrap();
                })
                .detach();
            }
            w.refresh();
        })
    }
}

impl Render for Postcard {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let view = cx.weak_entity();
        let picker = GlassSegmentedPicker::new(
            "kind",
            "Preview",
            ["Photo", "Icon", "Text", "Link"],
            self.mode,
            move |index, _, cx| {
                let _ = view.update(cx, |this, cx| this.select(index, cx));
            },
        );
        let (message, color) = match self.last.get() {
            Some(GlassShareResult::Cancelled) => ("Cancelled", 0x72532c),
            Some(GlassShareResult::Copied) => ("Copied", 0x05715f),
            Some(GlassShareResult::HandedOff) => ("Handed off", 0x2550ae),
            Some(_) => ("Try again", 0xaf3827),
            None => ("Ready", 0x526474),
        };
        let item = self.items[self.mode].clone();
        div()
            .relative()
            .size_full()
            .bg(rgb(0xf2f4f5))
            .text_color(rgb(0x13324a))
            .text_size(px(14.))
            .on_key_down(cx.listener(Self::key))
            .child(
                div()
                    .absolute()
                    .inset_0()
                    .px(px(28.))
                    .flex()
                    .flex_col()
                    .child(
                        div()
                            .flex()
                            .items_center()
                            .justify_between()
                            .h(px(76.))
                            .w_full()
                            .child(
                                div()
                                    .text_size(px(24.))
                                    .font_weight(FontWeight::SEMIBOLD)
                                    .child("Postcard"),
                            )
                            .child(
                                self.action()
                                    .button("post", "Share", item.clone())
                                    .prominent(true),
                            ),
                    )
                    .child(
                        div()
                            .h(px(262.))
                            .w_full()
                            .rounded(px(20.))
                            .overflow_hidden()
                            .child(self.artwork.clone().resizable().scaled_to_fill().clipped()),
                    )
                    .child(
                        div()
                            .w_full()
                            .h(px(76.))
                            .flex()
                            .items_center()
                            .justify_between()
                            .child(
                                div()
                                    .flex_1()
                                    .min_w_0()
                                    .mr(px(16.))
                                    .flex()
                                    .flex_col()
                                    .gap(px(4.))
                                    .child(
                                        div()
                                            .font_weight(FontWeight::SEMIBOLD)
                                            .text_size(px(18.))
                                            .child(item.title().to_owned()),
                                    )
                                    .child(
                                        div()
                                            .truncate()
                                            .text_color(rgb(0x526474))
                                            .child(item.value().to_owned()),
                                    ),
                            )
                            .child(
                                div()
                                    .rounded(px(14.))
                                    .px(px(13.))
                                    .py(px(6.))
                                    .bg(rgb(color))
                                    .text_color(rgb(0xffffff))
                                    .child(message),
                            ),
                    )
                    .child(div().w_full().flex().justify_center().child(picker)),
            )
            .child(self.link.overlay("review"))
    }
}

pub fn install(cx: &mut App, configure: fn(&Window), report: Option<PathBuf>) {
    let extent = size(px(640.), px(480.));
    GlassWindow::new(
        move |cx| WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, extent, cx))),
            window_min_size: Some(extent),
            app_id: Some("com.cloakyard.glassloom.Postcard".into()),
            ..Default::default()
        },
        move |w, cx| {
            configure(w);
            w.set_window_title("Postcard");
            cx.new(|cx| Postcard::new(w, cx, report.clone()))
        },
    )
    .show(cx);
    cx.activate(true);
}

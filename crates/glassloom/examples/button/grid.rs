//! Two labels at each control size, in row-major tab order.
use glassloom::{
    GlassButton, GlassButtonSize, GlassButtonStyle, GlassLabel, GlassLabelStyle, GlassLink,
    gpui::{
        Context, FocusHandle, KeyDownEvent, MouseButton, Render, Window, div, prelude::*, px, rgb,
    },
};

#[derive(Clone, Copy, PartialEq)]
pub enum Layout {
    All,
    Disabled,
    Removed,
    Pair,
    Wrap,
    Host,
    Empty,
}

impl Layout {
    fn hidden(self, index: usize) -> bool {
        match self {
            Self::All | Self::Disabled => false,
            Self::Removed => index == 4,
            Self::Pair | Self::Host => matches!(index, 4 | 5),
            Self::Wrap => matches!(index, 8 | 9 | 0),
            Self::Empty => true,
        }
    }
}

pub struct ButtonGrid {
    pub stops: [FocusHandle; 10],
    pub actions: i32,
    pub backdrop: u32,
    disable_all: bool,
    prominent: bool,
    variants: bool,
    links: bool,
    #[cfg(target_os = "macos")]
    help_book: Option<glassloom::gpui::SharedString>,
    detail: Option<usize>,
    scroll_offset: Option<usize>,
    pub on_scroll_render: Option<fn(usize)>,
    photos: Vec<std::sync::Arc<glassloom::gpui::RenderImage>>,
    container: FocusHandle,
    layout: Layout,
}

impl ButtonGrid {
    pub fn new(cx: &mut Context<Self>) -> Self {
        Self {
            stops: std::array::from_fn(|_| cx.focus_handle()),
            actions: 0,
            backdrop: 0x388fa3,
            disable_all: false,
            links: std::env::var("GLASS_BUTTON_LINKS").as_deref() == Ok("1")
                || std::env::args_os().any(|arg| arg == "--links"),
            variants: std::env::var("GLASS_BUTTON_VARIANTS").as_deref() == Ok("1")
                || std::env::args_os().any(|arg| arg == "--variants"),
            #[cfg(target_os = "macos")]
            help_book: std::env::args_os()
                .skip_while(|arg| arg != "--help-book")
                .nth(1)
                .and_then(|s| s.into_string().ok())
                .map(Into::into),
            prominent: std::env::var("GLASS_BUTTON_PROMINENT").as_deref() == Ok("1")
                || std::env::args_os().any(|arg| arg == "--prominent"),
            detail: None,
            scroll_offset: None,
            on_scroll_render: None,
            photos: Vec::new(),
            container: cx.focus_handle().tab_stop(false),
            layout: Layout::All,
        }
    }

    pub fn initial_focus(&self, window: &mut Window, cx: &mut glassloom::gpui::App) {
        if self.variants || self.links {
            #[cfg(gpui_accesskit)]
            window.focus(&self.container, cx);
            #[cfg(not(gpui_accesskit))]
            {
                window.focus(&self.container);
                if !self.links {
                    GlassButton::focus_for_navigation(&self.stops[0], window, cx);
                }
            }
        } else {
            GlassButton::focus_for_navigation(&self.stops[0], window, cx);
        }
    }

    pub fn scroll_photo(&mut self, photo: usize, offset: usize, cx: &mut Context<Self>) {
        self.scroll_offset = Some(offset);
        self.set_detail(photo * 10 + 5, cx);
    }

    #[cfg(gpui_accesskit)]
    fn start_scroll(photo: usize, cx: &mut Context<Self>) {
        // The compositor sampler runs independently of these updates.
        cx.spawn(async move |grid, cx| {
            use std::time::{Duration, Instant};
            let start = Instant::now();
            for (step, offset) in (1..=48).chain((0..48).rev()).enumerate() {
                let delay = if step == 48 { 120 } else { 32 };
                cx.background_executor()
                    .timer(Duration::from_millis(delay))
                    .await;
                if grid
                    .update(cx, |view, cx| {
                        println!("scroll {} {}", offset, start.elapsed().as_micros());
                        view.scroll_photo(photo, offset, cx);
                    })
                    .is_err()
                {
                    break;
                }
            }
        })
        .detach();
    }

    pub fn set_detail(&mut self, sample: usize, cx: &mut Context<Self>) {
        use glassloom::gpui::{Image, ImageFormat};
        if self.photos.is_empty() {
            let root =
                std::env::var("GLASS_BUTTON_ART").unwrap_or_else(|_| "reference/groups".into());
            for name in [
                "coffee",
                "rocket",
                "chelsea",
                "astronaut",
                "camera",
                "brick",
                "stripes",
            ] {
                let png = std::fs::read(format!("{root}/{name}.png")).unwrap();
                self.photos.push(
                    Image::from_bytes(ImageFormat::Png, png)
                        .to_image_data(cx.svg_renderer())
                        .unwrap(),
                );
            }
        }
        self.detail = Some(sample);
        self.disable_all = sample % 10 >= 5;
        cx.notify();
    }

    pub fn set_tone(&mut self, sample: usize, cx: &mut Context<Self>) {
        if self.links {
            println!("link sample {}", sample + 1);
        }
        self.backdrop = [0x388fa3, 0x252830, 0xeee7d6, 0xa3617a][sample / 2];
        self.disable_all = sample % 2 == 1;
        cx.notify();
    }

    pub fn set_layout(&mut self, layout: Layout, window: &mut Window, cx: &mut Context<Self>) {
        let removed =
            self.stops.iter().enumerate().filter_map(|(i, stop)| {
                (layout.hidden(i) && !self.layout.hidden(i)).then_some(stop)
            });
        GlassButton::prepare_removals(removed, &self.container, window);
        self.layout = layout;
        if layout == Layout::Host {
            GlassButton::focus_for_navigation(&self.stops[2], window, cx);
        }
        cx.notify();
    }
}

impl Render for ButtonGrid {
    fn render(&mut self, window: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        if let (Some(report), Some(offset)) = (self.on_scroll_render, self.scroll_offset) {
            report(offset);
        }
        let mut root = div()
            .track_focus(&self.container)
            // This container receives keys only. Clicking the backdrop must
            // leave the previous button focused, even when a slot is empty.
            .on_mouse_down(MouseButton::Left, |_, window, _| window.prevent_default())
            .relative()
            .size_full()
            .bg(rgb(self.backdrop))
            .on_key_down(GlassButton::handle_tab)
            .on_key_down(cx.listener(|view, event: &KeyDownEvent, window, cx| {
                if event.keystroke.modifiers == Default::default() {
                    #[cfg(gpui_accesskit)]
                    if std::env::var("GLASS_BUTTON_SCROLL").as_deref() == Ok("1") {
                        let photo =
                            if std::env::var("GLASS_BUTTON_PATTERN").as_deref() == Ok("stripes") {
                                6
                            } else {
                                3
                            };
                        match event.keystroke.key.as_str() {
                            "s" => {
                                window.focus(&view.container, cx);
                                view.scroll_photo(photo, 0, cx);
                                return;
                            }
                            "m" if view.scroll_offset == Some(0) => {
                                Self::start_scroll(photo, cx);
                                return;
                            }
                            _ => {}
                        }
                    }
                    #[cfg(gpui_accesskit)]
                    if event.keystroke.key == "n"
                        && std::env::var("GLASS_BUTTON_DETAIL").as_deref() == Ok("1")
                    {
                        window.focus(&view.container, cx);
                        view.set_detail(view.detail.map_or(0, |i| (i + 1) % 30), cx);
                        return;
                    }
                    #[cfg(gpui_accesskit)]
                    if let Ok(sample @ 1..=8) = event.keystroke.key.parse::<usize>() {
                        // Preserve focus across an enabled route change
                        // so the next Space tests the same physical stop.
                        if !view.links || sample % 2 == 0 {
                            window.focus(&view.container, cx);
                        }
                        view.set_tone(sample - 1, cx);
                        return;
                    }
                    #[cfg(not(gpui_accesskit))]
                    if view.links
                        && let Ok(sample @ 1..=8) = event.keystroke.key.parse::<usize>()
                    {
                        view.set_tone(sample - 1, cx);
                        return;
                    }
                    let layout = match event.keystroke.key.as_str() {
                        "d" => Layout::Disabled,
                        "r" => Layout::Removed,
                        "e" => Layout::All,
                        "p" => Layout::Pair,
                        "w" => Layout::Wrap,
                        "h" => Layout::Host,
                        "x" => Layout::Empty,
                        _ => return,
                    };
                    view.set_layout(layout, window, cx);
                }
            }));
        if let Some(sample) = self.detail {
            use glassloom::gpui::{Bounds, canvas, point, size};
            let offset = [0., 17., 43., 17., 0.][sample % 5];
            let offset = self.scroll_offset.map_or(offset, |x| x as f32);
            if sample < 20 || self.scroll_offset.is_some() {
                let origin = if sample < 20 {
                    point(px(-80.), px(-30.))
                } else {
                    point(px(0.), px(0.))
                };
                let image = self.photos[sample / 10].clone();
                let dims = image.size(0);
                root = root.child(
                    canvas(
                        |_, _, _| (),
                        move |b, _, w, _| {
                            let bounds = Bounds::new(
                                b.origin + origin - point(px(offset), px(0.)),
                                size(px(dims.width.0 as f32), px(dims.height.0 as f32)),
                            );
                            #[cfg(gpui_accesskit)]
                            w.paint_image(bounds, bounds, Default::default(), image, 0, false)
                                .unwrap();
                            #[cfg(not(gpui_accesskit))]
                            w.paint_image(bounds, Default::default(), image, 0, false)
                                .unwrap();
                        },
                    )
                    .absolute()
                    .inset_0()
                    .size_full(),
                );
            } else {
                for i in 0..21 {
                    root = root.child(
                        div()
                            .absolute()
                            .left(px((i * 21) as f32 - offset))
                            .w(px((1 << (i % 3)) as f32))
                            .h_full()
                            .bg(rgb(if i % 2 == 0 { 0xffffff } else { 0 })),
                    );
                }
            }
        }
        #[cfg(gpui_accesskit)]
        {
            let status = format!("Actions {}", self.actions);
            root = root.child(
                div()
                    .id("status")
                    .role(glassloom::gpui::Role::Label)
                    .aria_value(status.clone())
                    .text_size(px(10.))
                    .child(status),
            );
        }
        if self.links {
            use glassloom::gpui::WindowAppearance;
            const FIRST: &str = "https://example.invalid/notes";
            const SECOND: &str = "https://example.invalid/second?view=map#top";
            let dark = matches!(
                window.appearance(),
                WindowAppearance::Dark | WindowAppearance::VibrantDark
            );
            let row = |y: f32| {
                div()
                    .absolute()
                    .flex()
                    .items_center()
                    .justify_center()
                    .top(px(y - 25.))
                    .w_full()
                    .h(px(50.))
            };
            #[cfg(target_os = "macos")]
            if let Some(book) = &self.help_book {
                use glassloom::GlassHelpLink;
                // Number keys change or disable the first topic during a press.
                let first = match self.backdrop {
                    0xa3617a => ("session", None),
                    0x252830 => ("arrival", Some(book.clone())),
                    _ => ("arrival", None),
                };
                root = root.bg(rgb(if dark { 0x1f2126 } else { 0xf5f5f7 }));
                for (i, (id, label, (anchor, name))) in [
                    ("arrival", "Arrival help", first),
                    ("session", "Session help", ("session", Some(book.clone()))),
                    ("hidden", "Hidden help", ("index", None)),
                ]
                .into_iter()
                .enumerate()
                {
                    let button = GlassHelpLink::anchor(id, label, anchor, name)
                        .expect("valid Help Book name and topic")
                        .track_focus(&self.stops[i])
                        .disabled(i == 2 || (i == 0 && self.disable_all));
                    root = root.child(row(100. + i as f32 * 70.).child(button));
                }
                return root;
            }
            let destination = if self.backdrop == 0xa3617a {
                SECOND
            } else {
                FIRST
            };
            let view = cx.weak_entity();
            #[cfg(target_os = "windows")]
            {
                let container = self.container.clone();
                root = root.on_mouse_down(MouseButton::Left, move |_, w, cx| {
                    if w.focused(cx).is_none() {
                        #[cfg(gpui_accesskit)]
                        w.focus(&container, cx);
                        #[cfg(not(gpui_accesskit))]
                        w.focus(&container);
                    }
                });
            }
            let notes = GlassLink::new("notes", "Field notes", destination)
                .disabled(self.disable_all)
                .track_focus(&self.stops[0])
                .on_open(move |url, _, cx| {
                    // Intercept every activation. The weighted counter also catches
                    // stale or truncated destinations after the same ID is reused.
                    let _ = view.update(cx, |v, cx| {
                        println!("link opened {url}");
                        v.actions += match url {
                            FIRST => 1,
                            SECOND => 100,
                            _ => -10000,
                        };
                        cx.notify();
                    });
                });
            let notes = if std::env::args_os().any(|arg| arg == "--guide") {
                notes.into_help().into_any_element()
            } else {
                notes.into_any_element()
            };
            root = root
                .bg(rgb(if dark { 0x1f2126 } else { 0xf5f5f7 }))
                .child(row(50.).child(notes));
            for (i, (title, style)) in [
                ("Bookmarks", GlassLabelStyle::TitleAndIcon),
                ("Downloads", GlassLabelStyle::TitleOnly),
                ("Favorites", GlassLabelStyle::IconOnly),
            ]
            .into_iter()
            .enumerate()
            {
                let marker = div().size(px(14.)).rounded_full().bg(rgb(0xf25c2e));
                root = root.child(
                    row(120. + i as f32 * 70.)
                        .child(GlassLabel::new(title, title, marker).style(style)),
                );
            }
            return root;
        }
        if self.variants {
            use GlassButtonStyle::*;
            // A destructive action keeps the ordinary glass treatment in the
            // SwiftUI fixture. The example only counts activations.
            let entries = [
                ("Browse", Bordered),
                ("Details", Plain),
                ("Remove", Glass),
                ("Save", Glass),
            ];
            for (i, (label, style)) in entries.into_iter().enumerate() {
                let view = cx.weak_entity();
                let button = GlassButton::new(label, label, move |_, cx| {
                    let _ = view.update(cx, |v, cx| {
                        v.actions += 1 << i;
                        cx.notify();
                    });
                })
                .style(style)
                .track_focus(&self.stops[i])
                .disabled(self.disable_all);
                let row = div()
                    .absolute()
                    .flex()
                    .items_center()
                    .justify_center()
                    .top(px(10. + 80. * i as f32))
                    .w_full()
                    .h(px(80.));
                if i == 3 {
                    let (save, on_return) = button.into_default_action();
                    root = root.on_key_down(on_return).child(row.child(save));
                } else {
                    root = root.child(row.child(button));
                }
            }
            return root;
        }
        use GlassButtonSize::*;
        let sizes = [Mini, Small, Regular, Large, ExtraLarge];
        for (i, focus) in self.stops.iter().enumerate() {
            if self.layout.hidden(i) {
                continue;
            }
            let view = cx.weak_entity();
            let label = if i % 2 == 0 { "Route" } else { "Soundings" };
            let button = GlassButton::new(("sample", i), label, move |_, cx| {
                let _ = view.update(cx, |v, cx| {
                    v.actions += 1 << i;
                    cx.notify();
                });
            })
            .prominent(self.prominent)
            .control_size(sizes[i / 2])
            .disabled(self.disable_all || (i == 4 && self.layout == Layout::Disabled))
            .track_focus(focus);
            root = root.child(
                div()
                    .absolute()
                    .flex()
                    .items_center()
                    .justify_center()
                    .left(px((i % 2 * 180) as f32))
                    .top(px((15 + i / 2 * 62) as f32))
                    .w(px(180.))
                    .h(px(62.))
                    .child(button),
            );
        }
        root
    }
}

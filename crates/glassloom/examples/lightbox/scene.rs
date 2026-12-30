//! A fixture provider supplies local images. No camera, scanner or paired phone is required.
use glassloom::{
    GlassButton, GlassButtonSize, GlassCommand, GlassCommandGroup, GlassCommandMenu,
    GlassDefaultToolbarItem::{Inspector, Sidebar},
    GlassImage, GlassImageData, GlassMenuBarExtra, GlassMenuBarStyle, GlassSegmentedPicker,
    GlassStatusItem, GlassToolbar, GlassToolbarPlacement, GlassWindow,
    commands::{ToggleInspector, ToggleSidebar},
    gpui::{
        self, App, Bounds, Context, Div, FontWeight, KeyDownEvent, Render, Window, WindowBounds,
        WindowOptions, div, prelude::*, px, rgb, size,
    },
};
use std::{io::Write, path::PathBuf};

gpui::actions!(lightbox, [TakePhoto, ScanDocument, AddSketch]);

const DEVICES: [&str; 4] = ["Scanner", "Tablet", "Offline", "Camera"];
// The sample provider owns device capabilities. The command menu stays the same.
const PHOTO: usize = 0;
const SCAN: usize = 1;
const SKETCH: usize = 2;
const CAPTURES: [&[usize]; DEVICES.len()] = [&[SCAN], &[PHOTO, SKETCH], &[], &[PHOTO]];
const LAYOUTS: [&str; 4] = ["Standard", "Moved", "Hidden", "Replaced"];
const TITLES: [&str; 3] = ["Delta survey", "Field record", "Contour study"];

// Generate two reproducible sample pages, each with its own paper and ink.
// The camera uses Fieldwork's embedded photograph.
fn page(sketch: bool, cx: &mut App) -> GlassImage {
    let mut bytes = Vec::with_capacity(640 * 384 * 4);
    for y in 0..384 {
        for x in 0..640 {
            let color: u32 = if sketch {
                let dx = x as f32 - 318.;
                let dy = y as f32 - 191.;
                let angle = dy.atan2(dx);
                let radius = (dx * dx * 0.36 + dy * dy).sqrt()
                    + 19. * (3. * angle).sin()
                    + 7. * (6. * angle).cos();
                if (20.0..154.0).contains(&radius) && radius.rem_euclid(15.) < 3. {
                    0x136f6a
                } else if (x - 433_i32).pow(2) + (y - 166_i32).pow(2) < 24 * 24 {
                    0xe87540
                } else {
                    0xe4f2eb
                }
            } else if (48..592).contains(&x) && (46..54).contains(&y) {
                0xcb6235
            } else if (48..264).contains(&x) && (84..112).contains(&y) {
                0x253f56
            } else if (420..592).contains(&x) && (84..284).contains(&y) {
                if y > 152 + (x - 420) / 3 {
                    0x286d74
                } else if y > 115 + (592 - x) / 3 {
                    0x6ab5b2
                } else {
                    0xffc17c
                }
            } else if (48..384).contains(&x)
                && (145..292).contains(&y)
                && y % 26 < 7
                && (y / 26 % 3 != 1 || x < 282)
            {
                0x75858b
            } else if (48..148).contains(&x) && (320..334).contains(&y) {
                0xcb6235
            } else {
                0xfff7e7
            };
            bytes.extend_from_slice(&(color << 8 | 255).to_be_bytes());
        }
    }
    GlassImage::from_rgba8(640, 384, 2., bytes, cx).unwrap()
}

fn heading(text: impl Into<glassloom::gpui::SharedString>) -> Div {
    div()
        .font_weight(FontWeight::SEMIBOLD)
        .text_size(px(18.))
        .child(text.into())
}

struct Lightbox {
    extra: GlassMenuBarExtra,
    status: Option<GlassStatusItem>,
    report: Option<PathBuf>,
    images: [GlassImage; 3],
    selected: Option<usize>,
    count: usize,
    device: usize,
    layout: usize,
    sidebar: bool,
    inspector: bool,
}

impl Lightbox {
    fn new(w: &mut Window, cx: &mut Context<Self>, report: Option<PathBuf>) -> Self {
        let menu = GlassCommandMenu::new("Capture").group(
            GlassCommandGroup::new("capture")
                .item(GlassCommand::new("Take Photo", TakePhoto))
                .item(GlassCommand::new("Scan Document", ScanDocument))
                .item(GlassCommand::new("Add Sketch", AddSketch)),
        );
        let extra = GlassMenuBarExtra::new("Capture", menu, size(px(288.), px(162.)), cx)
            .strength(0.68)
            .content_backing(0.72);
        #[cfg(gpui_accesskit)]
        w.focus(extra.focus_handle(), cx);
        #[cfg(not(gpui_accesskit))]
        w.focus(extra.focus_handle());
        #[cfg(target_os = "macos")]
        let registration = extra.install_with_panel(w, cx, Self::panel);
        #[cfg(not(target_os = "macos"))]
        let registration = extra.install(w, cx);
        cx.spawn(async move |weak, cx| {
            let result = registration.await;
            let _ = weak.update(cx, |this, cx| {
                this.status = result.ok();
                this.record(if this.status.is_some() {
                    "registered"
                } else {
                    "window-only"
                });
                cx.notify();
            });
        })
        .detach();
        cx.observe_window_activation(w, |this, w, cx| {
            if !w.is_window_active() && this.extra.is_presented_in(w, cx) {
                this.extra.dismiss(w, cx);
            }
        })
        .detach();
        let photo = GlassImageData::from_encoded(include_bytes!("../fieldwork/river.jpg"), 1.)
            .unwrap()
            .into_image(cx);
        Self {
            extra,
            status: None,
            report,
            images: [photo, page(false, cx), page(true, cx)],
            selected: None,
            count: 0,
            device: 0,
            layout: 0,
            sidebar: false,
            inspector: false,
        }
    }

    fn record(&self, event: &str) {
        if let Some(path) = &self.report {
            let mut f = std::fs::OpenOptions::new()
                .create(true)
                .append(true)
                .open(path)
                .unwrap();
            writeln!(
                f,
                "{}\t{}\t{}\t{}",
                event, DEVICES[self.device], LAYOUTS[self.layout], self.count
            )
            .unwrap();
        }
    }

    fn capture(&mut self, index: usize, cx: &mut Context<Self>) {
        // A device can disconnect after the command was queued.
        if !CAPTURES[self.device].contains(&index) {
            return;
        }
        self.selected = Some(index);
        self.count += 1;
        self.record(TITLES[index]);
        cx.notify();
    }

    fn layout(&mut self, cx: &mut Context<Self>) {
        self.layout = (self.layout + 1) % LAYOUTS.len();
        self.record("layout");
        cx.notify();
    }

    fn device(&mut self, index: usize, cx: &mut Context<Self>) {
        self.extra.invalidate_commands(cx);
        self.device = index;
        self.record("device");
        cx.notify();
    }

    fn change_style(&mut self, w: &mut Window, cx: &mut Context<Self>) {
        let next = match self.extra.style() {
            GlassMenuBarStyle::Menu => GlassMenuBarStyle::Panel,
            GlassMenuBarStyle::Panel => GlassMenuBarStyle::Menu,
        };
        self.extra.set_style(next, w, cx);
        self.record("style");
        cx.notify();
    }

    fn key(&mut self, e: &KeyDownEvent, w: &mut Window, cx: &mut Context<Self>) {
        if e.is_held || e.keystroke.modifiers != Default::default() {
            return;
        }
        match e.keystroke.key.as_str() {
            "d" => self.device((self.device + 1) % DEVICES.len(), cx),
            "l" => self.layout(cx),
            "v" => self.change_style(w, cx),
            "a" => self.extra.activate(w, cx),
            _ => {}
        }
    }

    fn toolbar(&self, cx: &mut Context<Self>) -> GlassToolbar {
        let mut bar = GlassToolbar::new("tools", heading("Lightbox"))
            .default_item(Sidebar)
            .default_item(Inspector)
            .item(self.extra.trigger("status"))
            .strength(0.68);
        match self.layout {
            1 => bar = bar.place_default(Sidebar, GlassToolbarPlacement::Trailing),
            2 => bar = bar.remove_default(Sidebar),
            3 => {
                let weak = cx.weak_entity();
                bar = bar.replace_default(
                    Sidebar,
                    GlassButton::new("clear", "Clear", move |_, cx| {
                        let _ = weak.update(cx, |this, cx| {
                            this.selected = None;
                            this.count = 0;
                            this.record("clear");
                            cx.notify();
                        });
                    })
                    .prominent(true),
                );
            }
            _ => {}
        }
        bar
    }

    fn panel(&self, cx: &mut Context<Self>) -> Div {
        let weak = cx.weak_entity();
        let done = self.extra.clone();
        div()
            .size_full()
            .flex()
            .flex_col()
            .justify_center()
            .px(px(18.))
            .gap(px(9.))
            .text_size(px(13.))
            .child(
                div()
                    .font_weight(FontWeight::SEMIBOLD)
                    .child("Capture source"),
            )
            .child(format!(
                "{}    /    {} {}",
                DEVICES[self.device],
                self.count,
                if self.count == 1 { "import" } else { "imports" }
            ))
            .child(if CAPTURES[self.device].is_empty() {
                "No device connected"
            } else {
                "Sample device connected"
            })
            .child(
                div()
                    .w_full()
                    .flex()
                    .items_center()
                    .justify_between()
                    .child(
                        GlassButton::new("cycle", "Next device", move |_, cx| {
                            let _ = weak.update(cx, |this, cx| {
                                this.device((this.device + 1) % DEVICES.len(), cx)
                            });
                        })
                        .control_size(GlassButtonSize::Regular)
                        .track_focus(self.extra.panel_focus()),
                    )
                    .child(
                        GlassButton::new("done", "Done", move |w, cx| done.dismiss(w, cx))
                            .control_size(GlassButtonSize::Regular),
                    ),
            )
    }

    fn board(&self) -> Div {
        let mut board = div()
            .relative()
            .w_full()
            .h(px(288.))
            .rounded(px(18.))
            .overflow_hidden()
            .bg(rgb(0x143347))
            .text_color(rgb(0xffffff))
            .flex()
            .flex_col()
            .items_center()
            .justify_center()
            .gap(px(12.));
        if let Some(i) = self.selected {
            board = board
                .child(
                    div().w(px(320.)).h(px(192.)).child(
                        self.images[i]
                            .clone()
                            .resizable()
                            .scaled_to_fill()
                            .clipped(),
                    ),
                )
                .child(heading(format!("{:02}   /   {}", self.count, TITLES[i])));
        } else {
            board = board
                .child(
                    div()
                        .w(px(70.))
                        .h(px(52.))
                        .rounded(px(10.))
                        .border_2()
                        .border_color(rgb(0x76d4c7))
                        .flex()
                        .items_center()
                        .justify_center()
                        .child(div().size(px(26.)).rounded_full().bg(rgb(0x76d4c7))),
                )
                .child(heading("Ready to import"))
                .child(
                    div()
                        .text_color(rgb(0xb1ced4))
                        .child("Choose Capture to see available actions"),
                );
        }
        if self.sidebar {
            board = board.child(
                div()
                    .absolute()
                    .left_0()
                    .top_0()
                    .h_full()
                    .w(px(136.))
                    .p(px(16.))
                    .bg(rgb(0x235767))
                    .flex()
                    .flex_col()
                    .gap(px(14.))
                    .child(heading("Sources"))
                    .children(DEVICES.into_iter().enumerate().map(|(i, name)| {
                        div()
                            .text_color(rgb(if i == self.device { 0xffcd79 } else { 0xd1e4e7 }))
                            .child(name)
                    })),
            );
        }
        if self.inspector {
            board = board.child(
                div()
                    .absolute()
                    .right_0()
                    .top_0()
                    .h_full()
                    .w(px(136.))
                    .p(px(16.))
                    .bg(rgb(0x415176))
                    .flex()
                    .flex_col()
                    .gap(px(14.))
                    .child(heading("Details"))
                    .child("Imports")
                    .child(heading(self.count.to_string()))
                    .child("Source")
                    .child(DEVICES[self.device]),
            );
        }
        board
    }
}

impl Render for Lightbox {
    fn render(&mut self, _: &mut Window, cx: &mut Context<Self>) -> impl IntoElement {
        let pick = cx.weak_entity();
        let style = cx.weak_entity();
        let layout = cx.weak_entity();
        let available = CAPTURES[self.device];
        let next = if self.extra.style() == GlassMenuBarStyle::Menu {
            "Use panel"
        } else {
            "Use menu"
        };
        div()
            .relative()
            .size_full()
            .text_color(rgb(0x13324a))
            .bg(rgb(0xf2f4f5))
            .text_size(px(14.))
            .on_key_down(cx.listener(Self::key))
            .on_action(cx.listener(|this, _: &ToggleSidebar, _, cx| {
                this.sidebar = !this.sidebar;
                this.record("sidebar");
                cx.notify();
            }))
            .on_action(cx.listener(|this, _: &ToggleInspector, _, cx| {
                this.inspector = !this.inspector;
                this.record("inspector");
                cx.notify();
            }))
            .when(available.contains(&SCAN), |d| {
                d.on_action(cx.listener(|this, _: &ScanDocument, _, cx| this.capture(SCAN, cx)))
            })
            .when(available.contains(&SKETCH), |d| {
                d.on_action(cx.listener(|this, _: &AddSketch, _, cx| this.capture(SKETCH, cx)))
            })
            .when(available.contains(&PHOTO), |d| {
                d.on_action(cx.listener(|this, _: &TakePhoto, _, cx| this.capture(PHOTO, cx)))
            })
            .child(self.toolbar(cx))
            .child(
                div()
                    .px(px(20.))
                    .pt(px(8.))
                    .flex()
                    .flex_col()
                    .gap(px(14.))
                    .child(self.board())
                    .child(
                        div()
                            .w_full()
                            .flex()
                            .items_center()
                            .justify_between()
                            .child(GlassSegmentedPicker::new(
                                "sources",
                                "Device",
                                DEVICES,
                                self.device,
                                move |index, _, cx| {
                                    let _ = pick.update(cx, |this, cx| this.device(index, cx));
                                },
                            ))
                            .child(GlassButton::new("style", next, move |w, cx| {
                                let _ = style.update(cx, |this, cx| this.change_style(w, cx));
                            }))
                            .child(GlassButton::new("layout", "Layout", move |_, cx| {
                                let _ = layout.update(cx, |this, cx| this.layout(cx));
                            })),
                    )
                    .child(
                        div()
                            .w_full()
                            .flex()
                            .items_center()
                            .justify_between()
                            .text_color(rgb(0x486578))
                            .child(format!(
                                "{} toolbar    /    {}",
                                LAYOUTS[self.layout],
                                if self.status.is_some() {
                                    "Status item installed"
                                } else {
                                    "In-window controls"
                                }
                            ))
                            .child("D  Device     V  View     L  Layout"),
                    ),
            )
            .child(self.extra.overlay("capture-layer", || self.panel(cx)))
    }
}

pub fn install(cx: &mut App, configure: fn(&Window), report: Option<PathBuf>) {
    let extent = size(px(680.), px(456.));
    GlassWindow::new(
        move |cx| WindowOptions {
            window_bounds: Some(WindowBounds::Windowed(Bounds::centered(None, extent, cx))),
            window_min_size: Some(extent),
            app_id: Some("com.cloakyard.glassloom.Lightbox".into()),
            ..Default::default()
        },
        move |w, cx| {
            configure(w);
            w.set_window_title("Lightbox");
            cx.new(|cx| Lightbox::new(w, cx, report.clone()))
        },
    )
    .show(cx);
    cx.activate(true);
}
